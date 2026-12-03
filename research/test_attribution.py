"""Post-decision TEST attribution (diagnostic only; nothing is selected from it).

The adopted configuration was frozen on TRAIN and read on TEST once (pairs.run). TEST came in
far below TRAIN (Sharpe 0.15 vs 0.79). This script asks *which step* lost the edge out of
sample, by replaying the cumulative chain on TEST. Every config below was already decided
before this script ran; its output may only be reported, never used to pick a config.

    uv run --project ~/quant python -m research.test_attribution
"""
from __future__ import annotations

from pairs import config as cfg
from pairs import selection as sel
from research import harness as H

OUT = cfg.ROOT / "outputs" / "improvement_tests"

LAG1_LEG = dict(RETURN_BASIS="leg", REQUIRE_SHORTABLE=False, COST_CASH_BPS=0.0, COST_FUT_BPS=0.0,
                Z_LEVEL="formation", RANK_BY="ssd", PIT_TURNOVER_TOP_N=0)
CHAIN = [
    ("lag-1 baseline (ADR-0016)", LAG1_LEG),
    ("+ gross basis", dict(LAG1_LEG, RETURN_BASIS="gross")),
    ("+ shortable gate", dict(LAG1_LEG, RETURN_BASIS="gross", REQUIRE_SHORTABLE=True)),
    ("+ costs 17/8", dict(LAG1_LEG, RETURN_BASIS="gross", REQUIRE_SHORTABLE=True,
                          COST_CASH_BPS=17.0, COST_FUT_BPS=8.0)),
    ("+ PIT top 200", dict(LAG1_LEG, RETURN_BASIS="gross", REQUIRE_SHORTABLE=True,
                           COST_CASH_BPS=17.0, COST_FUT_BPS=8.0, PIT_TURNOVER_TOP_N=200)),
    ("+ EWMA level", dict(LAG1_LEG, RETURN_BASIS="gross", REQUIRE_SHORTABLE=True,
                          COST_CASH_BPS=17.0, COST_FUT_BPS=8.0, PIT_TURNOVER_TOP_N=200,
                          Z_LEVEL="ewma")),
    ("+ SSD+crossings = ADOPTED", {}),
]


def main():
    rows, cache = [], {}
    for label, kv in CHAIN:
        with H.overrides(**kv):
            key = cfg.PIT_TURNOVER_TOP_N
            if key not in cache:
                cache[key] = H.prepare(splits=("test",))
            m, _, _ = H.evaluate(cache[key], "test", rank=sel.rank_verified)
        rows.append({"config": label, **m})
        print(label, round(m["sharpe"], 3), flush=True)
    df, txt = H.table(rows, ["config", "sharpe", "ann", "max_dd", "trades", "hit", "force%",
                             "book_pnl", "runaway_pnl", "cost_sum"])
    print("\nTEST attribution (diagnostic, post-decision):\n" + txt)
    df.to_csv(OUT / "test_attribution.csv", index=False)


if __name__ == "__main__":
    main()
