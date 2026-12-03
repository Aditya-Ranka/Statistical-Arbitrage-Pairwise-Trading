# Review of the December 2026 improvement round

Written 2026-12-03. This reviews the whole improvement round, from the execution lag (ADR-0016) to the final validation (ADR-0027), as a strict reviewer would before the result is shown to anyone. It covers both the strategy and **my own conclusions** from the round. Several of those conclusions are wrong or overstated, and they come first.

**Checks I ran for this review** (code and outputs in this repo):
- read `_level`, `vol_target` and the 6-book averaging code;
- recomputed the deflated Sharpe with different sets of trials;
- checked the price cache for duplicate dates, NaNs, weekend rows, jumps over 25% and stale prices;
- checked the trade log for concentration and for trades that span a price jump;
- computed the standard error of the Sharpe for each sample length.

---

## Critical risks

1. **"Below the 6.8% risk-free rate, so not deployable" is the wrong comparison.** This is my framing error, and it appears in ADR-0027, `improvements.md` Part D and the summary. The P&L is built from spot returns, with capital as the denominator. In practice:
   - Committed capital that is not in a trade sits in cash or liquid funds and earns roughly the risk-free rate.
   - The short leg is a futures short, which earns the futures premium (about the risk-free rate on its notional) as the basis converges. The model leaves this out.

   So the model's return is roughly an **excess return**: real total return ≈ risk-free rate + model P&L, less funding on the long leg plus the futures carry. Those last two roughly cancel. The right questions are whether a 0.2–0.7 excess Sharpe is worth running, and what the tracking error is. Comparing 2.4% a year with 6.8% is not the right test. The verdict "weak, not proven" still stands. The verdict "loses to T-bills" does not.

2. **TEST was used more than once, and the reported TEST number moved after a code change made after reading it.**
   - The first TEST read was 0.15.
   - I then fixed the crossings-rank tie-break, which raised TEST to 0.24. The fix is defensible: the TRAIN decisions were made with SSD-ordered input, so the fix makes `pairs.run` match what was tested. But it is still a change made after seeing TEST that moved TEST up, and the headline should be "0.15–0.24, depending on an arbitrary tie-break".
   - On top of that, `research/test_attribution.py` ran seven configurations on TEST.

   TEST is now contaminated for any future decision. Only the Jun–Nov 2026 window, and data after it, is clean.

3. **The levers were judged on TRAIN single-book differences that are smaller than the noise.**
   - The standard error of an annualized Sharpe is about 0.41 over 6 years of TRAIN, 0.50 over 4 years of TEST and about 1.4 over the 6-month hold-out.
   - The EWMA-level gain (+0.52) is about one standard error, and the crossings-rank gain (+0.09) is well inside the noise.
   - TRAIN 0.74 against TEST 0.24 is a difference of about 0.8 standard errors of the difference. TEST is not statistically worse than TRAIN, and it is not evidence that the edge exists either.
   - The deflated Sharpe sits between 0.49 and 0.56 for any trial count from 100 to 214, and still only reaches 0.68 at N = 30. That conclusion is robust.

4. **Futures lot sizes make the book untradeable at a student's or small fund's capital.** Since SEBI's Nov 2024 change, the minimum single-stock futures contract is ₹15 lakh. With 26 pairs, each short leg at least ₹15 lakh, and a long cash leg to match, a fully deployed book needs several crore rupees of gross exposure. That isn't modelled. With little capital you would have to run fewer pairs, which makes timing luck worse.

---

## Data checks

