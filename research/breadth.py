"""Breadth: residual mean-reversion across the whole shortable universe (round 2, B1/B2).

Why (improvements.md round 2): the fundamental law IR ~ IC * sqrt(breadth). 26 pairs held for
~26 days is ~500 bets in 6 years. A residual-reversion book over ~150-200 names makes
thousands of small, weakly correlated bets. Evidence: Avellaneda & Lee (2010) ETF-residual
s-scores (Sharpe ~1.1 1997-2007, 1.5 with volume); Blitz et al. (2013) residual reversal ~2x
plain reversal and robust to costs in large caps; Hameed & Mian (2015) intra-industry
reversals; Da, Liu & Schaumburg (2014) the non-fundamental part is what reverses.

Two signal families, both on residuals vs a leave-one-out sector basket (A-L "ETF" variant,
since there are no Indian sector ETFs with history):
  * "sscore": Avellaneda-Lee OU s-score on the 60-day cumulative residual, with their band
    rules (open |s|>1.25, close short s<0.75, close long s>-0.5) and kappa filter.
  * "xsrev": Blitz-style cross-sectional residual reversal, signal = -sum of the last L
    residuals / residual vol, weights demeaned within sector, smoothed toward target
    (Garleanu-Pedersen partial trading) to control turnover.

Timing: everything known at close t decides target weights W[t]; they are filled at close
t+1 (EXECUTION_LAG = 1) and earn r[t+2]. So pnl[t] = W[t-2] . r[t]. Betas use a window ending
at t-1. Costs: every unit of turnover pays the cash/futures side cost, shorts pay futures
rolls. Universe each day: F&O names (shortable) inside the trailing-252d top-200 turnover
screen (point-in-time; survivors only -- see ADR-0019). One-day moves >25% are masked as
probable unadjusted corporate actions and the name is benched for 60 days.

    uv run --project ~/quant python -m research.breadth          # TRAIN grid + split check
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from pairs import config as cfg
from pairs import data as datamod
from pairs import metrics as met
from pairs import universe as uni

OUT = cfg.ROOT / "outputs" / "breadth"
TD = cfg.TRADING_DAYS_PER_YEAR


# --------------------------------------------------------------------------- data
def load_panel(start=None, end=None):
    universe = uni.load_universe()
    fno = set(pd.read_csv(cfg.FNO_CSV)["ticker"])
    universe = universe[universe["ticker"].isin(fno)].reset_index(drop=True)
    tickers = universe["ticker"].tolist()
    start, end = start or cfg.START_DATE, end or cfg.END_DATE
    px = datamod.load_prices(tickers, start, end)
    vol = datamod.load_volumes(tickers, start, end).reindex(px.index)
    sector = universe.set_index("ticker")["sector"].reindex(px.columns)
    return px, vol, sector


def eligibility(px, vol, top_n=200, lookback=252, jump=0.25, bench=60):
    """Daily boolean mask, using data up to t only."""
    r = np.log(px).diff()
    tv = (px * vol).rolling(lookback, min_periods=120).median()
    rank = tv.rank(axis=1, ascending=False)
    ok = (rank <= top_n) & px.notna() & px.shift(lookback // 2).notna()
    jumps = (r.abs() > jump)
    benched = jumps.astype(float).rolling(bench, min_periods=1).max().astype(bool)
    return ok & ~benched, r.where(~jumps), r   # (mask, signal returns, raw P&L returns)


def residuals(r, sector, beta_win=60):
    """Residual vs leave-one-out equal-weight sector basket (market basket if the sector has
    < 3 members that day). Beta from a window ending at t-1."""
    f = pd.DataFrame(index=r.index, columns=r.columns, dtype=float)
    mkt = r.mean(axis=1)
    for s, cols in sector.groupby(sector).groups.items():
        cols = list(cols)
        sub = r[cols]
        n = sub.notna().sum(axis=1)
        tot = sub.sum(axis=1)
        for c in cols:
            loo = (tot - sub[c].fillna(0.0)) / (n - sub[c].notna().astype(int))
            f[c] = loo.where(n - sub[c].notna().astype(int) >= 2, mkt)
    cov = r.rolling(beta_win, min_periods=40).cov(f)
    var = f.rolling(beta_win, min_periods=40).var()
    beta = (cov / var).shift(1).clip(-0.5, 2.5)
    return r - beta * f, beta


# --------------------------------------------------------------------------- signals
def sscore(res, win=60, kappa_min=252 / 30):
    """Avellaneda-Lee s-score on cumulative residuals (shift-invariant, see notes)."""
    C = res.fillna(0.0).cumsum()
    Cl = C.shift(1)
    cov = C.rolling(win).cov(Cl)
    var_l = Cl.rolling(win).var()
    var_c = C.rolling(win).var()
    b = (cov / var_l).clip(1e-6, 0.9999)
    a = C.rolling(win).mean() - b * Cl.rolling(win).mean()
    m = a / (1 - b)
    zeta_var = (var_c - b * cov).clip(lower=1e-12)
    sig_eq = np.sqrt(zeta_var / (1 - b ** 2))
    kappa = -np.log(b) * TD
    s = (C - m) / sig_eq
    return s.where(kappa > kappa_min)


def sscore_positions(s, elig, s_open=1.25, s_close_short=0.75, s_close_long=0.5):
    S, E = s.values, elig.values
    pos = np.zeros_like(S)
    cur = np.zeros(S.shape[1])
    for t in range(S.shape[0]):
        st = S[t]
        ok = E[t] & np.isfinite(st)
        cur[~ok] = 0.0
        cur[(cur == 0) & ok & (st > s_open)] = -1.0
        cur[(cur == 0) & ok & (st < -s_open)] = 1.0
        cur[(cur == -1) & (st < s_close_short)] = 0.0
        cur[(cur == 1) & (st > -s_close_long)] = 0.0
        pos[t] = cur
    return pd.DataFrame(pos, index=s.index, columns=s.columns)


def xsrev_target(res, elig, sector, look=5, vol_win=60):
    sig = -(res.rolling(look).sum() / (res.rolling(vol_win, min_periods=40).std() * np.sqrt(look)))
    sig = sig.where(elig).clip(-3, 3)
    dm = sig.copy()
    for s, cols in sector.groupby(sector).groups.items():
        cols = list(cols)
        sub = sig[cols]
        dm[cols] = sub.sub(sub.mean(axis=1), axis=0)
    return dm.fillna(0.0)


# --------------------------------------------------------------------------- book
def scale(W):
    g = W.abs().sum(axis=1).replace(0, np.nan)
    return W.div(g, axis=0).fillna(0.0)


def hedge_and_scale(pos, beta, sector, elig):
    """Long residual = long stock, short beta x sector basket. The hedge is spread equally
    over the sector's eligible names (the basket the residual was measured against); then
    normalise to gross 1 (per rupee gross, ADR-0017)."""
    W = pos.copy().fillna(0.0)
    b = beta.reindex_like(pos).fillna(1.0)
    for s, cols in sector.groupby(sector).groups.items():
        cols = list(cols)
        h = (pos[cols] * b[cols]).sum(axis=1)
        live = elig[cols]
        n = live.sum(axis=1).replace(0, np.nan)
        W[cols] = W[cols] - live.mul((h / n).fillna(0.0), axis=0)
    return scale(W)


def smooth(W, alpha):
    if alpha >= 1:
        return W
    V = W.values
    out = np.zeros_like(V)
    prev = np.zeros(V.shape[1])
    for t in range(len(V)):
        prev = prev + alpha * (V[t] - prev)
        out[t] = prev
    return scale(pd.DataFrame(out, index=W.index, columns=W.columns))


def book_returns(W, r, cash_bps=None, fut_bps=None, lag=1):
    cash_bps = cfg.COST_CASH_BPS if cash_bps is None else cash_bps
    fut_bps = cfg.COST_FUT_BPS if fut_bps is None else fut_bps
    Wf = W.shift(lag)                                   # filled at close t+lag
    gross = (Wf.shift(1) * r.fillna(0.0)).sum(axis=1)   # earns the next bar
    dW = Wf.diff().fillna(Wf)
    buys = dW.clip(lower=0).sum(axis=1)                 # long side mostly cash
    sells = (-dW.clip(upper=0)).sum(axis=1)             # short side via futures
    roll = Wf.clip(upper=0).abs().sum(axis=1) * 2 * fut_bps / 1e4 / cfg.FUT_ROLL_DAYS
    cost = (buys * cash_bps + sells * fut_bps) / 1e4 + roll
    turnover = (dW.abs().sum(axis=1)).mean() * TD
    return gross, gross - cost, turnover


def stats(x):
    x = x.dropna()
    eq = met.equity_curve(x)
    return {"sharpe": met.sharpe(x), "ann": met.annualized_return(eq, len(x)),
            "max_dd": met.max_drawdown(eq)}


# --------------------------------------------------------------------------- run
def build(px, vol, sector, family, **kw):
    elig, r, r_raw = eligibility(px, vol)
    res, beta = residuals(r, sector)
    if family == "sscore":
        s = sscore(res, win=kw.get("win", 60))
        pos = sscore_positions(s, elig, s_open=kw.get("s_open", 1.25))
        W = hedge_and_scale(pos, beta, sector, elig.fillna(False).astype(float))
    else:   # sector-demeaned target is already dollar-neutral within each sector
        tgt = xsrev_target(res, elig, sector, look=kw.get("look", 5))
        W = smooth(scale(tgt), kw.get("alpha", 1.0))
    return W, r_raw          # P&L always on raw returns: masking jumps must not hide losses


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    px, vol, sector = load_panel()
    print(f"panel {px.shape}, F&O names with sectors: {sector.notna().sum()}", flush=True)
    grid = [("sscore", dict(win=60, s_open=1.25)), ("sscore", dict(win=60, s_open=1.5)),
            ("sscore", dict(win=40, s_open=1.25))]
    grid += [("xsrev", dict(look=L, alpha=a)) for L in (5, 10, 21) for a in (1.0, 0.5, 0.25)]
    rows, streams = [], {}
    train_end = pd.Timestamp(cfg.TRAIN_END)
    half = pd.Timestamp("2019-01-01")
    for fam, kw in grid:
        W, r = build(px, vol, sector, fam, **kw)
        g, n, to = book_returns(W, r)
        g, n = g[(g.index >= "2016-01-01") & (g.index < train_end)], n[(n.index >= "2016-01-01") & (n.index < train_end)]
        name = fam + " " + " ".join(f"{k}={v}" for k, v in kw.items())
        streams[name] = n
        row = {"config": name, "turnover_x_per_yr": to,
               **{f"gross_{k}": v for k, v in stats(g).items()},
               **{f"net_{k}": v for k, v in stats(n).items()},
               "net_sharpe_16_18": met.sharpe(n[n.index < half]),
               "net_sharpe_19_21": met.sharpe(n[n.index >= half])}
        rows.append(row)
        print(name, {k: round(v, 3) for k, v in row.items() if k != "config"}, flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "breadth_train_grid.csv", index=False)
    pd.DataFrame(streams).to_csv(OUT / "breadth_train_streams.csv")
    print(df.round(3).to_string(index=False))


if __name__ == "__main__":
    main()
