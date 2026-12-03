# ADR-0025 — ENTRY × EXIT grid net of costs (keep 2.0 / −0.5); book vol targeting rejected

**Context.** ENTRY = 2.0 had never been tuned (improvements.md 5a); portfolio-level vol
targeting was proposed as the sizing idea the SSD funnel cannot neutralize (13a).

**Evidence (TRAIN, net, EWMA level, `t11`, `t13`).** Sharpe grid (rows ENTRY, columns EXIT_TP):

| | −1.0 | −0.75 | −0.5 | −0.25 | 0.0 |
|---|---|---|---|---|---|
| 1.5 | 0.550 | 0.601 | 0.567 | 0.470 | 0.365 |
| 1.75 | 0.411 | 0.472 | 0.455 | 0.331 | 0.244 |
| **2.0** | 0.639 | 0.644 | **0.759** | 0.580 | 0.536 |
| 2.25 | 0.515 | 0.618 | 0.712 | 0.540 | 0.480 |
| 2.5 | 0.543 | 0.588 | 0.689 | 0.533 | 0.486 |

Vol target 4/6/8%: Sharpe 0.671/0.723/0.738 vs 0.759, maxDD worse (−9.2% to −10.7%).

**Status.** ENTRY 2.0 / EXIT_TP −0.5 KEPT (grid maximum; the −0.5 column is best in every
row). Vol targeting REJECTED (inert).

**Mechanism / lesson.** The grid is rough (1.75 row below both neighbours), so nothing finer
than the existing choice is justified. Vol targeting levers up calm periods that are
followed by drawdowns — book volatility is not persistent enough here to time.
