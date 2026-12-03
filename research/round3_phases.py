"""Appends round-3 phases (36+) to outputs/phase_replay/extra_phases_train.csv for the replay
graph. Same basis as phases 1-27: offset-0 book, TRAIN 2016-21, net, per Rs gross, lag 1.
Adopted steps are cumulative (each adds to the previous); side tests are vs the round-1 book.

    uv run --project ~/quant python -m research.round3_phases
"""
import pandas as pd

from pairs import config as cfg
from pairs import metrics as met
from research import harness as H
from research import round3 as R

OUT = cfg.ROOT / "outputs" / "phase_replay"
T = {"FILL_AT_OPEN": True}
TF = dict(T, LONG_VIA_FUTURES=True)
TFN = dict(TF, NEWS_FILTER_SIGMA=4.0, NEWS_FILTER_RELVOL=2.0)
D = "2026-12-04"


def main():
    twap, op = R._twap()
    P = R.prep(0)
    phases = [  # id, label, status, ref, note, cfg, opens, n_pairs
        ("r3a", "36. Next-OPEN fill|(D1, optimistic)", "parked", "ADR-0030",
         "recovers lag-1 loss; relies on the opening print", T, op, None),
        ("r3b", "37. Day-TWAP fill|sqrt(O*C) of t+1", "adopted", "ADR-0030",
         "beats close fill in both halves; no open-print reliance", T, twap, None),
        ("r3c", "38. + long leg|via futures (D2)", "adopted", "ADR-0030", "cheaper long leg, +0.02", TF, twap, None),
        ("r3d", "39. OU-optimal entry|(F1, Bertram)", "rejected", "ADR-0030", "doubles trades, 6-book 0.59",
         {}, None, None),
        ("r3e", "40. Peer-confirmed|divergence (C5)", "rejected", "ADR-0030", "no effect (0.697)", {"PEER_CONFIRM": True},
         None, None),
        ("r3f", "41. Walk-forward|meta-label (C7b)", "rejected", "ADR-0030", "+0.04, inside noise; adds a model",
         {}, None, None),
        ("r3g", "42. + N_PAIRS=10|(D3, capacity)", "adopted", "ADR-0030", "fewer, better-ranked pairs win net of costs",
         TF, twap, 10),
        ("r3h", "43. + news filter|4 sd on 2x volume", "adopted", "ADR-0030", "FINAL: 6-book TRAIN 1.42",
         TFN, twap, 10),
    ]
    rows = []
    for pid, lab, status, ref, note, kv, opens, n in phases:
        hook = R._peer_hook() if kv.get("PEER_CONFIRM") else None
        with H.overrides(**kv):
            _, _, d = H.evaluate(P, "train", n_pairs=n, opens=opens, fit_hook=hook)
        if pid in ("r3d", "r3f"):    # side tests whose streams need their own hooks: use the 6-book CSVs
            src = {"r3d": ("f1_ou_entry.csv", 1), "r3f": ("c7b_meta_label.csv", 1)}[pid]
            c = pd.read_csv(R.OUT / src[0]).iloc[src[1]]
            rows.append({"phase": pid, "label": lab, "date": D, "status": status, "ref": ref,
                         "note": note + " (6-book value)", "sharpe": c["sharpe6"], "ann_return": c["ann"],
                         "max_dd": c["max_dd"]})
            continue
        eq = met.equity_curve(d)
        rows.append({"phase": pid, "label": lab, "date": D, "status": status, "ref": ref, "note": note,
                     "sharpe": met.sharpe(d), "ann_return": met.annualized_return(eq, len(d)),
                     "max_dd": met.max_drawdown(eq)})
        print(lab.replace("|", " "), round(rows[-1]["sharpe"], 3), flush=True)
    f = OUT / "extra_phases_train.csv"
    old = pd.read_csv(f)
    old = old[~old["phase"].astype(str).str.startswith("r3")]
    pd.concat([old, pd.DataFrame(rows)], ignore_index=True).to_csv(f, index=False)


if __name__ == "__main__":
    main()
