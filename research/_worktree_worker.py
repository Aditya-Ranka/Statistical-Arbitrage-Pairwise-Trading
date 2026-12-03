"""Worker for research/phase_replay.py: runs INSIDE the kalman-filter-research worktree
(PYTHONPATH points at it), so `pairs` here is that branch's package. Changes no files;
all settings are set in memory. Prints one JSON line: {static, frag, kb, ka}.

Usage (called by phase_replay):  python _worktree_worker.py <train|test|full>
"""
import json
import sys

import numpy as np
import pandas as pd

from pairs import backtest as bt
from pairs import config as cfg
from pairs import data as datamod
from pairs import metrics as met
from pairs import selection as sel
from pairs import signal as sig
from pairs import universe as uni

split = sys.argv[1] if len(sys.argv) > 1 else "train"
splits = {"train", "test"} if split == "full" else {split}

# Baseline as of v1.0-paper; fragility gates inert inside verify(), applied below instead.
cfg.EXIT_TP, cfg.STOP_LOSS, cfg.N_PAIRS = -0.5, 0.0, 26
cfg.CROSS_MIN, cfg.HURST_MAX, cfg.BETA_DRIFT_MAX = 0, 999.0, 999.0
cfg.KALMAN_DELTA = 1e-7                      # TRAIN-best delta for both A and B (ADR-0011)

universe = uni.load_universe()
prices = datamod.load_prices(universe["ticker"].tolist(), cfg.START_DATE, cfg.END_DATE)
windows = []
for fs, fe, ts, te in bt.make_windows(prices.index):
    sp = "test" if pd.Timestamp(ts) >= pd.Timestamp(cfg.TRAIN_END) else "train"
    if sp not in splits:
        continue
    fpr = prices[(prices.index >= fs) & (prices.index < fe)]
    tpr = prices[(prices.index >= ts) & (prices.index < te)]
    if len(fpr) < 60 or len(tpr) < 10:
        continue
    fits = sel.select(fpr, uni.candidate_pairs(uni.eligible_tickers(fpr, tpr, universe), universe))
    for f in fits:
        sig.verify(f)
    verified = sorted([f for f in fits if f.verified], key=lambda f: f.ssd)
    windows.append((verified, fpr, tpr))


def fragility_pool(verified):
    """Illustrative gate: per window, drop the worst 15% on EACH fragility stat
    (fewest mean-crossings, highest Hurst, highest beta-drift), then rank by SSD."""
    if len(verified) < 4:
        return verified
    cr = np.array([f.n_crossings for f in verified], float)
    hu = np.array([f.hurst for f in verified], float)
    bd = np.array([f.beta_drift for f in verified], float)
    keep = (cr > np.nanquantile(cr, 0.15)) | np.isnan(cr)
    keep &= (hu < np.nanquantile(hu, 0.85)) | np.isnan(hu)
    keep &= (bd < np.nanquantile(bd, 0.85)) | np.isnan(bd)
    return [f for f, k in zip(verified, keep) if k]


def run(mode, gate=False):
    cfg.SIGNAL_MODE = mode
    parts, trades = [], []
    for verified, fpr, tpr in windows:
        nominated = (fragility_pool(verified) if gate else verified)[:cfg.N_PAIRS]
        if not nominated:
            continue
        cols = {}
        for f in nominated:
            tr, dp = bt.trade_pair(f, fpr, tpr)
            cols[f"{f.t_i}-{f.t_j}"] = dp
            trades.extend(vars(t) for t in tr)
        parts.append(pd.DataFrame(cols).fillna(0.0).sum(axis=1) / len(nominated))
    daily = pd.concat(parts).sort_index()
    tdf = pd.DataFrame(trades)
    eq = met.equity_curve(daily)
    return {"sharpe": met.sharpe(daily), "ann_return": met.annualized_return(eq, len(daily)),
            "max_dd": met.max_drawdown(eq), "hit_rate": float((tdf["gross_return"] > 0).mean()),
            "trades": int(len(tdf)),
            "force_close_pct": float((tdf["exit_reason"] == "force_close").mean()),
            "avg_hold": float(tdf["holding_days"].mean())}


out = {"static": run("static"), "frag": run("static", gate=True),
       "kb": run("kalman_b"), "ka": run("kalman_a")}
print(json.dumps(out))
