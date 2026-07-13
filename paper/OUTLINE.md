# Paper Skeleton — Statistical Arbitrage Working Paper

> Working title options (pick one, refine later):
> 1. *The Anatomy of Losses in Walk-Forward Pairs Trading: Evidence from Indian Equities*
> 2. *When Cointegration Breaks: What Formation-Window Statistics Cannot Tell You*
> 3. *Runaway Trades: A Loss Decomposition of a Cointegration Pairs Strategy on the NSE*

**Author:** Aditya Ranka — MIT Manipal
**Format target:** SSRN/arXiv working paper (q-fin.TR / q-fin.PM), 14–18 pages, LaTeX article class

---

## Abstract (~180 words, write last)

One sentence each: (1) what was built — cointegration pairs pipeline, 243 NSE names, 2015–2026 walk-forward with a sealed train/test split; (2) baseline result — gross Sharpe 0.87, 67.5% hit, −9% maxDD, stable out-of-sample; (3) the central finding — the entire loss book is ~290 runaway force-closes that are statistically invisible at entry; (4) the negative results — stops, fragility filters, half-life bounds, window geometry, and time-varying betas all fail, for identifiable reasons; (5) the implication — losses stem from genuine out-of-sample cointegration breaks, so remediation must act in trade-time, not at selection; (6) the honest hurdle — gross return sits below the Indian risk-free rate and costs halve the edge.

---

## 1. Introduction

- Pairs trading in one paragraph; why the cointegration approach (cite Krauss 2015 taxonomy).
- The gap: the empirical literature overwhelmingly reports what works, gross of costs, on US data. Little is written about *why* these strategies lose when they lose, or which popular fixes fail out-of-sample.
- Contributions, stated as a numbered list of three:
  1. A loss decomposition showing losses concentrate entirely in unconverged "runaway" trades.
  2. Systematic negative results on six remediation ideas under a sealed validation protocol.
  3. Evidence that formation-window statistics carry no information about future de-cointegration.
- One-paragraph roadmap of the paper.

## 2. Related Work

- Distance vs. cointegration vs. copula lineage: Krauss (2015); Rad, Low & Faff (2016).
- Ranking and threshold refinements: Do & Faff (crossings).
- Model-based responses to regime breaks: Clegg & Krauss (partial cointegration); Avellaneda & Lee (2010) for the residual-reversion frame; Adams & MacKay (2007) if you keep the change-point discussion.
- Keep it tight — 1 page. Position your paper as diagnostic, not method-horse-race.

## 3. Data and Methodology

### 3.1 Universe and Data
- 243 NSE large/mid-caps, 24 sectors; daily closes 2015-01 → 2026-05.
- The data-quality note: why NSE (.NS) and not BSE (.BO) — completeness screen; four dropped names. (Footnote-level, but it signals care.)

### 3.2 Pair Nomination and Verification
- SSD ranking on normalized prices → Engle-Granger test → OU half-life bounds (AR(1) OLS discretization, validated on synthetic OU).
- N_PAIRS = 26 cap as a quality filter; forward-reference the N_PAIRS=50 result in §6.
- **Table 1:** full parameter table (pulled from code, not memory).

### 3.3 Trading Rules
- z-score on formation-frozen OLS α/β; entry |z| ≥ 2; take-profit at z = −0.5; forced close at window end; no stop-loss (forward-reference §6.1); re-arm gate.
- Every trade logs its exit reason — this is the instrumentation §5 depends on, so say it explicitly here.

### 3.4 Walk-Forward Design and Validation Protocol
- 12-month formation / 6-month trading, 20 windows.
- Sealed split at 2022-01-01: 12 TRAIN / 8 TEST windows; tune on TRAIN, read TEST once.
- The small-sample lesson from the early "OOS decay" scare (optional; good methodological color).

## 4. Baseline Results

- **Table 2:** TRAIN vs. TEST — Sharpe, annualized return, hit rate, maxDD, trade count.
- **Figure 1:** cumulative equity curve with drawdown shading, TRAIN/TEST boundary marked.
- The universe-expansion result (64 → 243 names): payoff was risk-adjusted, not raw — Sharpe 0.69 → 0.87, maxDD −24% → −9%.
- One honest paragraph: 5.8% gross annualized, in context of a ~6.8% risk-free rate. State it here plainly; §8 develops it.

## 5. The Anatomy of Losses  *(core section 1 of 2)*

