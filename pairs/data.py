"""Data layer: download + cache corporate-action-adjusted daily prices.

Primary source (default): yfinance with auto_adjust=True, so the 'Close' column is
adjusted for splits AND dividends (a clean total-return-style series).

Fallback (only if a source lacks adjusted prices): a rebased market-cap proxy.
It is IMPERFECT -- market cap moves with share issuance/buybacks, so it is NOT
equivalent to a total-return-adjusted price. Prefer the adjusted-close path.

Downloaded data is cached to parquet so we do not re-download on every run.
Series are aligned on common trading dates; forward-fill across missing days is
NOT used (eligibility rules drop offending tickers per window instead).
"""
from __future__ import annotations

import warnings

import pandas as pd

from . import config as cfg


def _cache_base(start: str, end: str):
    """Cache file path WITHOUT extension; format (.parquet or .csv) chosen at write time."""
    cfg.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return cfg.CACHE_DIR / f"prices_{start}_{end}"


def _read_cache(base):
    """Read a cached price frame (parquet preferred, CSV fallback). None if absent."""
    pq = base.with_suffix(".parquet")
    csv = base.with_suffix(".csv")
    if pq.exists():
        try:
            return pd.read_parquet(pq)
        except Exception:
            pass
    if csv.exists():
        return pd.read_csv(csv, index_col=0, parse_dates=True)
    return None


def _write_cache(df, base):
    """Write parquet if an engine is available, else fall back to CSV."""
    try:
        df.to_parquet(base.with_suffix(".parquet"))
    except Exception:
        df.to_csv(base.with_suffix(".csv"))


def load_prices(tickers, start: str = None, end: str = None) -> pd.DataFrame:
    """Return a DataFrame of adjusted close prices (index=dates, columns=tickers)."""
    start = start or cfg.START_DATE
    end = end or cfg.END_DATE
    tickers = sorted(set(tickers))

    base = _cache_base(start, end)
    cached = _read_cache(base)
    if cached is not None and set(tickers).issubset(cached.columns):
        return cached[tickers]
    # else: cache absent or missing some requested tickers -> re-download the full set

    if cfg.USE_MARKETCAP_PROXY:
        prices = _marketcap_proxy(tickers, start, end)
    else:
        prices = _download_adjusted(tickers, start, end)

    _write_cache(prices, base)
    return prices


def _download_adjusted(tickers, start, end) -> pd.DataFrame:
    import yfinance as yf

    raw = yf.download(
        tickers, start=start, end=end,
        auto_adjust=cfg.AUTO_ADJUST, progress=False, group_by="column",
    )
    if isinstance(raw.columns, pd.MultiIndex):
        prices = raw[cfg.PRICE_FIELD].copy()
    else:
        # single-ticker frame has flat (field) columns
        prices = raw[[cfg.PRICE_FIELD]].copy()
        prices.columns = tickers

    prices = prices.reindex(columns=tickers)
    prices.index = pd.to_datetime(prices.index)
    prices = prices.sort_index()
    prices = prices.dropna(how="all")          # drop fully-empty (non-trading) rows
    return prices


def _marketcap_proxy(tickers, start, end) -> pd.DataFrame:
    """IMPERFECT fallback: (unadjusted close) x (current shares outstanding).

    Uses a CONSTANT current share count, so it does not capture historical
    issuance/buybacks and is not a true total-return series. Use only when an
    adjusted-close source is unavailable.
    """
    import yfinance as yf

    warnings.warn(
        "USING MARKET-CAP PROXY: imperfect, constant-shares approximation -- "
        "not equivalent to total-return-adjusted prices. Prefer adjusted close.",
        RuntimeWarning, stacklevel=2,
    )
    raw = yf.download(tickers, start=start, end=end, auto_adjust=False, progress=False)
    close = raw["Close"] if isinstance(raw.columns, pd.MultiIndex) else raw[["Close"]]
    close = close.reindex(columns=tickers)
    for t in tickers:
        try:
            shares = yf.Ticker(t).info.get("sharesOutstanding")
        except Exception:
            shares = None
        if shares:
            close[t] = close[t] * float(shares)
    close.index = pd.to_datetime(close.index)
    return close.sort_index().dropna(how="all")
