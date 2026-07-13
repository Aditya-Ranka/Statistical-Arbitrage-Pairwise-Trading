# ADR-0006 — N_PAIRS cap at 26 (and why 50 hurt)

**Context.** How many verified pairs should trade per window? The cap defines
the committed-capital denominator — every slot is reserved whether or not it
trades — so it is both a selection-quality and a capital-utilization knob.

**Decision.** **N_PAIRS = 26**, the top verified pairs by least SSD.

**Protocol / Evidence.** Two separate results:
1. *Uncapped hurts:* on the v1 64-name universe, nominating all verified pairs
   (≈50) cut cumulative return 57% → 44% and Sharpe 0.56 → 0.46
   `[from project log — v1 universe, not reproducible at v1.0-paper]`.
2. *26 is the sweep optimum:* after the 243-name expansion (ADR-0007), a
   TRAIN-only sweep of N ∈ [10, 40] via a single-pass evaluation (the funnel is
   N-independent: compute the top-40 pair P&L once, then subset) put the joint
   maximum of TRAIN Sharpe (0.822) and TRAIN annualized return (5.74%) at
   **N = 26**; the curve is bumpy/bimodal, not smoothly unimodal
   `[from project log — sweep artifacts not preserved; the N=26 endpoint is
   recomputed in outputs/summary.json]`.

**Status.** ADOPTED.

**Mechanism / lesson.** SSD rank correlates with pair quality: below the top
~26, additional pairs bring weaker equilibria whose losses dilute more than
their diversification adds. The cap is therefore a *quality filter*, not a
scale lever — a deeper universe raises the quality of the best 26; raising N
past the knee just admits the marginal pairs again. (Related consequence for
sizing: the SSD funnel also homogenizes what gets through — ADR-0012.)