### 5.1 Exit-Reason Decomposition
- 892 trades: 506 take-profit exits at 100% win; ~290 force-closes at 0% win, −36.5 summed log-PnL vs. +14.9 net for the book.
- **Figure 2:** PnL decomposition by exit reason (the paper's flagship figure).

### 5.2 Runaways Are Invisible at Entry
- At entry, runaways look like every other trade: normal z, normal beta, half-lives identical to winners (6.78 vs. 6.61 median).
- Attribute to genuine structural breaks — demergers, asset-quality shocks, sector re-ratings — i.e., news the formation window cannot contain.
- **Figure 3:** case-study runaway pair — z-trace through a visible cointegration break.

### 5.3 Time Is the Only Signal
- Runaways declare themselves by persisting: median 78 days open; trades under 40 days win 76–93%.
- **Figure 4:** win rate as a function of days held.
- Counterfactual: removing runaways lifts total PnL ~2–3× — the ceiling any fix is chasing.

## 6. What Does Not Work  *(core section 2 of 2)*

One subsection per experiment. Uniform template: what was tried → protocol → result → *mechanism* for the failure. The mechanism sentences are the paper's value.

### 6.1 Spread Stop-Losses
- Fires on 50–82% of trades, collapses returns; for a mean-reversion book, a deeper dip is where reversion is most likely — a |z| stop exits at exactly the wrong moment. (Mention the re-arm churn bug fix in a footnote.)

### 6.2 Formation-Window Fragility Filters
- Mean-crossings, Hurst, beta-drift as selection gates: Spearman |ρ| ≤ 0.13 with future PnL — zero separation.

### 6.3 Half-Life Tightening
- Nominated half-lives all land in 3–14 days; the filter never binds, and runaways match winners.

### 6.4 Window Geometry
- T = 3mo: TRAIN Sharpe 1.59, TEST ≈ 0 — a textbook overfit trap, plus turnover that dies under costs.
- N_PAIRS = 50: dilution below the quality cap (Sharpe 0.56 → 0.46 on the v1 universe).

### 6.5 Time-Varying Hedge Ratios (Kalman, live-beta spread)
- TEST Sharpe 0.42 vs. 0.96 static. Mechanism: the frozen formation beta *is* the Engle-Granger cointegrating vector; letting it random-walk destroys the stationarity the strategy rests on.

### 6.6 Inverse-Volatility Sizing
- SSD nomination pre-homogenizes spread vols (p90/p10 ≈ 1.8×); nothing to reweight. General lesson: check what the selection funnel has already neutralized.

### 6.7 Synthesis
- One unifying paragraph: every failure points the same direction — the frozen structure does real work, and entry-time statistics cannot foresee out-of-sample breaks. Therefore remediation must operate *during* the trade. Sets up §7.

## 7. Promising Directions

### 7.1 Trading the Kalman Innovation (unadopted, evidence-supported)
- Sharpe 1.09, maxDD −3.5%, force-closes 386 → ~98 (self-truncating) — at the cost of absolute return (~18-day holds idle capital).
- Be explicit about why it's parked: TEST was consumed across the A/B sweeps; requires a fresh hold-out and the cost layer.

### 7.2 Shorter Formation Window (F = 6mo)
- Improves both TRAIN and TEST (TEST Sharpe 1.10, hit 71%, maxDD −4.9%); fresher hedge ratios. Supported, uncommitted.

### 7.3 Time / No-Progress Stops
- The lever §5 points to directly: runaways can't be filtered, can't be z-stopped, but can be truncated by holding-time or lack-of-progress rules. Frame as the designed next experiment (v2 of this paper).

## 8. Transaction Costs and the Hurdle

- All results gross by design; the one costed run halved the edge; gross 5.8% < risk-free ~6.8%.
- State the gate honestly: Kalman-A adoption, OU-optimal thresholds, and the runaway stop are all conditional on a rebuilt cost layer and net measurement.
- This section is short (~half page) but it's what makes the paper credible.

## 9. Conclusion

- Restate the three contributions; the practical takeaway (loss remediation belongs in trade-time, not selection); the v2 agenda (cost layer + time stop + fresh hold-out).

## References

Krauss (2015); Rad, Low & Faff (2016); Do & Faff; Clegg & Krauss; Avellaneda & Lee (2010); Adams & MacKay (2007) — BibTeX from the start.

## Appendix A — Full Parameter and Configuration Table
## Appendix B — Reproduction
- Tagged commit, `python3 -m pairs.run`, script that regenerates every figure and table.

---

### Figure/Table manifest (build these first, Phase 1)

| # | Item | Section |
|---|------|---------|
| Tab. 1 | Parameter table | 3.2 |
| Tab. 2 | TRAIN vs. TEST performance | 4 |
| Fig. 1 | Equity curve + drawdown, split marked | 4 |
| Fig. 2 | PnL by exit reason | 5.1 |
| Fig. 3 | Case-study runaway z-trace | 5.2 |
| Fig. 4 | Win rate vs. days held | 5.3 |
| Tab. 3 | Experiment summary (idea / protocol / verdict / mechanism) | 6 |
| Fig. 5 | Kalman-A vs. static comparison | 7.1 |
