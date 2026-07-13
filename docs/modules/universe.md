# `pairs/universe.py` — universe, eligibility, candidate pairs

**Purpose.** Load the ticker universe, apply the per-window data-quality screen,
and emit same-sector candidate pairs for Stage A.

**Key functions.**
- `load_universe()` — reads `data/universe.csv` (ticker, name, sector; 243 NSE
  names across 24 sectors — [ADR-0007](../adr/0007-universe-expansion.md)),
  normalizes column names, dedupes.
- `eligible_tickers(formation_prices, trade_prices, universe)` — RLF-style
  cleaning per walk-forward window: a ticker qualifies only with *complete* data
  in **both** the formation and trading windows (any NaN → dropped for that
  window; forward-fill is never used) and no formation price below
  `MIN_PRICE` (Rs 5). `MIN_TURNOVER` is a wired-but-off liquidity hook.
- `candidate_pairs(eligible, universe)` — all same-sector `C(n, 2)`
  combinations as `(ticker_i, ticker_j, sector)`; cross-sector pairs are never
  tested.

**Design decisions.**
- **Same-sector only** (Krauss note 2b): raises the prior probability of a
  genuine economic equilibrium and cuts the spurious-cointegration multiple-
  testing burden (~13k candidate tests per split rather than ~29k
  all-pairs-per-window).
- **The completeness screen is the data-quality gate for the whole pipeline** —
  it is why the universe must be NSE `.NS` (clean shared calendar; 243/247
  eligible in a typical window) and why the BSE build produced zero candidates
  ([ADR-0002](../adr/0002-nse-over-bse.md)).
