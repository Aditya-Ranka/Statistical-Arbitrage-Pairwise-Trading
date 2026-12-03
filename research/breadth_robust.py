"""Robustness of the residual-reversal book on TRAIN: execution lag, cost multiple, by year.
    uv run --project ~/quant python -m research.breadth_robust
"""
import pandas as pd
from pairs import config as cfg
from pairs import metrics as met
from research import breadth as B

CANDS = [("xsrev", dict(look=21, alpha=0.25)), ("xsrev", dict(look=10, alpha=0.25)),
         ("xsrev", dict(look=5, alpha=0.25)), ("sscore", dict(win=60, s_open=1.25))]


def main():
    px, vol, sector = B.load_panel()
    rows = []
    for fam, kw in CANDS:
        W, r = B.build(px, vol, sector, fam, **kw)
        name = fam + " " + " ".join(f"{k}={v}" for k, v in kw.items())
        for lag in (1, 2):
            for cm in (0.0, 1.0, 1.5):
                g, n, to = B.book_returns(W, r, cfg.COST_CASH_BPS * cm, cfg.COST_FUT_BPS * cm, lag=lag)
                n = n[(n.index >= "2016-01-01") & (n.index < cfg.TRAIN_END)]
                yr = n.groupby(n.index.year).apply(met.sharpe).round(2).to_dict()
                rows.append({"config": name, "lag": lag, "cost_x": cm, "sharpe": met.sharpe(n),
                             "ann": met.annualized_return(met.equity_curve(n), len(n)),
                             "turnover": to, **{f"y{k}": v for k, v in yr.items()}})
                print(rows[-1], flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(B.OUT / "breadth_train_robust.csv", index=False)
    print(df.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
