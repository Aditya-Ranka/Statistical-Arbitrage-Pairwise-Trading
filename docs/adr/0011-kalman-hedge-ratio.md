# ADR-0011 — Kalman time-varying hedge ratio: mode B rejected, mode A parked

**Context.** The baseline freezes α, β, μ, σ at formation for the whole 6-month
trading window; the hedge ratio is 6–18 months stale by window end. A pure-numpy
2-state Kalman filter (`pairs/kalman.py`, research branch only) models
[α_t, β_t] as a random walk (Chan one-knob `W = δ/(1−δ)·I`), warm-started on
the formation OLS fit and run across formation first (no lookahead). Two ways
to use it: **B** — trade a live-β spread, z-scored against a trailing rolling
mean/std; **A** — trade the standardized one-step innovation z = e/√Q. Both
config-gated (`SIGNAL_MODE`), default `"static"` reproducing the baseline
byte-identically; P&L freezes β at entry in both.

**Decision.** **Mode B rejected. Mode A parked** (supported, unadopted; default
stays static). Branch `kalman-filter-research` is never merged.

**Protocol / Evidence.** TRAIN δ-sweeps, then TEST reads (which, across A+B,
consumed the hold-out — ADR-0003):
- **B:** TRAIN peak at δ=1e-7 (Sharpe 0.93) did **not** generalize — TEST
  Sharpe 0.42 vs 0.96 static, hit 53% vs 66% `[from project log]`. δ ≥ 1e-5
  collapses TRAIN Sharpe to ~0.16.
- **A:** recomputed for this paper via a full worktree rerun
  (`@ a695076`, `paper/tables/tab4_kalman_comparison.csv`): FULL Sharpe
  **1.09 vs 0.87**, hit 70.4% vs 67.5%, force-closes **98 vs 386**, mean hold
  18.0 vs 43.6 d — but annualized return **5.06% vs 5.77%** (cum 62.2% vs
  73.3%), and FULL maxDD −10.67% vs −9.19% (the celebrated −3.5% figure is
  TEST-scope; see `paper/DISCREPANCIES.md` #6).

**Status.** B REJECTED; A PARKED pending a fresh hold-out.

**Mechanism / lesson.** The frozen formation β **is** the Engle-Granger
cointegrating vector — letting it random-walk destroys the stationarity the
whole strategy rests on (B). The innovation signal (A) self-truncates the
runaway tail (a soft, built-in exit) and wins on every risk-adjusted measure,
but its ~18-day holds leave committed capital idle, so absolute return drops:
a consistency-for-magnitude trade, not a free lunch. Implementation trap worth
recording: defining the tradeable spread with the filter's posterior intercept
α_t strips the spread's mean daily and collapses it to white noise — use the
slope only, let a rolling mean supply the level.
