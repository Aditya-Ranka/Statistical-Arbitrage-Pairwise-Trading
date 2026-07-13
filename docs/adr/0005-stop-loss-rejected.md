# ADR-0005 — |z| stop-loss rejected; the re-arm gate it exposed

**Context.** The loss book is concentrated in trades that keep diverging after
entry (paper §5). The classic remedy is a stop-loss at some |z| beyond entry —
cap the fat left tail of "diverge and never converge".

**Decision.** **Stop-loss OFF** (`STOP_LOSS = 0.0`) at every level tested. Keep
the mechanism in the code (config-gated) plus the **re-arm gate** its testing
exposed: after any exit, no re-entry until |z| returns inside ENTRY.

**Protocol / Evidence.** Same TRAIN-only grid as ADR-0004. Recomputed at
`v1.0-paper` (`outputs/paper_cache/exit_grid.csv`, exit-at-mean baseline):
stop at 3.0 fires on **67.8%** of trades, annualized return 5.35% → 1.74%,
Sharpe 0.76 → 0.50; stop at 2.5 fires on **81.6%**, Sharpe 0.55, hit rate
collapses to 29.1%. Max drawdown does improve (−9.7% → −5.7%) — the stop does
cap the tail — but it destroys several times more P&L than the tail costs.

**Status.** REJECTED (as a loss remedy). The re-arm gate is ADOPTED and active
in the baseline.

**Mechanism / lesson.** In a mean-reversion book, distance from the mean is the
*signal*: a deeper dip is where expected reversion P&L is highest, so a |z|
stop systematically exits at the point of maximum expected gain. It cannot
distinguish "deep dip that reverts" from "trending away" — only *time /
lack of progress* can (the paper's §7.3 direction). Engineering lesson: the
first stop-loss run churned open→stop→open daily while |z| stayed beyond
entry; any exit rule that can fire outside the entry band needs a re-arm
condition.
