"""Round-3 final validation (ADR-0030): the adopted round-1 book vs the round-3 FINAL book.

  1. TRAIN 2016-21, 6-book average (the decision basis) + halves.
  2. 2022-25: CONTAMINATED -- read before for the pairs family (ADR-0027); descriptive only.
  3. Fresh window Jun-Nov 2026 (formation 2025-06..2026-05): read once before for the adopted
     book (Sharpe 0.58); read here once for FINAL. Single window: Sharpe SE ~1.4.
  4. Deflated Sharpe of FINAL over every pairs trial (round 1 + round 2 pairs + round 3).
  5. Round-3 phases for the replay graph (offset-0 book, same basis as phases 1-27).

    uv run --project ~/quant python -m research.round3_final
"""
from __future__ import annotations

import glob
import json

import numpy as np
import pandas as pd

from pairs import config as cfg
from pairs import data as datamod
from pairs import metrics as met
from pairs import universe as uni
from research import harness as H
from research import round3 as R
from research.final_validation import ADR_TRIALS, deflated_sharpe
from research.opens import load_opens

OUT = R.OUT
# Fixed 2026-12-04 from TRAIN only (outputs/round3/combo.csv, pre-stated choice rule) BEFORE
# any 2022+ or fresh number of a round-3 config was computed.
FINAL_CFG = {"FILL_AT_OPEN": True, "LONG_VIA_FUTURES": True, "NEWS_FILTER_SIGMA": 4.0,
             "NEWS_FILTER_RELVOL": 2.0}
FINAL_N = 10
NO_NEWS = {"FILL_AT_OPEN": True, "LONG_VIA_FUTURES": True}
CONFIGS = (("adopted (round 1)", {}, None), ("FINAL (round 3)", FINAL_CFG, FINAL_N),
           ("FINAL without news filter (attribution)", NO_NEWS, FINAL_N))


def six_split(split, kv, n_pairs=None, opens=None):
    books = []
    for o in R.OFFSETS:
        P = R.prep(o, f"base_{split}") if split == "test" else R.prep(o)
        if split == "test" and not P:
            continue
        with H.overrides(WINDOW_OFFSET_M=o, **kv):
            _, _, d = H.evaluate(P, split, n_pairs=n_pairs, opens=opens)
        books.append(d.rename(o))
    D = pd.concat(books, axis=1)
    D = D.loc[D.dropna().index.min():]
    return D.fillna(0.0).mean(axis=1)


def st(x, lo=None, hi=None):
    if lo is not None:
        x = x[(x.index >= lo) & (x.index < hi)]
    eq = met.equity_curve(x)
    return {"sharpe": met.sharpe(x), "ann": met.annualized_return(eq, len(x)),
            "max_dd": met.max_drawdown(eq), "days": len(x)}


def main():
    twap, _ = R._twap()
    res = {}
    # test-split prepares (cached under a separate tag)
    for o in R.OFFSETS:
        key = (o, "base_test")
        f = OUT / f"prep_base_test_off{o}.pkl"
        if not f.exists():
            import pickle
            with H.overrides(WINDOW_OFFSET_M=o):
                P = H.prepare(splits=("test",))
            pickle.dump(P, open(f, "wb"))
    streams = {}
    for lab, kv, n in CONFIGS:
        tr = six_split("train", kv, n, twap if kv else None)
        te = six_split("test", kv, n, twap if kv else None)
        streams[lab] = pd.concat([tr[tr.index < cfg.TRAIN_END], te[te.index >= cfg.TRAIN_END]])
        res[lab] = {"train": st(tr, "2016-01-01", cfg.TRAIN_END),
                    "train_16_18": st(tr, "2016-01-01", "2019-01-01"),
                    "train_19_21": st(tr, "2019-01-01", cfg.TRAIN_END),
                    "test_2022_25_contaminated": st(te, cfg.TRAIN_END, "2026-06-01")}
        print(lab, json.dumps({k: round(v["sharpe"], 3) for k, v in res[lab].items()}), flush=True)

    # fresh window
    universe = uni.load_universe()
    tick = universe["ticker"].tolist()
    start, end = "2025-05-29", "2026-12-02"
    prices = datamod.load_prices(tick, start, end)
    volumes = datamod.load_volumes(tick, start, end)
    opf = load_opens(tick, start, end).reindex_like(prices)
    twf = np.sqrt(opf * prices)
    for lab, kv, n in CONFIGS:
        with H.overrides(START_DATE=start, END_DATE=end, **kv):
            Pf = H.prepare(splits=("test",), prices=prices, volumes=volumes, universe=universe)
            mf, _, df = H.evaluate(Pf, "test", n_pairs=n, opens=twf if kv else None)
        res[lab]["fresh_jun_nov_2026"] = {"sharpe": mf["sharpe"], "ann": mf["ann"], "max_dd": mf["max_dd"],
                                          "trades": mf["trades"]}
        streams[lab + " fresh"] = df
        print(lab, "fresh", round(mf["sharpe"], 3), flush=True)

    # deflated Sharpe over all pairs trials
    tr = []
    for f in glob.glob(str(cfg.ROOT / "outputs" / "improvement_tests" / "t[0-9]*.csv")):
        d = pd.read_csv(f)
        tr += d["sharpe"].dropna().tolist() if "sharpe" in d else []
    tr += pd.read_csv(cfg.ROOT / "outputs" / "breadth" / "combos_pairs_train.csv")["sharpe"].dropna().tolist()
    for f in glob.glob(str(OUT / "*.csv")):
        d = pd.read_csv(f)
        if "sharpe6" in d:
            tr += d["sharpe6"].dropna().tolist()
    final_tr = streams["FINAL (round 3)"]
    final_tr = final_tr[(final_tr.index >= "2016-01-01") & (final_tr.index < cfg.TRAIN_END)]
    res["dsr_final"] = deflated_sharpe(final_tr, tr, len(tr) + ADR_TRIALS)
    print("DSR:", {k: round(float(v), 3) for k, v in res["dsr_final"].items()}, flush=True)
    json.dump(res, open(OUT / "final.json", "w"), indent=2, default=float)
    pd.DataFrame({k: v for k, v in streams.items() if "fresh" not in k}).to_csv(OUT / "final_streams.csv")


if __name__ == "__main__":
    main()
