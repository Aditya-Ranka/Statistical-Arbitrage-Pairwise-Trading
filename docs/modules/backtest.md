# `pairs/backtest.py` — walk-forward windows, trading rule, gross P&L

**Purpose.** Turn a nominated `PairFit` into trades and daily P&L over its
trading window, using **frozen** formation parameters (no re-estimation, no
lookahead), and define the walk-forward window geometry.

**Key pieces.**
- `make_windows(index)` — non-overlapping windows: formation = the 12 months
  immediately before a 6-month trading period, stepping by 6 months;
  `form_end == trade_start`, half-open intervals.
- `trade_pair(fit, trade_prices)` — the state machine. z = (spread − μ)/σ with
  formation α, β, μ, σ. Open at |z| ≥ 2 (long spread at z ≤ −2, short at
  z ≥ +2); close on the first of take-profit (signed band `EXIT_TP`), stop-loss
  (off by default), or window-end force-close. Daily P&L of an open pair is
  `position × Δspread` (Rs 1 notional, log units). Multiple round trips per
  window are allowed.
- `_exit_reason(pos, z)` — the exit-policy predicate; stop-loss checked before
  take-profit ([ADR-0004](../adr/0004-exit-band.md),
  [ADR-0005](../adr/0005-stop-loss-rejected.md)).
- `Trade` dataclass / `TRADE_COLUMNS` — the per-trade log: entry/exit z, β,
  holding bars, gross log-return, and `exit_reason` ∈ {take_profit, stop_loss,
  force_close}. This instrumentation is what makes the paper's loss anatomy
  (§5) computable.
- `apply_costs(trades)` — deliberate no-op hook; the study is gross by scope
  ([ADR-0013](../adr/0013-gross-scope.md)).

**Design decisions.**
- **The re-arm gate** (`armed` flag): after any exit, a new position may open
  only once z has returned inside ±ENTRY. Without it, a stop-loss exit while
  |z| > 2 re-opens the same trade the next bar and churns open→stop→open daily.
  Found when the stop-loss experiment exposed it
  ([ADR-0005](../adr/0005-stop-loss-rejected.md)).
- **Force-close skips 0-bar positions**: a position opened on the last bar held
  0 bars and accrued nothing — logging it would create phantom trades.
- `holding_days` counts **trading bars with P&L accrual**, not calendar days
  (fixed in commit `bf73a80`).
- On the research branch a parallel `_trade_pair_kalman` shares this state
  machine with Kalman-based z signals, entry-frozen-β P&L
  ([ADR-0011](../adr/0011-kalman-hedge-ratio.md)).
