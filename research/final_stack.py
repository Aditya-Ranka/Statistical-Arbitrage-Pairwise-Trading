"""Round-2 final: pre-registered stacks of the combinations that passed on TRAIN.

Candidates were fixed BEFORE this script ran (2026-12-04), from components that beat all
their parts in both TRAIN halves (combos_train.csv), plus the two that did not quite pass
(dispersion conditioning, pairs blend) so their stacked value is measured, not assumed:
  K1  netted reversal L=5+10+21+42, partial trading 0.25, no-trade band 1.0
  K2  K1 x dispersion conditioning
  K3  K1 blended 50/50 risk with the adopted pairs book
  K4  K2 blended 50/50 risk with the adopted pairs book
Selection: highest 2016-18 net Sharpe among candidates whose 2019-21 net Sharpe also >= 1.0.
Then robustness (lag 2, costs x1.5, long side via futures), deflated Sharpe over every
round-1 + round-2 trial, ONE TEST read (2022-2025) and the fresh window (Jun-Nov 2026) for
the selected stack only.

    uv run --project ~/quant python -m research.final_stack
"""
from __future__ import annotations

import glob
import json

import numpy as np
import pandas as pd

from pairs import config as cfg
from pairs import metrics as met
from research import breadth as B
from research import combos as C
from research import harness as H
from research.final_validation import deflated_sharpe

OUT = B.OUT
LOOKS = (5, 10, 21, 42)


def book(px, vol, sector, cond=False, lag=1, cash=None, fut=None):
    elig, r_sig, r = B.eligibility(px, vol)
    res, _ = B.residuals(r_sig, sector)
    tgt = B.scale(sum(C.zscore_target(res, elig, sector, L) for L in LOOKS))
    W = C.band_trade(tgt, 0.25, 1.0)
    if cond:
        W = W.mul(C.dispersion_scale(res), axis=0)
    g, n, to = B.book_returns(W, r, cash, fut, lag=lag)
    return g, n, to


def blend(a, b):
    idx = a.index.union(b.index)
    a, b = a.reindex(idx).fillna(0.0), b.reindex(idx).fillna(0.0)
    return 0.5 * a / a.std() + 0.5 * b / b.std()


def scale_to(x, ref):
    """Express a risk-weighted blend at the volatility of `ref` (for readable ann/maxDD)."""
    return x * (ref.std() / x.std())


def stats(x, lo, hi):
    x = x[(x.index >= lo) & (x.index < hi)]
    eq = met.equity_curve(x)
    return {"sharpe": met.sharpe(x), "ann": met.annualized_return(eq, len(x)),
            "max_dd": met.max_drawdown(eq), "days": len(x)}


def candidates(px, vol, sector, pairs):
    k1g, k1, to1 = book(px, vol, sector)
    k2g, k2, to2 = book(px, vol, sector, cond=True)
    out = {"K1": (k1g, k1, to1), "K2": (k2g, k2, to2)}
    if pairs is not None:
        out["K3"] = (None, scale_to(blend(k1, pairs), k1), to1)
        out["K4"] = (None, scale_to(blend(k2, pairs), k2), to2)
    return out


