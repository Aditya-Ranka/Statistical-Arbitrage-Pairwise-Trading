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


def half_life(spread) -> float:
    """Half-life of mean reversion (trading days) from an AR(1)/OU fit.

    Returns +inf if the series is not mean reverting (lambda >= 0).
    """
    s = np.asarray(spread.values if hasattr(spread, "values") else spread, dtype=float)
    s_lag = s[:-1]
    ds = np.diff(s)
    X = sm.add_constant(s_lag)
    res = sm.OLS(ds, X).fit()
    lam = float(res.params[1])
    if lam >= 0:
        return float("inf")
    return float(-np.log(2.0) / lam)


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

    fit.verified = True
    fit.reject_reason = ""
    return fit
