# ADR-0024 — Kalman-A innovation signal, net of costs: still parked

**Context.** ADR-0011 parked Kalman-A pending costs. Ported to the main pipeline
(`Z_SIGNAL = "kalman_a"`, `pairs/kalman.py` copied from `kalman-filter-research`), so it runs
with the lag, gross basis, shortability, costs and ranking. Difference from the original:
P&L uses the frozen formation β (the original froze β at entry; at δ = 1e-7 they ~coincide).

**Evidence (TRAIN, net, `t12`).**

| signal | Sharpe | ann | book P&L | trades | hold |
|---|---|---|---|---|---|
| adopted EWMA-level spread | 0.848 | **2.74%** | **+4.21** | 459 | 26 d |
| kalman_a δ=1e-7 | **0.956** | 2.35% | +3.60 | 371 | 17 d |
| kalman_a δ=1e-6 | 0.590 | 0.90% | +1.38 | 215 | 9 d |

**Status.** PARKED (default `"spread"`). Same trade-off as ADR-0011 — higher Sharpe, lower
return and P&L — and fragile in δ (one step of δ halves Sharpe).

**Mechanism / lesson.** The EWMA level captures much of what made Kalman-A attractive (an
adaptive equilibrium) while keeping the longer holds that earn the return. Kalman-A remains
the higher-Sharpe, lower-capacity variant; it would need a sizing/leverage rationale to win.
