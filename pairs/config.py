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
RANK_BY = "ssd_crossings"  # ADOPTED (ADR-0026). nomination order: "ssd" (RLF; v1.0-paper) | "ssd_crossings" (Do & Faff)
N_PAIRS = 26            # max pairs to NOMINATE per trading window (committed-capital slots)

# ---------------------------------------------------------------- Stage B: time-series verification
ADF_ALPHA = 0.05        # ADF p-value threshold on the spread
HL_MIN = 1.0            # reject half-life <= this (trading days) -- reverts implausibly fast / noise
HL_MAX = 126.0          # reject half-life >= this (~ one 6-month trading window) -- too slow to round-trip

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

# ---------------------------------------------------------------- execution timing
# Bars between the close that generates a signal and the close at which it is filled.
# 0 = decide and fill on the SAME close (v1.0-paper; optimistic -- the signal close carries
# bid-ask bounce). 1 = GGR (2006) one-day waiting rule: signal on day k, fill on day k+1.
# Applies to entries and exits alike. See docs/adr/0016-execution-lag.md.
EXECUTION_LAG = 1          # ADOPTED 2026-12-03 (ADR-0016); 0 reproduces v1.0-paper

# ---------------------------------------------------------------- volume gate (Avellaneda-Lee "trading time")
# A-L (2008) sec. 6 weight returns by <dV>/dV_t so that mean-reversion is measured in
# TRADING time: a move on heavy volume is damped ("we believe more a print that occurs on
# high volume and are less ready to bet against it"), a move on light volume is amplified.
#
# We do NOT port their eq. (20) literally. A-L re-fit every day on a fresh 60-day window
# whose cumulated residual always ends at zero, so weighting noise never accumulates. We
# freeze parameters for 6 months, and rebuilding the spread from volume-weighted increments
# over an 18-month span accumulates |vw_spread - spread| of ~4.1 sigma_e (median; 10.6 at
# p90) -- larger than ENTRY itself, i.e. pure noise. See docs/adr/0014-volume-gate.md.
#
# Instead we keep the A-L INTUITION as an entry gate: refuse to open a contrarian position
# on a day when either leg trades on abnormally heavy volume (a likely genuine repricing --
# the structural break that drives our loss tail). The spread, z, mu_e and sigma_e are
# untouched. Exits are never gated: once in, we still want out.
VW_VOL_WINDOW = 60      # trailing days for the "typical" volume <dV> (median; A-L's window)
VW_MAX_REL_VOL = 0.0    # block entry when max over legs of dV_t/<dV> exceeds this.
                        # 0.0 = OFF (inert -> reproduces the baseline exactly).
                        # e.g. 2.0 = refuse to open when a leg trades at 2x its typical volume.

# ---------------------------------------------------------------- exit-side stops (loss-tail management)
# The loss book is ~290 "runaway" force-closes: spread keeps diverging after entry
# (|exit_z| > |entry_z|), 0% win, ~100% of gross loss. They are INVISIBLE at entry and
# declare themselves only by PERSISTING (median 78 days open). A plain |z| stop-loss was
# rejected (ADR-0005): it can't tell a deep dip that reverts from one that trends away.
# These exits key on TIME / lack-of-progress instead, which can. All default 0 = OFF
# (inert -> baseline reproduces byte-identically). Tune on TRAIN. See docs/adr/0015.
EXIT_MAX_DAYS = 0        # force-close a position open longer than this many trading bars (0=off)
EXIT_NOPROG_DAYS = 0     # after this many bars, exit if |z| has NOT fallen below |entry_z|
                        # (the spread never began reverting) -- the "no-progress" stop (0=off)

# ---------------------------------------------------------------- regime exit (per-pair Markov switch)
# A 2-state Markov-switching AR(1) is fit on each pair's FORMATION spread (reverting vs
# broken/high-persistence state) and FROZEN, then the trading window is scored by the
# Hamilton FILTER (forward-only -> no lookahead). We exit when the filtered probability of
# the broken state crosses REGIME_EXIT_PROB. This is the per-pair regime model (NOT the
# market-wide HMM of Wong 2026 / Avellaneda-Lee: our runaways do not cluster in market
# crises -- chi2 p=0.54 -- so a market gate cannot target them). 0.0 = OFF. See docs/adr/0015.
REGIME_EXIT_PROB = 0.0   # exit when filtered P(broken regime) >= this (0=off; e.g. 0.8)

