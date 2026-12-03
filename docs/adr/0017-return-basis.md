# ADR-0017 — Returns per rupee of gross exposure (equal capital per pair)

**Context.** Daily P&L was `pos × Δspread` = Rs 1 in stock i plus Rs |β| in stock j, so a
pair's capital was (1+|β|) (TRAIN median 1.81) yet returns were reported per Rs 1. This also
gave high-β pairs implicitly more capital. improvements.md A2.

**Decision.** `RETURN_BASIS = "gross"`: each pair is Rs 1 gross (legs 1/(1+|β|) and
|β|/(1+|β|)). ADOPTED as an accounting correction. `"leg"` reproduces v1.0-paper.

**Evidence (TRAIN, lag 1, `research/run_tests.py t2`).** Same 548 trades and hit rate.
Sharpe 0.664 → **0.468**, annualized 4.54% → **1.94%**, maxDD −8.98% → −6.85%.

**Mechanism / lesson.** Returns roughly halve, as expected, but Sharpe also falls: the leg
basis was silently over-weighting the high-β pairs, which happened to carry more of the
profit. Equal gross capital per pair is the honest equal-weight book. Caveat: if the short leg
is margin-financed futures, capital per pair is nearer long notional + ~20% margin, so return
on *actual* capital sits between the two bases; Sharpe comparisons are unaffected.
