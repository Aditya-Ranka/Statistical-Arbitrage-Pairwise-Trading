"""Stress-gated residual-reversal book (round 2, C3'; ADR-0029). Pre-registered 2026-12-04.

Prior (not fitted): reversal returns are the price of liquidity provision, and their
conditional Sharpe rises with implied volatility (Nagel 2012, RFS; Hameed & Mian 2015: intra-
industry reversals stronger in volatile times). The round-2 book (K1) died after 2021 while
India's liquidity was abundant; its one strong recent half (2025H1) was a stress period.

Rules, frozen BEFORE any gated result was computed:
  * Book: K1 = residual reversal, look-backs 5+10+21+42 netted, partial trading 0.25,
    no-trade band 1.0 (research/final_stack.book). Costs 17/8 bp + rolls, lag 1.
  * PRIMARY gate G1: hold the book only on days when India VIX close > its trailing 252-day
    median (data up to and including t; applied to W[t], so filled at t+1). Otherwise target 0.
  * SECONDARY gate G2 (reported, not used for the decision): VIX > trailing 252-day 70th pct.
  * (A forward-test rule was registered here and voided the same day; G1 failed on TRAIN
    and the family is closed -- ADR-0029.)

Historical numbers printed here: TRAIN is clean; 2022-2026 has already been read for this
book family (ADR-0028), so those rows are descriptive only and cannot support adoption.

    uv run --project ~/quant python -m research.stress_reversal
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from pairs import config as cfg
from pairs import metrics as met
from research import breadth as B
from research import combos as C
from research import final_stack as F

VIX_CSV = cfg.DATA_DIR / "india_vix.csv"
OUT = B.OUT
SPEC = {"looks": [5, 10, 21, 42], "alpha": 0.25, "band": 1.0, "gate": "vix > rolling252 median",
        "gate_window": 252, "cash_bps": 17.0, "fut_bps": 8.0, "lag": 1, "frozen": "2026-12-04"}


def load_vix():
    v = pd.read_csv(VIX_CSV, index_col=0, parse_dates=True).iloc[:, 0]
    return v.sort_index()


def gate(vix, index, q=0.5, win=252):
    v = vix.reindex(index).ffill()
    thr = vix.rolling(win, min_periods=120).quantile(q).reindex(index).ffill()
    return (v > thr).astype(float)


def gated_book(px, vol, sector, vix, q=0.5, **cost):
    elig, r_sig, r = B.eligibility(px, vol)
    res, _ = B.residuals(r_sig, sector)
    tgt = B.scale(sum(C.zscore_target(res, elig, sector, L) for L in SPEC["looks"]))
    g = gate(vix, tgt.index, q=q, win=SPEC["gate_window"])
    W = C.band_trade(tgt.mul(g, axis=0), SPEC["alpha"], SPEC["band"])   # gate the target
    W = W.mul(g, axis=0)                                                 # and go flat when off
    gross, net, to = B.book_returns(W, r, cost.get("cash"), cost.get("fut"), lag=SPEC["lag"])
    return gross, net, to, g


def stats(x, lo, hi):
    x = x[(x.index >= lo) & (x.index < hi)]
    eq = met.equity_curve(x)
    return {"sharpe": met.sharpe(x), "ann": met.annualized_return(eq, len(x)),
            "max_dd": met.max_drawdown(eq)}


def main():
    px, vol, sector = B.load_panel()
    vix = load_vix()
    rows = []
    k1g, k1n, k1to = F.book(px, vol, sector)
    runs = {"K1 ungated": (k1g, k1n, k1to, None)}
    for name, q in (("G1 VIX > 1y median (PRIMARY)", 0.5), ("G2 VIX > 1y 70th pct", 0.7)):
        runs[name] = gated_book(px, vol, sector, vix, q=q)
    periods = [("TRAIN 2016-21 (clean)", "2016-01-01", cfg.TRAIN_END),
               ("2022-25 (already read, descriptive)", cfg.TRAIN_END, "2026-01-01"),
               ("2026 Jan-May (descriptive)", "2026-01-01", "2026-06-01")]
    for name, (g, n, to, gt) in runs.items():
        for plab, lo, hi in periods:
            sg, sn = stats(g, lo, hi), stats(n, lo, hi)
            on = float(gt[(gt.index >= lo) & (gt.index < hi)].mean()) if gt is not None else 1.0
            rows.append({"book": name, "period": plab, "gross_sharpe": sg["sharpe"],
                         "net_sharpe": sn["sharpe"], "net_ann": sn["ann"], "net_max_dd": sn["max_dd"],
                         "time_on": on, "turnover": to})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "stress_reversal_history.csv", index=False)
    # Nagel check on TRAIN: is ungated gross P&L higher on high-VIX days? (the prior itself)
    g_on = gate(vix, k1g.index, 0.5)
    tr = (k1g.index >= "2016-01-01") & (k1g.index < cfg.TRAIN_END)
    hi = k1g[tr & (g_on.shift(2).fillna(0) > 0).values]      # P&L earned under a gate known 2 bars earlier
    lo_ = k1g[tr & (g_on.shift(2).fillna(0) == 0).values]
    nagel = {"train_gross_sharpe_high_vix": met.sharpe(hi), "train_gross_sharpe_low_vix": met.sharpe(lo_),
             "train_mean_bp_high": float(hi.mean() * 1e4), "train_mean_bp_low": float(lo_.mean() * 1e4)}
    json.dump({"spec": SPEC, "nagel_check_train": nagel}, open(OUT / "stress_reversal_spec.json", "w"),
              indent=2)
    print(df.round(3).to_string(index=False))
    print("Nagel check (TRAIN, ungated K1 gross):", {k: round(v, 3) for k, v in nagel.items()})


if __name__ == "__main__":
    main()
