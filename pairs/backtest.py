"""Walk-forward windows + the z-score trading rule + gross (no-cost) P&L.

Trading rule (RLF), applied in the trading window using FROZEN formation params
(beta, alpha, mu_e, sigma_e -- no re-estimation, no lookahead):

    spread_t = log(P_i) - (alpha + beta * log(P_j))
    z_t = (spread_t - mu_e) / sigma_e

  - Open when |z_t| >= ENTRY:
        z_t <= -ENTRY : spread below equilibrium -> LONG spread  (long stock i, short beta*stock j)
        z_t >= +ENTRY : spread above equilibrium -> SHORT spread (short stock i, long beta*stock j)
  - Close on the FIRST of:
        take-profit: long when z >= EXIT_TP,  short when z <= -EXIT_TP
                     (EXIT_TP < 0 = exit band/early; 0 = at the mean; > 0 = overshoot)
        stop-loss:   long when z <= -STOP_LOSS, short when z >= +STOP_LOSS  (0 = off)
    Multiple round trips allowed, but after any exit a new position only opens once z
    has returned inside +/-ENTRY (prevents churn right after a stop-loss).
  - Force-close any position still open at the end of the trading window (mark to market).

Daily P&L of an open pair = position * (spread_t - spread_{t-1})   (RLF eq. 4-5),
position in {+1, -1}. Because spread is on log prices, this is the long/short
log-return differential of a beta-weighted, market-neutral unit-notional (Rs 1) pair.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import config as cfg


# Order of columns written to trades.csv (kept stable even when there are no trades).
# "split" (train/test) is appended by run.py per trade.
TRADE_COLUMNS = [
    "pair", "sector", "direction", "open_date", "close_date",
    "entry_z", "exit_z", "beta", "holding_days", "gross_return",
    "exit_reason", "split",
]


@dataclass
class Trade:
    pair: str
    sector: str
    direction: int            # +1 long spread, -1 short spread
    open_date: object
    close_date: object
    entry_z: float
    exit_z: float
    beta: float
    holding_days: int         # trading bars held == bars over which P&L accrued (NOT calendar days)
    gross_return: float       # sum of daily spread-change P&L over the trade (log units)
    exit_reason: str          # "take_profit", "stop_loss", or "force_close"


def apply_costs(trades):
    """No-op cost hook (provisional/gross). Transaction costs, market impact,
    short-borrow and taxes get wired in HERE later -- see README Roadmap."""
    return trades


def make_windows(index: pd.DatetimeIndex):
    """Non-overlapping walk-forward windows.

    Each iteration: formation = the FORMATION_M months immediately before a trading
    window; trade = the next TRADING_M months; then step forward by TRADING_M months.
    Returns a list of (form_start, form_end, trade_start, trade_end); formation is
    [form_start, form_end) and trading is [trade_start, trade_end) with form_end ==
    trade_start (no overlap, no lookahead).
    """
    start, end = index.min(), index.max()
    windows = []
    trade_start = start + pd.DateOffset(months=cfg.FORMATION_M)
    while True:
        form_start = trade_start - pd.DateOffset(months=cfg.FORMATION_M)
        form_end = trade_start
        trade_end = trade_start + pd.DateOffset(months=cfg.TRADING_M)
        if trade_end > end:
            break
        windows.append((form_start, form_end, trade_start, trade_end))
        trade_start = trade_end
    return windows


def _exit_reason(pos, zk):
    """Exit trigger for an open position, or None to stay open.

    pos = +1 long spread (entered z <= -ENTRY), -1 short spread (entered z >= +ENTRY).
    Stop-loss is checked before take-profit (they sit on opposite sides of the mean,
    so at most one can fire on a given day). Force-close (window end) is the caller's job.
    """
    if pos == +1:                                       # long: profits as z rises to EXIT_TP
        if cfg.STOP_LOSS > 0 and zk <= -cfg.STOP_LOSS:
            return "stop_loss"
        if zk >= cfg.EXIT_TP:
            return "take_profit"
    else:                                               # short: profits as z falls to -EXIT_TP
        if cfg.STOP_LOSS > 0 and zk >= cfg.STOP_LOSS:
            return "stop_loss"
        if zk <= -cfg.EXIT_TP:
            return "take_profit"
    return None


def trade_pair(fit, trade_prices):
    """Run the z-score rule for one nominated pair over the trading window.

    Returns (list[Trade], daily_pnl pd.Series indexed by trading dates).
    """
    ti, tj = fit.t_i, fit.t_j
    sub = trade_prices[[ti, tj]].dropna()
    spread = np.log(sub[ti]) - (fit.alpha + fit.beta * np.log(sub[tj]))
    z = (spread - fit.mu_e) / fit.sigma_e
    dates = spread.index

    daily_pnl = pd.Series(0.0, index=dates)
    trades = []
    pair_name = f"{ti}-{tj}"

    pos = 0                 # +1 long spread, -1 short spread, 0 flat
    armed = True            # may we open? re-armed only after z returns inside the entry band
    entry_z = np.nan
    open_date = None
    open_k = -1             # bar index in `dates` where the current position was opened
    cum_ret = 0.0

    for k in range(len(dates)):
        d = dates[k]

        # 1) accrue P&L from the position held since yesterday
        if pos != 0 and k > 0:
            pnl = pos * (spread.iloc[k] - spread.iloc[k - 1])
            daily_pnl.iloc[k] = pnl
            cum_ret += pnl

        zk = float(z.iloc[k])

        # Re-arm once the spread is back inside the entry band. This stops an immediate
        # re-entry right after a stop-loss (when z is still beyond ENTRY) -- otherwise the
        # pair would churn open->stop->open every day until the signal normalizes.
        if abs(zk) < cfg.ENTRY:
            armed = True

        # 2) act on today's z (open at most one round trip per state; no same-day flip)
        if pos == 0:
            if armed and zk <= -cfg.ENTRY:
                pos, entry_z, open_date, open_k, armed = +1, zk, d, k, False   # long spread
            elif armed and zk >= cfg.ENTRY:
                pos, entry_z, open_date, open_k, armed = -1, zk, d, k, False   # short spread
        else:
            reason = _exit_reason(pos, zk)
            if reason is not None:
                trades.append(Trade(pair_name, fit.sector, pos, open_date, d,
                                    entry_z, zk, fit.beta,
                                    k - open_k, cum_ret, reason))
                pos, entry_z, open_date, cum_ret = 0, np.nan, None, 0.0

    # force-close at the end of the trading window. Skip a position opened on the very
    # last bar (open_k == last): it held 0 bars and accrued 0 P&L, so it is a non-trade.
    if pos != 0 and open_k < len(dates) - 1:
        d = dates[-1]
        trades.append(Trade(pair_name, fit.sector, pos, open_date, d,
                            entry_z, float(z.iloc[-1]), fit.beta,
                            (len(dates) - 1) - open_k, cum_ret, "force_close"))

    return trades, daily_pnl
