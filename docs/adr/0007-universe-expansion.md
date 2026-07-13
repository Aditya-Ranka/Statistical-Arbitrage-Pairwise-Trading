# ADR-0007 — Universe expansion 64 → 243 NSE names

**Context.** The v1 universe (64 names, 9 sectors) produced full-period Sharpe
0.69 with a −24% max drawdown; candidate depth per sector was thin, and the
same-sector-only rule (ADR-0001) makes universe breadth the binding constraint
on funnel quality.

**Decision.** Expand to **243 NSE large/mid-caps across 24 sectors** (a curated
~top-200 proxy), keeping every other pipeline rule unchanged, then re-tune only
N_PAIRS on TRAIN (→ 26, ADR-0006).

**Protocol / Evidence.** Recomputed at `v1.0-paper`: full Sharpe **0.87**, max
drawdown **−9.19%**, annualized 5.77%, hit 67.49% (TRAIN 68.3% / TEST 66.2% —
holds OOS). The pre-expansion side of the comparison (0.69 / −24%) is
`[from project log — v1 universe run not preserved]`. Universe build lesson
recorded in ADR-0002 (NSE over BSE; four names dropped).

**Status.** ADOPTED (merged as PR #1; part of `v1.0-paper`).

**Mechanism / lesson.** The payoff was **risk-adjusted, not raw**: annualized
return barely moved (~5.8%), but Sharpe rose ~25% and max drawdown shrank by
~60%. With a deeper same-sector candidate pool, the top-26 slots fill with
tighter equilibria and more sectors, so idiosyncratic blowups overlap less.
Breadth improved the *quality and diversification* of a fixed-size book — it
did not scale returns, because N_PAIRS caps exposure by design.
