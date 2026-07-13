"""Central configuration.

Every tunable parameter and path lives here. Logic modules import from this file
so there are NO magic numbers in the logic. Change the market/universe/dates here
in one place. Deterministic given the same cached data.
"""
from __future__ import annotations

from pathlib import Path

# ---------------------------------------------------------------- paths
ROOT = Path(__file__).resolve().parent.parent          # project root
DATA_DIR = ROOT / "data"
CACHE_DIR = DATA_DIR / "cache"
OUTPUT_DIR = ROOT / "outputs"
UNIVERSE_CSV = DATA_DIR / "universe.csv"

# ---------------------------------------------------------------- study date range
START_DATE = "2015-01-01"
END_DATE = "2026-05-31"

# ---------------------------------------------------------------- out-of-sample hold-out split
# Walk-forward windows whose TRADING period starts BEFORE TRAIN_END form the TRAIN
# (development) set; everything from TRAIN_END onward is the SEALED TEST set.
# Discipline: tune all parameters on TRAIN only, then read the TEST result ONCE.
# If you tweak anything after looking at TEST, the hold-out is burned.
TRAIN_END = "2022-01-01"

# ---------------------------------------------------------------- walk-forward windows (calendar months)
FORMATION_M = 12        # formation period: estimate beta, mu_e, sigma_e, half-life here ONLY
TRADING_M = 6           # trading period length AND the walk-forward step (non-overlapping)

# ---------------------------------------------------------------- universe eligibility (RLF, simplified)
MIN_PRICE = 5.0         # drop any stock priced below this in the formation window (e.g. Rs 5)
MIN_TURNOVER = 0.0      # optional liquidity floor (Rs traded value/day); 0.0 = OFF for the first run
USE_MARKETCAP_PROXY = False  # fallback only; prefer corporate-action-adjusted close

# ---------------------------------------------------------------- Stage A: cointegration selection
COINT_ALPHA = 0.05      # Engle-Granger p-value threshold (MacKinnon, estimated-residual null)
N_PAIRS = 26            # max pairs to NOMINATE per trading window (committed-capital slots)

# ---------------------------------------------------------------- Stage B: time-series verification
ADF_ALPHA = 0.05        # ADF p-value threshold on the spread
HL_MIN = 1.0            # reject half-life <= this (trading days) -- reverts implausibly fast / noise
HL_MAX = 126.0          # reject half-life >= this (~ one 6-month trading window) -- too slow to round-trip

# ---------------------------------------------------------------- Stage B: fragility filters
# The entire loss book comes from pairs that DE-COINTEGRATE mid-trade (spread drifts
# one way, never reverts, force-closed at a big loss). These three formation-window
# statistics proxy how robustly mean-reverting a pair is; a fragile pair is rejected
# BEFORE nomination. All default OFF (inert -> reproduces the baseline) -- tune on
# TRAIN only, then read TEST once. See signal.mean_crossings / hurst / beta_drift.
CROSS_MIN = 0           # require >= this many mean-crossings in formation (0 = OFF)
HURST_MAX = 999.0       # require Hurst < this  (999 = OFF; ~0.5 keeps only mean-reverting)
BETA_DRIFT_MAX = 999.0  # require |b_1sthalf - b_2ndhalf|/|beta| < this (999 = OFF)

