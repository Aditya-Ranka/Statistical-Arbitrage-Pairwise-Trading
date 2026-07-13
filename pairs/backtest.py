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
from . import kalman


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


def trade_pair(fit, form_prices, trade_prices):
    """Run the z-score rule for one nominated pair over the trading window.

    SIGNAL_MODE dispatches between the frozen-beta STATIC path (below, the
    original behaviour) and two Kalman paths (_trade_pair_kalman):
      "kalman_a" -- Option A: trade the standardized one-step innovation e/sqrt(Q).
      "kalman_b" -- Option B: live-beta spread z-scored against a rolling window.
    form_prices is only used to warm up the Kalman filter and is ignored by the
    static path.

    Returns (list[Trade], daily_pnl pd.Series indexed by trading dates).
    """
    if cfg.SIGNAL_MODE == "kalman_a":
        return _trade_pair_kalman(fit, form_prices, trade_prices, mode="a")
    if cfg.SIGNAL_MODE == "kalman_b":
        return _trade_pair_kalman(fit, form_prices, trade_prices, mode="b")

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


def _trade_pair_kalman(fit, form_prices, trade_prices, mode):
    """Kalman signal paths. Same entry/exit state machine and P&L as the static
    path, but the z-signal is generated from a daily-updated Kalman filter
    (pairs.kalman) warm-started at the formation OLS fit and run across the
    formation window FIRST (no lookahead -- formation is pre-trade), so the state
    has settled and any rolling window is pre-filled before trading begins.

      mode == "a"  (Option A): trade the standardized ONE-STEP INNOVATION,
                   z = e_t / sqrt(Q_t) -- self-normalizing, no rolling window.
                   The innovation is ~white by construction, so this is a fast,
                   short-horizon signal.
      mode == "b"  (Option B): rebuild a live spread from the filtered SLOPE only,
                   logP_i - beta_t*logP_j, and z-score it against a TRAILING
                   rolling mean/std (ROLL_WINDOW). (alpha_t stays in the filter to
                   de-bias the slope but is NOT subtracted -- see note below.)

    Both freeze the hedge ratio at ENTRY (beta_hold): daily P&L is
    pos*(dlogP_i - beta_hold*dlogP_j), the realized P&L of the spread you actually
    put on. The Trade.beta logged is this entry beta. Only the z-signal differs
    between modes, so A vs B vs static is a clean apples-to-apples comparison.
    """
    ti, tj = fit.t_i, fit.t_j
    fsub = form_prices[[ti, tj]].dropna()
    tsub = trade_prices[[ti, tj]].dropna()
    dates = tsub.index
    if len(dates) == 0:
        return [], pd.Series(dtype=float)

    # formation (warm-up) then trade, in order; formation is strictly earlier so the
    # concatenation is chronological. Guard a possible duplicate at the boundary.
    full = pd.concat([fsub, tsub])
    full = full[~full.index.duplicated(keep="first")]

    log_i = np.log(full[ti].values)
    log_j = np.log(full[tj].values)

    # Kalman filter warm-started at the formation OLS fit; R = formation residual var.
    theta0 = np.array([fit.alpha, fit.beta], dtype=float)
    P0 = np.eye(2)
    R = fit.sigma_e ** 2 if np.isfinite(fit.sigma_e) and fit.sigma_e > 0 else 1e-4
    kf = kalman.filter_beta(log_i, log_j, theta0, P0, R, cfg.KALMAN_DELTA)

    idx = full.index
    if mode == "a":
        # Option A: the one-step innovation is already zero-mean and Q_t is its
        # conditional variance, so e/sqrt(Q) is a ready-made z -- no rolling window.
        z_full = pd.Series(kf["e"] / np.sqrt(kf["Q"]), index=idx)
    else:
        # Option B: live spread uses the filtered SLOPE only. The intercept alpha_t is
        # left in the filter (it de-biases the slope) but is NOT subtracted here: alpha_t
        # is a fast local level that would strip the spread's mean every day and collapse
        # it into the ~white innovation (that IS Option A). The spread's LEVEL is handled
        # instead by the trailing rolling mean below, keeping the deviation persistent.
        spread = pd.Series(log_i - kf["beta"] * log_j, index=idx)
        roll_mean = spread.rolling(cfg.ROLL_WINDOW).mean()
        roll_std = spread.rolling(cfg.ROLL_WINDOW).std(ddof=1)
        z_full = (spread - roll_mean) / roll_std

    # per-day log-price changes on the full series so the first traded day's prior bar
    # is the last formation bar (that boundary diff is never used: position is flat then).
    dlog_i = pd.Series(log_i, index=idx).diff()
    dlog_j = pd.Series(log_j, index=idx).diff()

    # slice everything to trading dates (positional -> fast, aligned)
    z = z_full.reindex(dates).values
    beta_t = pd.Series(kf["beta"], index=idx).reindex(dates).values
    di = dlog_i.reindex(dates).values
    dj = dlog_j.reindex(dates).values

    daily_pnl = pd.Series(0.0, index=dates)
    trades = []
    pair_name = f"{ti}-{tj}"

    pos = 0                 # +1 long spread, -1 short spread, 0 flat
    armed = True            # may we open? re-armed only after z returns inside the entry band
    entry_z = np.nan
    open_date = None
    open_k = -1
    beta_hold = np.nan      # hedge ratio frozen at entry, used for P&L and logged
    cum_ret = 0.0

    for k in range(len(dates)):
        d = dates[k]

        # 1) accrue P&L from the position held since yesterday (entry-frozen beta)
        if pos != 0 and k > 0:
            pnl = pos * (di[k] - beta_hold * dj[k])
            daily_pnl.iloc[k] = pnl
            cum_ret += pnl

        zk = float(z[k])
        if not np.isfinite(zk):
            # not enough rolling history yet -> no tradeable signal today (P&L still accrues)
            continue

        # Re-arm once the spread is back inside the entry band (mirrors the static path).
        if abs(zk) < cfg.ENTRY:
            armed = True

        # 2) act on today's z
        if pos == 0:
            if armed and zk <= -cfg.ENTRY:
                pos, entry_z, open_date, open_k, armed = +1, zk, d, k, False   # long spread
                beta_hold = float(beta_t[k])
            elif armed and zk >= cfg.ENTRY:
                pos, entry_z, open_date, open_k, armed = -1, zk, d, k, False   # short spread
                beta_hold = float(beta_t[k])
        else:
            reason = _exit_reason(pos, zk)
            if reason is not None:
                trades.append(Trade(pair_name, fit.sector, pos, open_date, d,
                                    entry_z, zk, beta_hold,
                                    k - open_k, cum_ret, reason))
                pos, entry_z, open_date, cum_ret, beta_hold = 0, np.nan, None, 0.0, np.nan

    # force-close any position still open at the window end (skip a 0-bar last-day open).
    if pos != 0 and open_k < len(dates) - 1:
        d = dates[-1]
        trades.append(Trade(pair_name, fit.sector, pos, open_date, d,
                            entry_z, float(z[-1]), beta_hold,
                            (len(dates) - 1) - open_k, cum_ret, "force_close"))

    return trades, daily_pnl