- **Timestamp alignment: OK.** 2,817 daily rows with dates increasing in order. Signals use the close of day k−1 and fills happen at the close of day k (`zk = z.iloc[k-lag]`). The EWMA level at bar t uses only values up to t−1: `_level` writes `mu[t]` before updating.
- **Missing values: Issue (minor).** 4.7% of cells are NaN and 27 names are more than 20% NaN, mostly late listings. Eligibility screens each window. yfinance also failed on `GUJGASLTD.NS` in the hold-out download, and missing names are dropped without any warning. **Cannot tell** whether a missing name ever dropped out in the middle of a trade.
- **Duplicates: OK.** There are no duplicate dates. Three weekend rows are NSE special sessions (budget-day and Muhurat trading), which is fine.
- **Calendar / timezone: OK.** The data is daily on the NSE calendar only, so timezone doesn't matter.
- **Universe / survivorship: Issue.** Three problems remain:
  - The 243 names are 2026 survivors. The point-in-time top-200 screen only reorders survivors; firms that died or were delisted are still missing.
  - The F&O list is the 2026-12-03 list applied back to 2016. Stocks enter and leave F&O every year, so in early windows some pairs are gated as "shortable" when they weren't, and the reverse.
  - Demerger jumps (ABFRL 2025-05, SKF India 2025-10, Vedanta 2026-04, with one-day log moves of 0.8–1.1) look like corporate actions that yfinance didn't adjust. **I checked:** no traded position spanned them. They can still distort the formation windows that contain them, through the cointegration fit, SSD and σ.

## Leakage checks

- **Future data: OK in the code paths I read.** The lagged signal, the EWMA level (up to t−1), the point-in-time filter (formation volumes only) and `vol_target` (shifted by one bar) are all fine. β is frozen from formation.
- **Rolling windows shifted: OK** (see above).
- **Train/test split: Issue.** The split date itself is respected. But TEST was read for ADR-0016 and for the final read, re-read after the tie-break fix, and then read seven more times for the attribution (Critical risk 2). The ranking change was also first motivated by literature, but the specific blend (SSD + crossings, not crossings alone at 0.904) was chosen among options on TRAIN, which is fine.
- **Feature timing: OK.** Crossings, SSD, half-life and partial cointegration are all computed on formation data.
- **Target construction: OK.** Hit rate and P&L are measured on `net_return` at the fill dates.

## Backtest realism

- **Costs: partly OK, one Issue.** 17 bp per side on cash and 8 bp per side on futures, with a roll every 21 days, is plausible for STT, stamp duty, brokerage and impact on large caps. Missing:
  - **futures carry/basis** (understates the P&L; see Critical risk 1);
  - **short-term capital gains tax**: the median hold is about 26 days, and tax is a real drag on net returns;
  - **margin and mark-to-market cash needs** on the futures leg.
- **Slippage: Cannot tell.** It is folded into one flat bp number. There is no spread or volume dependence, and no sweep at 1.5× costs on the final configuration. The t6 sweep was run before the levers.
- **Execution timing: OK.** Fills happen at the next day's close (lag 1). The next-day open, a more realistic middle ground, is still not modelled.
- **Liquidity: Issue.**
  - The point-in-time top-200 screen ranks names by turnover, but there is no position-size cap as a share of ADV.
  - The futures leg assumes the stock-futures contract is liquid for all 219 names, back to 2016.
  - **Correlated bets:** four Bank of Baroda pairs were open together across the 25 Oct 2017 PSU recapitalisation, adding 0.40 net, about 13% of all TRAIN net P&L, from one news day. No stock-level exposure cap means one leg can carry several pairs.
- **Capacity: Issue.** Lot sizes set a floor on capital (Critical risk 4). The ceiling was never estimated.

## Statistical robustness

- **Sample size: Issue.** About 500 trades in TRAIN and 310 in TEST, but only 12 and 8 six-month windows respectively. The effective sample for regime-level conclusions is about 20 windows, and the hold-out is 38 trades in one window.
- **Outliers: OK, with a note.** The top five trades are 15% of total net P&L, so returns aren't dominated by a few winners. Daily returns have skew 2.3 and kurtosis 43, which the PSR/DSR handle and a plain Sharpe does not.
- **Regime dependence: Issue.** In TEST the average take-profit falls from +2.8% to +1.8%, while force-close losses stay the same (about −5.0%). The edge didn't decay because of more failures; the winners got smaller. That points to tighter spreads or more competition after 2022, not just bad luck.
- **Multiple testing: Issue (handled, but the conclusion is weak).** The DSR is about 0.5 with any reasonable N. The "6/6 books improved" evidence in ADR-0023 is weaker than it sounds, because the six offset books overlap (each shares most pairs and dates with its neighbours), so they aren't six independent confirmations.
- **Sensitivity checks: Issue.**
  - EWMA half-life: 20 → 0.71, 40 → 0.76, 60 → 0.55 and 120 → 0.28, so 40 sits near the edge of a cliff. This was never checked on the 6-book average.
  - The point-in-time cut is not monotone: 200 → 0.59, 150 → 0.15, 100 → 0.29. That is noise, not a smooth effect, so "PIT 200" is one draw of it.
  - Entry/exit was tested before ranking changed.

