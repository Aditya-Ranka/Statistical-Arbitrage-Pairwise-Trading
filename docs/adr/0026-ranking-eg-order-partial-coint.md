# ADR-0026 — Rank by SSD + mean-crossings (adopted); EG order and partial cointegration

**Context.** improvements.md 7a/7b and 1b. Do & Faff (2010) use the number of zero-crossings
of the formation spread *in the ranking*, combined with SSD (ADR-0008 had tested crossings
only as a hard gate). Engle-Granger is order-dependent; partial cointegration (Clegg &
Krauss 2018) gives a model-based fragility score.

**Evidence (TRAIN, net, EWMA level).**
- Ranking (`t13`): SSD 0.759 / 2.29% / −5.91% → **SSD + crossings 0.848 / 2.74% / −3.95%**;
  crossings alone 0.904 / 3.35% / −3.34%.
- EG order (`t10`, first 4 TRAIN windows): of 3,842 candidates, 175 cointegrated in both
  orders and **480 flip with the order** — 73% of accepted pairs pass in one order only.
  Requiring both orders (`t10b`): Sharpe 0.848 → 0.857, ann 2.74% → 2.26%, book +4.21 → +3.45.
- Partial cointegration (`t13b`, local level + AR(1) state space on the formation spread):
  R²_MR median 0.995; AUC(low R²_MR → runaway) = **0.488**; Spearman vs pair P&L −0.08 (p 0.25).

**Decision.** `RANK_BY = "ssd_crossings"` **ADOPTED** — the published Do & Faff combination,
chosen over crossings-only (higher on TRAIN) to avoid picking the best of several rankers.
Both-orders requirement NOT ADOPTED (no gain). Partial-cointegration score REJECTED.

**Mechanism / lesson.** A pair that has crossed its mean often has a *track record* of
corrections — a property of behaviour, not of formation shape, so it survives where the
fragility gates failed. The EG asymmetry is large but harmless to P&L: ranking and the level
adaptation already decide which pairs earn. Partial cointegration confirms ADR-0008 again:
formation data cannot see the out-of-sample break.
