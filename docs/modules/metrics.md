# `pairs/metrics.py` — performance metrics and the two capital measures

**Purpose.** Convert daily portfolio returns into the summary statistics the
paper reports: equity curve, Sharpe, annualized return, max drawdown, plus
per-trade aggregates.

**Key functions.**
- `equity_curve(daily_returns)` — cumulative wealth from 1.0 via
  `(1 + r).cumprod()`.
- `max_drawdown(equity)` — min of `equity / running_peak − 1`.
- `annualized_return(equity, n_days)` — geometric, on 252 trading days/year.
- `sharpe(daily_returns)` — daily mean/std × √252, rf = 0 (config).
- `summarize(daily_returns, trades_df, pairs_traded, label)` — one dict per
  (capital measure × split): cumulative/annualized return, Sharpe, maxDD, trade
  count, win rate, average holding days.

**Design decisions.**
- **Committed vs employed capital (RLF):** `run.py` feeds this module two
  return streams — window P&L divided by all `N_PAIRS=26` slots (committed:
  capital reserved whether or not a pair trades) and divided by pairs that
  actually traded (employed). Committed is the conservative headline; both are
  in `summary.json`. With 26/26 slots almost always traded they differ little
  at baseline, but the gap is informative for high-turnover variants (the
  Kalman-A run works harder when deployed).
- Sharpe uses rf = 0 by explicit choice; the risk-free comparison (India ~6.8%)
  is made in prose against the *annualized return*, not baked into Sharpe
  ([ADR-0013](../adr/0013-gross-scope.md)).
- `fillna(0.0)` on returns: days with no open position earn exactly zero —
  idle-capital drag is *in* the committed numbers by construction.
