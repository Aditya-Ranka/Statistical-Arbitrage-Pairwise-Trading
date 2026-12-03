# ADR-0015 — Regime-aware exits: Markov spread-regime REJECTED, time stop promising

**Context.** The loss book is ~290 "runaway" force-closes (spread keeps diverging after
entry, |exit_z| > |entry_z|, 0% win, ~100% of gross loss). They are invisible at entry and
declare themselves only by persisting (median 78 days open); a plain |z| stop-loss was
rejected (ADR-0005) because it cannot tell a deep dip that reverts from one that trends
away. Prompted by Wong (2026, "ARCANA", `docs/study-guide-...`) and asked to "make a Markov
model to detect regime change and exit the trade," we tested regime-aware exits.

**Decision.** Built three config-gated, default-off exit levers and adjudicated on TRAIN
(ADR-0003 intact; TEST not read). **The per-pair Markov regime exit is REJECTED.** A simple
**time stop is promising on TRAIN and awaits a TEST read.** All levers kept inert
(`EXIT_MAX_DAYS = EXIT_NOPROG_DAYS = 0`, `REGIME_EXIT_PROB = 0.0`), baseline byte-identical.

**Two regime concepts, and why we did not copy the paper.** ARCANA's HMM is *market-wide*
(3-state Bull/Neutral/Crisis on SPY), used to scale book size. Our runaways **do not cluster
in market-crisis regimes** — runaway rate is flat across a universe-vol proxy (calm 34.5%,
crisis 31.1%, elevated 34.1%, normal 29.3%; chi-square p=0.54), and crisis periods carry our
*highest* mean return (consistent with RLF "cointegration best in turbulence"). A market gate
would cut good trades and miss the tail. So we modelled the regime of each **spread** instead:
a 2-state Markov-switching AR(1) (`pairs/regime.py`), fit on formation, filtered forward on
the trading window (Hamilton filter → no lookahead).

**Diagnostic that set expectations** (549 TRAIN trades, day-20 checkpoint, AUC for flagging a
runaway among still-open trades): |z|-level 0.829, divergence-progress 0.822, **spread
persistence (regime signal) 0.673**. The regime signal is real but dominated by simply
measuring divergence — a warning the Markov route was the weaker lever.

**TRAIN P&L** (committed capital, EXIT_TP=−0.5):

| config | Sharpe | ann | book_pnl | runaway_pnl | trades |
|---|---|---|---|---|---|
| baseline | 0.822 | 5.74% | +8.9 | −23.7 | 549 |
| **time 60d** | **0.987** | **6.57%** | **+10.1** | −10.0 | 650 |
| time 40d | 0.909 | 5.63% | +8.7 | −3.9 | 737 |
| noprog 20d | 1.047 | 5.70% | +8.7 | −1.9 | 839 |
| **regime P≥.90** | **0.598** | 1.19% | **+1.8** | −0.4 | **1324** |
| regime P≥.80 | 0.381 | 0.69% | +1.1 | −0.2 | 1341 |
| noprog30 + regime.8 | 0.384 | 0.69% | +1.1 | −0.1 | 1345 |

**Why the Markov exit fails.** The formation spread is mean-reverting by construction (passed
ADF + half-life), so the MS-AR cannot identify a distinct "broken" state from formation data:
the two fitted state variances come out near-equal (0.87 vs 0.84) and both AR coefficients
near zero. The filtered broken-probability is therefore near-constant noise (~0.63 mean) that
crosses any threshold constantly — the exit fires almost immediately and re-enters forever
(**trades 2.4× baseline**), zeroing the runaways only by killing every winner too. It is the
ADR-0005 stop-loss failure mode, amplified. No threshold rescues it; the signal is empty.

**Status.** Markov spread-regime exit REJECTED (supported, unadopted, default off). Time stop
and no-progress stop retained default-off pending a TEST read (owner's call — reading TEST
burns the hold-out; the T3 window sweep is the cautionary precedent, ADR-0010, where a TRAIN
Sharpe spike collapsed out-of-sample).

**Mechanism / lesson.**
1. **A regime model is only as good as its state identifiability.** Fitting two states on
   data that contains only one (a reverting spread) yields a noise detector, not a break
   detector. The right test was P&L, and it exposed this where the AUC diagnostic only hinted.
2. **The simple time stop is what the notes predicted and the data supports.** 60 days lifts
   Sharpe *and* book P&L (not just volatility) at modest turnover — the most cost-robust of
   the winners (the 839-/1300-trade variants will bleed to the unbuilt cost layer).
3. **The tail is real but not cheaply removable.** The idealized "cut all runaways → book
   +32.6" is unreachable: any time/progress rule force-closes winners and spawns re-entry
   runaways, so the achievable gain (+1.2 book, +0.16 Sharpe on TRAIN) is modest, not
   transformative. Consistent with de-cointegration being a genuine OOS structural break that
   no in-trade rule fully anticipates.
