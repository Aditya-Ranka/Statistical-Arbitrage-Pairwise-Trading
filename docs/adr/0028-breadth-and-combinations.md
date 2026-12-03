# ADR-0028 — Round 2: breadth (residual reversal) and combinations of ideas

**Context.** Owner's target: Sharpe ≥1.5 before costs, ≥1.2 after. The literature review
(`improvements.md` §1, 36 papers) says no daily 26-pair book reaches that after 2002; daily
results >1 come from breadth (factor-residual statarb), conditioning on liquidity stress, and
cleaning out fundamental moves. And `improvements.md` §2 gives the three ways two
individually weak ideas can beat both: stream blending (low ρ), signal netting (lower
turnover), and interaction/conditioning.

**What was built.** `research/breadth.py` (residual vs leave-one-out sector basket, 152 F&O
names in a PIT top-200 turnover screen; lag 1; costs 17/8 bp + rolls; P&L on raw returns),
`research/combos.py`, `research/combos_pairs.py`, `research/final_stack.py` (pre-registered
stacks K1–K4, chosen on 2016–18, checked on 2019–21, one TEST read, fresh window).

## TRAIN results (2016–2021, net unless stated)

| idea | net Sharpe | 16–18 / 19–21 | note |
|---|---|---|---|
| pairs variants blended (best: Kalman A + crossings) | 0.84 | 1.19 / 0.55 | variants correlate 0.6–0.96 → blending adds ~nothing |
| residual reversal L=21 (gross 2.14) | 0.91 | 0.58 / 1.23 | survives lag 2 (gross 1.85); dies at costs ×1.5 |
| Avellaneda–Lee s-score book (gross 1.58) | −0.78 | — | 77×/yr turnover |
| net 4 look-backs in one book | 1.05 | 0.80 / 1.29 | **beats every part in both halves** (netting) |
| + no-trade band × partial trading (K1, gross 2.06) | 1.14 | 0.81 / 1.46 | interaction of two turnover controls |
| + dispersion conditioning (K2, gross 2.18) | 1.36 | 0.81 / 1.81 | fails the 16–18 half check |
| K1 blended with pairs book (K3, ρ = 0.32) — **selected** | 1.11 | 0.98 / 1.25 | |

Owner's target was met *on TRAIN* (gross ~2.1, net 1.1–1.4). DSR of K3 over 304 trials: **0.46**.

## Out of sample (one read each)

| | TEST 2022–25 | fresh Jun–Nov 2026 |
|---|---|---|
| K3 selected (net) | **−0.18** | — |
| residual core K1 net | −0.89 | −1.52 |
| residual core K1 gross | 0.17 | −0.43 |
| pairs adopted (net) | 0.24 | — |

**Diagnosis (post-decision):** gross Sharpe of the residual book by year is 1.6, 1.9, 1.8, 3.2,
2.6 for 2016–20, then 1.1 (2021; H2 −0.7), 0.75, −0.73, −0.31, 1.04, −1.11. Plain 5-day
reversal decays in the same way, so this is the market, not the construction. The break lines
up with India's post-2021 retail F&O and algo boom: if reversal is the price of liquidity
provision (Nagel 2012), abundant liquidity removes it. The one strong recent half (2025H1,
+3.0) was a stress period, again as Nagel predicts.

## Decision

- Nothing from round 2 is adopted for deployment. The pairs book (ADR-0027) stays the baseline.
- **Combination findings stand as method:** netting and band×partial interactions beat all
  their parts in both TRAIN halves; blends of highly correlated variants don't help; the
  blend formula S² = (s₁² + s₂² − 2ρs₁s₂)/(1 − ρ²) predicted both outcomes.
- **Next (forward-only, no more 2022–25 reads):** stress-conditioned reversal — trade the
  residual book only when India VIX / cross-sectional dispersion is high (economic prior,
  Nagel; Hameed–Mian), evaluated on data after 2026-12-04 only. Cost relief from long-via-futures
  (TRAIN 1.14 → 1.40) is real but cannot rescue a gross edge of ~0.
