# ADR-0023 — Overlapping books: timing luck dominates single-book results

**Context.** GGR-style walk-forward rebalances on fixed calendar dates (formation 12 m,
trade 6 m starting Jan/Jul). Which month the schedule starts on is arbitrary. `improvements.md`
A5 (after Blitz, Hoogteijling et al. on "rebalance timing luck"): if results move a lot with
the start month, single-book Sharpe comparisons are mostly noise.

**Test.** `WINDOW_OFFSET_M ∈ {0..5}` shifts every window by m months. Six books, TRAIN.
`research/run_tests.py` t9 / t9b.

| per-book Sharpe (PIT 200, costs) | 0 | 1 | 2 | 3 | 4 | 5 | 6-book avg |
|---|---|---|---|---|---|---|---|
| costs, frozen level, SSD | 0.23 | 0.45 | 0.13 | −0.02 | −0.06 | 0.25 | 0.231 |
| + EWMA level | 0.58 | 0.91 | 0.13 | 0.12 | 0.01 | 0.18 | 0.433 |
| + SSD+crossings rank | 0.74 | 1.08 | 0.37 | 0.19 | 0.24 | 0.46 | **0.695** |

(PIT off: 0.360 → 0.624 → 0.808.)

**Findings.**
1. Timing luck is as large as any lever: the same config ranges 0.19–1.08 Sharpe across
   start months. The default offset-0 book is the second-luckiest of six.
2. Both adopted levers improve the *average* of the six books, and crossings ranking
   improves 6/6 books under PIT 200 — so they are not offset-0 artefacts. The EWMA level
   helped 5/6 (flat on book 2).
3. **Caveat (review):** the six books overlap heavily — neighbouring offsets share most pairs
   and dates — so "6/6 improved" is not six independent confirmations. It rules out a pure
   offset-0 artefact; it does not multiply the evidence by six.

**Decision.** The **6-book average** (an overlapping-portfolio, as in Jegadeesh–Titman) is the
evaluation standard for future levers; single-book differences under ~0.3 Sharpe are not
evidence. Live trading would run the six books as one portfolio (1/6 capital each), which
also smooths turnover. `WINDOW_OFFSET_M` stays 0 in `pairs.run` for continuity.
