"""Grid-search the exit policy (EXIT_TP, STOP_LOSS) on the TRAIN set ONLY.

Selection (Stage A/B) is independent of the exit parameters, so we run it ONCE per
window and cache the nominated pairs, then sweep the exit grid by re-running only the
(cheap) trading step. Configs are ranked by a TRAIN objective.

Discipline: choose parameters here on TRAIN, then read the TEST result ONCE via
`python -m pairs.run` with the chosen values set in config.py. Do not pick based on
TEST -- that burns the hold-out.

Run:  python -m pairs.tune
"""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

from . import backtest as bt
from . import config as cfg
from . import data as datamod
from . import metrics as met
from . import regime as reg
from . import selection as sel
from . import signal as sig
from . import universe as uni
from . import volume as vol


def prepare_windows(with_volume=None, with_regime=None):
    """Run selection once per window; cache nominated pairs + trade prices + split.

    This is the expensive step (cointegration), and it does NOT depend on the exit
    parameters, so we do it a single time and reuse it across the whole grid.

    `with_volume` loads the relative-volume frame for the A-L entry gate; `with_regime`
    fits the per-pair Markov-switching model and caches each nominated pair's filtered
    broken-prob series. Both default to whether their feature is currently on, so the
    baseline stays reproducible from the price cache alone (no volume load, no MS-AR fits).
    PASS with_volume=True / with_regime=True WHEN SWEEPING those levers: a sweep sets the
    cfg threshold *after* this function runs, so the default would cache nothing and the
    lever would never fire -- silently returning baseline numbers that look like a sweep.
    """
    with_volume = (cfg.VW_MAX_REL_VOL > 0) if with_volume is None else with_volume
    with_regime = (cfg.REGIME_EXIT_PROB > 0) if with_regime is None else with_regime
    universe = uni.load_universe()
    prices = datamod.load_prices(universe["ticker"].tolist(), cfg.START_DATE, cfg.END_DATE)
    relvol = vol.relative_volume(
        datamod.load_volumes(universe["ticker"].tolist(), cfg.START_DATE, cfg.END_DATE)) \
        if with_volume else None
    prepared = []
    for fs, fe, ts, te in bt.make_windows(prices.index):
        fprices = prices[(prices.index >= fs) & (prices.index < fe)]
        tprices = prices[(prices.index >= ts) & (prices.index < te)]
        if len(fprices) < 60 or len(tprices) < 10:
            continue
        elig = uni.eligible_tickers(fprices, tprices, universe)
        fits = sel.select(fprices, uni.candidate_pairs(elig, universe))
        for f in fits:
            sig.verify(f)
        nominated = sorted([f for f in fits if f.verified], key=lambda f: f.ssd)[:cfg.N_PAIRS]
        split = "test" if pd.Timestamp(ts) >= pd.Timestamp(cfg.TRAIN_END) else "train"

        tregime = None
        if with_regime:
            tregime = {}
            for f in nominated:
                sub = tprices[[f.t_i, f.t_j]].dropna()
                tspread = np.log(sub[f.t_i]) - (f.alpha + f.beta * np.log(sub[f.t_j]))
                tregime[f"{f.t_i}-{f.t_j}"] = reg.broken_prob(f.spread, tspread)

        prepared.append({"nominated": nominated, "tprices": tprices, "split": split,
                         "trelvol": relvol.reindex(tprices.index)
                                    if relvol is not None else None,
                         "tregime": tregime})
    return prepared


