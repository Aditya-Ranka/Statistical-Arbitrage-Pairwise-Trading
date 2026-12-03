# ADR-0016 — Execution lag: same-close fills overstate the edge by ~20%

**Context.** `backtest.trade_pair` computed z from day k's close and filled on that same
close. That assumes you can trade at exactly the print you just used to decide — the
optimism Gatev, Goetzmann & Rouwenhorst (2006) addressed with a one-day waiting rule
(closing-price signals are inflated by bid-ask bounce). Flagged as A1 in `improvements.md`
during the project-wide audit; it is a realism correction, not a lever.

**Decision.** Added `EXECUTION_LAG` (config, default **0** = v1.0-paper behaviour,
byte-identical): fills on day k act on the signal observed on day k−lag, for entries and
exits alike; the volume gate and regime exit read the signal date. Trades record fill
dates. Whether to make lag 1 the default is the owner's call (it changes every reported
number, including the paper's).

**Protocol / Evidence.** TRAIN only (TEST not read; ADR-0003 intact).
`research/test_01_execution_lag.py`; lag 0 asserted to reproduce TRAIN Sharpe 0.8217.

| lag | EXIT_TP | time stop | Sharpe | ann | maxDD | hit | trades |
|---|---|---|---|---|---|---|---|
| 0 | −0.5 | off | 0.822 | 5.74% | −9.19% | 68.3% | 549 |
| **1** | **−0.5** | **off** | **0.664** | **4.54%** | −8.98% | 67.5% | 548 |
| 2 | −0.5 | off | 0.475 | 3.12% | −8.13% | 65.3% | 547 |
| 0 | −0.5 | 60 d | 0.987 | 6.57% | −9.19% | 63.7% | 650 |
| 1 | −0.5 | 60 d | 0.824 | 5.38% | −9.08% | 63.0% | 649 |
| 1 | 0.0 | off | 0.560 | 3.82% | −9.55% | 64.4% | 491 |

**Status.** ADOPTED 2026-12-03: `EXECUTION_LAG = 1` is the new default baseline (owner's
decision). `EXECUTION_LAG = 0` reproduces v1.0-paper exactly; the paper's numbers belong to
that setting.

**New baseline (lag 1, `python -m pairs.run`; TEST read once for this adopted change, per
ADR-0003):**

| | TRAIN | TEST | FULL | (v1.0-paper FULL, lag 0) |
|---|---|---|---|---|
| hit rate | 67.52% | 65.69% | 66.82% | 67.49% |
| Sharpe | 0.66 | 0.83 | 0.72 | 0.87 |
| annualized | 4.54% | 4.91% | 4.69% | 5.77% |
| max drawdown | −8.98% | −9.01% | −9.01% | −9.19% |
| trades | 548 | 341 | 889 | 892 |

TEST hit rate 65.7% ± 2.6 pp vs TRAIN 67.5% (−1.8 pp, within error): the edge still holds
out-of-sample after the correction.

**Mechanism / lesson.**
1. **The edge is front-loaded.** A one-day delay costs 0.16 Sharpe and 1.2 pp/yr; a second
   day costs about the same again. If it were pure bid-ask bounce, the damage would stop at
   lag 1. A *steady* decline means a real part of the reversion happens in the first days
   after the divergence — being late forfeits it. Gross annualized at lag 1 (4.5%) is now
   further below the ~6.8% Indian risk-free rate. (Corrected later: that comparison is wrong — the
   model's P&L is close to an excess return; see ADR-0027 and improvements-review.md.)
2. **Earlier decisions survive the correction.** At lag 1 the exit band still beats
   exit-at-mean (0.664 vs 0.560) and the 60-day time stop still adds ~+0.16 Sharpe
   (0.664 → 0.824). Relative rankings are robust; levels are not.
3. **Next refinement (not done):** fill at the next day's *open* rather than its close — a
   realistic middle ground between lag 0 and lag 1, since signals computed after the close
   can be executed at the next open. Needs the Open field from the data layer.
