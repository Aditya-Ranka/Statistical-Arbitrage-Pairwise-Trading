# FACTS.md — verified-numbers ledger

Every number that appears in `paper/OUTLINE.md`, recomputed from pipeline outputs at
tag **`v1.0-paper`** (commit `970e9c1`, branch `paper`). Kalman-A numbers come from a
worktree run of `kalman-filter-research @ a695076` (never merged). Regenerate every
value with `python3 paper/make_assets.py`; the machine-readable copy of most rows is
`outputs/paper_cache/facts_computed.json` (referenced below as `facts:<key>`).

Legend for the last column: **YES** = matches the prior claim in the outline/project
log; **~** = same conclusion, different exact value (see `DISCREPANCIES.md`);
**UNVERIFIED** = `[from project log — unverified]`, raw artifacts no longer exist;
**UNVERIFIABLE** = `[unverifiable from current outputs]`.

## Baseline results (Outline §4, Abstract, Table 2)

| Claim | Recomputed value | Source (file + command/script) | Matches prior claim? |
|---|---|---|---|
| FULL gross Sharpe 0.87 | 0.87 | `outputs/summary.json` full.committed.sharpe | YES |
| FULL hit rate 67.5% | 67.49% | `outputs/trades.csv`, `gross_return > 0` mean | YES |
| FULL annualized return ~5.8% | 5.77% (committed), 5.88% (employed) | `outputs/summary.json` | YES |
| FULL max drawdown ~−9% | −9.19% | `outputs/summary.json` full.committed.max_drawdown | YES |
| Total trades 892 | 892 | `outputs/trades.csv` row count | YES |
| TRAIN Sharpe / hit / ann / maxDD | 0.82 / 68.31% / 5.74% / −9.19% (549 trades, 42.1 d held) | `paper/tables/tab2_performance.csv` | YES |
| TEST Sharpe / hit / ann / maxDD | 0.96 / 66.18% / 5.81% / −8.36% (343 trades, 45.9 d held) | `paper/tables/tab2_performance.csv` | YES |
| TEST hit change vs TRAIN | −2.1 pp, binomial SE ±2.6 pp (n=343) → "holds up out-of-sample" | `pairs/run.py` verdict block, rerun 2026-07-13 | YES |
| FULL cumulative return | 73.27% committed / 75.05% employed | `outputs/summary.json` | YES |
| Universe-expansion payoff (Sharpe 0.69→0.87, maxDD −24%→−9%) | 0.87 / −9.19% recomputed; 0.69 / −24% are pre-expansion values, not reproducible at v1.0-paper | project log (64-name universe) | UNVERIFIED (left side) |
| Gross 5.8% vs Indian risk-free ~6.8% | 5.77% recomputed; 6.8% is an external market datum, not in outputs | RBI/T-bill yield, external | 5.77% YES; 6.8% UNVERIFIABLE from outputs |

## Design parameters (Outline §3, Table 1)

| Claim | Recomputed value | Source | Matches prior claim? |
|---|---|---|---|
| 243 NSE names, 24 sectors | 243 tickers, 24 sectors | `data/universe.csv` nunique | YES |
| Study range 2015-01 → 2026-05 | 2015-01-01..2026-05-31 | `pairs/config.py` START/END_DATE | YES |
| 20 windows, 12 TRAIN / 8 TEST | 20 / 12 / 8 | `outputs/pair_diagnostics.csv` window×split nunique | YES |
| 12 m formation / 6 m trading, split 2022-01-01 | as claimed | `pairs/config.py` | YES |
| ENTRY 2.0, EXIT_TP −0.5, stop-loss off, N_PAIRS 26, HL band (1, 126), EG/ADF α 0.05, min price Rs 5 | as claimed | `pairs/config.py` via `make_tab1` | YES |
| Four names dropped for unusable Yahoo feeds; BSE (.BO) build failed the completeness screen | narrative, not recomputable from current outputs | project log | UNVERIFIED |
| Re-arm gate (no re-entry until |z| < ENTRY) | present in code | `pairs/backtest.py:140-151` | YES |
| Exit reason logged per trade | `exit_reason` column | `pairs/backtest.py` TRADE_COLUMNS | YES |

## Loss anatomy (Outline §5; `facts:*`)

