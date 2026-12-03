"""Shared harness for the improvements.md test queue.

prepare(): run Stage A/B once per window and keep ALL verified fits ranked by SSD, so that
N_PAIRS, ranking and pool filters are cheap slices of the same funnel.
evaluate(): trade one split under the CURRENT cfg; committed capital; returns metrics,
the trade log and the daily series.

TEST discipline: callers pass split="train" unless a test is the single, recorded TEST read
for an adopted change.
"""
from __future__ import annotations

import contextlib

import numpy as np
import pandas as pd

from pairs import backtest as bt
from pairs import config as cfg
from pairs import data as datamod
from pairs import metrics as met
from pairs import selection as sel
from pairs import signal as sig
from pairs import universe as uni
from pairs import volume as vol


@contextlib.contextmanager
def overrides(**kv):
    old = {k: getattr(cfg, k) for k in kv}
    try:
        for k, v in kv.items():
            setattr(cfg, k, v)
        yield
    finally:
        for k, v in old.items():
            setattr(cfg, k, v)


def split_of(ts):
    return "test" if pd.Timestamp(ts) >= pd.Timestamp(cfg.TRAIN_END) else "train"


def prepare(splits=("train",), with_volume=True, prices=None, volumes=None, universe=None,
            keep_fits=False):
    """Selection once per window under the current cfg (geometry, offset, PIT screen)."""
    universe = uni.load_universe() if universe is None else universe
    tickers = universe["ticker"].tolist()
    prices = datamod.load_prices(tickers, cfg.START_DATE, cfg.END_DATE) if prices is None else prices
    if volumes is None and (with_volume or cfg.PIT_TURNOVER_TOP_N > 0):
        volumes = datamod.load_volumes(tickers, cfg.START_DATE, cfg.END_DATE)
    relvol = vol.relative_volume(volumes) if (with_volume and volumes is not None) else None
    out = []
    for fs, fe, ts, te in bt.make_windows(prices.index):
        split = split_of(ts)
        if split not in splits:
            continue
        fpr = prices[(prices.index >= fs) & (prices.index < fe)]
        tpr = prices[(prices.index >= ts) & (prices.index < te)]
        if len(fpr) < 60 or len(tpr) < 10:
            continue
        elig = uni.eligible_tickers(fpr, tpr, universe)
        if cfg.PIT_TURNOVER_TOP_N > 0:
            elig = uni.pit_turnover_filter(elig, fpr, volumes)
        fits = sel.select(fpr, uni.candidate_pairs(elig, universe))
        for f in fits:
            sig.verify(f)
        verified = sorted([f for f in fits if f.verified], key=lambda f: f.ssd)
        out.append({"verified": verified, "fits": fits if keep_fits else None,
                    "fprices": fpr, "tprices": tpr, "split": split, "trade_start": ts,
                    "trelvol": relvol.reindex(tpr.index) if relvol is not None else None})
    return out


def nominate(w, n_pairs=None, pool=None, rank=None):
    n_pairs = cfg.N_PAIRS if n_pairs is None else n_pairs
    cand = w["verified"] if pool is None else pool(w)
    cand = rank(cand) if rank is not None else sel.rank_verified(cand)   # cfg.RANK_BY
    return cand[:n_pairs]


def evaluate(prepared, split="train", n_pairs=None, pool=None, rank=None, weights=None,
             opens=None, entry_gate=None, fit_hook=None):
    """Committed-capital metrics for one split ("train" | "test" | "full")."""
    parts, trades = [], []
    for w in prepared:
        if split != "full" and w["split"] != split:
            continue
        nominated = nominate(w, n_pairs, pool, rank)
        if not nominated:
            continue
        wts = weights(nominated) if weights else np.ones(len(nominated))
        cols = {}
        for f, wt in zip(nominated, wts):
            if fit_hook is not None:
                fit_hook(f, w)
            gate = entry_gate(w) if entry_gate is not None else None
            tr, dp = bt.trade_pair(f, w["tprices"], w["trelvol"], form_prices=w["fprices"],
                                   trade_opens=opens, entry_gate=gate)
            cols[f"{f.t_i}-{f.t_j}"] = dp * wt
            for t in tr:
                row = vars(t).copy()
                row["split"] = w["split"]
                row["half_life"] = f.half_life
                row["window_start"] = w["trade_start"]
                row["ssd"] = f.ssd
                trades.append(row)
        parts.append(pd.DataFrame(cols).fillna(0.0).sum(axis=1) / len(nominated))
    daily = pd.concat(parts).sort_index() if parts else pd.Series(dtype=float)
    daily = met.vol_target(daily)
    tdf = pd.DataFrame(trades)
    return metrics(daily, tdf), tdf, daily


def metrics(daily, tdf):
    eq = met.equity_curve(daily)
    n = len(tdf)
    out = {"sharpe": met.sharpe(daily), "ann": met.annualized_return(eq, len(daily)),
           "max_dd": met.max_drawdown(eq), "trades": n}
    if n:
        runaway = (tdf.exit_reason == "force_close") & (tdf.exit_z.abs() > tdf.entry_z.abs())
        out.update({"hit": float((tdf.net_return > 0).mean()),
                    "force%": float((tdf.exit_reason == "force_close").mean()),
                    "hold": float(tdf.holding_days.mean()),
                    "book_pnl": float(tdf.net_return.sum()),
                    "runaway_pnl": float(tdf.loc[runaway, "net_return"].sum()),
                    "cost_sum": float(tdf.cost.sum())})
    return out


def table(rows, cols=None):
    df = pd.DataFrame(rows)
    fmt = {"sharpe": "{:.3f}", "ann": "{:.2%}", "max_dd": "{:.2%}", "hit": "{:.1%}",
           "force%": "{:.1%}", "hold": "{:.1f}", "book_pnl": "{:+.2f}", "runaway_pnl": "{:+.2f}",
           "cost_sum": "{:.2f}"}
    show = df.copy() if cols is None else df[cols].copy()
    for c, f in fmt.items():
        if c in show:
            show[c] = show[c].map(lambda v: f.format(v) if pd.notna(v) else "")
    return df, show.to_string(index=False)
