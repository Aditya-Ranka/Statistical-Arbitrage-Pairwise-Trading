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
from . import volume as vol


# Order of columns written to trades.csv (kept stable even when there are no trades).
# "split" (train/test) is appended by run.py per trade.
TRADE_COLUMNS = [
    "pair", "sector", "direction", "open_date", "close_date",
    "entry_z", "exit_z", "beta", "holding_days", "gross_return",
    "exit_reason", "cost", "net_return", "split",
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
    exit_reason: str          # "take_profit", "stop_loss", "force_close", or a management stop
    cost: float = 0.0         # transaction costs charged to this trade (same units as returns)
    net_return: float = 0.0   # gross_return - cost


def apply_costs(trades):
    """Kept for API compatibility. Costs are now charged inside trade_pair (config
    COST_*; ADR-0020), so they reach both the trade log and the daily P&L. No-op."""
    return trades


def trade_cost_rates(pos, beta, ti=None, tj=None):
    """Per-leg cost rates for one position. Returns (entry_or_exit_cost, roll_cost) as a
    fraction of the pair's capital basis.

    Long leg = cash delivery (COST_CASH_BPS per side). Short leg = single-stock futures
    (COST_FUT_BPS per side), rolled every FUT_ROLL_DAYS bars at a futures round trip.
    Leg weights follow RETURN_BASIS: "leg" = Rs 1 in stock i and Rs |beta| in stock j;
    "gross" = both scaled by 1/(1+|beta|) so the pair is Rs 1 gross.
    """
    scale = _basis_scale(beta)
    w_i, w_j = 1.0 * scale, abs(beta) * scale
    long_w, short_w = (w_i, w_j) if pos == +1 else (w_j, w_i)
    long_t = ti if pos == +1 else tj
    long_fut = cfg.LONG_VIA_FUTURES and long_t is not None and _is_fno(long_t)
    long_bps = cfg.COST_FUT_BPS if long_fut else cfg.COST_CASH_BPS
    side = (long_w * long_bps + short_w * cfg.COST_FUT_BPS) / 1e4
    roll = (short_w + (long_w if long_fut else 0.0)) * 2.0 * cfg.COST_FUT_BPS / 1e4
    return side, roll


def _is_fno(t):
    global _FNO
    if _FNO is None:
        _FNO = set(pd.read_csv(cfg.FNO_CSV)["ticker"].astype(str).str.strip())
    return t in _FNO


def _news_days(fit, sub, relvol, form_prices):
    """Boolean Series over trading dates: a leg moved > NEWS_FILTER_SIGMA formation sigmas
    in one day on > NEWS_FILTER_RELVOL x its usual volume (Engelberg-Gao-Jagannathan: news
    divergences don't converge). Uses only that day's data."""
    out = pd.Series(False, index=sub.index)
    for t in (fit.t_i, fit.t_j):
        r = np.log(sub[t]).diff()
        sd = np.log(form_prices[t]).diff().std() if form_prices is not None else r.std()
        jump = (r.abs() / sd) > cfg.NEWS_FILTER_SIGMA
        if relvol is not None and cfg.NEWS_FILTER_RELVOL > 0 and t in relvol.columns:
            jump &= relvol[t].reindex(sub.index).fillna(0) > cfg.NEWS_FILTER_RELVOL
        out |= jump.fillna(False)
    return out


def _peer_ok(peer, d, new):
    """peer: DataFrame [div_i, div_j] of each leg's 5-day return minus its sector peers'.
    Long spread (+1) bets i up / j down: require i lagged its peers or j led its peers."""
    if d not in peer.index:
        return True
    di, dj = peer.at[d, "div_i"], peer.at[d, "div_j"]
    if not np.isfinite(di) or not np.isfinite(dj):
        return True
    return (di < 0 or dj > 0) if new == +1 else (di > 0 or dj < 0)


def _basis_scale(beta):
    return 1.0 / (1.0 + abs(beta)) if cfg.RETURN_BASIS == "gross" else 1.0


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
    trade_start = start + pd.DateOffset(months=cfg.FORMATION_M + cfg.WINDOW_OFFSET_M)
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


def _manage_exit(pos, zk, entry_z, held, reg, d, hl=None, cusum=0.0):
    """Exit-side management stops (loss-tail control), checked BEFORE take-profit/stop-loss.

    Returns an exit reason or None to stay open. All levers are config-gated and default off,
    so with defaults this always returns None and the baseline is reproduced exactly.

      - regime:      filtered P(broken regime) >= REGIME_EXIT_PROB (per-pair Markov switch)
      - time_stop:   held >= EXIT_MAX_DAYS bars (hard time cap)
      - hl_stop:     held >= EXIT_MAX_HL_MULT * formation half-life (pair-specific time cap)
      - no_progress: held >= EXIT_NOPROG_DAYS AND |z| has not fallen below |entry_z|
                     (the spread never began reverting -- the runaway signature)
      - cusum:       one-sided CUSUM of adverse OU innovations since entry > EXIT_CUSUM_H
    """
    if reg is not None and cfg.REGIME_EXIT_PROB > 0 and d in reg.index:
        p = reg.loc[d]
        if np.isfinite(p) and p >= cfg.REGIME_EXIT_PROB:
            return "regime"
    if cfg.EXIT_MAX_DAYS > 0 and held >= cfg.EXIT_MAX_DAYS:
        return "time_stop"
    if cfg.EXIT_MAX_HL_MULT > 0 and hl is not None and np.isfinite(hl) \
            and held >= max(1, int(np.ceil(cfg.EXIT_MAX_HL_MULT * hl))):
        return "hl_stop"
    if cfg.EXIT_NOPROG_DAYS > 0 and held >= cfg.EXIT_NOPROG_DAYS and abs(zk) >= abs(entry_z):
        return "no_progress"
    if cfg.EXIT_CUSUM_H > 0 and cusum > cfg.EXIT_CUSUM_H:
        return "cusum"
    return None


MANAGEMENT_EXITS = {"regime", "time_stop", "hl_stop", "no_progress", "cusum"}


def ou_params(formation_spread):
    """AR(1) fit ds_t = a + b*s_{t-1} + e on the formation spread -> (a, b, sd_e)."""
    s = np.asarray(formation_spread, dtype=float)
    x, y = s[:-1], np.diff(s)
    X = np.column_stack([np.ones_like(x), x])
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ coef
    return float(coef[0]), float(coef[1]), float(resid.std(ddof=2))


def z_series(fit, spread, form_prices=None, trade_sub=None):
    """z-score of the trading-window spread.

    Z_SCALE = "formation": (s - mu_e) / sigma_e, all frozen (baseline).
    Z_SCALE = "ewma": the level mu_e and the cointegrating vector stay frozen, but the
    SCALE follows recent volatility: sigma_t = sigma_e * ewma_sd(ds)_{t-1} / sd(ds)_formation,
    using only increments observed before t (no lookahead). ADR-0018.
    """
    if cfg.Z_SIGNAL == "kalman_a":
        return _kalman_innovation_z(fit, spread, form_prices, trade_sub)
    mu = _level(fit, spread)
    if cfg.Z_SCALE != "ewma":
        return (spread - mu) / fit.sigma_e
    fds = np.diff(np.asarray(fit.spread, dtype=float))
    base_sd = float(np.std(fds, ddof=1))
    lam = 1.0 - 0.5 ** (1.0 / cfg.Z_EWMA_HALFLIFE)
    ds = np.diff(np.asarray(spread, dtype=float))
    var = np.empty(len(spread))
    var[0] = base_sd ** 2                    # sd used AT bar t uses increments up to t-1
    v = base_sd ** 2
    for t in range(1, len(spread)):
        var[t] = v                           # known before bar t's increment
        v = (1 - lam) * v + lam * ds[t - 1] ** 2
    sd_prev = pd.Series(np.sqrt(var), index=spread.index)
    return (spread - mu) / (fit.sigma_e * sd_prev / base_sd)


def _kalman_innovation_z(fit, spread, form_prices, trade_sub):
    """Kalman-A signal (ADR-0011), ported for the costed comparison (ADR-0024): standardized
    one-step innovation e_t/sqrt(Q_t) of a random-walk [alpha, beta] filter warm-started at
    the formation OLS fit and run across formation first (no lookahead). P&L still uses the
    frozen formation spread (the original froze beta at entry; at delta=1e-7 they ~coincide)."""
    from . import kalman
    ti, tj = fit.t_i, fit.t_j
    fsub = form_prices[[ti, tj]].dropna()
    log_i = np.concatenate([np.log(fsub[ti].values), np.log(trade_sub[ti].values)])
    log_j = np.concatenate([np.log(fsub[tj].values), np.log(trade_sub[tj].values)])
    R = fit.sigma_e ** 2 if np.isfinite(fit.sigma_e) and fit.sigma_e > 0 else 1e-4
    kf = kalman.filter_beta(log_i, log_j, np.array([fit.alpha, fit.beta]), np.eye(2), R,
                            cfg.KALMAN_DELTA)
    n = len(spread)
    return pd.Series((kf["e"] / np.sqrt(kf["Q"]))[-n:], index=spread.index)


def _level(fit, spread):
    """Equilibrium level used for z. "formation": frozen mu_e (baseline). "ewma": an
    exponentially weighted mean of the spread, seeded at mu_e and updated with values up to
    t-1 only, while beta and alpha stay frozen (unlike Kalman-B, the cointegrating vector is
    untouched). ADR-0018."""
    if cfg.Z_LEVEL != "ewma":
        return fit.mu_e
    lam = 1.0 - 0.5 ** (1.0 / cfg.Z_LEVEL_HALFLIFE)
    vals = np.asarray(spread, dtype=float)
    mu = np.empty(len(vals))
    m = fit.mu_e
    for t in range(len(vals)):
        mu[t] = m                       # level known before bar t
        m = (1 - lam) * m + lam * vals[t]
    return pd.Series(mu, index=spread.index)


def trade_pair(fit, trade_prices, trade_relvol=None, trade_regime_prob=None, form_prices=None,
               trade_opens=None, entry_gate=None):
    """Run the z-score rule for one nominated pair over the trading window.

    `trade_relvol` is an optional DataFrame of dV_t/<dV> (see pairs/volume.py). When given
    AND cfg.VW_MAX_REL_VOL > 0, entries on abnormally heavy volume are refused (Avellaneda-
    Lee "trading time" intuition).

    `trade_regime_prob` is an optional Series of filtered P(broken regime) aligned to the
    trading dates (see pairs/regime.py). When given AND cfg.REGIME_EXIT_PROB > 0, an open
    position is closed once that probability crosses the threshold.

    Other levers are read straight from config (all default off -> baseline reproduced):
    EXIT_MAX_DAYS, EXIT_MAX_HL_MULT, EXIT_NOPROG_DAYS, EXIT_CUSUM_H, EXIT_COOLDOWN,
    Z_SCALE, RETURN_BASIS, COST_*, REQUIRE_SHORTABLE, EXECUTION_LAG.

    Round-3 hooks (all off by default; ADR-0030):
      * fit.entry_override: per-pair entry threshold (OU-optimal levels, F1).
      * trade_opens + cfg.FILL_AT_OPEN: fills at the next OPEN instead of the next close (D1).
      * cfg.NEWS_FILTER_SIGMA: a divergence that contains a one-day leg move > k formation
        sigmas on > NEWS_FILTER_RELVOL x volume is treated as news and not faded (C7a).
      * cfg.PEER_CONFIRM: the leg we bet against must also have diverged from its sector
        peers in the same direction (intra-industry confirmation, C5).
      * entry_gate(ctx) -> bool: external veto, e.g. a walk-forward meta-label (C7b).

    Returns (list[Trade], daily_pnl pd.Series indexed by trading dates). daily_pnl is NET
    of costs when costs are on.
    """
    ti, tj = fit.t_i, fit.t_j
    sub = trade_prices[[ti, tj]].dropna()
    spread = np.log(sub[ti]) - (fit.alpha + fit.beta * np.log(sub[tj]))
    z = z_series(fit, spread, form_prices, sub)
    dates = spread.index
    rel = trade_relvol if (trade_relvol is not None and cfg.VW_MAX_REL_VOL > 0) else None
    reg = trade_regime_prob.reindex(dates) if (trade_regime_prob is not None
                                               and cfg.REGIME_EXIT_PROB > 0) else None
    scale = _basis_scale(fit.beta)
    costs_on = cfg.COST_CASH_BPS > 0 or cfg.COST_FUT_BPS > 0
    can_long, can_short = shortable_directions(ti, tj)
    entry_thr = getattr(fit, "entry_override", None) or cfg.ENTRY
    so = None
    if cfg.FILL_AT_OPEN and trade_opens is not None:
        osub = trade_opens[[ti, tj]].reindex(dates)
        so = (np.log(osub[ti]) - (fit.alpha + fit.beta * np.log(osub[tj]))).fillna(spread)
    news = _news_days(fit, sub, trade_relvol, form_prices) if cfg.NEWS_FILTER_SIGMA > 0 else None
    peer = getattr(fit, "peer_div", None) if cfg.PEER_CONFIRM else None
    if cfg.EXIT_CUSUM_H > 0:
        ou_a, ou_b, ou_sd = ou_params(fit.spread)

    daily_pnl = pd.Series(0.0, index=dates)
    trades = []
    pair_name = f"{ti}-{tj}"

    pos = 0                 # +1 long spread, -1 short spread, 0 flat
    armed = True            # may we open? re-armed only after z returns inside the entry band
    benched = False         # EXIT_COOLDOWN: pair barred for the rest of the window
    entry_z = np.nan
    open_date = None
    open_k = -1             # bar index in `dates` where the current position was opened
    cum_ret = 0.0
    cum_cost = 0.0
    side_cost = roll_cost = 0.0
    cusum = 0.0

    lag = int(cfg.EXECUTION_LAG)
    for k in range(len(dates)):
        d = dates[k]

        # 1) accrue P&L from the position held since yesterday
        if pos != 0 and k > 0:
            pnl = pos * (spread.iloc[k] - spread.iloc[k - 1]) * scale
            daily_pnl.iloc[k] += pnl
            cum_ret += pnl
            held_now = k - open_k
            if costs_on and cfg.FUT_ROLL_DAYS > 0 and held_now % cfg.FUT_ROLL_DAYS == 0:
                daily_pnl.iloc[k] -= roll_cost
                cum_cost += roll_cost
            if cfg.EXIT_CUSUM_H > 0 and k - lag >= 1:
                ks = k - lag                  # innovation known at the signal bar
                e = (spread.iloc[ks] - spread.iloc[ks - 1]) - (ou_a + ou_b * spread.iloc[ks - 1])
                cusum = max(0.0, cusum + (-pos * e / ou_sd) - cfg.EXIT_CUSUM_K)

        # Execution lag: today's fill acts on the signal observed `lag` bars ago (GGR's
        # one-day waiting rule). lag=0 -> decide and fill on the same close (baseline).
        if k < lag:
            continue
        zk = float(z.iloc[k - lag])
        d = dates[k - lag]        # signal date: volume gate / regime read what was known then

        # Re-arm once the spread is back inside the entry band. This stops an immediate
        # re-entry right after a stop-loss (when z is still beyond ENTRY) -- otherwise the
        # pair would churn open->stop->open every day until the signal normalizes.
        if abs(zk) < entry_thr:
            armed = True

        # Volume gate (A-L): refuse to fade a move made on abnormally heavy volume -- it is
        # more likely a genuine repricing than an over-reaction. This only DEFERS an entry:
        # `armed` is left untouched, so the same divergence still opens on a later day once
        # volume normalizes and z is still beyond ENTRY.
        blocked = benched or vol.entry_blocked(
            rel.loc[d] if rel is not None and d in rel.index else None, ti, tj)

        # 2) act on today's z (open at most one round trip per state; no same-day flip)
        if pos == 0:
            new = 0
            if armed and not blocked and zk <= -entry_thr and can_long:
                new = +1                                                    # long spread
            elif armed and not blocked and zk >= entry_thr and can_short:
                new = -1                                                    # short spread
            if new != 0 and news is not None and news.iloc[max(0, k - lag - cfg.NEWS_LOOKBACK + 1):k - lag + 1].any():
                new, armed = 0, False          # news-driven divergence: skip the whole episode
            if new != 0 and peer is not None and not _peer_ok(peer, d, new):
                new = 0                        # not confirmed against peers: defer
            if new != 0 and entry_gate is not None and not entry_gate(
                    {"fit": fit, "k": k, "lag": lag, "z": z, "zk": zk, "pos": new, "dates": dates,
                     "spread": spread, "sub": sub}):
                new, armed = 0, False
            if new != 0:
                pos, entry_z, open_date, open_k, armed = new, zk, dates[k], k, False
                cusum = 0.0
                if so is not None:              # filled at today's open: earn open -> close
                    adj = pos * (spread.iloc[k] - so.iloc[k]) * scale
                    daily_pnl.iloc[k] += adj
                    cum_ret += adj
                if costs_on:
                    side_cost, roll_cost = trade_cost_rates(pos, fit.beta, ti, tj)
                    daily_pnl.iloc[k] -= side_cost
                    cum_cost = side_cost
        else:
            held = k - open_k
            reason = _manage_exit(pos, zk, entry_z, held, reg, d, fit.half_life, cusum) \
                or _exit_reason(pos, zk)
            if reason is not None:
                if so is not None:              # exited at today's open, not its close
                    adj = -pos * (spread.iloc[k] - so.iloc[k]) * scale
                    daily_pnl.iloc[k] += adj
                    cum_ret += adj
                if costs_on:
                    daily_pnl.iloc[k] -= side_cost
                    cum_cost += side_cost
                trades.append(Trade(pair_name, fit.sector, pos, open_date, dates[k],
                                    entry_z, zk, fit.beta,
                                    held, cum_ret, reason, cum_cost, cum_ret - cum_cost))
                if cfg.EXIT_COOLDOWN and reason in MANAGEMENT_EXITS:
                    benched = True
                pos, entry_z, open_date, cum_ret, cum_cost = 0, np.nan, None, 0.0, 0.0

    # force-close at the end of the trading window. Skip a position opened on the very
    # last bar (open_k == last): it held 0 bars and accrued 0 P&L, so it is a non-trade.
    if pos != 0 and open_k < len(dates) - 1:
        d = dates[-1]
        if costs_on:
            daily_pnl.iloc[-1] -= side_cost
            cum_cost += side_cost
        trades.append(Trade(pair_name, fit.sector, pos, open_date, d,
                            entry_z, float(z.iloc[-1]), fit.beta,
                            (len(dates) - 1) - open_k, cum_ret, "force_close",
                            cum_cost, cum_ret - cum_cost))
    elif pos != 0 and costs_on:          # opened on the last bar: refund the entry charge
        daily_pnl.iloc[-1] += side_cost

    return trades, daily_pnl


_FNO = None


def shortable_directions(ti, tj):
    """(can_long_spread, can_short_spread). Long spread shorts stock j; short spread
    shorts stock i. With REQUIRE_SHORTABLE the shorted leg must be in FNO_CSV (ADR-0019)."""
    global _FNO
    if not cfg.REQUIRE_SHORTABLE:
        return True, True
    if _FNO is None:
        _FNO = set(pd.read_csv(cfg.FNO_CSV)["ticker"].astype(str).str.strip())
    return (tj in _FNO), (ti in _FNO)
