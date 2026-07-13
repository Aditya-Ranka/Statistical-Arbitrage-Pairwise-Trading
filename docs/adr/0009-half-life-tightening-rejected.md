# ADR-0009 — Half-life tightening rejected (the filter never binds)

**Context.** Stage B bounds the OU half-life to (1, 126) trading days
(ADR-0001). Since fast reversion is what makes a pair tradeable, tightening
`HL_MAX` toward 15–20 days looked like a free quality upgrade — and a possible
runaway screen.

**Decision.** Keep **HL_MAX = 126**; do not tighten.

**Protocol / Evidence.** Recomputed at `v1.0-paper`
(`facts:half_life_all_nominated_range`, n = 520 nominations): fitted half-lives
span 2.96–20.36 days, p5–p95 = 4.20–10.06, median 6.62. `HL_MAX=126` never
binds; even `HL_MAX=15` would remove only 5 of 520 nominations (~1%), and
`HL_MAX=21` removes zero. On the runaway question: median half-life of runaway
trades 6.60 vs 6.38 days for winners — indistinguishable
(`facts:runaways/winners.median_half_life`).

**Status.** REJECTED (no-op in practice).

**Mechanism / lesson.** The SSD-ranked, cointegration-gated funnel already
concentrates nominations in the 4–10-day half-life range, so the band has
nothing left to cut — and a *short in-sample half-life is just another
formation-shape statistic*: it does not protect against out-of-sample breaks
(same lesson as ADR-0008). A filter should be tightened only after checking
what actually reaches it.
