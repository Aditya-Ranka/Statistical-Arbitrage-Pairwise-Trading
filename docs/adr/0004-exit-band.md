# ADR-0004 — Take-profit band EXIT_TP = −0.5 (adopted)

**Context.** The original rule exited at the mean (z = 0). Many trades
converged most of the way and then lingered or reversed; a configurable signed
take-profit (`EXIT_TP < 0` band / `0` mean / `> 0` overshoot) was added to test
where profit should be collected.

**Decision.** Adopt **EXIT_TP = −0.5**: a long spread exits at z ≥ −0.5, a
short at z ≤ +0.5 — collect ~0.5 σ before the mean.

**Protocol / Evidence.** Grid search on TRAIN only (`pairs/tune.py`,
EXIT_TP × STOP_LOSS); TEST read once after adoption. Recomputed at `v1.0-paper`
(`outputs/paper_cache/exit_grid.csv`): vs exit-at-mean on TRAIN, Sharpe
0.763 → 0.822, force-close share 51.2% → 42.6%, mean hold 49.9 → 42.1 days,
hit 64.4% → 68.3%. (The original tuning numbers were on the v1 64-name
universe — same direction, different magnitudes; see `paper/DISCREPANCIES.md`
#5.)

**Status.** ADOPTED.

**Mechanism / lesson.** The last 0.5 σ of convergence is the least reliable
part of the reversion path: waiting for the exact mean converts finished trades
into force-closes when the window ends first. Banking slightly early trades a
sliver of per-trade profit for materially more completed round trips and
shorter holds. Complementary result: the *overshoot* direction (EXIT_TP > 0)
never ranked competitively on TRAIN.
