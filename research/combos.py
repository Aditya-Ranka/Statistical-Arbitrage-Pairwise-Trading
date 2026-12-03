"""Combinations of ideas (round 2, C-section of improvements.md). TRAIN only.

Three ways two individually weak ideas can beat both (see improvements.md "Why combinations
can work"):
  1. Stream blending: S_p^2 = s' C^{-1} s for Sharpe vector s and correlation C. A stream
     with Sharpe ~0 still helps if it is correlated with the other's noise.
  2. Signal netting: a fast and a slow signal held in ONE book net their trades, so the
     combined book's turnover is below the average of its parts -- with costs, the combo can
     beat both even when gross alpha just averages.
  3. Conditioning / interaction: one idea decides WHEN or HOW MUCH another trades (Nagel
     2012: reversal pays more when liquidity is scarce; Hameed & Mian 2015: intra-industry
     reversal stronger after volatile periods; no-trade bands cut cost per unit alpha).

Selection discipline (Novy-Marx 2015; Bailey et al. 2017): weights are fixed in advance
(equal weights, no fitted mixing), each combo is chosen on 2016-2018 and must also beat both
parts on 2019-2021. Every row tried is saved, so it counts toward the deflated Sharpe.

    uv run --project ~/quant python -m research.combos
"""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

from pairs import config as cfg
from pairs import metrics as met
from research import breadth as B

OUT = B.OUT
H1, END = pd.Timestamp("2019-01-01"), pd.Timestamp(cfg.TRAIN_END)


def split_sharpes(x):
    x = x[(x.index >= "2016-01-01") & (x.index < END)]
    return met.sharpe(x), met.sharpe(x[x.index < H1]), met.sharpe(x[x.index >= H1])


def zscore_target(res, elig, sector, look):
    t = B.xsrev_target(res, elig, sector, look=look)
    return B.scale(t)


def band_trade(tgt, alpha, band):
    """Partial trading toward target, skipping names whose gap is inside a no-trade band
    (band in units of the average absolute target weight)."""
    V = tgt.values
    out = np.zeros_like(V)
    prev = np.zeros(V.shape[1])
    for t in range(len(V)):
        gap = V[t] - prev
        thr = band * np.abs(V[t])[np.abs(V[t]) > 0].mean() if (np.abs(V[t]) > 0).any() else 0
        move = np.where(np.abs(gap) > thr, gap, 0.0)
        prev = prev + alpha * move
        out[t] = prev
    return B.scale(pd.DataFrame(out, index=tgt.index, columns=tgt.columns))


def dispersion_scale(res, lo=0.5, hi=2.0):
    """Nagel-style conditioning: book size proportional to recent residual dispersion relative
    to its trailing-year median. Known at close t, applied to W[t]."""
    disp = res.rolling(21, min_periods=10).std().mean(axis=1)
    k = (disp / disp.rolling(252, min_periods=120).median()).clip(lo, hi)
    return k.fillna(1.0)


def main():
    px, vol, sector = B.load_panel()
    elig, r_sig, r = B.eligibility(px, vol)
    res, beta = B.residuals(r_sig, sector)
    rows, streams = [], {}

    def record(name, W, kind, parts=()):
        g, n, to = B.book_returns(W, r)
        s_all, s1, s2 = split_sharpes(n)
        gs = split_sharpes(g)[0]
        streams[name] = n
        rows.append({"config": name, "kind": kind, "net_sharpe": s_all, "net_16_18": s1,
                     "net_19_21": s2, "gross_sharpe": gs, "turnover": to,
                     "parts": " + ".join(parts)})
        print(f"{name:55s} gross {gs:5.2f} net {s_all:5.2f} ({s1:5.2f} / {s2:5.2f}) TO {to:5.1f}",
              flush=True)

    # --- singles (fixed smoothing 0.25 from the breadth grid)
    tg = {L: zscore_target(res, elig, sector, L) for L in (5, 10, 21, 42)}
    for L in tg:
        record(f"xsrev L={L}", band_trade(tg[L], 0.25, 0.0), "single")

    # --- 2. signal netting: equal-weight sums of fast + slow targets in one book
    for a, b in itertools.combinations(tg, 2):
        record(f"net L={a}+{b}", band_trade(B.scale(tg[a] + tg[b]), 0.25, 0.0), "netting",
               (f"xsrev L={a}", f"xsrev L={b}"))
    record("net L=5+10+21+42", band_trade(B.scale(sum(tg.values())), 0.25, 0.0), "netting",
           tuple(f"xsrev L={L}" for L in tg))

    # --- 3a. no-trade band x partial trading (interaction of two turnover controls)
    base = B.scale(tg[10] + tg[21])
    for alpha, band in ((1.0, 0.5), (1.0, 1.0), (0.5, 0.5), (0.25, 0.5), (0.25, 1.0)):
        record(f"net L=10+21 alpha={alpha} band={band}", band_trade(base, alpha, band),
               "band", ("net L=10+21",))

    # --- 3b. conditioning on dispersion (Nagel / Hameed-Mian)
    k = dispersion_scale(res)
    for name in ("xsrev L=21", "net L=10+21"):
        W = band_trade(tg[21] if name == "xsrev L=21" else base, 0.25, 0.0)
        record(f"{name} x dispersion", W.mul(k, axis=0), "condition", (name,))

    # --- 1. stream blending, including the pairs book (adopted config, TRAIN)
    try:
        pairs = pd.read_csv(OUT / "pairs_adopted_train_daily.csv", index_col=0,
                            parse_dates=True).iloc[:, 0]
        streams["pairs adopted"] = pairs
        s_all, s1, s2 = split_sharpes(pairs)
        rows.append({"config": "pairs adopted", "kind": "single", "net_sharpe": s_all,
                     "net_16_18": s1, "net_19_21": s2})
    except FileNotFoundError:
        print("  (pairs stream missing: run research.combos_pairs first)")
    S = pd.DataFrame(streams).loc["2016-01-01":END - pd.Timedelta(days=1)].fillna(0.0)
    for a, b in itertools.combinations([c for c in S.columns if c in
                                        ("xsrev L=21", "net L=10+21", "pairs adopted",
                                         "xsrev L=5", "xsrev L=42")], 2):
        va, vb = S[a].std(), S[b].std()
        blend = 0.5 * S[a] / va + 0.5 * S[b] / vb            # equal risk, fixed in advance
        name = f"blend [{a}] & [{b}]"
        s_all, s1, s2 = split_sharpes(blend)
        rho = S[a].corr(S[b])
        rows.append({"config": name, "kind": "blend", "net_sharpe": s_all, "net_16_18": s1,
                     "net_19_21": s2, "parts": f"{a} + {b}", "rho": rho})
        print(f"{name:55s} net {s_all:5.2f} ({s1:5.2f} / {s2:5.2f}) rho {rho:+.2f}", flush=True)

    df = pd.DataFrame(rows)
    # does a combo beat BOTH parts in BOTH halves?
    single = df.set_index("config")
    def beats(row):
        parts = [p for p in str(row.get("parts", "")).split(" + ") if p in single.index]
        if not parts:
            return np.nan
        return bool(all(row["net_16_18"] > single.loc[p, "net_16_18"] and
                        row["net_19_21"] > single.loc[p, "net_19_21"] for p in parts))
    df["beats_all_parts_both_halves"] = df.apply(beats, axis=1)
    df.to_csv(OUT / "combos_train.csv", index=False)
    S.to_csv(OUT / "combos_train_streams.csv")
    print(df.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
