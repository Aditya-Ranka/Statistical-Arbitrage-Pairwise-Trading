"""Writes outputs/phase_replay/extra_phases_train.csv: round-2 phases for the replay graph.
TRAIN values, net of costs, per rupee gross, lag 1. Status = final decision after the
out-of-sample reads (ADR-0028): supported on TRAIN but failed TEST/fresh -> "parked".
    uv run --project ~/quant python -m research.round2_phases
"""
import pandas as pd
from pairs import config as cfg
from pairs import metrics as met
from research import breadth as B, final_stack as F, harness as H

OUT = cfg.ROOT / "outputs" / "phase_replay"


def m(x):
    x = x[(x.index >= "2016-01-01") & (x.index < cfg.TRAIN_END)]
    eq = met.equity_curve(x)
    return {"sharpe": met.sharpe(x), "ann_return": met.annualized_return(eq, len(x)),
            "max_dd": met.max_drawdown(eq)}


def main():
    S = pd.read_csv(B.OUT / "combos_train_streams.csv", index_col=0, parse_dates=True)
    G = pd.read_csv(B.OUT / "breadth_train_streams.csv", index_col=0, parse_dates=True)
    PS = pd.read_csv(B.OUT / "combos_pairs_train_streams.csv", index_col=0, parse_dates=True)
    px, vol, sector = B.load_panel()
    k1g, k1, _ = F.book(px, vol, sector)
    _, k2, _ = F.book(px, vol, sector, cond=True)
    pairs = S["pairs adopted"]
    k3 = F.scale_to(F.blend(k1, pairs), k1)
    pv = F.scale_to(F.blend(PS["kalman A"], PS["crossings rank only"]), PS["kalman A"])
    rows = [
        ("pv", "28. Blend pairs|variants (KA+cross)", "rejected", "ADR-0028", pv,
         "pairs variants correlate 0.6-0.96: blending adds ~nothing"),
        ("b1", "29. Residual reversal|150 F&O names", "parked", "ADR-0028", S["xsrev L=21"],
         "gross 2.1 TRAIN; died after 2021H2"),
        ("b2", "30. Avellaneda-Lee|s-score book", "rejected", "ADR-0028",
         G["sscore win=60 s_open=1.25"], "turnover 77x/yr; net negative"),
        ("c1", "31. Net 4 look-backs|in one book", "parked", "ADR-0028",
         S["net L=5+10+21+42"], "beats every part in both halves"),
        ("c2", "32. + no-trade band|x partial trading", "parked", "ADR-0028", k1,
         "K1: gross 2.06 / net 1.14 TRAIN; TEST net -0.89, fresh -1.52"),
        ("c3", "33. + dispersion|conditioning", "parked", "ADR-0028", k2,
         "K2: failed the 2016-18 half check"),
        ("c4", "34. Blend residual book|+ pairs book", "parked", "ADR-0028", k3,
         "K3 selected: TRAIN 1.11, TEST -0.18 (read once)"),
    ]
    out = [{"phase": k, "label": lab, "date": "2026-12-04", "status": st, "ref": ref,
            "note": note, **m(x)} for k, lab, st, ref, x, note in rows]
    pd.DataFrame(out).to_csv(OUT / "extra_phases_train.csv", index=False)
    print(pd.DataFrame(out)[["label", "status", "sharpe", "ann_return", "max_dd"]].round(3))


if __name__ == "__main__":
    main()
