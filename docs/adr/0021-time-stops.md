# ADR-0021 — Time-stop family with pair cool-down: superseded by the EWMA level

**Context.** ADR-0015 left a 60-day time stop "promising, TEST pending", and noted that
stops spawn re-entry runaways. improvements.md 16a–c added a **cool-down** (after a
management exit the pair is barred for the rest of the window, `EXIT_COOLDOWN`) and a
**half-life-scaled** stop (`EXIT_MAX_HL_MULT`).

**Evidence (TRAIN, net, on top of the adopted EWMA level, `t7`).** Baseline 0.759 Sharpe /
2.29% / book +3.54 / runaways −3.75.

| config | Sharpe | ann | book | runaway |
|---|---|---|---|---|
| time 60 | 0.780 | 2.32% | +3.58 | −1.87 |
| time 60 + cooldown | 0.769 | 2.21% | +3.40 | −1.28 |
| time 80 + cooldown | 0.777 | 2.32% | +3.57 | −1.99 |
| hl ×8 + cooldown | 0.835 | 2.33% | +3.58 | −0.80 |
| hl ×6 / ×10 + cooldown | 0.721 / 0.774 | | | |
| noprog 20/30/40 + cooldown | 0.264 / 0.605 / 0.725 | | | |

**Status.** NOT ADOPTED (inert, default off). Cool-down does what it should (runaway P&L
shrinks) but book P&L does not rise.

**Mechanism / lesson.** Once the level adapts (ADR-0018) the runaway book is already small
(−3.75 vs −9.65), so a time cap has little left to cut; the best variant (hl ×8) is a lone
peak with weaker neighbours (×6, ×10) — noise, not a plateau. The time stop's TRAIN gain in
ADR-0015 was real *for the frozen-level strategy* and is now subsumed.
