"""Adjusted OPEN prices on the same adjustment basis as the cached closes (D1).
If the closes are auto-adjusted "Close", opens are auto-adjusted "Open"; if closes are
"Adj Close", opens are scaled by the same Adj Close / Close factor."""
from __future__ import annotations

import pandas as pd

from pairs import config as cfg

CACHE = cfg.DATA_DIR / "cache"


def load_opens(tickers, start=None, end=None):
    start, end = start or cfg.START_DATE, end or cfg.END_DATE
    f = CACHE / f"opens_{start}_{end}_{len(tickers)}.pkl"
    if f.exists():
        return pd.read_pickle(f)
    import yfinance as yf
    raw = yf.download(tickers, start=start, end=end, auto_adjust=cfg.AUTO_ADJUST,
                      progress=False, group_by="column")
    o = raw["Open"].copy()
    if not cfg.AUTO_ADJUST and cfg.PRICE_FIELD == "Adj Close":
        o = o * (raw["Adj Close"] / raw["Close"])
    o = o.reindex(columns=tickers)
    o.index = pd.to_datetime(o.index)
    o = o.sort_index().dropna(how="all")
    CACHE.mkdir(parents=True, exist_ok=True)
    o.to_pickle(f)
    return o
