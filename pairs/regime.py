"""Per-pair regime detection: a 2-state Markov-switching AR(1) on the spread.

The loss tail is idiosyncratic per-pair structural breaks (a spread that de-cointegrates
mid-trade), NOT market-wide crises -- our runaways do not cluster in high market-vol
regimes (chi-square p=0.54). So the market-wide HMM of Wong (2026, "ARCANA") and
Avellaneda-Lee (2010), which gates the whole book on an index-level Bull/Neutral/Crisis
state, cannot target them. This module models the regime of each SPREAD instead.

Model (Hamilton 1989): a 2-state Markov-switching autoregression of order 1 with switching
variance,

    S_t = c_{r_t} + phi_{r_t} S_{t-1} + eps_t,   eps_t ~ N(0, sigma^2_{r_t}),

r_t in {calm, broken} following a Markov chain. The "broken" state is the higher-variance
one: a structural break shows up as the spread's variance exploding. (We do NOT key on the
AR coefficient: on a formation spread that is mean-reverting by construction, the fitted
per-state AR terms come out near zero and uninformative -- variance is what separates the
states, if anything does.)

NO LOOKAHEAD. Parameters are estimated on the FORMATION spread only and frozen. The trading
window is then scored by the Hamilton FILTER (filtered_marginal_probabilities), which is
forward-only: the probability at day t uses observations up to and including t, never the
future. We deliberately do NOT use the smoother (which would peek ahead).

Caveat, stated honestly: the formation spread is mean-reverting by construction (it passed
ADF + the half-life band), so the "broken" state is only weakly identified from formation
data -- the two fitted state variances are often close. Whether the filtered broken-prob
actually predicts runaways is settled by the TRAIN backtest, not assumed here.
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

_ORDER = 1
_K = 2


def broken_prob(formation_spread, trading_spread) -> pd.Series:
    """Filtered P(broken regime) over the trading window; frozen formation fit, no lookahead.

    Returns a Series indexed by `trading_spread.index`. On any fit/filter failure (or a
    degenerate spread) it returns all-zeros: "never in the broken state", which leaves the
    regime exit inert for that pair rather than force-exiting on a numerical artifact.
    """
    idx = trading_spread.index
    zeros = pd.Series(0.0, index=idx)

    form = formation_spread.dropna()
    fs = np.asarray(form.values, dtype=float)
    ts = np.asarray(trading_spread.values, dtype=float)
    if len(fs) < 30 or np.std(fs) == 0 or not np.all(np.isfinite(fs)):
        return zeros

    try:
        from statsmodels.tsa.regime_switching.markov_autoregression import (
            MarkovAutoregression,
        )
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            res = MarkovAutoregression(
                fs, k_regimes=_K, order=_ORDER, switching_variance=True
            ).fit()

            # broken = higher-variance state. Param layout (k=2, order=1, switching_variance):
            # [p00, p10, const0, const1, ar0, ar1, sigma2_0, sigma2_1] -> variances are last K.
            broken = int(np.argmax(np.asarray(res.params, dtype=float)[-_K:]))

            # Filter the FULL series (formation + trading) with the FROZEN formation params.
            # Filtered (not smoothed) probabilities are forward-only -> no lookahead; keep the
            # trading-window tail only.
            full = np.concatenate([fs, ts])
            filt = MarkovAutoregression(
                full, k_regimes=_K, order=_ORDER, switching_variance=True
            ).filter(res.params)
        probs = np.asarray(filt.filtered_marginal_probabilities)[:, broken]
    except Exception:
        return zeros

    # MarkovAutoregression drops the first `order` observations; align the tail to trading dates.
    full_index = form.index.append(trading_spread.index)[_ORDER:]
    bp = pd.Series(probs, index=full_index).reindex(idx)
    return bp.fillna(0.0)