## Economic intuition

- **Why this could work:** related large caps share fundamentals, and liquidity shocks and flows temporarily push them apart. Tracking a slowly moving equilibrium is a sensible fix for gradual re-rating, and it is the mechanism that did replicate: forced closes fell from about 43% to 24% on TRAIN, TEST and the hold-out alike.
- **Why this could fail:**
  - With an EWMA level, the strategy becomes "reversion to a 40-day moving average of a fixed-β spread". That is a Bollinger-band style rule, and the cointegration step matters less.
  - Exits can happen because the level catches up with the spread rather than because prices converge. Those count as "take_profit" even when the actual move was small.
  - Daily mean-reversion on NSE large caps is crowded, and the shrinking winners in TEST fit that.
  - Costs and lot-size frictions eat most of the remaining edge.

---

## Next 3 tests

1. **Sharpe on an excess-return basis, including futures carry (cheap; fixes the headline).**
   - **What to do:** add the risk-free rate on idle committed capital and the futures-premium carry on the short leg, minus funding on the long leg. Report the total return against the risk-free rate, and the Sharpe of (total − risk-free rate), on TRAIN and the hold-out only.
   - **Supports the result:** the excess Sharpe stays about 0.5 or higher on TRAIN, and the conclusion becomes "a small positive overlay".
   - **Kills it:** the excess Sharpe falls toward 0 once carry is modelled properly.

2. **Robustness grid on the 6-book average for the adopted configuration (TRAIN only).**
   - **What to do:** run EWMA half-life {30, 40, 50}, costs ×{1, 1.5}, the point-in-time cut {175, 200, 225}, and a per-stock cap of at most two open pairs per stock.
   - **Supports the result:** the 6-book Sharpe stays at or above 0.5 in most cells.
   - **Kills it:** it collapses below 0.3 at half-life 50 or at 1.5× costs. That would mean hl = 40 and 17/8 bp sit on a knife edge.

3. **A new forward hold-out, and a capital-feasible version.**
   - **What to do:** freeze the code (tag it) and paper-trade, or replay, Dec 2026 onward on new data only. In parallel, simulate a 6–8 pair book with real lot sizes, using the minimum contract and integer lots, and STCG tax.
   - **Supports the result:** after 2 or more windows, the forward excess Sharpe is above 0 with a forced-close rate around 25%.
   - **Kills it:** the forward Sharpe is about 0 or below, or the lot-sized small book has a Sharpe below 0.2. Then move to the breadth approach (Avellaneda–Lee residuals) instead of tuning this one.

---

## Corrections to the existing docs (applied 2026-12-03)

- **ADR-0027 and `improvements.md` Part D:**
  - Change "below the ~6.8% risk-free rate" to a statement on an excess-return basis (see Critical risk 1).
  - Report TEST as 0.15–0.24 and explain the post-read tie-break fix.
- **ADR-0023:** say that the six offset books overlap heavily, so "6/6 improved" is not six independent tests.
- **ADR-0019:** add the lot-size capital floor and note that the F&O list is not point-in-time.
- **`research/phase_replay.py` graph:** phases 1–19 and 20–27 are on different accounting bases (leg vs gross, gross vs net). The drop at phases 17–20 is accounting, not ideas failing. Consider a vertical divider and a second axis label.
