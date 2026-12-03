# ADR-0027 — Final validation of the adopted configuration

**Adopted config** (`pairs/config.py` defaults, 2026-12-03): lag 1 (0016), gross-exposure
basis (0017), shortable-direction gate + PIT top-200 universe (0019), costs 17/8 bps + rolls
(0020), EWMA equilibrium level hl 40 with β frozen (0018), SSD+crossings ranking (0026).
Everything else as v1.0. Reproduce v1.0-paper with the overrides in
`research/final_validation.py::V10`.

## 1. The single TEST read (`python -m pairs.run`)

| | TRAIN | TEST | FULL |
|---|---|---|---|
| Sharpe | 0.74 | **0.24** (0.15 before the tie-break fix) | 0.56 |
| annualized | 2.39% | 0.58% | 1.67% |
| max drawdown | −2.95% | −4.44% | −4.44% |
| hit rate (net) | 68.9% | 64.5% | 67.2% |
| trades | 498 | 310 | 808 |

The edge does **not** hold up out of sample at a useful level.
(A first read gave TEST 0.15: the crossings rank broke ties by input-list order, so
`pairs.run` and the research harness nominated slightly different pairs. Fixed — ties now go
to SSD — and the TRAIN decisions were made on the harness, which already sorted by SSD.
That ±0.09 swing from a tie-break is itself a fragility signal.)
**This fix was made after reading TEST and moved TEST up**, so report TEST as **0.15–0.24**.
Together with the attribution below (seven more configs on TEST), TEST is now spent: it can
inform no further decision. Only Jun–Nov 2026 and later data is clean.

Statistical scale: the standard error of an annualized Sharpe is ~0.41 on 6 years (TRAIN),
~0.50 on 4 years (TEST) and ~1.4 on 6 months. TRAIN 0.74 vs TEST 0.24 is ~0.8 standard errors
of the difference: neither a significant decay nor evidence of an edge.

## 2. Where TEST was lost (`research/test_attribution.py`, diagnostic, post-decision)

| cumulative step | TEST Sharpe | ann |
|---|---|---|
| lag-1 baseline (ADR-0016, matches its recorded 0.83) | 0.829 | 4.91% |
| + gross basis | 0.752 | 2.61% |
| + shortable gate | 0.510 | 1.30% |
| + costs 17/8 | 0.186 | 0.45% |
| + PIT top 200 | 0.046 | 0.10% |
| + EWMA level | −0.091 | −0.33% |
| + SSD+crossings (ADOPTED) | 0.236 | 0.58% |

Almost all of the decline is the **realism corrections** (basis, shorting, costs, PIT), which
were not choices: they describe what the strategy would actually have earned. The two
levers net to roughly zero on TEST (−0.14 then +0.33), versus +0.51 on TRAIN — they did not
clearly generalize, though they did not destroy value either.

## 3. Deflated Sharpe (Bailey & López de Prado 2014)

(Robust to the trial count: DSR is 0.49–0.56 for N = 100–214, using all trials or net-of-cost
trials only, and only 0.68 at N = 30.)

TRAIN daily returns of the adopted config, N = 214 trials (134 rows of the improvement-test
grids + ~80 earlier ADR configs), skew 2.27, kurtosis 43:

- PSR vs 0: **0.97**
- expected max Sharpe of 214 null trials: 0.73 (annualized)
- **DSR: 0.51** — after the search that produced it, the TRAIN Sharpe of 0.74 is no better
  than the best of 214 coin-flips would look. (N is rough; the trial Sharpes are correlated,
  so the effective N is smaller and this is somewhat conservative.)

## 4. Fresh hold-out (never seen; formation 2025-05-29 → 2026-05-29, trade → 2026-12-01)

| config | Sharpe | ann | maxDD | trades |
|---|---|---|---|---|
| v1.0-paper settings | 0.270 | 1.69% | −5.61% | 49 |
| lag-1 baseline | 0.010 | −0.18% | −5.89% | 49 |
| **ADOPTED** | **0.581** | 2.17% | −1.78% | 38 |

One six-month window and 38 trades: the standard error of a 6-month Sharpe is ~1.4, so this
is consistent with anything from "no edge" to "good". The adopted config had the smallest
drawdown and halved forced closes (23.7% vs 49%), which is the mechanism the EWMA level was
meant to deliver — that part replicates.

## Not modelled (see improvements-review.md)

- Futures carry/basis on the short leg (understates P&L) and risk-free interest on idle capital.
- Short-term capital gains tax; margin and mark-to-market cash.
- Lot sizes: minimum stock-futures contract ₹15 lakh (SEBI, Nov 2024), so a 26-pair book needs
  several crore of gross exposure.
- A cap on pairs per stock: four Bank of Baroda pairs across the 25 Oct 2017 PSU
  recapitalisation made ~13% of TRAIN net P&L on one day.
- Winners shrank in TEST (average take-profit +2.8% → +1.8%) while force-close losses stayed at
  ~−5%: the edge per trade decayed, it is not just more failures.

## Conclusion

After realistic execution, shorting, costs and universe, this GGR/RLF pairs strategy on NSE
large caps earns roughly 0.5–2% a year *over cash* at Sharpe ~0.2–0.7 depending on the period,
and is not distinguishable from selection luck (DSR 0.5).

*Correction (review, 2026-12-03):* an earlier version said this was "below the ~6.8% Indian
risk-free rate". That compared the wrong things — excess-return note: the model's P&L is close to an *excess* return — idle committed capital would earn ~rf in cash, and the futures short earns the futures premium (~rf on its notional), which spot returns leave out. So compare the Sharpe (rf = 0 on this P&L) with zero, not the annual return with the ~6.8% rf (improvements-review.md, Critical risk 1). Futures carry is not yet modelled.
It is a sound, honest research artefact, not a deployable strategy. The levers that did
replicate *mechanically* (fewer runaway force-closes from the EWMA level) are the useful
lessons; the next step that could change the verdict is breadth (Avellaneda–Lee residual
reversion across the whole universe, `improvements.md` B-section), not more tuning here.
