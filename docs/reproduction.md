# Reproduction — bare clone to every paper figure

Everything in the working paper regenerates from two commands. The paper is
anchored to the annotated tag **`v1.0-paper`**; the paper assets live on the
`paper` branch (a superset of `v1.0-paper` — same pipeline code, plus
`paper/` and `docs/`).

## 1. Environment

- Python ≥ 3.9 (developed on macOS / python3.9; there is no `python` alias —
  use `python3`).
- Packages: `pandas`, `numpy`, `statsmodels`, `scipy`, `matplotlib`, `yfinance`.
  `pyarrow` is optional — without it the price cache falls back from parquet to
  CSV transparently.

```bash
git clone https://github.com/Aditya-Ranka/Statistical-Arbitrage-Pairwise-Trading.git
cd Statistical-Arbitrage-Pairwise-Trading
git checkout paper                     # or: git checkout v1.0-paper (pipeline only)
python3 -m pip install pandas numpy statsmodels scipy matplotlib yfinance
```

## 2. Price cache

The pipeline reads corporate-action-adjusted daily closes for the 243 tickers in
`data/universe.csv` (2015-01-01 → 2026-05-31). On first run it downloads them
from Yahoo Finance via `yfinance` and caches to
`data/cache/prices_2015-01-01_2026-05-31.{parquet|csv}`; every later run is
offline and deterministic from that file.

> **Exactness caveat:** Yahoo occasionally revises adjusted history. Given the
> *same cache file*, every number in the paper reproduces exactly; a *fresh*
> download years later may differ in the last decimals. Preserve
> `data/cache/` alongside the repo if bit-level reproduction matters.

## 3. Baseline run

```bash
python3 -m pairs.run          # ~2–4 min from cache (add download time on first run)
```

Expected console headline (FULL column, gross, committed capital):

| metric | value |
|---|---|
| Profitable hit rate | **67.49%** (TRAIN 68.31%, TEST 66.18%) |
| Total trades | **892** |
| Sharpe (rf = 0) | **0.87** |
| Annualized return | **5.77%** |
| Max drawdown | **−9.19%** |

Outputs land in `outputs/`: `trades.csv` (one row per trade, with `entry_z`,
`exit_z`, `holding_days`, `exit_reason`, `split`), `pair_diagnostics.csv` (one
row per candidate pair per window — the full funnel), `equity_curve.csv/.png`,
`summary.json`.

## 4. Paper figures and tables

```bash
python3 paper/make_assets.py           # first run ~10 min, cached reruns ~1 min
```

One command regenerates everything under `paper/figures/` (fig1–fig5, PDF + PNG,
300 dpi) and `paper/tables/` (tab1–tab4, CSV + booktabs `.tex`), plus the
machine-readable statistics ledger `outputs/paper_cache/facts_computed.json`.
It performs, lazily (each step skipped if its artifact exists; `--force` redoes
all):

1. the baseline run above, if `outputs/` is missing;
2. the **Kalman-A comparison run**: adds a git worktree `../statarb-kalman` on
   branch `kalman-filter-research`, copies the price cache in, flips
   `SIGNAL_MODE` to `"kalman_a"` there, and runs the pipeline (the worktree is
   disposable and never merged). `--skip-kalman` omits fig5/tab4;
3. one TRAIN-only selection pass (`pairs.tune.prepare_windows`) reused for the
   exit-policy grid and the inverse-vol dispersion diagnostic;
4. the loss-anatomy statistics from `trades.csv`.

Reproducing **fig1–fig4 in one sitting** therefore needs only steps 1, 3, 4:
`python3 paper/make_assets.py --skip-kalman` (~6 min cold).

Built-in cross-checks will abort the script if the recomputation drifts from the
committed baseline: the exit-grid's adopted cell must reproduce the TRAIN trade
count, and the fig3 z-trace reconstruction must match the logged `entry_z` to
1e-6.

## 5. Optional: TRAIN-only exit grid (the full tuning table)

```bash
python3 -m pairs.tune         # ~5 min; grid over EXIT_TP × STOP_LOSS on TRAIN only
```

Prints the grid that ADR-0004/0005 summarize. Reading TEST after changing
`config.py` is a one-shot act — see the discipline note in
`docs/architecture.md`.
