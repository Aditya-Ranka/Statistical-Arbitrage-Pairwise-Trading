# DISCREPANCIES.md — every mismatch found, both values, suspected cause

Rule 2 of the brief: discrepancies are flagged, never resolved silently. Neither value
is "picked" here; the paper's author decides, with the recomputed value always
available via `python3 paper/make_assets.py`.

## 1. Outline §5.1 conflates force-closes with runaways

- **Outline claim:** "~290 force-closes at 0% win, −36.5 summed log-PnL".
- **Recomputed:** 386 force-closes in total (24.9% win, Σ −33.88). The **runaway
  subset** of them is 290 trades at 0% win, Σ −36.53; the other 96 force-closes all
  ended profitable (+2.65).
- **Suspected cause:** the outline sentence merged two separate prior facts (386
  force-closes; 290 runaways). The underlying numbers each verify; the sentence
  needs rewording in §5.1.

## 2. Counterfactual multiple higher than the prior range

- **Prior claim (project log):** cutting runaways lifts summed PnL 14.9 → ~34–48
  (≈2.3–3.2×).
- **Recomputed:** naive removal of the 290 runaways gives Σ = +51.40 = 3.46× the
  actual +14.87.
- **Suspected cause:** the prior range was likely an adjusted estimate (assuming a
  time/divergence stop captures only part of each runaway's loss), whereas the
  recomputed figure removes runaway trades entirely — the theoretical ceiling. Both
  are "correct" for their own definition; the paper should state which one it uses
  (§5.3 says "~2–3×", which is the conservative reading).

## 3. Runaway vs winner half-life medians

- **Prior claim:** 6.78 (runaways) vs 6.61 (winners) days.
- **Recomputed:** 6.60 vs 6.38 days (join of `trades.csv` to nominated
  `pair_diagnostics.csv` rows by pair + trading window).
- **Suspected cause:** a different grouping in the original analysis (possibly all
  force-closes vs all take-profits, or a different pair→half-life join). The
  conclusion is unchanged — the distributions are statistically indistinguishable —
  but the exact medians differ; the paper should quote the recomputed pair.

## 4. "Trades under 40 days win 76–93%"

- **Prior claim:** 76–93% (per-bin range).
- **Recomputed:** per 10-day bins: 93.2% (0–10), 90.4% (10–20), 81.6% (20–30),
  **67.2%** (30–40); aggregate under 40 days: 86.5% (n=503).
- **Suspected cause:** different bin edges in the original analysis (the 30–40 bin
  dips below the quoted floor). Safest paper phrasing: "trades closed within 30
  days win 82–93%; all trades under 40 days win 86.5% in aggregate".

## 5. Exit-policy tuning numbers predate the universe expansion

- **Prior claims (project log, v1 64-name universe, N_PAIRS=20):** exit band Sharpe
  0.598→0.602, force-close share 53%→45%, holding 76→64 d; stop-loss fires on
  50–82% of trades, ann 6.3%→~2%.
- **Recomputed at v1.0-paper (243 names, N_PAIRS=26):** exit band Sharpe
  0.763→0.822, force-close 51.2%→42.6%, hold 49.9→42.1 d; stop-loss (3.0 / 2.5)
  fires on 67.8% / 81.6%, ann 5.35%→1.74% / 1.65%, Sharpe 0.76→0.50 / 0.55.
- **Suspected cause:** not an error — the original tuning was run before the
  universe expansion. Directions and mechanisms are identical; magnitudes belong to
  different configurations. The paper should cite the recomputed (current-universe)
  grid, which `make_assets.py` regenerates.

## 6. Kalman-A max-drawdown scope

- **Prior claim / outline §7.1:** "maxDD −3.5%" for kalman_a (vs −8.4% static).
- **Recomputed:** that is the **TEST**-period committed maxDD (−3.54% vs −8.36%).
  On the FULL period kalman_a's maxDD is **−10.67%, worse than static's −9.19%**
  (the damage sits in TRAIN, 2016 H2).
- **Suspected cause:** the prior discussion focused on TEST; quoted without scope it
  overstates kalman_a. §7.1 must label the −3.5% as TEST-only and ideally mention
  the FULL figure.

## 7. Kalman-A mean holding period

- **Prior claim:** ~18.7 days. **Recomputed:** 18.0 days (814 trades).
- **Suspected cause:** the prior figure predates the holding-days accounting fix
  (commit `bf73a80`) or was read from a slightly different sweep configuration.
  Immaterial to any conclusion.

## Non-discrepancies worth recording

- Both runaway definitions (force_close ∧ adverse move; force_close ∧ negative PnL)
  select the **identical 290 trades** — the runaway count is definition-robust.
- Inverse-vol diagnostic reproduced to two decimals (1.81× dispersion, 1.64× max
  weight, 24.5 effective slots).
- Tail concentration reproduced: worst 5% of trades = −102% of net PnL, worst 10% =
  −160%.
