# Architecture

A walk-forward pairs-trading research pipeline on NSE equities: cointegration
selects the pairs, a time-series check verifies they are tradeable, a frozen
z-score rule trades them, and a sealed train/test split keeps the evaluation
honest. Everything lives in the `pairs/` package (~1,100 lines, one module per
stage) and is driven by `python3 -m pairs.run`. All results are **gross of
costs** by design (`backtest.apply_costs` is a deliberate no-op hook).

## Pipeline

```mermaid
flowchart TD
    U["data/universe.csv<br/>243 NSE tickers, 24 sectors"] --> D
    D["data.py — adjusted closes<br/>yfinance auto_adjust, cached"] --> W
    W["backtest.make_windows<br/>12 m formation / 6 m trading,<br/>non-overlapping, 20 windows"] --> E
    E["universe.eligible_tickers<br/>complete data both windows,<br/>min price Rs 5, no forward-fill"] --> C
    C["universe.candidate_pairs<br/>same-sector C(n,2) only"] --> A
    A["Stage A — selection.select<br/>Engle-Granger p &lt; 0.05 (MacKinnon),<br/>OLS hedge ratio, SSD rank"] --> B
    B["Stage B — signal.verify<br/>ADF p &lt; 0.05, OU half-life in (1, 126) d"] --> N
    N["top N_PAIRS=26 verified<br/>by least SSD"] --> T
    T["backtest.trade_pair<br/>z-rule: enter |z| ≥ 2, take-profit at −0.5 band,<br/>re-arm gate, force-close at window end"] --> M
    M["metrics.summarize + run.py<br/>committed & employed capital,<br/>TRAIN / TEST / FULL reporting"] --> O
    O["outputs/: trades.csv, pair_diagnostics.csv,<br/>equity_curve.csv/.png, summary.json"]
```

Stage narrative, in execution order:

1. **Universe screen** (`universe.py`) — per window, a ticker is eligible only if
   it has *complete* data in both the formation and the trading window (missing
   days are never forward-filled; the offending ticker is dropped for that window)
   and never trades below Rs 5 in formation. This screen is why the universe is
   NSE `.NS` symbols: Yahoo's BSE `.BO` feed has sporadic gaps that zero out
   eligibility (see ADR-0002).
2. **Nomination** (`selection.py`) — all same-sector combinations are tested;
   cross-sector pairs are never considered (raises the prior of a real economic
   equilibrium, cuts spurious cointegration). Each candidate gets an SSD score on
   rebased prices and a two-step Engle-Granger test on log prices, using
   `statsmodels.coint`'s MacKinnon critical values (correct for an
   estimated-residual null — deliberately not a hand-rolled OLS+ADF). Cointegrated
   pairs carry an OLS hedge ratio (α, β) and the formation spread with its μ, σ.
3. **Verification** (`signal.py`) — a cointegrated pair must also be *tradeable*:
   ADF stationarity on the spread, plus an AR(1)/OU half-life inside
   (1, 126) trading days. A spread that reverts slower than the window cannot
   complete round trips.
4. **Trading** (`backtest.py`) — the top 26 verified pairs by least SSD trade the
   next 6 months with **formation-frozen** parameters: z = (spread − μ)/σ with the
   formation α, β, μ, σ; no re-estimation, no lookahead. Enter at |z| ≥ 2 (long
   spread below, short above), exit at the signed take-profit band EXIT_TP = −0.5
   (0.5 σ before the mean), stop-loss off, force-close whatever is open at window
   end. After any exit, re-entry is blocked until z returns inside ±2 (the re-arm
   gate — prevents open→stop→open churn). Every trade logs entry/exit z, holding
   bars, and its `exit_reason` — the instrumentation the loss-anatomy analysis
   (paper §5) depends on.
5. **Aggregation** (`metrics.py`, `run.py`) — daily P&L per pair is
   `position × Δspread` on Rs 1 notional. Portfolio returns are reported under
   two RLF capital measures: **committed** (divide by all 26 slots) and
   **employed** (divide by pairs that actually traded). Windows are labelled
   train/test and summarized separately.

## The two load-bearing design principles

**(a) The cointegration gate is separate from trade-readiness.** Stage A asks "is
there a statistical equilibrium?" (Engle-Granger); Stage B asks "does it revert
fast enough to trade inside one window?" (ADF + half-life band). Keeping them
separate keeps the funnel diagnosable — `pair_diagnostics.csv` records one row
per candidate with the exact rejection reason (`not_cointegrated`,
`not_stationary`, `halflife_too_slow`, `not_top_n`, …), so you can always see
where a pair died and why.

**(b) The sealed TRAIN/TEST split.** Walk-forward windows whose trading period
starts before `TRAIN_END = 2022-01-01` are the development set (12 windows); the
8 windows after it are a sealed hold-out. Every parameter (exit policy, N_PAIRS)
was tuned on TRAIN only (`pairs/tune.py` enforces this by construction — its grid
search only ever evaluates the train split), and TEST is read once per adopted
change. The headline check is whether the profitable-trade hit rate holds up
out-of-sample, reported with its binomial standard error. Where the discipline
was bent (the window-geometry sweep and the Kalman A/B sweeps peeked at TEST),
that is recorded and those results are treated as descriptive, not confirmatory
(ADR-0010, ADR-0011).

## Research modes not part of the baseline

The branch `kalman-filter-research` (never merged) adds config-gated
alternatives: `SIGNAL_MODE = "kalman_a" | "kalman_b"` (time-varying-β Kalman
filter signals) and formation fragility stats (mean-crossings, Hurst, β-drift)
with inert gates. With defaults, that branch reproduces the baseline
byte-identically; the paper uses it only for the Kalman-A comparison (fig5) and
the fragility Spearman statistics, always labelled with its commit hash.

## Repository landmarks

| Path | Role |
|---|---|
| `pairs/config.py` | every tunable, no magic numbers elsewhere |
| `pairs/run.py` | orchestration + TRAIN/TEST report |
| `pairs/tune.py` | TRAIN-only exit-policy grid search |
| `outputs/` | regenerated artifacts (gitignored) |
| `paper/make_assets.py` | regenerates every paper figure/table |
| `docs/adr/` | one ADR per design decision, 0001–0013 |
