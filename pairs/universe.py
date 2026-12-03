"""Universe loading, per-window eligibility filtering, and same-sector candidate pairs.

The industry/sector screen (Krauss note 2b): we ONLY form candidate pairs within the
same sector. This raises the prior probability of a genuine economic equilibrium and
cuts spurious cointegration. Cross-sector pairs are never tested.
"""
from __future__ import annotations

from itertools import combinations

import pandas as pd

from . import config as cfg


def load_universe() -> pd.DataFrame:
    """Load the universe CSV (ticker, name, sector)."""
    df = pd.read_csv(cfg.UNIVERSE_CSV)
    df.columns = [c.strip().lower() for c in df.columns]
    if "sector" not in df.columns and "industry" in df.columns:
        df = df.rename(columns={"industry": "sector"})
    missing = {"ticker", "sector"} - set(df.columns)
    if missing:
        raise ValueError(f"universe.csv missing required column(s): {missing}")
    df["ticker"] = df["ticker"].astype(str).str.strip()
    df["sector"] = df["sector"].astype(str).str.strip()
    if "name" not in df.columns:
        df["name"] = df["ticker"]
    return df[["ticker", "name", "sector"]].drop_duplicates("ticker").reset_index(drop=True)


def eligible_tickers(formation_prices: pd.DataFrame,
                     trade_prices: pd.DataFrame,
                     universe: pd.DataFrame) -> list:
    """RLF-style cleaning, applied within a single walk-forward window.

    A ticker is eligible only if it has complete data in BOTH the formation and the
    trading window (no forward-fill) and never trades below MIN_PRICE in formation.
    """
    elig = []
    for t in universe["ticker"]:
        if t not in formation_prices.columns:
            continue
        f = formation_prices[t]
        if f.isna().any():
            continue
        if t not in trade_prices.columns or trade_prices[t].isna().any():
            continue
        if float(f.min()) < cfg.MIN_PRICE:
            continue
        # MIN_TURNOVER hook is intentionally off (needs volume data); see config.
        elig.append(t)
    return elig


def candidate_pairs(eligible: list, universe: pd.DataFrame) -> list:
    """All same-sector C(n, 2) combinations. Returns list of (ticker_i, ticker_j, sector)."""
    sector_of = universe.set_index("ticker")["sector"].to_dict()
    by_sector = {}
    for t in eligible:
        by_sector.setdefault(sector_of[t], []).append(t)

    pairs = []
    for sector, members in by_sector.items():
        for a, b in combinations(sorted(members), 2):
            pairs.append((a, b, sector))
    return pairs


def pit_turnover_filter(eligible: list, formation_prices: pd.DataFrame,
                        formation_volumes: pd.DataFrame) -> list:
    """Point-in-time size screen (ADR-0019): keep the PIT_TURNOVER_TOP_N eligible names with
    the highest median daily traded value (close x volume) in the FORMATION window only.

    The 243-name universe was picked by 2026 size, i.e. with hindsight. This keeps only names
    that were already large *at the time*, removing look-ahead in size (but not missing dead
    firms, which are absent from the cache altogether). Off when PIT_TURNOVER_TOP_N == 0.
    """
    if cfg.PIT_TURNOVER_TOP_N <= 0 or formation_volumes is None:
        return eligible
    cols = [t for t in eligible if t in formation_volumes.columns]
    tv = (formation_prices[cols] * formation_volumes[cols].reindex(formation_prices.index)).median()
    keep = set(tv.sort_values(ascending=False).index[:cfg.PIT_TURNOVER_TOP_N])
    return [t for t in eligible if t in keep]

