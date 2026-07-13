"""Stage B -- signal verification by time-series mean-reversion.

A pair can be statistically cointegrated yet revert too slowly to be tradeable.
Before any pair is allowed to trade we confirm the formation-window spread is a
genuinely tradeable mean-reverting process:

  1. Stationarity: ADF on the spread (p < ADF_ALPHA). EG already implies this, but
     we check and log it explicitly.
  2. Half-life of mean reversion via a discrete Ornstein-Uhlenbeck / AR(1) fit:
        d(spread)_t = const + lambda * spread_{t-1} + eps
        half_life = -ln(2) / lambda      (trading days)
     Require lambda < 0 (mean reverting) and HL_MIN < half_life < HL_MAX. A spread
     that reverts slower than the trading window cannot complete round trips.
"""
from __future__ import annotations

import numpy as np
import statsmodels.api as sm
from statsmodels.tsa.stattools import adfuller

from . import config as cfg


def _arr(spread):
    return np.asarray(spread.values if hasattr(spread, "values") else spread, dtype=float)


def half_life(spread) -> float:
    """Half-life of mean reversion (trading days) from an AR(1)/OU fit.

    Returns +inf if the series is not mean reverting (lambda >= 0).
    """
    s = _arr(spread)
    s_lag = s[:-1]
    ds = np.diff(s)
    X = sm.add_constant(s_lag)
    res = sm.OLS(ds, X).fit()
    lam = float(res.params[1])
    if lam >= 0:
        return float("inf")
    return float(-np.log(2.0) / lam)


# --------------------------------------------------------------------------
# Fragility statistics (Stage-B robustness filters).
#
# The strategy's entire loss book comes from a minority of nominated pairs whose
# spread DE-COINTEGRATES during the trading window: after entry the spread keeps
# diverging (one-directional drift) instead of reverting, and is force-closed at
# a large loss. Such pairs are only weakly distinguishable at entry, but a truly
# robust mean-reverting formation spread tends to (a) oscillate across its mean
# many times, (b) be anti-persistent (Hurst < 0.5), and (c) carry a hedge ratio
# that is STABLE across the formation window. These three statistics proxy that
# robustness; the gates in verify() reject fragile pairs before they are traded.
# --------------------------------------------------------------------------


def mean_crossings(spread) -> int:
    """Count how many times the formation spread crosses its own mean.

    A genuinely mean-reverting spread oscillates and crosses often; a slow drift
    that merely happened to pass the stationarity test crosses few times.
    """
    s = _arr(spread)
    d = s - s.mean()
    sign = np.sign(d)
    sign = sign[sign != 0]                 # ignore exact-mean touches
    if sign.size < 2:
        return 0
    return int((np.diff(sign) != 0).sum())


def hurst(spread) -> float:
    """Hurst exponent via the lagged-differences (variance) method.

        std( spread_{t+tau} - spread_t )  ~  tau ** H
        => H = slope of  log(std)  vs  log(tau).

    H < 0.5 anti-persistent / mean-reverting, ~0.5 random walk, > 0.5 trending.
    Returns 0.5 (neutral -> never rejected) if it cannot be estimated.
    """
    s = _arr(spread)
    n = len(s)
    if n < 20:
        return 0.5
    logtau, logsd = [], []
    for tau in range(2, min(20, n // 2)):
        d = s[tau:] - s[:-tau]
        sd = float(np.std(d))
        if sd <= 0:
            continue
        logtau.append(np.log(tau))
        logsd.append(np.log(sd))
    if len(logtau) < 3:
        return 0.5
    return float(np.polyfit(logtau, logsd, 1)[0])


def verify(fit):
    """Mutate and return the PairFit, setting adf_p, half_life, verified, reject_reason."""
    if not fit.cointegrated:
        fit.verified = False
        if not fit.reject_reason:
            fit.reject_reason = "not_cointegrated"
        return fit

    # guard against a degenerate (constant) spread -> z-score undefined
    if not np.isfinite(fit.sigma_e) or fit.sigma_e == 0.0:
        fit.verified = False
        fit.reject_reason = "degenerate_spread"
        return fit

    spread = fit.spread

    # 1) stationarity
    try:
        adf_p = adfuller(np.asarray(spread.values, dtype=float), autolag="AIC")[1]
    except Exception:
        fit.verified = False
        fit.reject_reason = "adf_error"
        return fit
    fit.adf_p = float(adf_p)
    if adf_p >= cfg.ADF_ALPHA:
        fit.verified = False
        fit.reject_reason = "not_stationary"
        return fit

    # 2) half-life band
    hl = half_life(spread)
    fit.half_life = hl
    if not np.isfinite(hl) or hl <= cfg.HL_MIN:
        fit.verified = False
        fit.reject_reason = "halflife_too_fast_or_none"
        return fit
    if hl >= cfg.HL_MAX:
        fit.verified = False
        fit.reject_reason = "halflife_too_slow"
        return fit

    # 3) fragility filters. Stats are ALWAYS computed (so diagnostics can be used
    # to tune the thresholds); the gates below default OFF and are inert until set.
    # beta_drift is computed upstream in selection.select() (needs formation prices).
    fit.n_crossings = mean_crossings(spread)
    fit.hurst = hurst(spread)

    if fit.n_crossings < cfg.CROSS_MIN:
        fit.verified = False
        fit.reject_reason = "too_few_crossings"
        return fit
    if fit.hurst >= cfg.HURST_MAX:
        fit.verified = False
        fit.reject_reason = "hurst_trending"
        return fit
    if np.isfinite(fit.beta_drift) and fit.beta_drift >= cfg.BETA_DRIFT_MAX:
        fit.verified = False
        fit.reject_reason = "beta_unstable"
        return fit

    fit.verified = True
    fit.reject_reason = ""
    return fit
