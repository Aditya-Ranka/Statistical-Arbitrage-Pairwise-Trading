"""Relative trading volume, for the Avellaneda-Lee "trading time" entry gate.

A-L (2008), sec. 6, measure mean-reversion in TRADING time rather than calendar time by
weighting returns:

    R_bar_t = R_t * <dV> / (V(t+dt) - V(t))          ... A-L eq. (20)

so a move on light volume is amplified and a move on heavy volume is damped. Their
rationale, quoted: "we believe more a print that occurs on high volume and [are] less
ready to bet against it." A stock that rallies on huge volume probably repriced for a
reason; one that drifts up on nothing is noise worth fading.

WHY WE GATE INSTEAD OF WEIGHTING. A-L can apply eq. (20) to the signal directly because
they re-estimate every day on a trailing 60-day window whose cumulated residual is pinned
to zero by construction (X_60 = 0), so weighting noise is reset daily and never
accumulates. Our pipeline freezes alpha/beta/mu_e/sigma_e for a 6-month trading window,
and rebuilding the spread from volume-weighted increments across the 18-month information
span accumulates a divergence from the real spread of ~4.1 sigma_e (median, 10.6 at p90;
2.8 even clipped to [1/2, 2]) -- larger than ENTRY = 2.0, i.e. the signal would be
dominated by accumulated weighting noise rather than mispricing. Measured, not assumed;
see docs/adr/0014-volume-gate.md.

So we keep the intuition and drop the arithmetic: refuse to OPEN when the move happened on
abnormally heavy volume. The spread, z, mu_e and sigma_e are untouched, so there is
nothing to accumulate.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as cfg


def relative_volume(volumes: pd.DataFrame, window: int = None) -> pd.DataFrame:
    """dV_t / <dV>: today's share volume over its trailing typical level.

    <dV> is the MEDIAN over the prior `window` trading days -- median, not mean, because
    share volume is heavily right-skewed and a single spike would inflate a mean and mask
    later spikes. The window is shifted by one day so that <dV> uses only days strictly
    before t; dV_t itself is same-day, which is legitimate because the rule acts at the
    close (A-L likewise trade at the close on that day's signal). No lookahead.

    Returns 1.0 wherever the ratio is undefined (missing data, or a zero-volume trailing
    median): 1.0 means "typical", which leaves the entry gate open. Absence of volume
    evidence must not silently block trades -- that would make the gate's effect depend on
    data coverage rather than on volume.
    """
    window = window if window is not None else cfg.VW_VOL_WINDOW
    typical = volumes.rolling(window).median().shift(1)
    rv = volumes / typical
    return rv.replace([np.inf, -np.inf], np.nan).fillna(1.0)


def entry_blocked(rel_vol_row, t_i: str, t_j: str, threshold: float = None) -> bool:
    """True if either leg is trading on abnormally heavy volume today.

    Uses the MAX across the two legs: the spread moved because of one or both legs, so a
    genuine high-volume repricing in EITHER one makes the divergence suspect. Taking the
    max is the conservative reading of A-L, whose signal is per-stock.

    threshold <= 0 disables the gate (returns False always), keeping the feature inert.
    """
    threshold = threshold if threshold is not None else cfg.VW_MAX_REL_VOL
    if threshold <= 0 or rel_vol_row is None:
        return False
    try:
        rv = max(float(rel_vol_row[t_i]), float(rel_vol_row[t_j]))
    except (KeyError, TypeError, ValueError):
        return False                      # no volume info -> do not block
    if not np.isfinite(rv):
        return False
    return rv > threshold
