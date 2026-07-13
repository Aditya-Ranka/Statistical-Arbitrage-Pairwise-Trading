# ADR-0003 — Sealed TRAIN/TEST split at 2022-01-01

**Context.** Walk-forward backtests are still tunable into overfit: every
parameter chosen after seeing full-period results is in-sample. The study needed
an out-of-sample protocol that one researcher could actually adhere to.

**Decision.** Split by *trading-window start date* at `TRAIN_END = 2022-01-01`:
12 TRAIN windows (develop/tune) and 8 sealed TEST windows. Tune on TRAIN only
(`pairs/tune.py` structurally evaluates only the train split); read TEST once
per adopted change. Headline OOS check: the **profitable-trade hit rate** with
its binomial standard error (n = 343 TEST trades gives ±2.6 pp) — trade-level
counts carry a clean error bar where a 4-year Sharpe does not. `run.py` prints
TRAIN/TEST/FULL side by side plus a plain-language verdict.

**Protocol / Evidence.** Recomputed at `v1.0-paper`: TRAIN hit 68.31% vs TEST
66.18% (−2.1 pp, within ±2.6 pp) → the edge generalizes; TEST Sharpe 0.96 vs
TRAIN 0.82. Methodological color: an early scare ("returns decay OOS") on the
short 2022–23 test set disappeared when END_DATE was extended and TEST grew to
343 trades — it was a small-sample artifact, which is exactly why the binomial
SE is printed next to the hit rate.

**Status.** ADOPTED (protocol).

**Mechanism / lesson.** The hold-out only works while it is scarce. Two
recorded violations — the window-geometry sweep (ADR-0010) and the Kalman A/B
sweeps (ADR-0011) each read TEST multiple times — mean those results are
labelled descriptive, not confirmatory, and any adoption of kalman-A or F=6m
requires a *fresh* hold-out (post-2026 data). Burned hold-outs are logged, not
laundered.
