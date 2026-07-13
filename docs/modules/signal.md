# `pairs/signal.py` — Stage B: time-series verification (ADF + OU half-life)

**Purpose.** A pair can be statistically cointegrated yet revert too slowly to
trade inside a 6-month window. Stage B confirms the formation spread is a
*tradeable* mean-reverting process before the pair may be nominated.

**Key functions.**
- `half_life(spread)` — the pipeline's OU half-life estimator: discrete
  AR(1)/OU fit `Δs_t = c + λ·s_{t−1} + ε`, `half_life = −ln 2 / λ` in trading
  days; returns `+inf` when λ ≥ 0 (not mean-reverting). This is the estimator
  the brief refers to as "ou_halflife" — it lives here, there is **no separate
  module**, and (flagged in `paper/HANDOFF.md`) **no synthetic-OU validation
  script exists in the repo**.
- `verify(fit)` — mutates the `PairFit` in place, in order: degenerate-spread
  guard (σ = 0 → z undefined), ADF stationarity (p < 0.05, `autolag="AIC"`),
  half-life inside (`HL_MIN`, `HL_MAX`) = (1, 126) days. Sets `verified` and a
  specific `reject_reason` at the first failing gate.

**Design decisions.**
- **Explicit even when redundant:** Engle-Granger already implies spread
  stationarity, but ADF is checked and logged anyway — the diagnostics file
  should show each gate's own verdict.
- **The half-life band is a tradeability filter, not a quality signal.** In
  practice nominated half-lives land in ~3–20 days (p5–p95 = 4.2–10.1), so
  `HL_MAX=126` never binds — and tightening it removes nothing while runaway
  and winning trades have indistinguishable half-lives
  ([ADR-0009](../adr/0009-half-life-tightening-rejected.md)).
- On the research branch, `verify` additionally gates on mean-crossings /
  Hurst / β-drift, all inert by default and all rejected as predictors
  ([ADR-0008](../adr/0008-fragility-filters-rejected.md)).