# ---------------------------------------------------------------- improvements.md levers (2026-12)
# Every lever below defaults to the value that reproduces the baseline before it was tested;
# adopted ones are changed here with their ADR number.
EXIT_MAX_HL_MULT = 0.0   # time stop at ceil(k * formation half-life) bars (0 = off; ADR-0021)
EXIT_CUSUM_H = 0.0       # exit when one-sided CUSUM of adverse OU innovations > H (0 = off; ADR-0022)
EXIT_CUSUM_K = 0.5       # CUSUM reference value (allowance per bar, in innovation sds)
EXIT_COOLDOWN = False    # after a management exit (time/hl/no-progress/cusum/regime) bar the
                         # pair for the rest of the window -- no re-entry into a broken pair (ADR-0021)
Z_SCALE = "formation"    # "formation" (frozen sigma_e) | "ewma" (scale tracks recent vol; ADR-0018)
Z_EWMA_HALFLIFE = 20     # bars, for Z_SCALE="ewma"
Z_SIGNAL = "spread"      # "spread" (z of the cointegrating spread) | "kalman_a" (innovation; ADR-0024)
KALMAN_DELTA = 1e-7      # Chan drift knob for Z_SIGNAL="kalman_a" (TRAIN-best in ADR-0011)
Z_LEVEL = "ewma"         # ADOPTED (ADR-0018). "formation" (frozen mu_e; v1.0-paper) | "ewma" (level tracks the spread; beta frozen)
Z_LEVEL_HALFLIFE = 40    # bars, for Z_LEVEL="ewma" (TRAIN plateau 20-60; ADR-0018)
RETURN_BASIS = "gross"   # ADOPTED (ADR-0017). "leg": Rs 1 in stock i + Rs |beta| in j (v1.0-paper) | "gross": pair = Rs 1 gross
COST_CASH_BPS = 17.0     # ADOPTED (ADR-0020). per side, cash (long) leg: STT 10 + stamp ~1 + fees/GST ~1 + slippage 5
COST_FUT_BPS = 8.0      # ADOPTED (ADR-0020). per side, futures (short) leg: STT ~2.5 avg + fees ~0.5 + slippage 5
FUT_ROLL_DAYS = 21       # short leg rolled every N bars at a futures round trip (needs costs on)
REQUIRE_SHORTABLE = True   # ADOPTED (ADR-0019). only open a direction if the leg to be shorted is in FNO_CSV
FNO_CSV = DATA_DIR / "fno_stocks.csv"
PIT_TURNOVER_TOP_N = 200 # ADOPTED (ADR-0019). keep the top N names by formation-window median turnover (0 = off; v1.0-paper)
WINDOW_OFFSET_M = 0      # shift the walk-forward grid by N months (overlapping books; ADR-0023)
BOOK_VOL_TARGET = 0.0    # annualized vol target for the whole book (0 = off; ADR-0025)
BOOK_VOL_LOOKBACK = 60   # bars of trailing book vol (lagged one bar)
BOOK_MAX_LEVERAGE = 2.0

# ---------------------------------------------------------------- accounting / annualization
TRADING_DAYS_PER_YEAR = 252
RISK_FREE = 0.0         # rf = 0 for Sharpe

# ---------------------------------------------------------------- data source
PRICE_FIELD = "Close"   # with AUTO_ADJUST=True this column is split+dividend adjusted
AUTO_ADJUST = True

# ---- Round 3 levers (ADR-0030). All default OFF.
FILL_AT_OPEN = False          # D1: fill at the next open (needs open prices passed in)
LONG_VIA_FUTURES = False      # D2: long leg via futures when it is an F&O name
NEWS_FILTER_SIGMA = 0.0       # C7a: skip divergences containing a one-day leg jump > k sigma ...
NEWS_FILTER_RELVOL = 2.0      #      ... on relative volume > this (0 = ignore volume)
NEWS_LOOKBACK = 3             #      days of the divergence inspected
PEER_CONFIRM = False          # C5: require the divergence to show against sector peers too
