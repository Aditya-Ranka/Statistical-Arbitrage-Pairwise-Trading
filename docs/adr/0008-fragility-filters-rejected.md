# ADR-0008 — Formation-window fragility filters rejected

**Context.** The loss book is ~290 "runaway" trades whose spreads de-cointegrate
after entry (paper §5). If fragile relationships could be spotted in the
*formation* window, selection could refuse them. Three robustness statistics
were implemented as gated filters: mean-crossings of the formation spread,
its Hurst exponent, and β-drift (hedge ratio re-estimated on each half of the
formation window).

**Decision.** All three filters **rejected**; the stats remain computed on the
research branch with inert gates (`CROSS_MIN=0`, `HURST_MAX=999`,
`BETA_DRIFT_MAX=999`) for diagnostics only.

**Protocol / Evidence.** Gates implemented in `signal.verify`/`selection.select`
on `kalman-filter-research`; baseline with gates off re-ran byte-identical.
Discriminative power tested as Spearman ρ of each stat vs realized pair-window
P&L. Recomputed for this paper from the research branch's diagnostics
(`@ a695076`, selection verified identical to baseline; n = 510 nominations):
crossings **+0.079**, Hurst **−0.109** (p = 0.014), β-drift **−0.050** — no
usable separation (|ρ| ≤ 0.11). Prior worst-15%-vs-rest comparisons showed the
same nothing `[from project log]`.

**Status.** REJECTED.

**Mechanism / lesson.** De-cointegration is a *genuine out-of-sample structural
break* — a demerger, an asset-quality shock, a sector re-rating that happens
during the trade. The formation spread's shape carries no information about
news that has not happened yet. The only faint signal (lower Hurst → marginally
better) is consistent with "more mean-reversion is mildly good" and far too
weak to gate on. Corollary that shaped everything after: if losers are
invisible at entry, remediation must act **in trade-time** (exit side), not at
selection.
