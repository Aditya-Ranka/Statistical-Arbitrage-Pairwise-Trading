# Improvements, round 2: where the alpha is, and how ideas combine

Started 2026-12-04. Round 1 is archived in `docs/improvements-round1.md`: its adopted items are now config defaults and are **not repeated here**. These are lag 1, gross basis, shortable gate, point-in-time universe, costs, EWMA level and crossings rank. Review caveats are in `improvements-review.md`.

**Goal set by the owner:** Sharpe ≥ 1.5 before costs and ≥ 1.2 after, at daily frequency on NSE.

**Starting point:** the pairs book is at 0.74 on TRAIN, 0.15–0.24 on TEST and 0.58 on the fresh window, all net.

---

## 1. What the literature says about the target (36 papers, verified 2026-12-04)

| # | Paper | What it implies for us |
|---|---|---|
| 1 | Gatev, Goetzmann & Rouwenhorst (2006, RFS) | Distance pairs earned ~11%/yr before 2002, driven by a common latent factor. Zhu (2024, Yale) finds ~6%/yr in 2003–23. |
| 2 | Do & Faff (2010 FAJ; 2012 JFR) | After costs, ~24–30 bp/month for refined-industry pairs, and **largely unprofitable after 2002**. Our net result is in line with this. |
| 3 | Rad, Low & Faff (2016, QF) | Before costs 91/85/43 bp/month for distance, cointegration and copula; after costs 38/33/5 bp. All three do better in volatile markets. |
| 4 | Krauss (2017, J. Econ. Surveys) | Survey of the five pair-selection families. Simple pairs sit around Sharpe 0.5–1.0. |
| 5 | Huck & Afawubo (2015, Applied Econ) | Cointegration beats distance after costs. |
| 6 | Clegg & Krauss (2018, QF) | Partial cointegration earns >12%/yr after costs on the S&P 500. In our test it carried no information (R²_MR ≈ 1). |
| 7 | Stübinger, Mangold & Krauss (2018, QF) | Vine-copula multivariate pairs: Sharpe **1.12 after costs** on the S&P 500, 1992–2015. |
| 8 | Stübinger & Endres (2018, QF) | Jump-diffusion pairs on **minute data**: Sharpe 5.3. The high-Sharpe pairs results are intraday. |
| 9 | Sarmento & Horta (2020, ESWA) | PCA + OPTICS clusters on 5-minute ETF data: Sharpe 3.8. Again intraday. |
| 10 | Han, He & Toh (2023, EJOR) | Clustering on **firm characteristics** improves pair selection over price-only methods. |
| 11 | Ramos-Requena et al. (2017 Physica A; 2020 Mathematics) | Hurst exponent as a selection criterion. A weak lever, already covered by round 1's fragility test. |
| 12 | Chen, Chen, Chen & Li (2019, Mgmt Sci) | **Pair profits = short-term reversal + pairs momentum (≈ 1-month industry momentum).** The two parts have different dynamics. |
| 13 | Engelberg, Gao & Jagannathan (2009) | Divergences driven by liquidity or common news converge. Firm-specific news divergences don't. Closing at 10 days beats 6 months. |
| 14 | Jacobs & Weber (2015, JFM) | Pairs profits are persistent across 34 markets, larger when investor attention is limited, and larger after macro-news divergences. |
| 15 | Avellaneda & Lee (2010, QF) | Residual OU s-scores: ETF Sharpe 1.1 (1997–2007), **1.51 with volume** (2003–07). The factor-residual version of pairs. |
| 16 | Yeo & Papanicolaou (2017, RDA) | Pick fast mean-reverting residuals and control mean-reversion-time risk. Shows how factor count, window and costs interact. |
| 17 | Guijarro-Ordonez, Pelger & Zanotti (2022, Mgmt Sci) | Deep-learning residual portfolios: the highest out-of-sample Sharpe in the statarb literature, but it needs a large universe and ML. |
| 18 | Krauss, Do & Huck (2017, EJOR) | ML ensemble on lagged returns: 0.45%/day before costs, **decaying after 2001**. |
| 19 | Lehmann (1990, QJE) | Weekly reversal profits survive costs and come from illiquidity after large moves. |
| 20 | Lo & MacKinlay (1990, RFS) | Contrarian profits partly come from cross-asset **lead-lag**, not just overreaction. |
| 21 | Blitz, Huij, Lansdorp & Verbeek (2013, JFM) | **Residual** reversal earns ~2× plain reversal and survives costs in large caps after 1990. |
| 22 | Da, Liu & Schaumburg (2014, Mgmt Sci) | Only the *non-fundamental* part of returns reverses. A news-cleaned reversal earns 4× the risk-adjusted return. |
| 23 | Hameed & Mian (2015, JFQA) | **Intra-industry** reversals are larger and stronger after market declines and in volatile times. |
| 24 | Nagel (2012, RFS) | Reversal = liquidity provision. Expected returns and Sharpe **rise strongly with the VIX**. |
| 25 | Moskowitz & Grinblatt (1999, JF) | Industry momentum is strongest at a 1-month horizon. It is the *opposite* force inside pair divergences (see #12). |
| 26 | Lou, Polk & Skouras (2019, JFE) | Reversal profits are earned **overnight**. Clienteles pull overnight and intraday returns in opposite directions. |
| 27 | Asness, Moskowitz & Pedersen (2013, JF) | Value and momentum are negatively correlated, so the combination beats either alone in every market. |
| 28 | Grinold (1989); Clarke, de Silva & Thorley (2002) | IR = TC · IC · √breadth. Breadth and the transfer coefficient (costs, constraints) set the ceiling. |
| 29 | Kakushadze (2015, J. Asset Mgmt) | Mean reversion runs from pairs to factor models. Optimising with linear costs; combining alphas. |
| 30 | Bertram (2010, Physica A) | Analytic OU entry/exit levels that maximise return or Sharpe. |
| 31 | Leung & Li (2015, IJTAF) | Optimal OU entry/exit **with costs and a stop-loss**. The entry region sits strictly inside the stop. |
| 32 | López de Prado (2018); Joubert (2022) | Meta-labelling: a second model decides *whether and how much* to take a primary signal's bets. |
| 33 | Novy-Marx (2015, NBER w21329) | **Combining signals because they backtest well together is heavily overfit.** The best 3 of 20 signals carry as much bias as the best single signal of 1,780. |
| 34 | Bailey, Borwein, López de Prado & Zhu (2017, JCF) | Probability of backtest overfitting via CSCV. |
| 35 | DeMiguel, Garlappi & Uppal (2009, RFS) | Out of sample, fitted mixing weights rarely beat 1/N, so blends should use fixed weights. |
| 36 | India: Sen (2022, arXiv); Asia-Pac. Fin. Markets (2021) | NSE pairs profits are concentrated in **stock futures**. Spot-equity pairs struggle after costs. |

**Synthesis: where the alpha is.**
- No daily-frequency, 26-pair, price-only pairs book in the literature reaches Sharpe 1.5 after 2002.
- Daily results above about 1 come from three things:
  - **breadth**: residual or factor statarb across the whole universe (#15, #17, #21);
  - **conditioning**: on liquidity stress, dispersion or volatility (#3, #23, #24);
  - **cleaning the signal of fundamental moves** (#12, #13, #22).
- Results above 3 are all intraday (#8, #9).
- Tuning entry and exit on the existing pairs book is not where the gap is.

## 2. Why two weak ideas can beat both: the maths

1. **Blending return streams.** Mix two streams with Sharpes s₁, s₂ and correlation ρ at the best weights. The blend's Sharpe satisfies

   S² = (s₁² + s₂² − 2ρ·s₁·s₂) / (1 − ρ²).

   - If ρ = 0, then S = √(s₁² + s₂²): two Sharpe-0.7 books give about 1.0.
   - If s₂ = 0, then S = s₁/√(1 − ρ²): a *zero-alpha* stream still helps when it is correlated with the other's noise, because it acts as a hedge.
   - The gain comes from a low or negative ρ, never from a high one. Asness et al. (#27) is the textbook case.
2. **Netting signals inside one book.** Two signals held in the same book net their trades. With costs c and turnovers TO₁ and TO₂, the combined book's turnover is below (TO₁ + TO₂)/2 whenever the signals disagree on direction. So net Sharpe can rise even when gross alpha just averages. This is the main lever here, because costs, not alpha, bind.
3. **Interaction and conditioning.** E[r | A, B] is not E[r | A] + E[r | B]. A filter with no alpha of its own can raise Sharpe by removing bets where the primary signal has none. Examples:
   - Nagel (#24): reversal pays when liquidity is scarce.
   - Engelberg et al. (#13): divergences on news don't converge.
   - Chen et al. (#12): cut out the industry-momentum component.

   Round 1 already showed this effect in reverse: time stops helped a lot under the frozen level and stopped helping under the EWMA level. The two act as **substitutes** for the same fix, the level drift. The test is a 2×2 factorial with an interaction term, judged on the 6-book average.
4. **Breadth.** IR ≈ TC·IC·√N (#28). With 26 pairs open about 26 days each, the book makes about 500 bets in 6 years. A residual book over 150 names makes tens of thousands of small bets. The same IC with far more breadth is where a 2–3× Sharpe gain comes from.

**The guard against fooling ourselves (#33–35).**
- Combos use **fixed equal (risk) weights**, not fitted ones.
- Each combo is chosen on 2016–18 and **must beat every part on 2019–21 too**.
- Every configuration tried is saved and counts toward the deflated Sharpe.
- TEST (2022–25) gets **one** read for the final new-family configuration, then the fresh window.

## 3. Queue (round 2)

| # | Idea | Type | Source | Status |
|---|---|---|---|---|
| B1 | Residual reversal across F&O ∩ PIT-200 (sector-residual, Blitz-style) | breadth | #19–23 | **tested, see §4** |
| B2 | Avellaneda–Lee s-score book | breadth | #15–16 | **tested, see §4** |
| C1 | Fast + slow reversal netted in one book | combination (netting) | §2.2 | **tested** |
| C2 | No-trade band × partial trading | combination (interaction) | #29, #31 | **tested** |
| C3 | Dispersion/volatility conditioning of book size | combination (conditioning) | #3, #23, #24 | **tested** |
| C4 | Blend of the pairs book with the breadth book, and pairs variants with each other | combination (blending) | §2.1 | **tested** |
| C5 | Strip the industry-momentum component from pair divergences | combination (interaction) | #12, #25 | **tested r3: no effect** |
| C6 | Volume-conditioned entries in the breadth book (A-L volume) | conditioning | #15 | **tested r3: works on TRAIN (control fails), dead after 2021** |
| C7 | Meta-label / news filter on pair entries | conditioning | #32, #13 | **tested r3: news filter adopted in FINAL; meta-label rejected** |
| D1 | Next-open fills; overnight vs intraday residual split | execution / alpha | #26 | **tested r3: day-TWAP fill adopted** |
| D2 | Long side also via futures (whole universe is F&O) | cost | ADR-0020 | **tested r3: adopted (+0.02)** |
| D3 | Book size / capacity (N_PAIRS sweep, ₹15 lakh lots) | realism | review | **tested r3: N=10 adopted** |
| E1 | Return-correlation clusters for candidate pairs (price-only stand-in for firm characteristics) | selection | #10 | **tested r3, see §5** |
| F1 | OU-optimal entry thresholds net of costs (Bertram; Leung–Li) | thresholds | ADR-0025 | **tested r3: rejected** |

## 4. Results

Filled in as tests run: `outputs/breadth/*.csv`, `research/breadth.py`, `research/combos*.py`. See below.

### Round-2 results (2026-12-04): see ADR-0028

| | TRAIN net | TEST net (once) | fresh net |
|---|---|---|---|
| residual book + netting + band (K1), gross 2.06 | 1.14 | −0.89 | −1.52 |
| K1 + pairs blend (K3, selected) | 1.11 | −0.18 | — |
| pairs book (baseline) | 0.74 | 0.24 | 0.58 |

- **Combinations:** netting signals and band × partial trading beat every part in both TRAIN halves. Blends of pairs variants didn't help, because they correlate 0.6–0.96. This is the blend formula working as expected.
- **Target:** met on TRAIN (gross ~2.1, net 1.1–1.4), **not out of sample.** Residual reversal on NSE large caps stopped working after mid-2021, and plain reversal decayed the same way. DSR 0.46.
- **Status of the queue:** B1, B2 and C1–C4 are done (parked or rejected). C5–C7 and D1–D3 remain. Any new test is now **forward-only**, because 2022–25 has been read.
- **Most promising next step:** stress-conditioned reversal (C3 with India VIX, an economic prior rather than a fitted one). Judge it on data after 2026-12-04.

### C3′ stress gate (2026-12-04): see ADR-0029
The VIX-gated residual book was pre-registered before any gated result was computed.
- TRAIN net fell from 1.14 to **0.38**.
- High-VIX days do earn more (×1.6), but switching the book on and off costs more than that.
- **Rejected. The breadth-reversal family is closed.** The forward monitor was removed: G1 failed on TRAIN, K1's decay is structural, and 126 days can't tell an edge from noise (Sharpe SE ≈ 1.4).
- **Next research:** sources the post-2021 market hasn't competed away: next-open and intraday execution (D1), the overnight vs intraday split (#26), and divergences cleaned of firm news (C5, #12/#13/#22).

## 5. Round 3 (2026-12-04): see ADR-0030 and CONCLUSION.md

Everything below is judged on the 6-book TRAIN average, which must improve in both halves. The adopted round-1 book scores 0.695 (1.01 / 0.53).

| test | result | verdict |
|---|---|---|
| D1 next-open fill | 0.847 (lag-0 reference 0.903) | passes; optimistic (relies on the opening print) |
| D1 day-TWAP proxy fill √(O·C) | 0.776 | **adopted** |
| D2 long leg via futures | 0.717 | **adopted** |
| D3 N_PAIRS 6 / 10 / 15 / 20 / 26 | 1.00 / 1.03 / 0.82 / 0.76 / 0.70 | **N = 10 adopted** |
| C7a news filter (4σ, 2× volume) | 0.820 alone (fails 2016–18); 1.417 inside the combination | **adopted inside FINAL** |
| C7b walk-forward meta-label | 0.732 | rejected (inside noise) |
| C5 peer confirmation | 0.697 | rejected |
| F1 OU-optimal entries | 0.586 (2× trades) | rejected |
| E1 correlation clusters (k = 20) | 0.542 (0.77 / 0.43) | rejected; sectors are the better prior |
| Breadth: P&L split | overnight −2.19, intraday +3.28 (TRAIN gross) | finding: reversal is earned intraday |
| Breadth: C6 volume + TWAP fill | TRAIN net 1.75; 2022–25 −0.01; fresh −1.11 | family stays closed |

**FINAL = TWAP fill + long via futures + N = 10 + news filter.**

| | TRAIN 6-book | 2022–25 (contaminated) | fresh Jun–Nov 2026 |
|---|---|---|---|
| Sharpe, net | **1.42** | 0.33 | 1.31 (9 trades) |
| Sharpe, gross (TRAIN) | 1.79 | | |

DSR is 0.95 over 291 trials.

**Queue status:** every round-2 queue item has now been tested. Open directions all need data or time, not more TRAIN trials:
1. Minute data for a real VWAP fill.
2. A survivor-free universe.
3. Forward paper trading of FINAL as frozen today; it needs 2–3 years to decide.
