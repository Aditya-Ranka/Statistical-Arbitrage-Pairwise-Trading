"""Daily TRAIN return streams of pairs-book variants, for combination tests (TRAIN only).

Answers "can two individually subpar phases combine?" for the pairs ideas already built:
each variant's net daily stream is saved; combos.py / this script blend them at fixed equal
risk and check, half by half, whether a blend beats both parts.

    uv run --project ~/quant python -m research.combos_pairs
"""
from __future__ import annotations

import itertools

import pandas as pd

from pairs import config as cfg
from pairs import metrics as met
from research import breadth as B
from research import harness as H

H1, END = pd.Timestamp("2019-01-01"), pd.Timestamp(cfg.TRAIN_END)
VARIANTS = {
    "pairs adopted": {},
    "frozen level": {"Z_LEVEL": "formation"},
    "kalman A": {"Z_SIGNAL": "kalman_a"},
    "time stop hl x8": {"EXIT_MAX_HL_MULT": 8, "EXIT_COOLDOWN": True},
    "cusum h=12": {"EXIT_CUSUM_H": 12, "EXIT_COOLDOWN": True},
    "volume gate 2x": {"VW_MAX_REL_VOL": 2.0},
    "entry 1.5 / exit -0.75": {"ENTRY": 1.5, "EXIT_TP": -0.75},
    "crossings rank only": {"RANK_BY": "crossings"},
    "N_PAIRS=50": {"N_PAIRS": 50},
}


def halves(x):
    x = x[(x.index >= "2016-01-01") & (x.index < END)]
    return met.sharpe(x), met.sharpe(x[x.index < H1]), met.sharpe(x[x.index >= H1])


def main():
    B.OUT.mkdir(parents=True, exist_ok=True)
    P = H.prepare(splits=("train",))
    streams = {}
    for name, kv in VARIANTS.items():
        with H.overrides(**kv):
            if kv.get("RANK_BY") == "crossings":
                from pairs import selection as sel
                rank = lambda c: sorted(c, key=lambda f: (-sel.mean_crossings(f), f.ssd))
                _, _, d = H.evaluate(P, "train", rank=rank)
            else:
                _, _, d = H.evaluate(P, "train")
        streams[name] = d
        print(name, [round(v, 3) for v in halves(d)], flush=True)
    S = pd.DataFrame(streams).fillna(0.0)
    S["pairs adopted"].to_frame().to_csv(B.OUT / "pairs_adopted_train_daily.csv")
    rows = [{"config": k, "kind": "single", **dict(zip(("sharpe", "s16_18", "s19_21"), halves(S[k])))}
            for k in S]
    for a, b in itertools.combinations(S.columns, 2):
        bl = 0.5 * S[a] / S[a].std() + 0.5 * S[b] / S[b].std()
        s, s1, s2 = halves(bl)
        ra, rb = halves(S[a]), halves(S[b])
        rows.append({"config": f"{a} & {b}", "kind": "blend", "sharpe": s, "s16_18": s1,
                     "s19_21": s2, "rho": S[a].corr(S[b]),
                     "beats_both_both_halves": s1 > max(ra[1], rb[1]) and s2 > max(ra[2], rb[2]),
                     "max_part_sharpe": max(ra[0], rb[0])})
    df = pd.DataFrame(rows)
    df.to_csv(B.OUT / "combos_pairs_train.csv", index=False)
    S.to_csv(B.OUT / "combos_pairs_train_streams.csv")
    print(df.round(3).sort_values("sharpe", ascending=False).to_string(index=False))


if __name__ == "__main__":
    main()
