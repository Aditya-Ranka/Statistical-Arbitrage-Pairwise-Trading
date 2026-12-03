# ADR-0030: Round 3. Execution timing, book size and news filtering; FINAL book

**Date:** 2026-12-04.

**Context.** Rounds 1–2 (ADR-0016 to ADR-0029) left the adopted pairs book at a 6-book TRAIN Sharpe of 0.70. The breadth-reversal family was closed. This round works through the rest of the improvements.md queue: C5–C7, D1–D3, E1, and F1 (OU-optimal thresholds). The breadth-book items C6 and D1 are tested for completeness.

**Protocol.**
- **Data and features**
  - TRAIN only (trading windows before 2022-01-01).
  - Every lever is judged on the **6-book average**: offsets 0–5 months, as in ADR-0023.
  - A lever must beat the adopted book in **both** halves, 2016–18 and 2019–21.
  - Every new hook defaults to off. The defaults reproduce the offset-0 TRAIN Sharpe of 0.7406 exactly.
  - All signals read data up to the signal bar `k − lag`. Fills happen on bar `k`.
- **Sources and runners**
  - Open prices come from yfinance, on the same `auto_adjust` basis as the closes (`research/opens.py`).
  - 1.7% of opens equal the previous close. That share is too small to turn open fills into a lag-0 artefact.
  - Runners: `research/round3.py`, `research/breadth_round3.py`, `research/round3_final.py`.
  - Results: `outputs/round3/*.csv`.

## Results: pairs book, 6-book TRAIN Sharpe (2016–18 / 2019–21)

| test | variant | Sharpe | halves | verdict |
|---|---|---|---|---|
| — | adopted (round 1) | 0.695 | 1.01 / 0.53 | baseline |
| D1 | next-open fill (signal at close *t*, fill at open *t*+1) | 0.847 | 1.14 / 0.69 | passes; optimistic |
| D1 | close fill, lag 0 (unrealistic reference) | 0.903 | 1.30 / 0.69 | — |
| D1r | open fill + 10 bp/side extra slippage | 0.511 | 0.74 / 0.39 | vs 0.353 for close fill with the same extra slippage |
| D1r | **day-TWAP proxy fill √(O·C) of *t*+1** | **0.776** | 1.09 / 0.61 | **adopted** |
| D2 | **long leg via futures when F&O** | 0.717 | 1.03 / 0.55 | **adopted** (small) |
| F1 | OU-optimal entry per pair, net of costs (Bertram) | 0.586 | 0.96 / 0.36 | rejected: trades double |
| C5 | peer-confirmed divergence (intra-industry) | 0.697 | 1.01 / 0.53 | rejected: no effect |
| C7a | news filter: one-day jump > 3σ on > 2× volume | 0.769 | 0.89 / 0.71 | fails the first half |
| C7a | news filter: > 4σ on > 2× volume | 0.820 | 0.91 / 0.78 | fails the first half alone |
| C7a | news filter: > 3σ, any volume | 0.787 | 0.89 / 0.72 | fails the first half |
| C7b | walk-forward logistic meta-label, veto P < 0.5 | 0.732 | 1.03 / 0.57 | passes narrowly; rejected (+0.04 is inside the noise and adds a model) |
| D3 | N_PAIRS = 6 / **10** / 15 / 20 / 26 | 1.00 / **1.03** / 0.82 / 0.76 / 0.70 | 10: 1.07 / 1.02 | **N = 10 adopted** |
| E1 | candidate pairs from correlation clusters (k = 20) | 0.542 | 0.77 / 0.43 | rejected: formation correlation clusters admit noise pairs; sector is the better prior (k = 35 not run, at ~7 min per prepare) |

**Why these results look the way they do**
- **D1 (fill timing).**
  - About half the loss from lag 1 happens overnight. A divergence seen at the close partly reverts in the next opening auction.
  - The open fill is realistic in the cash pre-open call auction (9:00–9:08). For futures before Dec 2023 it is optimistic.
  - So the adopted fill is the day-TWAP proxy, which assumes you work the order through day *t*+1 and doesn't rely on the opening print.
- **D3 (book size).**
  - The ranking (crossings, then SSD) carries information. Under costs, pairs ranked 11–26 add turnover but not edge.
  - The curve is smooth (8 → 1.22, 10 → 1.13, 12 → 0.96 inside the combination). It is not a spike.
- **F1 (OU-optimal entry).** Optimal entries computed from formation half-lives come out low, around 1.25–1.5σ. They double the trade count. With costs and lag-1 slippage, extra entries cost more than they earn.
- **C7a alone.** The news filter removes about 10% of trades. In 2016–18 those included winners.

## Combination (TRAIN 6-book)

**Choice rule, stated before the run:** among rows that beat the adopted book in both halves, take the simplest row within 0.05 of the best.

