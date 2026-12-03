# ADR-0018 — z calibration: the spread's LEVEL drifts, not its volatility; EWMA level adopted

**Context.** The 3σ stop-loss fired on 68% of trades entered near 2.2σ (ADR-0005), hinting
the frozen z-score is miscalibrated in the trading window. improvements.md 2a/2b.

**Diagnostic (TRAIN nominations, `t5`).** Ratio of trading-window to formation statistics:

| | median | p75 | p90 |
|---|---|---|---|
| sd of increments (vol) | **0.98** | 1.14 | 1.39 |
| sd of level | 1.44 | 1.96 | 3.01 |
| \|mean shift\| in formation σ | **1.82** | 3.07 | 4.21 |

Day-to-day volatility is well calibrated; the **equilibrium level moves** — by a median 1.8σ
between formation and trading. That is the partial-cointegration "random-walk component" in
plain sight, and it is what produces runaways and 3σ stop-outs.

**Decision.**
- EWMA *volatility* scale (`Z_SCALE="ewma"`): REJECTED — Sharpe 0.664 → 0.655/0.604/0.569 (hl 10/20/60).
- EWMA *level* (`Z_LEVEL="ewma"`, `Z_LEVEL_HALFLIFE=40`): **ADOPTED.** The equilibrium
  level is an exponentially weighted mean of the spread (seeded at μₑ, values up to t−1),
  while **α, β and σₑ stay frozen** — unlike Kalman-B (ADR-0011), the cointegrating vector
  is untouched, only the level adapts.

**Evidence (TRAIN, gross basis + shortability):**

| level | gross Sharpe | net Sharpe (17/8 bp) | net ann | runaway P&L (net) | hold |
|---|---|---|---|---|---|
| frozen μₑ | 0.518 | 0.239 | 0.76% | −9.65 | 42 d |
| ewma hl 20 | 1.024 | 0.714 | 1.95% | −0.84 | 19 d |
| **ewma hl 40** | **1.065** | **0.759** | **2.29%** | −3.75 | 26 d |
| ewma hl 60 | 0.843 | 0.548 | 1.71% | −5.89 | 31 d |
| ewma hl 120 | 0.560 | 0.276 | 0.86% | −8.12 | 37 d |

A plateau (hl 20–60 all well above frozen), not a spike; the net gain survives costs.

**Mechanism / lesson.** Runaways were not mainly *volatility* surprises but *level* breaks;
a level that follows the spread turns a runaway into a re-centred z, so the take-profit band
is reached far sooner (hold 42 → 26 d) and the loss tail shrinks ~60%. This is the first
lever in the project that attacks the tail without re-estimating β. Caveat: it is a new idea
found from a TRAIN diagnostic and selected on TRAIN (5 settings); its out-of-sample read is
in ADR-0027.
