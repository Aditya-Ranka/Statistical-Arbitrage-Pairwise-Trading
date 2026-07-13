# ADR-0001 — Cointegration selection + half-life verification (vs. distance / copula)

**Context.** Krauss's (2015) survey maps pairs trading into five approaches
(distance, cointegration, time-series, stochastic control, other); Rad/Low/Faff
(2016) compare distance, cointegration and copula empirically. A first working
pipeline needed one method with a defensible economic story and clean
econometrics, buildable end-to-end by one person.

**Decision.** Build the **cointegration approach for selection** (two-step
Engle-Granger, same-sector candidates, log prices, MacKinnon critical values via
`statsmodels.coint`) **combined with the time-series approach for verification**
(ADF + OU/AR(1) half-life band) — Stage A asks "is there an equilibrium?",
Stage B asks "does it revert fast enough to trade?". SSD (the distance metric)
is used only to *rank* verified pairs for nomination, not to select. Distance
and copula methods, Johansen, and FDR multiple-testing corrections were
explicitly deferred.

**Protocol / Evidence.** Method choice made from the literature (study guides in
`docs/study-guide-01/02`), not from a horse race on this data. The one
econometric non-negotiable: never hand-roll OLS + standard ADF for
cointegration — the residual is estimated, so standard ADF critical values
over-reject; `coint`'s MacKinnon values are correct for that null.

**Status.** ADOPTED (the baseline at `v1.0-paper`).

**Mechanism / lesson.** Cointegration gives a hedge ratio and an equilibrium
with an error-correction interpretation — something a pure distance rule lacks —
while the half-life band screens out statistically-valid-but-untradeable pairs.
The two-stage funnel also makes every rejection auditable
(`pair_diagnostics.csv` logs the reason per candidate per window).
