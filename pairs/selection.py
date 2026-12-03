"""Stage A -- selection by cointegration (two-step Engle-Granger) + SSD ranking.

For each same-sector candidate pair we work in LOG adjusted prices (Do et al.'s
refinement quoted in Krauss: define the spread on log prices, not level prices):

    y2 = log(P_i),  y1 = log(P_j)

Cointegration is tested with statsmodels.tsa.stattools.coint, which uses the
correct MacKinnon critical values for an *estimated-residual* null. We do NOT
hand-roll OLS-then-standard-ADF (whose critical values would be wrong because the
residual is fitted).

beta / intercept come from OLS  y2 ~ const + y1, and the spread is the OLS residual
    spread = y2 - (alpha + beta * y1).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import statsmodels.api as sm
from statsmodels.tsa.stattools import coint

from . import config as cfg


@dataclass(eq=False)   # eq=False -> identity semantics (so `fit in list` is safe with a Series field)
class PairFit:
    t_i: str                  # "stock 2" (y2) in RLF notation
    t_j: str                  # "stock 1" (y1)
    sector: str
    coint_p: float = float("nan")
    beta: float = float("nan")
    alpha: float = float("nan")
    ssd: float = float("nan")
    spread: object = None     # pd.Series: formation-window spread (log)
    mu_e: float = float("nan")    # formation spread mean
    sigma_e: float = float("nan") # formation spread std
    adf_p: float = float("nan")
    half_life: float = float("nan")
    cointegrated: bool = False
    verified: bool = False
    reject_reason: str = ""


def compute_ssd(formation_prices, t_i, t_j) -> float:
    """Sum of squared differences between prices rebased to 1.0 at the window start."""
    pi = formation_prices[t_i] / formation_prices[t_i].iloc[0]
    pj = formation_prices[t_j] / formation_prices[t_j].iloc[0]
    d = pi - pj
    return float((d * d).sum())


def select(formation_prices, candidates) -> list:
    """Run Engle-Granger on every candidate. Returns a PairFit per candidate
    (cointegrated ones carry beta/alpha/spread; rejected ones carry the reason)."""
    fits = []
    for t_i, t_j, sector in candidates:
        fit = PairFit(t_i, t_j, sector)
        fit.ssd = compute_ssd(formation_prices, t_i, t_j)

        y2 = np.log(formation_prices[t_i].values)
        y1 = np.log(formation_prices[t_j].values)

        try:
            _tstat, pval, _crit = coint(y2, y1)
        except Exception:
            fit.reject_reason = "coint_error"
            fits.append(fit)
            continue

        fit.coint_p = float(pval)
        if not np.isfinite(pval) or pval >= cfg.COINT_ALPHA:
            fit.reject_reason = "not_cointegrated"
            fits.append(fit)
            continue

        # cointegrated -> estimate hedge ratio and build the spread
        X = sm.add_constant(y1)
        ols = sm.OLS(y2, X).fit()
        fit.alpha = float(ols.params[0])
        fit.beta = float(ols.params[1])

        spread = formation_prices[t_i].apply(np.log) - (
            fit.alpha + fit.beta * formation_prices[t_j].apply(np.log)
        )
        fit.spread = spread
        fit.mu_e = float(spread.mean())
        fit.sigma_e = float(spread.std(ddof=1))
        fit.cointegrated = True
        fits.append(fit)
    return fits


def mean_crossings(fit) -> int:
    """Times the formation spread crossed its mean (Do & Faff 2010 'reversal frequency')."""
    d = np.asarray(fit.spread, dtype=float) - fit.mu_e
    return int((np.sign(d[1:]) != np.sign(d[:-1])).sum())


def rank_verified(verified: list) -> list:
    """Order verified pairs for nomination.

    RANK_BY = "ssd": least SSD first (RLF; v1.0-paper).
    RANK_BY = "ssd_crossings": sum of the SSD rank (ascending) and the mean-crossings rank
    (descending), ties by SSD -- Do & Faff (2010) style (ADR-0026).
    """
    by_ssd = sorted(verified, key=lambda f: f.ssd)
    if cfg.RANK_BY != "ssd_crossings" or not by_ssd:
        return by_ssd
    ssd_r = {id(f): i for i, f in enumerate(by_ssd)}
    # ties in crossings broken by SSD so the order never depends on the input list order
    cr_r = {id(f): i for i, f in enumerate(sorted(verified, key=lambda f: (-mean_crossings(f), f.ssd)))}
    return sorted(verified, key=lambda f: (ssd_r[id(f)] + cr_r[id(f)], f.ssd))

