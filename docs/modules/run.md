# `pairs/run.py` — orchestration and the TRAIN/TEST report

**Purpose.** The end-to-end driver: load data → walk forward → Stage A → Stage B
→ trade → aggregate → write `outputs/` → print the out-of-sample validation
report. Entry point: `python3 -m pairs.run`.

**Flow.**
1. Load universe + prices, build windows, print the split (12 train / 8 test at
   `TRAIN_END`).
2. Per window: eligibility → candidates → `selection.select` → `signal.verify`
   → sort verified by SSD → nominate top 26 → `backtest.trade_pair` each →
   collect trades (tagged with `split`) and daily P&L columns.
3. Per window, portfolio daily returns under both capital measures
   (`row_sum / n_nominated` committed, `/ n_traded` employed).
4. Aggregate: `metrics.summarize` per (measure × {train, test, full}); write
   `trades.csv`, `pair_diagnostics.csv`, `equity_curve.csv/.png`,
   `summary.json`.
5. `_print_oos(...)` — the console report: funnel per split, exit-reason mix,
   headline **profitable-trade hit rate** TRAIN vs TEST with binomial SE, and a
   plain-language verdict (`_verdict`), e.g. "holds up out-of-sample".

**Design decisions.**
- **One diagnostics row per candidate per window** — not just nominated pairs —
  so the whole funnel (`not_cointegrated` → `not_stationary` → `not_top_n` →
  `nominated`) is auditable offline. `paper/make_assets.py` recomputes window
  counts and fragility joins purely from this file.
- **Hit rate is the headline OOS check**, not Sharpe: trade-level hit rate has a
  clean binomial error bar at n=343 TEST trades, while split-level Sharpe on ~4
  years of daily data is far noisier ([ADR-0003](../adr/0003-sealed-train-test-split.md)).
- The split label is decided by *trading-window start date*, so no window
  straddles the boundary.
- Plot output (`equity_curve.png`) is a convenience view; the paper's figures
  are regenerated separately with publication styling by `paper/make_assets.py`.
