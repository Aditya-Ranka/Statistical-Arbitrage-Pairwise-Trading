# ADR-0013 — Gross-of-costs scope, and the cost layer as the gate

**Context.** Every result in this study is **gross**: no transaction costs,
market impact, short-borrow fees, or taxes. That was the original build spec's
explicit deferral, wired into the code as a visible seam — `backtest.apply_costs`
is a no-op hook where costs attach later, and `summary.json` carries
`"provisional_gross_no_costs": true` on every run.

**Decision.** Keep the study gross at `v1.0-paper` and say so loudly (it is in
the paper's title-page honesty, §8): gross annualized 5.77% sits **below**
India's ~6.8% risk-free rate, so the strategy as measured does not clear the
hurdle even before costs. No net-of-cost figures are reported anywhere,
because none exist in this repo's outputs.

**Protocol / Evidence.** Recomputed: 5.77% annualized / Sharpe 0.87 / hit
67.49% (`outputs/summary.json`). The ~6.8% risk-free comparator is an external
market datum (Indian T-bill/short-rate levels of the study period), not a
pipeline output — flagged as such in `paper/FACTS.md`.

**Status.** ADOPTED (scope boundary). Building the cost layer is the designated
next phase ("v2 agenda" in the paper's conclusion).

**Mechanism / lesson.** The gross scope is what makes the paper's *diagnostic*
claims clean — loss anatomy and the negative results are statements about the
signal, unconfounded by cost assumptions. But it gates every next step:
per-pair OU-optimal thresholds (Bertram 2010; Zeng & Lee 2014) take the cost
c as an *input* and degenerate at c = 0 (optimal entry → 0); and the kalman-A
decision (ADR-0011) turns on turnover economics — ~2.4× the round trips of
static — which cannot be priced without a cost model. Any turnover-increasing
"improvement" adopted before costs exist risks optimizing into expenses.
