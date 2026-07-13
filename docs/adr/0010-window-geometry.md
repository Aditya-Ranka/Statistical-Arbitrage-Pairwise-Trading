# ADR-0010 — Window geometry: T=3 m rejected, F=6 m supported but unadopted

**Context.** Baseline geometry is F12/T6 (12-month formation, 6-month trading).
Two levers were swept: a shorter *trading* window (caps how long a runaway can
bleed) and a shorter *formation* window (fresher hedge ratios).

**Decision.** Keep **F12/T6** at `v1.0-paper`. T=3 m is rejected outright;
F=6 m is recorded as supported-but-unadopted (a v2 candidate pending a fresh
hold-out).

**Protocol / Evidence.** 5-config sweep, TRAIN to decide, TEST to confirm
`[from project log — sweep artifacts not preserved]`:
- **F12/T3:** TRAIN Sharpe rockets 0.82 → 1.59 (cum 72.7%) but TEST collapses
  to −0.01 / −0.8% — the textbook overfit trap. It also failed its own purpose:
  runaway losses were unchanged (≈ −23.7) because halving the window doubles
  windows and therefore *re-entries* into the same diverging spreads; and 2×
  turnover is hostile to any future cost accounting.
- **F6/T6:** improves both splits on identical test dates — TRAIN Sharpe 0.91,
  TEST Sharpe 1.10, TEST hit 71%, TEST maxDD −4.9% (vs −8.4%); cost is a worse
  TRAIN maxDD (−15.2%).
- Discipline note: TEST was read across all 5 configs, partially burning the
  hold-out for window questions (ADR-0003) — hence F6 is *supported*, not
  adopted.

**Status.** T=3 m REJECTED; F=6 m PARKED (supported, unadopted).

**Mechanism / lesson.** No global window change touches the runaway tail: a
shorter T trades smaller-loss-per-runaway against more-runaways-from-re-entry —
a wash. The tail needs a **per-trade** time/no-progress exit, not different
window geometry. Separately: fresher formation fits genuinely help the winners
(F6), and a huge TRAIN improvement with a TEST collapse (T3) is the signature
of fitting the development set.
