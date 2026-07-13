# `pairs/data.py` — price download and cache

**Purpose.** Provide a DataFrame of corporate-action-adjusted daily closes
(index = dates, columns = tickers) with a local cache so the pipeline is
offline and deterministic after the first run.

**Key functions.**
- `load_prices(tickers, start, end)` — cache-first loader. Cache hit requires
  the cached frame to contain *all* requested tickers; otherwise the full set is
  re-downloaded and re-cached.
- `_download_adjusted(...)` — `yfinance.download(auto_adjust=True)`, so `Close`
  is split- **and** dividend-adjusted (a total-return-style series).
- `_read_cache` / `_write_cache` — parquet preferred, transparent CSV fallback
  when no parquet engine (e.g. pyarrow) is installed.
- `_marketcap_proxy(...)` — an explicitly IMPERFECT fallback (unadjusted close ×
  constant current share count) kept behind `USE_MARKETCAP_PROXY=False`; warns
  loudly if ever used.

**Design decisions.**
- **No forward-fill, ever.** Series are aligned on common trading dates and
  missing days stay missing; the per-window eligibility screen in `universe.py`
  drops offending tickers instead. Silent fills would fabricate prices inside
  cointegration tests. This choice is what made BSE `.BO` symbols unusable and
  fixed the universe on NSE `.NS` ([ADR-0002](../adr/0002-nse-over-bse.md)).
- One cache file per (start, end) range: `data/cache/prices_<start>_<end>.*`.
  Reproduction note: with the same cache file all paper numbers reproduce
  exactly; a fresh Yahoo download may differ if history was revised
  (see `docs/reproduction.md`).