| Claim | Recomputed value | Source | Matches prior claim? |
|---|---|---|---|
| Net book Σ log-PnL +14.9 | +14.87 | `facts:net_total_log_pnl` | YES |
| 506 take-profit exits, 100% win, +48.7 | 506 / 100.0% / +48.74 | `facts:by_exit_reason.take_profit` | YES |
| "~290 force-closes at 0% win, −36.5" (outline §5.1 wording) | force-closes are 386 (24.9% win, −33.88); the **290 runaways** within them are 0% win, −36.53 | `facts:by_exit_reason.force_close`, `facts:runaways` | ~ (outline conflates; see DISCREPANCIES #1) |
| Runaway definition | force_close AND direction·(exit_z−entry_z) < 0; alternative def (force_close AND loss) gives the identical 290 trades | `facts:runaway_definition` | YES (count) |
| Non-runaway force-closes +2.7 | 96 trades, all profitable, +2.65 | `facts:force_close_non_runaway` | YES |
| Runaways invisible at entry: normal entry z | median entry \|z\|: runaways 2.27 vs winners 2.21 | `facts:runaways/winners.median_entry_abs_z` | YES |
| Half-lives identical: 6.78 vs 6.61 d | 6.60 (runaways) vs 6.38 (winners) | `facts:*.median_half_life` | ~ (see DISCREPANCIES #3) |
| Runaways persist: median 78 days open | 78.0 (winners: 19.0) | `facts:runaways.median_days_held` | YES |
| Trades under 40 days win 76–93% | aggregate < 40 d: 86.5% (n=503); per-bin 93.2 / 90.4 / 81.6 / **67.2**% | `facts:win_rate_under_40d`, `facts:winrate_by_holding_bin` | ~ (see DISCREPANCIES #4) |
| Worst 5% of trades = −100% of net PnL; worst 10% = −159% | −102.0% / −159.9% | `facts:tail` | YES |
| Counterfactual: removing runaways lifts PnL ~2–3× | naive removal: Σ = +51.40 = **3.46×** actual | `facts:counterfactual_no_runaways` | ~ (see DISCREPANCIES #2) |
| Case-study runaway (fig3) | M&MFIN.NS–RECLTD.NS, window from 2023-07-01; long spread entered 2023-07-27 at z=−2.56, force-closed 2023-12-29 at z=−16.82, 104 bars, log-return −0.76. Criterion: force-closed ∧ bottom-decile PnL ∧ adverse move, max \|exit_z−entry_z\| | `facts:fig3_case_study` | n/a (new, programmatic) |

## What does not work (Outline §6, Table 3)

| Claim | Recomputed value | Source | Matches prior claim? |
|---|---|---|---|
| Stop-loss fires on 50–82% of trades, collapses returns | SL=3.0: fires 67.8%, TRAIN ann 5.35%→1.74%, Sharpe 0.76→0.50; SL=2.5: fires 81.6%, Sharpe 0.55 (grid at v1.0-paper config, EXIT_TP=0 baseline) | `outputs/paper_cache/exit_grid.csv` | ~ (prior % from v1 universe; see DISCREPANCIES #5) |
| EXIT_TP=−0.5 adopted on TRAIN | TRAIN Sharpe 0.763→0.822, force-close share 51.2%→42.6%, hold 49.9→42.1 d vs exit-at-mean | `outputs/paper_cache/exit_grid.csv` | ~ (prior values from v1 universe; see DISCREPANCIES #5) |
| Fragility filters: Spearman \|ρ\| ≤ 0.13 vs future pair PnL | ρ = +0.079 (crossings), −0.109 (Hurst), −0.050 (beta-drift); n=510 nominations | `facts:fragility_spearman_vs_pair_pnl` (diagnostics from `kalman-filter-research @ a695076`; selection verified identical to baseline) | YES |
| Half-lives all 3–14 d, HL filter never binds | nominated HL: min 2.96, p5–p95 4.20–10.06, median 6.62, max 20.36 d (n=520); 5 ≥ 15 d, 0 ≥ 21 d; HL_MAX=126 never binds | `facts:half_life_all_nominated_range` | YES |
| T=3 m: TRAIN Sharpe 1.59, TEST ≈ 0 | not reproducible from current outputs | project log (window sweep, 2026-07-06) | UNVERIFIED |
| N_PAIRS=50: cum 57%→44%, Sharpe 0.56→0.46 | not reproducible (v1 64-name universe) | project log | UNVERIFIED |
| Kalman B: TEST Sharpe 0.42 vs 0.96, hit 53% vs 66% | not rerun for this paper (would need a second worktree run in mode B) | project log (2026-07-10) | UNVERIFIED |
| Inverse-vol: vol dispersion ~1.8×, max weight 1.64×, effective slots ≈24.5/26 | median p90/p10 = 1.81×, max weight 1.64× equal, effective slots 24.5 of 26 (20 windows) | `facts:inverse_vol_diagnostic` | YES |

## Kalman-A (Outline §7.1, Figure 5, Table 4) — descriptive, TEST consumed by A/B sweeps

All from the worktree rerun `[kalman-filter-research @ a695076]`, same price cache.

| Claim | Recomputed value | Source | Matches prior claim? |
|---|---|---|---|
| FULL Sharpe 1.09 vs 0.87 | 1.09 vs 0.87 | worktree + baseline `summary.json` | YES |
| maxDD −3.5% vs −8.4% | **TEST**: −3.54% vs −8.36% ✓; **FULL**: −10.67% vs −9.19% (kalman_a worse on FULL) | both `summary.json` | YES for TEST; scope caveat (DISCREPANCIES #6) |
| Force-closes 386 → ~98 | 386 → 98 | both `trades.csv` | YES |
| Holds ~18 d vs ~44 d | 18.0 vs 43.6 | both `trades.csv` holding_days mean | ~ (prior said 18.7; DISCREPANCIES #7) |
| Lower absolute return (ann ~5.1% vs 5.8%) | 5.06% vs 5.77%; cum 62.21% vs 73.27% | both `summary.json` | YES |
| FULL hit 70.4% vs 67.5%; 814 vs 892 trades | 70.39% vs 67.49%; 814 vs 892 | both `trades.csv` | YES |
| TEST Sharpe 1.05 vs 0.96 | 1.05 vs 0.96 | both `summary.json` | YES |

## Promising directions & hurdle (Outline §7.2, §8)

| Claim | Recomputed value | Source | Matches prior claim? |
|---|---|---|---|
| F=6 m: TRAIN Sharpe 0.91, TEST 1.10, hit 71%, maxDD −4.9% | not reproducible from current outputs (needs a FORMATION_M=6 rerun) | project log (window sweep) | UNVERIFIED |
| §8: "the one costed run halved the edge" and any net-of-cost figures | no cost run exists in this repo; `apply_costs` is a no-op at v1.0-paper | — | UNVERIFIABLE from current outputs (see HANDOFF §4) |
| §8: gross 5.8% < risk-free ~6.8% | 5.77% recomputed; 6.8% external datum | see Baseline section | 5.77% YES |
