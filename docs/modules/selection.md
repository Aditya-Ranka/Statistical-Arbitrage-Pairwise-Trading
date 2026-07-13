# `pairs/selection.py` — Stage A: cointegration selection + SSD ranking

**Purpose.** Test every same-sector candidate for cointegration, estimate the
hedge ratio, and score tracking closeness (SSD) for the nomination ranking.

**Key pieces.**
- `PairFit` dataclass — one object per candidate carrying the whole audit trail:
  `coint_p`, `alpha`, `beta`, `ssd`, formation `spread` (a Series), `mu_e`,
  `sigma_e`, then Stage-B fields (`adf_p`, `half_life`), flags
  (`cointegrated`, `verified`) and `reject_reason`. `eq=False` gives identity
  semantics so fits containing a Series remain hashable/list-safe.
- `compute_ssd(...)` — sum of squared differences between prices rebased to 1.0
  at window start (the RLF distance-metric used *only for ranking*, not
  selection).
- `select(formation_prices, candidates)` — per candidate: SSD; Engle-Granger via
  `statsmodels.tsa.stattools.coint` on **log** prices; if p < 0.05, OLS
  `log P_i ~ const + log P_j` for (α, β) and the formation spread with μ, σ.

**Design decisions.**
- **Log prices** (Do et al.'s refinement quoted in Krauss): the spread is a
  log-price residual, so daily P&L is a long/short log-return differential.
- **`coint`, not hand-rolled OLS + ADF**: MacKinnon critical values are correct
  for an *estimated-residual* null; a standard ADF table on a fitted residual
  would over-reject. This is the module's one econometric non-negotiable
  ([ADR-0001](../adr/0001-method-choice.md)).
- **SSD ranks, cointegration gates.** Selection is binary at p < 0.05; among the
  verified, the tightest-tracking (least-SSD) pairs fill the 26 slots
  ([ADR-0006](../adr/0006-n-pairs-cap.md)). Side effect worth knowing: SSD
  nomination pre-homogenizes spread vols, which is what killed inverse-vol
  sizing ([ADR-0012](../adr/0012-inverse-vol-rejected.md)).
- On the research branch this module also computes the β-drift fragility stat
  (halves-of-formation re-estimation); tested useless as a selection gate
  ([ADR-0008](../adr/0008-fragility-filters-rejected.md)).
