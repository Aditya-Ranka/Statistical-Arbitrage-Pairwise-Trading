"""Final graph: growth of Rs 1 for the round-1 adopted book vs the round-3 FINAL book,
6-book average (offsets 0-5), net of costs, lag 1, 2016 -> Nov 2026, with the TRAIN /
2022-25 (contaminated) / fresh-window spans marked. Both books scaled to 10% annual vol on
TRAIN (one constant per book, fixed on TRAIN) so the curves are comparable.

    uv run --project ~/quant python -m research.final_graph
"""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from pairs import config as cfg
from pairs import data as datamod
from pairs import metrics as met
from pairs import universe as uni
from research import harness as H
from research import round3_final as RF
from research.opens import load_opens

OUT = cfg.ROOT / "outputs" / "round3"


def fresh_streams():
    universe = uni.load_universe()
    t = universe["ticker"].tolist()
    start, end = "2025-05-29", "2026-12-02"
    px = datamod.load_prices(t, start, end)
    vo = datamod.load_volumes(t, start, end)
    tw = np.sqrt(load_opens(t, start, end).reindex_like(px) * px)
    out = {}
    for lab, kv, n in RF.CONFIGS[:2]:
        with H.overrides(START_DATE=start, END_DATE=end, **kv):
            P = H.prepare(splits=("test",), prices=px, volumes=vo, universe=universe)
            _, _, d = H.evaluate(P, "test", n_pairs=n, opens=tw if kv else None)
        out[lab] = d
    return pd.DataFrame(out)


def main():
    S = pd.read_csv(OUT / "final_streams.csv", index_col=0, parse_dates=True)
    S = S[[c for c, _, _ in RF.CONFIGS[:2]]]
    F = fresh_streams()
    S = pd.concat([S[S.index < "2026-06-01"], F[F.index >= "2026-06-01"]]).fillna(0.0)
    S = S[S.index >= "2016-01-01"]
    tr = S.index < cfg.TRAIN_END
    k = 0.10 / (S[tr].std() * np.sqrt(cfg.TRADING_DAYS_PER_YEAR))
    G = (1 + S * k).cumprod()
    # gaps: stretches of >= 15 days where NO book had a live window (both streams exactly 0)
    z = (S == 0).all(axis=1)
    run = z.groupby((~z).cumsum()).transform("sum")
    G = G.mask(z & (run >= 15))
    res = json.load(open(OUT / "final.json"))
    fig, ax = plt.subplots(figsize=(13, 6.5))
    ax.axvspan(pd.Timestamp(cfg.TRAIN_END), pd.Timestamp("2026-06-01"), color="#f2e6c9", alpha=0.6, lw=0)
    ax.axvspan(pd.Timestamp("2026-06-01"), S.index[-1], color="#cfe8d5", alpha=0.8, lw=0)
    cols = {"adopted (round 1)": "#8a8a8a", "FINAL (round 3)": "#1f5fa8"}
    for c in G:
        r = res[c]
        lab = (f"{c}:  TRAIN {r['train']['sharpe']:.2f}  |  2022-25 {r['test_2022_25_contaminated']['sharpe']:.2f}"
               f"  |  fresh {r['fresh_jun_nov_2026']['sharpe']:.2f}")
        ax.plot(G.index, G[c], color=cols[c], lw=2.2 if "FINAL" in c else 1.6, label=lab)
    y = ax.get_ylim()[1]
    ax.text(pd.Timestamp("2016-02-01"), y * 0.985, "TRAIN 2016-21 (decisions made here)", va="top", fontsize=9)
    ax.text(pd.Timestamp("2022-02-01"), y * 0.985, "2022-25: read before (contaminated)", va="top", fontsize=9)
    ax.text(pd.Timestamp("2026-06-10"), y * 0.985, "fresh\nJun-Nov\n2026", va="top", fontsize=8)
    ax.set_title("NSE pairs book: round-1 adopted vs round-3 FINAL (6 staggered books, net of 17/8 bp + rolls, "
                 "lag 1; scaled to 10% vol on TRAIN)", fontsize=11)
    ax.set_ylabel("growth of Rs 1 (excess-return basis)")
    ax.text(0.995, 0.01, "gaps = no walk-forward window live (window geometry), not flat P&L",
            transform=ax.transAxes, ha="right", fontsize=8, color="#666666")
    ax.grid(alpha=0.3)
    ax.legend(loc="upper left", bbox_to_anchor=(0, 0.93), fontsize=9.5, frameon=False)
    fig.tight_layout()
    fig.savefig(OUT / "final_equity.png", dpi=150)
    print("saved", OUT / "final_equity.png")
    for c in G:
        x = S[c] * k[c]
        for lab, lo, hi in (("TRAIN", "2016-01-01", cfg.TRAIN_END), ("2022-25", cfg.TRAIN_END, "2026-06-01"),
                            ("fresh", "2026-06-01", "2026-12-02")):
            xx = x[(x.index >= lo) & (x.index < hi)]
            eq = met.equity_curve(xx)
            print(f"{c:22s} {lab:8s} ann {met.annualized_return(eq, len(xx)):7.2%}  maxDD {met.max_drawdown(eq):7.2%}")


if __name__ == "__main__":
    main()