def main():
    px, vol, sector = B.load_panel()
    P = H.prepare(splits=("train",))
    _, _, pairs_tr = H.evaluate(P, "train")
    cands = candidates(px, vol, sector, pairs_tr)

    rows = []
    for k, (g, n, to) in cands.items():
        r = {"cand": k, "turnover": to}
        for lab, lo, hi in (("16_18", "2016-01-01", "2019-01-01"),
                            ("19_21", "2019-01-01", cfg.TRAIN_END),
                            ("train", "2016-01-01", cfg.TRAIN_END)):
            r[f"net_{lab}"] = stats(n, lo, hi)["sharpe"]
        if g is not None:
            r["gross_train"] = stats(g, "2016-01-01", cfg.TRAIN_END)["sharpe"]
        rows.append(r)
    sel_df = pd.DataFrame(rows)
    ok = sel_df[sel_df["net_19_21"] >= 1.0]
    chosen = (ok if len(ok) else sel_df).sort_values("net_16_18", ascending=False).iloc[0]["cand"]
    print(sel_df.round(3).to_string(index=False), "\nSELECTED:", chosen, flush=True)

    # robustness of the breadth core (TRAIN)
    rob = []
    for lab, kw in (("lag 1", {}), ("lag 2", {"lag": 2}),
                    ("costs x1.5", {"cash": 1.5 * cfg.COST_CASH_BPS, "fut": 1.5 * cfg.COST_FUT_BPS}),
                    ("long via futures", {"cash": cfg.COST_FUT_BPS}),
                    ("no costs", {"cash": 0.0, "fut": 0.0})):
        g, n, to = book(px, vol, sector, cond=chosen in ("K2", "K4"), **kw)
        rob.append({"variant": lab, **stats(n, "2016-01-01", cfg.TRAIN_END)})
    rob = pd.DataFrame(rob)
    print(rob.round(3).to_string(index=False), flush=True)

    # deflated Sharpe: all round-1 TRAIN trials + all round-2 rows tried
    tr = []
    for f in glob.glob(str(cfg.ROOT / "outputs" / "improvement_tests" / "t[0-9]*.csv")):
        d = pd.read_csv(f)
        if "sharpe" in d:
            tr += d["sharpe"].dropna().tolist()
    for f, col in ((OUT / "breadth_train_grid.csv", "net_sharpe"),
                   (OUT / "combos_train.csv", "net_sharpe"),
                   (OUT / "combos_pairs_train.csv", "sharpe")):
        tr += pd.read_csv(f)[col].dropna().tolist()
    tr += sel_df["net_train"].tolist()
    n_trials = len(tr) + 80
    dsr = deflated_sharpe(cands[chosen][1][(cands[chosen][1].index >= "2016-01-01") &
                                           (cands[chosen][1].index < cfg.TRAIN_END)], tr, n_trials)
    print("DSR:", {k: round(float(v), 4) for k, v in dsr.items()}, flush=True)

    # ---- ONE TEST read (2022-2025), selected stack only + its parts for attribution
    Pt = H.prepare(splits=("test",))
    _, _, pairs_te = H.evaluate(Pt, "test")
    cands_te = candidates(px, vol, sector, pairs_te)
    test = {"selected " + chosen: stats(cands_te[chosen][1], cfg.TRAIN_END, "2026-01-01"),
            "breadth core (K1)": stats(cands_te["K1"][1], cfg.TRAIN_END, "2026-01-01"),
            "breadth core gross": stats(cands_te["K1"][0], cfg.TRAIN_END, "2026-01-01"),
            "pairs adopted": stats(pairs_te, cfg.TRAIN_END, "2026-01-01")}
    print("TEST (read once):", json.dumps({k: {a: round(b, 4) for a, b in v.items()} for k, v in test.items()}, indent=1), flush=True)

    # ---- fresh window Jun-Nov 2026 (breadth core; pairs book has one window there)
    pxf, volf, secf = B.load_panel("2025-01-01", "2026-12-02")
    gf, nf, _ = book(pxf, volf, secf, cond=chosen in ("K2", "K4"))
    fresh = {"breadth core net": stats(nf, "2026-06-01", "2026-12-02"),
             "breadth core gross": stats(gf, "2026-06-01", "2026-12-02")}
    print("FRESH:", json.dumps({k: {a: round(b, 4) for a, b in v.items()} for k, v in fresh.items()}, indent=1))

    json.dump({"selection": rows, "chosen": chosen, "robust": rob.to_dict("records"),
               "dsr": {k: float(v) for k, v in dsr.items()}, "test": test, "fresh": fresh},
              open(OUT / "final_stack.json", "w"), indent=2, default=float)
    pd.DataFrame({"train_" + chosen: cands[chosen][1]}).to_csv(OUT / "final_stack_train_daily.csv")


if __name__ == "__main__":
    main()
