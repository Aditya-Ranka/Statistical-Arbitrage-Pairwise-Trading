# ADR-0029 — Stress-gated residual reversal (pre-registered); breadth reversal closed

**Context.** ADR-0028: the residual-reversal book earned gross Sharpe ~2 in 2016–mid-2021
and ~0 afterwards. Nagel (2012) and Hameed & Mian (2015): reversal is paid for liquidity
provision, so it pays more when volatility is high. Hypothesis: gate the book by India VIX.

**Pre-registration (written before any gated result; `research/stress_reversal.py::SPEC`).**
Book K1 unchanged. PRIMARY gate G1: hold the book only when India VIX > trailing 252-day
median (known at t, filled t+1). SECONDARY G2: VIX > trailing 70th percentile. (Original forward rule, now void:
adopt after ≥126 trading days after 2026-12-04 only if net Sharpe > 0.5 and gross > 1.0;
kill if net < 0.)

**Results.**

| book | TRAIN 2016–21 gross / net | 2022–25 gross / net (descriptive) | time on |
|---|---|---|---|
| K1 ungated | 2.06 / 1.14 | 0.18 / −0.89 | 100% |
| G1 VIX > median (primary) | 1.69 / **0.38** | 0.09 / −1.22 | 45% |
| G2 VIX > 70th pct | 1.68 / 0.67 | 0.71 / −0.62 | 25% |

Nagel check on TRAIN (ungated K1, gross): high-VIX days earn 4.8 bp/day (Sharpe 2.37), low-VIX
days 3.0 bp/day (Sharpe 1.77). **The prior holds, but weakly (×1.6)**, and the gate loses more
than it gains: the book is out half the time, and switching it on and off *raises* turnover
from 24.6× to 30.9× a year. After 2021, even high-VIX days earned ~nothing.

**Decision.** REJECTED as a rescue. The conditioning effect is real but too small to beat the
cost of switching, and it does not revive the post-2021 premium. A smooth version (scale size
by VIX instead of on/off) is the obvious next form, but trying it now would be a second
fitted attempt on already-read data; it may only be pre-registered against forward data.

**Breadth reversal is closed (2026-12-04).** A forward monitor was built and then removed
the same day, for three reasons:
1. G1 failed on TRAIN, so forward-testing it would only wait for luck.
2. K1's failure since 2021H2 has a structural cause (the post-2021 retail F&O and algo
   liquidity), and plain reversal failed in the same way.
3. A 126-day window gives a Sharpe standard error of about 1.4, so the adopt/kill rule could
   not tell an edge from noise. Telling Sharpe 1 from 0 needs about 3–4 years.

A forward test is the right tool only when an idea has passed on development data, the later
data is unseen, and the window can actually decide the question. If the premium's return is
of interest, look at K1's rolling 1-year gross Sharpe once or twice a year (a chart, not a
decision rule).
