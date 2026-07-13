# `pairs/config.py` — central configuration

**Purpose.** Every tunable parameter and path in one module; logic modules import
from here so there are no magic numbers anywhere else. Deterministic given the
same cached data.

**Key groups.**

| Group | Parameters | Notes |
|---|---|---|
| Paths | `ROOT`, `DATA_DIR`, `CACHE_DIR`, `OUTPUT_DIR`, `UNIVERSE_CSV` | outputs and cache are gitignored |
| Study range | `START_DATE=2015-01-01`, `END_DATE=2026-05-31` | 20 walk-forward windows |
| Hold-out | `TRAIN_END=2022-01-01` | trading windows starting on/after this date are the sealed TEST set ([ADR-0003](../adr/0003-sealed-train-test-split.md)) |
| Windows | `FORMATION_M=12`, `TRADING_M=6` | non-overlapping; geometry sweep in [ADR-0010](../adr/0010-window-geometry.md) |
| Eligibility | `MIN_PRICE=5.0`, `MIN_TURNOVER=0.0` (off) | per-window completeness screen lives in `universe.py` |
| Stage A | `COINT_ALPHA=0.05`, `N_PAIRS=26` | cap tuned on TRAIN ([ADR-0006](../adr/0006-n-pairs-cap.md)) |
| Stage B | `ADF_ALPHA=0.05`, `HL_MIN=1`, `HL_MAX=126` | half-life band; [ADR-0009](../adr/0009-half-life-tightening-rejected.md) |
| Trading rule | `ENTRY=2.0`, `EXIT_TP=-0.5`, `STOP_LOSS=0.0` | exit policy adopted on TRAIN ([ADR-0004](../adr/0004-exit-band.md), [ADR-0005](../adr/0005-stop-loss-rejected.md)) |
| Accounting | `TRADING_DAYS_PER_YEAR=252`, `RISK_FREE=0.0` | Sharpe uses rf = 0 |
| Data source | `PRICE_FIELD="Close"`, `AUTO_ADJUST=True` | split+dividend adjusted ([ADR-0002](../adr/0002-nse-over-bse.md)) |

**Design decisions.**
- Config is a plain module, not a file format — experiments are code-reviewable
  diffs, and `pairs/tune.py` can mutate `cfg.EXIT_TP`/`cfg.STOP_LOSS` in-process
  for the grid search.
- Comments in the file record *why* each adopted value was chosen and what the
  TRAIN grid showed, so the config is also a lab notebook.
- The research branch (`kalman-filter-research`) extends this file with
  `SIGNAL_MODE`, `KALMAN_DELTA`, `ROLL_WINDOW` and the fragility gates
  (`CROSS_MIN`, `HURST_MAX`, `BETA_DRIFT_MAX`), all default-off
  ([ADR-0008](../adr/0008-fragility-filters-rejected.md),
  [ADR-0011](../adr/0011-kalman-hedge-ratio.md)).
