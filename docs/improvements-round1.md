# Improvements, round 1 (archived 2026-12-04; superseded by /improvements.md)

Written 2026-12-03. Each idea from the project is checked against the literature it came from, to see whether the way it was interpreted and applied did the original approach justice, and how it could be changed. The queue at the end orders the tests. We run them one at a time, with the same rule as before: **TRAIN only, write the hypothesis and diagnostic first, then the P&L, then record the result in an ADR.**

Companion: `research/phase_replay.py` plots every idea's TRAIN Sharpe, annualized return and max drawdown in the order the ideas were tried (`outputs/phase_replay/phase_timeline_train.png`).

**Verdict labels used below**
- **Faithful:** applied the way the source intended; the conclusion stands.
- **Partial:** the core idea was tested, but a key part of the original approach was left out.
- **Deviated:** what was tested is a different idea from the source's; the rejection doesn't cover the original.

---

## Part A: Problems that affect *every* number (check these first)

None of these are ideas you tried. They came up while auditing the code for this review, and they matter more than any single lever, because every Sharpe in the phase graph inherits them.

### A1. Trades fill at the same close that triggers the signal
`backtest.trade_pair` computes z on bar *k* from the close on bar *k* and opens the position on bar *k*. P&L then accrues from *k* to *k+1*. That assumes you can trade at exactly the close you just used to decide. Gatev, Goetzmann & Rouwenhorst (2006) added a **one-day waiting rule** for this reason: mean-reversion signals built on closing prices are inflated by bid-ask bounce. A secondary summary reports that much of their return disappears with the one-day lag; the original paper says returns fall but stay significant.
- **Change:** add `EXECUTION_LAG = 1`: signal on day *k*'s close, fill at day *k+1*'s close. Apply the same lag to exits.
- **Test:** rerun the baseline and the 60-day time stop with the lag. This is a realism correction, not a lever, so whatever the result, it becomes the new baseline.
- **Priority: 1.** If Sharpe drops sharply, every earlier comparison needs re-reading.
- **Result (2026-12-03, ADR-0016):** TRAIN Sharpe 0.822 → **0.664** at lag 1 (ann 5.74% → 4.54%), 0.475 at lag 2. The decline is steady, so the edge is front-loaded, not just bounce. Exit band and 60-day time stop both still win at lag 1. **Adopted as the default.** New FULL baseline: Sharpe 0.72, 4.69%/yr, maxDD −9.01%, hit 66.8% (TEST hit 65.7% vs TRAIN 67.5%, holds). All later tests compare against lag 1.
- Sources: [GGR, NBER w7032](https://nber.org/papers/w7032); [Stony Brook lecture summary](https://www3.cs.stonybrook.edu/~skiena/691/lectures/lecture23.pdf)

### A2. Returns are measured per Rs 1 on one leg, but the book holds about Rs 1.8 gross
Daily P&L is `pos × Δspread`, where spread = log Pᵢ − β·log Pⱼ. That is the return on Rs 1 in leg *i* plus Rs β in leg *j*. On TRAIN, nominated pairs have median β = 0.81, so median gross exposure (1 + |β|) is **1.81**. Measured per rupee of gross capital, which is how a broker sizes margin and how GGR/RLF-style "committed capital" is usually read, returns are roughly half of what is reported (~5.7% → ~3.2% a year). Sharpe doesn't change, but annual return and drawdown do. This matters for the gross-vs-risk-free comparison in ADR-0013.
- **Change:** report both "per unit of leg *i*" (current) and "per unit of gross exposure". Better still, size each pair to Rs 1 gross: w_i = 1/(1+|β|), w_j = β/(1+|β|).
- **Priority: 2.** It is bookkeeping, but it moves the headline number in the paper.

### A3. You can't hold a cash-equity short overnight in India
In the Indian cash market, a short sale has to be covered the same day. Overnight shorts need either **single-stock futures** (only F&O-listed names) or exchange **SLB** (securities lending and borrowing). Reuters-sourced reporting in 2025–26 puts SLB eligibility at only about **176 stocks**; SEBI is reviewing the framework. Many of the 243 names may not be shortable for a 6-month window, and the short leg of a pair could be either stock.
- **Change:** tag each ticker with F&O eligibility *as of each formation date*. A pair is tradeable only if the leg you would short is shortable. If futures are used, model rolls, basis, and futures STT (rising to 0.05% on the sell side from April 2026 per one source; sources conflict).
- **Test:** first just count how many of the 312 TRAIN nominations survive the shortability rule (a diagnostic). Then rerun.
- **Priority: 3.** This is the "unrealistic execution" check from your own checklist.
- Sources: [SEBI SLB review](https://www.securitiesfinancetimes.com/securitieslendingnews/regulationarticle.php?article_id=228743); [5paisa on SLB expansion](https://www.5paisa.com/blog/sebi-short-selling-slbm-expansion); [Bajaj Finserv on STT](https://www.bajajfinserv.in/securities-transaction-tax). **Verify against the current NSE F&O list and SEBI circulars before building.**

### A4. The universe is chosen with hindsight (survivorship)
The 243 names are today's large and mid caps. Selecting by 2026 size and back-testing from 2015 keeps only firms that survived and grew. It also drops exactly the firms that de-rated or went bust, which are plausibly the ones that break a cointegrating relationship. Clegg & Krauss (2018) deliberately use a survivor-bias-free S&P 500 dataset.
- **Change (cheapest honest version):** at each formation date, keep only names that were in the top ~200 by *point-in-time* traded value. The volume cache already supports this: turnover = price × volume over the formation window. The best version uses historical NIFTY 200 / NIFTY 500 membership from NSE archives.
- **Caveat:** a ticker that was delisted before 2026 isn't in the Yahoo cache at all. The cheap version removes *look-ahead in size* but not *missing dead firms*. Say so in the paper.
- **Priority: 4.**

### A5. Costs are still not modelled
This is already ADR-0013's gate. The concrete rates for India, to be verified before use:
- **Delivery:** STT 0.1% on both buy and sell; stamp duty 0.015% on the buy side.
- **Fees:** exchange charges about 0.003%; SEBI fee about Rs 10 per crore; GST 18% on brokerage and fees.
- **Futures:** STT on the sell side (0.02% → 0.05% from April 2026 per one source).

A round trip on both legs in the cash market costs roughly 0.25% of gross before brokerage and slippage. The book is gross ~5.7% a year with ~90 round trips a year per 26 slots, so costs are first-order.
- **Change:** fill in `apply_costs` with a per-leg cost in basis points, plus a slippage parameter, both config-gated.
- **Priority: 5.** It comes after A1–A4 because those decide *which* trades exist to be costed.
- Sources: [Groww on STT](https://groww.in/blog/what-is-stt); [IBKR India fees](https://www.interactivebrokers.com.sg/en/accounts/fees/indiaStockExchangeFees.php); [NSE levies](https://nseindia.com/invest/first-time-investor-sebi-turnover-fees-stt-other-levies)

### A6. The hold-out is partly spent, and many trials have been run
Sixteen ideas have been tried, several with sweeps, and TEST has been read for the window-geometry and Kalman experiments. Bailey & López de Prado's **deflated Sharpe ratio** corrects the best-of-N Sharpe for the number of trials and for non-normal returns. Two improvements:
- **A fresh hold-out now exists.** The cache ends 2026-05-31, and today is 2026-12-03. Jun–Nov 2026 is genuinely unseen data: one full 6-month trading window. It is small (roughly 40–50 trades), but it is the only clean out-of-sample read left. **Reserve it for the final adopted configuration only.**
- **Report the deflated Sharpe** with N ≈ the number of configurations evaluated on TRAIN (count from the ADRs, roughly 60–80 including sweeps).
- Sources: [Deflated Sharpe ratio, SSRN 2460551](https://papers.ssrn.com/abstract=2460551); [overview](https://en.wikipedia.org/wiki/Deflated_Sharpe_ratio)

---

## Part B: Each idea, in the order it was tried

### 1. The core method: Engle–Granger selection, then ADF + half-life "verification" (ADR-0001)
**What the sources mean.** Krauss (2015) splits a *cointegration approach* (for selecting pairs) from a *time-series approach*. In the time-series approach, the spread is modelled as an Ornstein–Uhlenbeck (OU) process, and **the trading rule itself comes from the fitted model**: Elliott et al. (2005), Bertram (2010), and Avellaneda & Lee's s-score. The survey's "frontier" is to select with cointegration and *trade* with the time-series rule.

**What was built.** The time-series approach was used as a *filter*, not as the trading rule. TRAIN diagnostics show the filter does almost nothing:
- Of 1,304 cointegrated candidates, **only 3 failed the ADF check**. The Engle–Granger test already *is* an ADF test on the same residual, with stricter critical values, so this is expected.
- The half-life band never binds (ADR-0009).

So **Stage B is inert**, and the trading rule is a plain ±2σ threshold with frozen parameters. **Verdict: partial.**

**Possible changes:**
- **1a. Use the OU fit for the trading rule.** Standardize the spread by the OU *equilibrium* std, σ_eq = σ/√(2κ), as in A-L's s-score, rather than the sample std. Consider per-pair entry and exit levels. Bertram and Leung & Li derive optimal levels, but **these need costs (A5)**: with zero cost the optimal entry collapses towards 0. So 1a is a v2 item after A5. A-L's own rule also needs no costs to define: enter at |s| > 1.25, exit at |s| < 0.5 (long) or 0.75 (short). Those levels were tuned on US data, so treat them as starting points, not results.
- **1b. Engle–Granger order dependence.** `coint(y_i, y_j)` is run in one direction only, the candidate order. Engle–Granger is known to give different answers depending on which series is the dependent variable. Test both orders (or Johansen's trace test, which is symmetric). A **diagnostic first**: what share of TRAIN candidates change their accept/reject decision when the order is swapped?
- **1c. Multiple testing.** 9.8% of TRAIN candidates pass at α = 5%. If most pairs were truly not cointegrated, about half of the passes would be false positives. **But a TRAIN check shows the p-value doesn't predict outcomes:** Spearman ρ(coint_p, trade return) = −0.02 (p = 0.63), and median p is 0.0179 for runaways vs 0.0184 for the rest (Mann-Whitney p = 0.25). A false-discovery-rate correction would shrink the pool, but there is no evidence it would remove runaways. **Low priority; noted for the paper's honesty section.**
- **1d. Ranking.** SSD favours the lowest-variance spreads, which is Krauss's central critique: small spread variance means small profit per trade. Alternatives: Do & Faff's zero-crossings added to the ranking (see #7), or rank by expected profit per day, roughly σ_eq × κ.

Sources: [Krauss survey PDF](https://finance.lab.nycu.edu.tw/Students/105莊凱臣/STATISTICAL-ARBITRAGE-PAIRS-TRADING-STRATEGIES-REVIEW-AND-OUTLOOK.pdf); [Bertram 2010](https://econpapers.repec.org/RePEc:eee:phsmap:v:389:y:2010:i:11:p:2234-2243); [EG asymmetry discussion](https://link.springer.com/article/10.1007/s10614-023-10539-4)

### 2. |z| stop-loss (ADR-0005): rejected
**What the literature says.** Leung & Li (2015) treat the stop-loss as part of a *joint* optimum with entry, take-profit and transaction costs. A higher stop level always lowers the optimal take-profit level, and the stop is never chosen on its own.

**What was done.** A fixed |z| stop with entry and take-profit held fixed. **Verdict: faithful** to the simple heuristic, and the mechanism given (in mean reversion, a deeper dip is the signal) is right.

**The overlooked clue.** The 3.0σ stop fired on **68% of trades**, even though trades enter at about 2.2σ. If the trading-window spread had the same volatility as in formation, reaching 3σ before 0 from 2.2σ should be far less common. This points to **z-score miscalibration**: trading-window spread volatility is larger than the frozen formation σ, which the volatility drift between windows would explain. That would also inflate entries and force-closes.
- **2a. Diagnostic (cheap, TRAIN):** for each nominated pair, compute std(trading-window spread) / σ_formation. A median well above 1 means the z-scores are mis-scaled.
- **2b. If it is miscalibrated:** standardize with a volatility estimate updated using past data only, for example EWMA of Δspread scaled to a level, but **keep α, β and μ frozen**. ADR-0011 established that the cointegrating vector must stay fixed; the scale doesn't have to. This is different from Kalman-B, which moved β.

Source: [Leung & Li, arXiv 1411.5062](https://arxiv.org/pdf/1411.5062.pdf)

### 3. N_PAIRS = 50, no cap (ADR-0006): rejected
**Verdict: faithful.** It reproduces in the replay (TRAIN Sharpe 0.53 → 0.45). The interpretation that the cap acts as a quality filter is sound. No change needed, except that it interacts with #9's overlapping-portfolio idea.

### 4. Extending the data to 2026-05: protocol change
No issue. The natural next step is A6: the Jun–Nov 2026 data is now available as a fresh hold-out.

### 5. Exit band, EXIT_TP = −0.5 (ADR-0004): adopted
**Verdict: faithful**, a reasonable deviation from GGR/RLF's exit at the crossing. **Gap: ENTRY = 2.0 has never been tuned.** `tune.py` sweeps only EXIT_TP × STOP_LOSS, but Bertram and Leung & Li show entry and exit are jointly optimal.
- **5a.** A TRAIN grid over ENTRY ∈ {1.5, 1.75, 2.0, 2.25, 2.5} × EXIT_TP. Do it after A1 (lag) and A2 (normalization), and ideally after A5 (costs), because lower entry means more trades.

### 6. Universe 64 → 243 names + N_PAIRS = 26 (ADR-0007): adopted
**Verdict:** the decision is right, but the universe carries hindsight bias (A4) and may include unshortable names (A3). This is the phase with the biggest jump in the graph (Sharpe 0.56 → 0.82, drawdown −24% → −9%), so it is the phase most worth re-checking under a point-in-time universe.

### 7. Fragility filters: crossings, Hurst, β-drift (ADR-0008): rejected
**What the sources mean.** Do & Faff (2010) don't use zero-crossings as a *gate*. They **combine** crossings with SSD (and industry homogeneity) into the *ranking*, and report about +22 bps a month for bank stocks. The intuition is "a track record of mispricings that the market corrected". Separately, Hurst exponents from about 250 daily observations are notoriously noisy, so a weak Spearman result was likely regardless of the underlying truth.

**What was done.** Three hard gates, judged by a Spearman correlation with realized pair P&L (|ρ| ≤ 0.11). **Verdict: partial.** The test was sound for *gates*, but the published version is a *ranking* signal.

**The principled version of "fragility" is partial cointegration** (Clegg & Krauss 2018). Model the spread as a mean-reverting component plus a random-walk component, fitted as a state-space model by maximum likelihood with a likelihood-ratio test. The share of variance from the mean-reverting part (R²_MR) is a *model-based* fragility score, not an *ad hoc* shape statistic. Their result is about 12% a year after costs on survivor-bias-free S&P 500 data, beating classical cointegration and distance variants.
- **7a. (cheap)** Re-rank nominations by SSD rank + crossings rank (Do & Faff style). TRAIN P&L.
- **7b. (larger)** Fit partial cointegration on the formation window. First check whether R²_MR separates runaways from winners (AUC). Only then gate or rank on it. Expect a weak result, because ADR-0008's lesson still applies: news that hasn't happened yet isn't in formation data. That is why this is tier 3.

Sources: [Do & Faff, FAJ 2010](https://rpc.cfainstitute.org/research/financial-analysts-journal/2010/does-simple-pairs-trading-still-work); [Clegg & Krauss, QF 2018](https://ideas.repec.org/a/taf/quantf/v18y2018i1p121-138.html); [working-paper PDF](https://www.iwf.rw.fau.de/files/2016/05/05-2016.pdf)

### 8. Half-life cap at 15 days (ADR-0009): rejected
**Verdict: faithful.** The replay confirms it has no effect on TRAIN. **Better use of the half-life: set the time stop with it.** See #16b. A pair whose half-life is 4 days and is still diverged on day 60 is far more anomalous than one with a 10-day half-life.

### 9–10. Window geometry: T = 3m rejected, F = 6m parked (ADR-0010)
**What RLF and GGR actually do.** They start a new 6-month trading period **every month**, so **six overlapping portfolios** run at once, and the reported return is their average. The project uses non-overlapping windows. This is a structural deviation **(partial)**. Non-overlapping windows make results depend on *when* the windows start ("timing luck"), and they give only 12 TRAIN windows. That makes geometry sweeps very noisy, and explains how T = 3m could reach TRAIN Sharpe 1.59 and then collapse.
- **9a.** Implement overlapping books: six F12/T6 portfolios, offset by one month, averaged. This is the published method, and it uses no new parameter. Compare TRAIN Sharpe *and its stability across the six offsets*. If the six offsets disagree widely, the earlier window results were timing luck.
- **9b.** Re-evaluate F = 6m under overlapping books before deciding anything. Its earlier support came from one window grid.

### 11. Kalman B, live β (ADR-0011): rejected
**What the source means.** Chan's Kalman pairs approach trades the **one-step forecast error** (the innovation e/√Q), which is mode A. Mode B, a random-walk β spread z-scored against a rolling 60-day mean and std, is a hybrid that the project designed itself. **Verdict: deviated**, but the rejection is still correct. Moving β destroys the cointegrating vector, as ADR-0011 explains. No further work here.

### 12. Kalman A, innovation signal (ADR-0011): parked
**Verdict: faithful** to Chan. Replay TRAIN: Sharpe 1.13 vs 0.82, but annual return 6.05% vs 5.74%, with shorter holds and more turnover. It is waiting on costs (A5) and a clean hold-out (A6). **A new use worth testing:** keep the static trade, but use the *innovation* stream as an **exit-side break detector**. Persistent same-sign innovations mean the filter keeps being surprised in one direction, which is roughly what a structural break looks like. This puts Kalman A's self-truncating property to work without giving up static entries. Compare against #15's detectors.

### 13. Inverse-volatility sizing (ADR-0012): rejected
**Verdict: faithful**, and the replay confirms the diagnostic: Sharpe 0.78, *below* equal weight. Cross-sectional risk parity has nothing to work with. **Different, untested sizing ideas:**
- **13a. Portfolio-level volatility targeting:** scale the whole book to constant ex-ante volatility using a trailing estimate of book volatility. This acts on *time-series* variation in risk, which the SSD funnel doesn't remove. Cheap.
- **13b. Conviction sizing:** weight by the OU expected return over the holding period, which depends on κ and the distance from the mean. This only makes sense after 1a.

### 14. Avellaneda–Lee volume gate (ADR-0014): rejected
**What A-L do.** They don't gate anything. They **rescale returns by volume ("trading time") inside the daily re-estimation** of the s-score, using a fresh 60-day window every day. ADR-0014 correctly showed that a literal port drifts badly under a frozen 6-month architecture. **Verdict: deviated, knowingly and well documented.** The decisive point, that 59% of entries are already on heavy-volume days, kills *entry gating*. It doesn't rule out two other uses:
- **14a. Leg asymmetry:** whether the divergence came from the leg with abnormal volume (news on one firm) or with no volume spike (liquidity noise). One leg's volume relative to the other's is different information from "a volume spike happened".
- **14b. Exit side:** sustained abnormal volume in one leg *during* the trade, as a structural-break flag. This joins the #15 detector bake-off.

Both are low priority: the feature already showed an inverted, weak relationship. Test only as features in the #15 AUC comparison, never as separate P&L sweeps.

### 15. Markov regime exit (ADR-0015): rejected
**Verdict: faithful** to the request, and the diagnosis is right. A 2-state model fitted on a formation spread that is mean-reverting by construction cannot *identify* a "broken" state. **Changes that address that specific failure:**
- **15a. A detector that needs no "broken" template.** Online change-point methods only need a model of *normal* behaviour, which the formation window does provide:
  - **CUSUM** on standardized OU innovations: the spread's forecast errors under the frozen OU fit.
  - **Bayesian online change-point detection** (Adams & MacKay 2007): a run-length posterior where a reset means "the old regime ended".
- **15b. Learn the "broken" state from history.** Pool TRAIN runaway trajectories and fit the broken state's dynamics on them, then filter forward. Leave-one-window-out on TRAIN to avoid leaking.
- **The bar to clear:** ADR-0015's day-20 AUCs. Plain |z| level gets 0.829 and divergence progress 0.822. Any detector that doesn't beat these simple features isn't worth its complexity; use the simple feature as the exit trigger instead (see #16).

Sources: [Adams & MacKay, arXiv 0710.3742](https://arxiv.org/abs/0710.3742); [robustness caveat, arXiv 2302.04759](https://arxiv.org/pdf/2302.04759)

### 16. Time stop, 60 days (ADR-0015): rejected after the EWMA level (ADR-0021)
**Verdict:** this is the lever the loss anatomy points to, and the replay confirms it on TRAIN (Sharpe 0.99, return 6.6%). The literature's closest analogue caps trades at the model's window length. Three changes:
- **16a. Pair cool-down after a stop.** ADR-0015 notes that time stops "spawn re-entry runaways": after the stop fires, the re-arm gate lets the *same* broken pair re-enter once z passes back inside ±2. A stopped pair should be **blocked for the rest of the window**, because the stop is evidence that the relationship broke. One line of code, and it targets the exact leak ADR-0015 identified.
- **16b. Half-life-scaled stop:** exit after k × (formation half-life) bars, with k swept on TRAIN, instead of a fixed 60 days. This connects #8 and #16. At a median half-life of 6.6 days, 60 days is about 9 half-lives.
- **16c. No-progress stop combined with cool-down:** ADR-0015's no-progress variant had the best TRAIN Sharpe (1.05) but 839 trades. With 16a, the churn should drop. Re-test it.
- **Then, and only then,** read the fresh Jun–Nov 2026 window (A6) once for the single best configuration.

Source: [Bollinger Bands Thirty Years Later, arXiv 1212.4890](https://arxiv.org/pdf/1212.4890)

---

## Part C: Test queue (in order; one at a time)

| # | Test | Type | Why at this point |
|---|---|---|---|
| 1 | A1 one-day execution lag | realism | Changes every number; becomes the new baseline |
| 2 | A2 gross-exposure normalization | accounting | Changes the headline return |
| 3 | A3 shortability (F&O / SLB) count, then rerun | realism | Some nominated pairs may not be tradeable |
| 4 | A4 point-in-time universe screen | bias | The universe phase drove the biggest jump in the graph |
| 5 | 2a z-calibration diagnostic (trading/formation σ ratio) | diagnostic | Cheap; explains the stop-loss's 68% firing rate |
| 6 | 16a time stop + pair cool-down | loss tail | Most direct fix for the known leak |
| 7 | 16b half-life-scaled stop, 16c no-progress + cool-down | loss tail | Same family; compare to #6 |
| 8 | 15a CUSUM / change-point detector, judged against the 0.829 AUC bar | loss tail | Only if it beats simple features |
| 9 | 9a overlapping books (6 offsets) | method fidelity | Published method; measures timing luck |
| 10 | 1b Engle–Granger order / Johansen diagnostic | method fidelity | Cheap diagnostic |
| 11 | A5 cost layer | gate | Required before #12–#14 |
| 12 | 5a ENTRY × EXIT grid; 1a OU s-score levels | trading rule | Turnover-sensitive, so needs costs |
| 13 | 12 Kalman A net of costs; Kalman innovation as exit detector | parked lever | Needs costs |
| 14 | 7a crossings ranking; 7b partial cointegration; 13a book vol targeting | lower priority | Weak prior evidence |
| — | A6 fresh hold-out (Jun–Nov 2026) + deflated Sharpe | validation | **Once, at the end, for the final configuration only** |

**Rules carried over from the ADRs:** TRAIN only until the final read. For each test, run the diagnostic before believing any tuning result. Every lever stays config-gated and off by default, so the baseline still reproduces exactly. Write one ADR per test, including negative results.

---

## Part D: Results (round completed 2026-12-03)

All decisions were made on TRAIN (2016–2021). Scripts: `research/run_tests.py` (t2–t13b),
`research/test_01_execution_lag.py`, `research/final_validation.py`,
`research/test_attribution.py`; outputs in `outputs/improvement_tests/`.

**One deviation from the queue order:** all four realism corrections (A1–A4 plus the cost
layer A5) went in *before* any lever. Every lever was therefore judged on net, tradeable
returns instead of being tuned on a frictionless book and then deflated. This matters because
several levers would have looked different gross (e.g. the entry/exit grid is turnover-sensitive).

### Results by test (TRAIN Sharpe, single book unless stated)

| # | Test | Result | Decision | ADR |
|---|---|---|---|---|
| 1 | A1 one-day lag | 0.822 → 0.664 | **Adopted** (realism) | 0016 |
| 2 | A2 gross-exposure basis | 0.664 → 0.468; ann 4.5% → 1.9% | **Adopted** (accounting) | 0017 |
| 3 | A3 shortable gate (by direction) | 0.468 → 0.518; trades 548 → 389 | **Adopted** (realism) | 0019 |
| 4 | A5 costs 17/8 bp + futures rolls | 0.518 → 0.239 | **Adopted** (realism) | 0020 |
| 5 | 2a z-scale: EWMA σ | 0.664 → 0.57–0.66 | Rejected: σ is not what drifts | 0018 |
| 5b | 2a z-level: EWMA μ (hl 40), β frozen | 0.239 → **0.759**; force-closes 43% → 24% | **Adopted** (lever) | 0018 |
| 6–7 | 16a–c time stops / no-progress / cooldown | best hl×8: 0.835 (+0.08, 1 of 13 configs) | Rejected: within noise once the level drift is fixed | 0021 |
| 8 | 15a CUSUM break exit | 0.759 → 0.29–0.69 | Rejected | 0022 |
| 9 | 9a overlapping books (6 offsets) | same config 0.01–0.99 across offsets | **Adopted as evaluation standard** | 0023 |
| 10 | 1b EG both orders required | 0.848 → 0.857 | Not adopted (no material change) | 0026 |
| 4 | A4 PIT universe top 200 | 6-book avg 0.808 → 0.695 | **Adopted** (bias) | 0019 |
| 12 | 5a ENTRY × EXIT grid | 2.0 / −0.5 is still best | Kept | 0025 |
| 13 | Kalman A net of costs | 0.848 → 0.956 but trades −20%, ann lower | Parked | 0024 |
| 14 | 7a SSD + crossings rank | 0.759 → **0.848**; improves 6/6 books under PIT | **Adopted** (lever) | 0026 |
| 14 | 13a book vol target | 0.759 → 0.67–0.74 | Rejected | 0025 |
| 14 | 7b partial cointegration (R²_MR) | most nominated pairs have R²_MR ≈ 1 → no information | Rejected | 0026 |

### Final validation (ADR-0027)

| | TRAIN | TEST (one read) | Fresh hold-out Jun–Nov 2026 |
|---|---|---|---|
| Sharpe | 0.74 | **0.15–0.24** (see note) | 0.58 (38 trades) |
| annualized | 2.39% | 0.58% | 2.17% |
| max drawdown | −2.95% | −4.44% | −1.78% |

- **TEST note:** the first read was 0.15. The crossings-rank tie-break was then fixed to match
  the harness the TRAIN decisions used, which moved TEST to 0.24. Because the fix came after
  reading TEST, report the range. TEST (also used by the attribution below) is now spent.
- **Deflated Sharpe 0.51** with N ≈ 214 trials: the TRAIN Sharpe is about what the best of
  214 null configs would show. PSR vs 0 is 0.97, so the edge is likely positive, just
  not proven to be more than search.
- **TEST attribution** (diagnostic only): the realism corrections take TEST from 0.83 to 0.05;
  the two levers then net +0.19. On TRAIN they added +0.51. The levers did not clearly
  generalize; the mechanism (fewer runaway force-closes) did.

### What this round established

1. **The paper's 0.87 Sharpe / 5.8% was mostly frictions.** Realistic execution, accounting,
   shorting, costs and universe bring it to roughly 0.2–0.7 Sharpe and 0.5–2.4% a year over
   cash. (Corrected: this is roughly an excess return, so it is *not* "below the risk-free rate";
   excess-return note: the model's P&L is close to an *excess* return — idle committed capital would earn ~rf in cash, and the futures short earns the futures premium (~rf on its notional), which spot returns leave out. So compare the Sharpe (rf = 0 on this P&L) with zero, not the annual return with the ~6.8% rf (improvements-review.md, Critical risk 1).)
2. **The loss tail was a level problem, not a volatility problem.** The equilibrium mean drifts
   ~1.8σ between formation and trading; tracking it (β frozen) halves forced closes. Every
   exit-side patch (time stops, CUSUM, regime) was treating that symptom.
3. **Timing luck is as large as any lever.** Single-book differences under ~0.3 Sharpe are not
   evidence; use the 6-book average.
4. **Review and corrections:** see `improvements-review.md` (excess-return framing, spent
   TEST, lot-size capital floor, per-stock concentration, sensitivity cliffs).
5. **Next, if continuing:** breadth rather than tuning — Avellaneda–Lee residual reversion
   across the whole F&O universe (many small bets instead of 26 pairs); then intraday/next-open
   fills (ADR-0016 note) and a point-in-time F&O list.
