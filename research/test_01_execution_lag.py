"""Test 1 (improvements.md A1): one-day execution lag, on TRAIN only.

Hypothesis: filling on the same close that generates the signal overstates returns
(bid-ask bounce / closing-print noise, GGR 2006). With EXECUTION_LAG=1 the edge should
shrink. Lag 2 separates a one-off bounce effect (lag1 ~= lag2) from a fast-decaying
signal (monotone decline).

Also re-checks that the decisions taken at lag 0 still hold at lag 1:
  - exit band EXIT_TP=-0.5 vs exit at the mean (ADR-0004)
  - the pending 60-day time stop (ADR-0015)

Run:  uv run --project ~/quant python -m research.test_01_execution_lag
"""
from __future__ import annotations

import itertools

import pandas as pd

from pairs import config as cfg
from pairs import tune

BASELINE_TRAIN_SHARPE = 0.8217180913117548       # outputs/summary.json, v1.0-paper


def main():
    prepared = tune.prepare_windows(with_volume=False, with_regime=False)
    rows = []
    grid = itertools.product([0, 1, 2], [-0.5, 0.0], [0, 60])
    for lag, tp, tstop in grid:
        cfg.EXECUTION_LAG, cfg.EXIT_TP, cfg.EXIT_MAX_DAYS = lag, tp, tstop
        s = tune.evaluate(prepared, "train")
        rows.append({"lag": lag, "EXIT_TP": tp, "time_stop": tstop,
                     "sharpe": s["sharpe"], "ann": s["annualized_return"],
                     "max_dd": s["max_drawdown"], "hit": s["hit_rate"],
                     "trades": s["total_trades"], "hold": s["avg_holding_days"],
                     "force%": s["force_close_pct"]})
    cfg.EXECUTION_LAG, cfg.EXIT_TP, cfg.EXIT_MAX_DAYS = 0, -0.5, 0

    df = pd.DataFrame(rows)
    base = df[(df.lag == 0) & (df.EXIT_TP == -0.5) & (df.time_stop == 0)].sharpe.iloc[0]
    assert abs(base - BASELINE_TRAIN_SHARPE) < 1e-9, f"lag=0 no longer reproduces baseline: {base}"
    print("lag=0 reproduces the v1.0-paper TRAIN baseline exactly.\n")

    out = cfg.ROOT / "outputs" / "phase_replay" / "test_01_execution_lag.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    fmt = {"sharpe": "{:.3f}", "ann": "{:.2%}", "max_dd": "{:.2%}", "hit": "{:.2%}",
           "hold": "{:.1f}", "force%": "{:.1%}"}
    show = df.copy()
    for c, f in fmt.items():
        show[c] = show[c].map(f.format)
    print(show.to_string(index=False))
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