def evaluate(prepared, split):
    """Re-trade the prepared windows of one split with the CURRENT cfg exit params."""
    daily_parts, trades = [], []
    for w in prepared:
        if w["split"] != split or not w["nominated"]:
            continue
        pnl_cols = {}
        treg = w.get("tregime")
        for f in w["nominated"]:
            pname = f"{f.t_i}-{f.t_j}"
            tr, dp = bt.trade_pair(f, w["tprices"], w.get("trelvol"),
                                   treg.get(pname) if treg else None)
            pnl_cols[pname] = dp
            trades.extend(vars(t) for t in tr)
        row_sum = pd.DataFrame(pnl_cols).fillna(0.0).sum(axis=1)
        daily_parts.append(row_sum / len(w["nominated"]))          # committed capital
    daily = pd.concat(daily_parts).sort_index() if daily_parts else pd.Series(dtype=float)
    tdf = pd.DataFrame(trades)
    s, _ = met.summarize(daily, tdf, tdf["pair"].nunique() if len(tdf) else 0, split)
    s["hit_rate"] = float((tdf["net_return"] > 0).mean()) if len(tdf) else 0.0
    if len(tdf):
        mix = tdf["exit_reason"].value_counts()
        s["force_close_pct"] = float(mix.get("force_close", 0) / len(tdf))
        s["stop_loss_pct"] = float(mix.get("stop_loss", 0) / len(tdf))
    else:
        s["force_close_pct"] = s["stop_loss_pct"] = 0.0
    return s


def grid_search(exit_tps, stop_losses, objective="sharpe"):
    """Return a TRAIN-only results table over the (EXIT_TP x STOP_LOSS) grid."""
    prepared = prepare_windows()
    rows = []
    for tp, sl in itertools.product(exit_tps, stop_losses):
        cfg.EXIT_TP, cfg.STOP_LOSS = tp, sl
        s = evaluate(prepared, "train")
        rows.append({
            "EXIT_TP": tp, "STOP_LOSS": sl,
            "sharpe": s["sharpe"], "ann_return": s["annualized_return"],
            "hit_rate": s["hit_rate"], "max_dd": s["max_drawdown"],
            "trades": s["total_trades"], "avg_hold": s["avg_holding_days"],
            "force_close%": s["force_close_pct"], "stop%": s["stop_loss_pct"],
        })
    return pd.DataFrame(rows).sort_values(objective, ascending=False).reset_index(drop=True)


if __name__ == "__main__":
    EXIT_TPS = [-0.5, -0.25, 0.0, 0.25, 0.5]
    STOP_LOSSES = [0.0, 2.5, 3.0, 3.5, 4.0]          # 0 = off; must be > ENTRY to be meaningful
    print(f"Grid search on TRAIN only ({cfg.START_DATE}..{cfg.TRAIN_END}); "
          f"ENTRY={cfg.ENTRY}, N_PAIRS={cfg.N_PAIRS}")
    print(f"EXIT_TP in {EXIT_TPS}  x  STOP_LOSS in {STOP_LOSSES}\n")
    table = grid_search(EXIT_TPS, STOP_LOSSES, objective="sharpe")
    pd.set_option("display.width", 140, "display.max_rows", None)
    fmt = {"sharpe": "{:.3f}", "ann_return": "{:.2%}", "hit_rate": "{:.2%}",
           "max_dd": "{:.2%}", "force_close%": "{:.2%}", "stop%": "{:.2%}",
           "avg_hold": "{:.1f}"}
    show = table.copy()
    for c, f in fmt.items():
        show[c] = show[c].map(lambda v: f.format(v))
    print(show.to_string(index=False))
    base = table[(table.EXIT_TP == 0.0) & (table.STOP_LOSS == 0.0)].iloc[0]
    best = table.iloc[0]
    print(f"\nbaseline (0.0, 0off): sharpe={base.sharpe:.3f}  hit={base.hit_rate:.2%}  ann={base.ann_return:.2%}")
    print(f"best by TRAIN sharpe : EXIT_TP={best.EXIT_TP}  STOP_LOSS={best.STOP_LOSS}  "
          f"sharpe={best.sharpe:.3f}  hit={best.hit_rate:.2%}  ann={best.ann_return:.2%}")
    print("\nNext: set the chosen EXIT_TP/STOP_LOSS in config.py, then `python -m pairs.run` to read TEST once.")
