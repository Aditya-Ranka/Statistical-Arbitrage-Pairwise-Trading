# ADR-0022 — CUSUM break detector: no better than |z|, rejected

**Context.** ADR-0015's Markov exit failed because a "broken" state cannot be identified
from formation data. A change detector needs only a model of *normal* behaviour: a
one-sided CUSUM of adverse standardized OU innovations since entry (formation AR(1) fit,
allowance k = 0.5). improvements.md 15a. Bar to clear: the simple features.

**Evidence (TRAIN, `t8`).** AUC for flagging a runaway among trades still open:

| checkpoint | \|z\| | divergence progress | CUSUM |
|---|---|---|---|
| day 10 | 0.716 | 0.726 | 0.714 |
| day 20 | 0.722 | 0.730 | 0.698 |
| day 30 | 0.715 | 0.721 | 0.696 |

P&L as an exit (+cool-down): h = 4/6/8/12 → Sharpe 0.29/0.40/0.46/0.69 vs 0.76 baseline.

**Status.** REJECTED (inert, `EXIT_CUSUM_H = 0`).

**Mechanism / lesson.** Accumulated adverse innovations are, by construction, almost the
same information as how far z has moved against you — so the detector cannot beat |z|, and
like every price-based exit it cuts deep-but-reverting trades. Bayesian online change-point
detection would use the same innovations and inherit the same ceiling; not pursued.
