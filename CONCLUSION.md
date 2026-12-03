# Conclusion: what three rounds of improvement achieved (2026-12-04)

This is a summary of the whole improvement programme on the NSE pairs-trading project: what was tried, what worked, what didn't, and the best strategy we have now.

- **Details:** ADRs 0016–0030 in `docs/adr/`, `improvements.md` (rounds 2–3) and `docs/improvements-round1.md`.
- **The graphs:**
  - `docs/results/round3/phase_timeline_train.png` shows every idea in order.
  - `docs/results/round3/final_equity.png` is the final equity curve (all round-3 tables are in the same folder).

## 1. The best strategy so far: "FINAL" (round 3)

A walk-forward pairs book on NSE large caps that can be shorted (F&O names, point-in-time top-200 by turnover).

| element | setting | from |
|---|---|---|
| Windows | 12-month formation → 6-month trading, re-selected every 6 months; **6 staggered books** (start months offset 0–5) | ADR-0023 |
| Selection | Engle–Granger within sector, ADF + half-life checks; rank by mean-crossings, ties broken by SSD | ADR-0026 |
| Book size | **top 10 pairs** per book | ADR-0030 (D3) |
| Signal | z-score of the log spread around an EWMA level (half-life 40), β frozen from formation; enter at ±2σ, exit at −0.5σ, usual stops | ADR-0021/0025 |
| News filter | **skip a divergence if either leg moved > 4 formation-σ in one day on > 2× normal volume in the last 3 days** | ADR-0030 (C7a) |
| Execution | signal at close *t*, **filled through day *t*+1** (day-TWAP proxy √(open·close)) | ADR-0030 (D1) |
| Instruments | short leg in single-stock futures; **long leg also in futures** where the name is F&O | ADR-0020, ADR-0030 (D2) |
| Costs | 17 bp per side for cash, 8 bp for futures, plus a futures roll every 21 bars | ADR-0020 |
| Accounting | per ₹1 gross, committed capital; the P&L is effectively an *excess* return (idle cash earns the risk-free rate, and the futures short earns the basis) | ADR-0017/0028 |

### Performance

Net of costs, lag 1, 6-book average. The annual return and drawdown are shown with the book scaled to 10% vol on TRAIN.

| period | status | Sharpe | ann. (10% vol) | max DD (10% vol) |
|---|---|---|---|---|
| TRAIN 2016–2021 | development data; every choice was made here | **1.42** (2016–18: 1.32, 2019–21: 1.50) | 14.6% | −14.1% |
| 2022 – May 2026 | read before for this family, so **contaminated** | **0.33** | 2.6% | −11.0% |
| Jun–Nov 2026 | fresh window, read once, **9 trades** | **1.31** | 17.4% | −3.7% |

- **Deflated Sharpe 0.95** over 291 trials. The best Sharpe expected from luck alone is 0.74.
- With costs × 1.5, the TRAIN Sharpe is 0.96.
- For comparison, the round-1 book scores 0.70 / −0.34 / 0.58 on the same three periods, with DSR 0.51.

## 2. What we learned, round by round

**Round 1: realism (ADRs 0016–0027).**
- The paper-style backtest (Sharpe ≈ 2 gross) was mostly friction it ignored. Four corrections account for it:
  1. same-close execution (lag 0);
  2. returns measured per leg rather than per rupee gross;
  3. no costs;
  4. names that can't be shorted.
- Once those were corrected, the book was worth about 0.7 on TRAIN.
- Two things that helped: an EWMA level for the z-score, and ranking by crossings.
- Things that didn't: a Kalman β, inverse-vol sizing, regime exits, time and CUSUM stops.

**Round 2: breadth and combinations (ADRs 0028–0029).**
- **36 papers reviewed.** Combination maths showed when two weak ideas beat both: low correlation, signal netting, and interaction effects.
- **The residual-reversal book** across all F&O names reached the target on TRAIN, at gross 2.1 and net 1.1.
- **It then died out of sample:** NSE large-cap short-term reversal stopped paying after mid-2021, and plain reversal decayed identically.
- **A VIX stress gate** could not rescue it: switching the book on and off costs more than the conditioning gains.
- **Lesson on forward tests:** don't forward-test something that already failed on TRAIN.

**Round 3: execution, book size, filters (ADR-0030).**

| idea | result |
|---|---|
| Fill timing (D1) | **Worked.** About half the lag-1 loss is overnight. Filling through the next day rather than at its close recovers it. |
| Long leg via futures (D2) | Small gain (+0.02). Adopted. |
| Book size (D3) | **Worked.** 10 pairs beat 26 net of costs: the ranking carries information and the tail pairs only add turnover. |
| News filter (C7a) | Mixed alone; **worked inside the 10-pair book** (+0.29). Firm-specific jumps on volume don't converge (Engelberg–Gao–Jagannathan). |
| OU-optimal entries (F1) | **Failed.** Lower thresholds double the trades, and costs eat them. |
| Peer confirmation (C5) | No effect. |
| Meta-label model (C7b) | +0.04: within noise and not worth a model. |
| Correlation clusters (E1) | **Failed** (0.54). Sectors are a better prior for pairs than formation-window correlation. |
| Breadth book, overnight vs intraday | Its edge is **all intraday** (the overnight leg loses: Lou–Polk–Skouras). |
| Breadth book, A–L volume conditioning | Works, with a failing control. Together these take the breadth book to TRAIN net 1.75, but **it stays dead after 2021**, so the family stays closed. |

## 3. How much to believe it

**For.**
- Each FINAL component has an economic reason, not just a fitted number:
  - a divergence at the close partly reverts in the next opening auction;
  - the top-ranked pairs carry the edge;
  - divergences driven by news are repricings, not noise.
- Every component passed both TRAIN halves.
- The two reads after 2021 rank the variants in the same order as TRAIN.
- The DSR is high even after charging for 291 trials.

**Against.**
- **No clean out-of-sample test exists.** 2022–25 was read before this round, and the fresh window has 9 trades (Sharpe SE ≈ 1.4).
- **Concentration:** single books range from 0.39 to 1.40, so the result depends on running all 6 staggered books.
- **The fill is a proxy.** √(open·close) is not a real VWAP, and futures had no pre-open auction before Dec 2023.
- **Capital:** at ₹15 lakh minimum per futures contract, ~₹3 crore per book and ~₹18 crore for six.
- **Survivorship:** the universe is today's tickers, filtered point in time by turnover (ADR-0019). That isn't fully survivor-free.
- **After 2021 it is still modest:** 0.33 is far below TRAIN. The market got more competitive, as the breadth book showed sharply.

**What would change the conclusion.**
1. Intraday (minute) data to price the real VWAP fill.
2. A survivor-free universe with delisted names.
3. Forward paper trading of FINAL, frozen as of 2026-12-04. That needs about 2–3 years before a Sharpe near 1 can be told apart from zero.

## 4. The user's target, honestly

| target | status |
|---|---|
| Sharpe ≥ 1.5 without costs | Met on TRAIN by FINAL (**gross 1.79**: 1.75 in 2016–18, 1.84 in 2019–21) and by the breadth book (gross 2.6). Not shown out of sample. |
| Sharpe ≥ 1.2 with costs | Met on TRAIN by FINAL (1.42). After 2021, 0.33 (contaminated) and 1.31 (fresh, 9 trades). |

The best realistic estimate of FINAL's forward Sharpe sits somewhere between the post-2021 read and the deflated TRAIN figure: probably **0.4–0.9 net**. That is clearly better than the round-1 book, but short of the target until forward data says otherwise.
