# ADR-0019 — Shortability gate and point-in-time liquidity universe

**Context.** Two survivorship / feasibility gaps flagged in `improvements.md` (A3, A4):
1. Indian cash equities cannot be held short overnight; a short leg needs a single-stock
   future (or thin SLB). v1.0 shorted any of the 243 names.
2. The 243-name universe is today's list applied to 2016 — names that became liquid later
   are traded in windows where they were not (survivorship / look-ahead in the universe).

**Decision.**
- `REQUIRE_SHORTABLE = True`: a trade direction is allowed only if the leg it shorts is on
  the F&O list (`data/fno_stocks.csv`, 219 names from NSE `fo_mktlots.csv`, 2026-12-03).
  Gate the *direction*, not the pair: a pair with one F&O leg can still trade one way.
  Caveat: this is today's F&O list applied back to 2016, not point-in-time. Stocks enter and
  leave F&O every year, so early windows mis-gate some directions both ways.
  Capital floor (not modelled): since SEBI's Nov 2024 change the minimum stock-futures contract
  is ₹15 lakh, so the short leg can't be sized below that; a 26-pair book needs several crore of
  gross exposure, and a small account must run fewer pairs (more timing luck).
- `PIT_TURNOVER_TOP_N = 200`: each window keeps the 200 names with the highest
  formation-window median turnover (close × volume), using formation data only.

**Evidence (TRAIN, lag 1, gross basis, no costs unless stated).** `research/run_tests.py` t3/t4/t9b.

| t3 shortability | Sharpe | ann | trades |
|---|---|---|---|
| no constraint | 0.468 | 1.94% | 548 |
| **direction gate, full pool** | **0.518** | 1.73% | 389 |
| pool restricted to ≥1 shortable leg | 0.397 | 1.53% | 431 |
| pool restricted to both legs shortable | 0.215 | 1.00% | 505 |

Restricting the *pool* back-fills with worse pairs; gating the *direction* keeps the best
pairs and simply skips infeasible trades — so it is the right implementation.

| t4 PIT (costs, EWMA level, single book) | Sharpe | ann | maxDD |
|---|---|---|---|
| off | 0.759 | 2.29% | −5.91% |
| **top 200** | **0.585** | 1.98% | −6.72% |
| top 150 | 0.149 | 0.48% | −6.97% |
| top 100 | 0.294 | 1.58% | −12.01% |

6-book average (t9b), adopted levers: PIT off 0.808 → PIT 200 0.695.

**Status.** ADOPTED as realism corrections (not levers: they lower the number). PIT 200 was
chosen because it is the loosest screen that still removes names that were illiquid at the
time; tighter screens are noisy, not monotone, and were not chosen on their Sharpe.
The non-monotone grid (200 → 0.59, 150 → 0.15, 100 → 0.29) means "PIT 200" is one draw of a
noisy effect. The screen also only reorders 2026 survivors; dead firms are still missing.