| combination | Sharpe | halves | min / max book |
|---|---|---|---|
| TWAP fill + long via futures | 0.797 | 1.11 / 0.63 | 0.17 / 1.11 |
| + N = 8 | 1.218 | 1.25 / 1.21 | 0.36 / 1.17 |
| + N = 10 | 1.131 | 1.10 / 1.17 | 0.20 / 1.22 |
| + N = 12 | 0.962 | 1.11 / 0.90 | 0.20 / 1.27 |
| open fill + futures + N = 10 (optimistic) | 1.187 | 1.08 / 1.28 | 0.28 / 1.25 |
| **TWAP + futures + N = 10 + news filter 4σ / 2× volume (FINAL)** | **1.417** | **1.32 / 1.50** | 0.39 / 1.40 |
| FINAL with costs × 1.5 | 0.956 | 0.89 / 1.01 | 0.09 / 1.10 |

- The rule selects FINAL. The news filter failed the halves rule on its own at N = 26, but inside the N = 10 book it improves both halves. This is an interaction effect, disclosed here.
- FINAL was fixed from these TRAIN rows before any later number for a round-3 config existed.

## Out-of-sample reads (after FINAL was fixed)

| | TRAIN 6-book | 2022–25 (contaminated) | fresh Jun–Nov 2026 (one window) | max DD on TRAIN |
|---|---|---|---|---|
| adopted (round 1) | 0.70 | −0.34 | 0.58 (38 trades) | −5.6% |
| FINAL without news filter | 1.13 | 0.11 | 0.73 (11 trades) | −5.1% |
| **FINAL** | **1.42** | **0.33** | **1.31** (9 trades) | **−3.6%** |

**How much these reads are worth**
- **2022–25** was read before for this family (ADR-0027). A pairs config chosen after that read cannot claim it as clean evidence. It is descriptive only.
- **Fresh window:** 9 trades in one window, so the Sharpe SE is about 1.4. It cannot confirm anything on its own.
- What the two reads do show: both point the same way and the ranking holds (FINAL > no-news > adopted). The adopted book's own 6-book 2022–25 figure is −0.34. That is worse than the single-book 0.15–0.24 reported in ADR-0027, which shows how much timing luck there is.

**Deflated Sharpe of FINAL (TRAIN 6-book):**
- 291 trials: the round-1 grids, the round-2 pairs blends, every round-3 row, and +80 for the ADR sweeps.
- Expected maximum Sharpe under the null: 0.74. FINAL: 1.42.
- **DSR = 0.95**, against 0.51 for the round-1 book. Skew is 0.67 and kurtosis 10.8, so the tails are fat.

## Results: breadth book (closed family; TRAIN decides, later years descriptive)

| book | TRAIN net (16–18 / 19–21) | TRAIN gross | 2022–25 net | fresh net |
|---|---|---|---|---|
| K1 close fill (round 2) | 1.14 (0.81 / 1.46) | 2.06 | −0.89 | −1.52 |
| K1 P&L earned **overnight** only | −2.19 | | −0.32 | |
| K1 P&L earned **intraday** only | 3.28 | | 0.33 | |
| K1 on intraday-only residuals | 0.97 | 1.35 | −0.40 | |
| C6 soft: weight ÷ relative volume | 1.52 (0.95 / 2.04) | 2.34 | −0.17 | −1.41 |
| C6 hard: drop names with relative volume > 2 | 1.25 | 2.13 | −0.20 | |
| C6 control: weight × relative volume | 0.41 | 1.22 | −1.12 | |
| C6 soft + TWAP fill | 1.75 (1.12 / 2.33) | 2.59 | −0.01 | −1.11 |
| C6 soft + open fill | 1.91 (1.28 / 2.49) | 2.75 | 0.14 | −0.81 |

**What the breadth tests show**
- **Lou–Polk–Skouras (2019) holds on NSE.** The reversal book loses overnight (losers keep falling into the open) and earns everything intraday.
- **The Avellaneda–Lee volume prior holds, with a control.** Fading low-volume moves helps (1.52), and fading high-volume moves hurts (0.41).
- **The combination meets the original target on TRAIN** (gross 2.6, net 1.75), but it stays dead after 2021. The family remains **closed**: these levers improve how the premium is harvested, but they don't bring it back.

## Decision

**Adopt FINAL as the current best strategy, with the caveats below.** All its changes are config-gated in `pairs/config.py` and default off, so the round-1 book remains reproducible.

FINAL is:
- the round-1 book;
- with a day-TWAP fill (`FILL_AT_OPEN=True` with √(O·C) prices);
- with `LONG_VIA_FUTURES=True`;
- with `N_PAIRS=10`;
- with `NEWS_FILTER_SIGMA=4`, `NEWS_FILTER_RELVOL=2`, `NEWS_LOOKBACK=3`.

**Caveats**
1. The TWAP proxy is two prints, not a real VWAP. Intraday data would settle the true fill.
2. Ten pairs per book is concentrated. Books range from 0.39 to 1.40, so the 6-staggered-book version is the one to run.
3. At the ₹15 lakh minimum futures contract, one book needs about ₹3 crore gross, and six staggered books about ₹18 crore.
4. Costs × 1.5 bring the Sharpe down to 0.96.
5. No out-of-sample read here is clean. The first clean evidence will be forward data after 2026-12-04, and it needs years, not months.