# ---------------------------------------------------------------- signal generation (hedge ratio)
# "static"  -- estimate alpha/beta ONCE by OLS on the formation window and freeze
#              them for the whole trading window (the original behaviour).
# "kalman"  -- re-estimate [alpha_t, beta_t] EVERY day with a Kalman filter (random
#              walk), so the hedge ratio stays fresh instead of going stale. The
#              live spread is z-scored against a trailing ROLL_WINDOW (the frozen
#              formation mu_e/sigma_e are mis-calibrated once beta moves). See
#              pairs/kalman.py. Default "static" reproduces the baseline exactly.
# KALMAN FINDINGS (2026-07-10), both opt-in; default stays "static":
#  * kalman_A (innovation z=e/sqrt(Q)): a modest OOS *improvement* in RISK-ADJUSTED
#    terms. TRAIN delta-sweep peaks ~1e-7 and it GENERALIZES: vs static, TEST
#    Sharpe 1.05 vs 0.96, hit 68.4% vs 66.2%, maxDD -3.5% vs -8.4% (the innovation
#    self-truncates the de-cointegration tail). Cost: shorter ~18d holds leave
#    capital idle more, so absolute/committed return is LOWER (full ann 5.1% vs
#    5.8%) -- worse against a fixed return hurdle unless levered/redeployed. Not
#    adopted pending a fresh hold-out (TEST now used).
#  * kalman_B (live-beta spread + rolling z): NEGATIVE. TRAIN peak at 1e-7 (Sharpe
#    0.93) did NOT generalize (TEST Sharpe 0.42 vs 0.96, hit 53% vs 66%). The
#    frozen formation beta IS the Engle-Granger cointegrating vector; random-
#    walking it breaks stationarity (delta>=1e-5 collapses it). Its only durable
#    effect is the rolling-mean acting as a blunt soft-stop on runaways.
# See kalman.py / backtest._trade_pair_kalman.
SIGNAL_MODE = "static"  # "static" | "kalman_a" (innovation z=e/sqrt(Q)) | "kalman_b" (live-beta + rolling z)
KALMAN_DELTA = 1e-7     # Chan drift knob W=delta/(1-delta)*I; TRAIN-best for both A (OOS+) and B (OOS-)
ROLL_WINDOW = 60        # trailing days for the rolling mean/std that standardizes the live spread

# ---------------------------------------------------------------- trading rule (RLF, gross)
ENTRY = 2.0             # open a position when |z| >= ENTRY  (z<=-2 -> long spread, z>=+2 -> short)

# Exit policy (in z units). A long-spread position is entered at z <= -ENTRY and
# profits as z rises back toward 0. A position closes on the FIRST trigger below,
# otherwise it is force-closed at the end of the trading window.
#
#  (a)+(c) TAKE-PROFIT at a signed target EXIT_TP (measured on the mean side):
#            long  closes when  z >= EXIT_TP ;   short closes when  z <= -EXIT_TP
#          EXIT_TP =  0.0 -> exit exactly at the mean            (original behaviour)
#          EXIT_TP = -0.5 -> (a) EXIT BAND: take profit BEFORE the mean -> shorter holds,
#                            more completed round-trips, slightly less profit per trade
#          EXIT_TP = +0.5 -> (c) OVERSHOOT: hold until the spread crosses PAST the mean
#                            -> aims to capture mean-reversion overshoot
#  (b) STOP-LOSS at |z| = STOP_LOSS  (0.0 = disabled; set > ENTRY, e.g. 3.0):
#            long  closes when  z <= -STOP_LOSS ;  short closes when  z >= +STOP_LOSS
#          caps the fat left tail of "diverge and never converge" trades.
#
# Defaults below reproduce the original exit-at-the-mean behaviour (the feature is
# inert until you change these). Tune on TRAIN only.
EXIT_TP = -0.5         # take-profit band: exit ~0.5 sigma BEFORE the mean (chosen on TRAIN
                       # via pairs.tune: best hit rate / fewest unconverged / fastest turnover,
                       # Sharpe tied within noise vs exit-at-mean)
STOP_LOSS = 0.0        # OFF: TRAIN grid showed any stop fires on 50-82% of trades and cuts
                       # return ~6.3% -> <2% (stop-loss conflicts with mean reversion)

# ---------------------------------------------------------------- accounting / annualization
TRADING_DAYS_PER_YEAR = 252
RISK_FREE = 0.0         # rf = 0 for Sharpe

# ---------------------------------------------------------------- data source
PRICE_FIELD = "Close"   # with AUTO_ADJUST=True this column is split+dividend adjusted
AUTO_ADJUST = True
