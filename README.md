# Cointegration-Selected, Time-Series-Verified Pairs Trading

A minimal but methodologically correct equity **pairs-trading backtest**. It
**selects** pairs by cointegration and **verifies** each trading signal with a
time-series mean-reversion check before allowing it to trade. Results are
**provisional and GROSS** — no transaction costs, market impact, short-borrow, or
taxes (those are deferred; the hook is wired but no-op).

> Methodological authorities (only these two):
> - **Krauss (2015)**, *Statistical Arbitrage Pairs Trading Strategies: Review and Outlook* — taxonomy. We use its **cointegration approach** for *selection* and its **time series approach** for *signal verification*. (Per Do et al. as quoted in Krauss, the spread is defined on **log prices**.)
> - **Rad, Low & Faff (2016)**, *Profitability of Pairs Trading Strategies* — implementation mechanics: 12-month formation / 6-month trading windows, two-step Engle–Granger selection, spread `= X2 − β·X1`, normalized-spread ±2σ trigger, and return-on-capital accounting.
>
> The distance and copula methods from RLF are **not** implemented here.

Study guides for both papers are in [`docs/`](docs/).

---

## The two-stage method

**Stage A — Selection by cointegration** (`selection.py`). Within each formation
window, for every **same-sector** candidate pair, run the **two-step Engle–Granger**
test (`statsmodels.tsa.stattools.coint`, which uses the correct MacKinnon critical
values for an *estimated-residual* null). Keep only pairs with `p < COINT_ALPHA`.
Estimate `β, α` via OLS on log prices; the **spread** is the OLS residual.

**Stage B — Signal verification by mean-reversion** (`signal.py`). For each
cointegrated pair confirm the spread is genuinely tradeable:
1. **ADF** stationarity (`p < ADF_ALPHA`).
2. **Half-life** of mean reversion from an AR(1)/Ornstein–Uhlenbeck fit
   (`half_life = −ln 2 / λ`). Keep only pairs with `HL_MIN < half_life < HL_MAX`
   (a spread reverting slower than the trading window can't round-trip).

Verified pairs are ranked by **SSD** (RLF tie-break) and the top `N_PAIRS` are
**nominated** to trade.

**The funnel:** `candidates → cointegrated → verified → nominated → traded`
(visible in `outputs/pair_diagnostics.csv`).

---

## Install & run

```bash
pip install -r requirements.txt          # pandas, numpy, statsmodels, yfinance, matplotlib, pyarrow
python -m pairs.run                       # run from the project root
```

First run downloads daily adjusted-close data from yfinance and caches it to
`data/cache/` as parquet; later runs reuse the cache. It prints a summary table and
writes four artifacts to `outputs/`.

To change the market, edit `data/universe.csv` (e.g. swap NSE `*.NS` tickers for
US tickers) and the dates in `pairs/config.py`. Everything is config-driven.

---

## Configuration (`pairs/config.py`)

| Parameter | Default | Meaning |
|---|---|---|
| `START_DATE`, `END_DATE` | 2015-01-01 … 2024-12-31 | Study date range |
| `TRAIN_END` | 2022-01-01 | Hold-out split: windows trading before this = TRAIN, the rest = sealed TEST |
| `FORMATION_M` / `TRADING_M` | 12 / 6 | Formation / trading window length (months); `TRADING_M` is also the walk-forward step |
| `MIN_PRICE` | 5.0 | Drop stocks trading below this in formation |
| `MIN_DOLLAR_VOLUME` | 0.0 | Optional liquidity floor (off) |
| `USE_MARKETCAP_PROXY` | False | Fallback price proxy if no adjusted close (imperfect) |
| `COINT_ALPHA` | 0.05 | Engle–Granger p-value threshold (Stage A) |
| `N_PAIRS` | 20 | Max pairs nominated per window (committed-capital slots) |
| `ADF_ALPHA` | 0.05 | ADF p-value threshold on spread (Stage B) |
| `HL_MIN` / `HL_MAX` | 1 / 126 | Half-life band in trading days (Stage B) |
| `ENTRY` | 2.0 | Open when `|z| ≥ ENTRY` |
| `EXIT_TP` | 0.0 | Take-profit level (signed): `<0` = exit band/early, `0` = at the mean, `>0` = overshoot |
| `STOP_LOSS` | 0.0 | Stop-loss `|z|` level; `0` = off (e.g. `3.0` caps "diverge-and-never-converge" trades) |

No lookahead: `β, α, μe, σe` and the half-life are estimated on the **formation
window only** and applied frozen to the trading window.

### Out-of-sample validation

Two layers of OOS protection:
1. **Walk-forward** (always on): each trading window is out-of-sample relative to the
   formation window that produced its parameters.
2. **Sealed hold-out** (`TRAIN_END`): windows before `TRAIN_END` are the **TRAIN**
   (development) set; everything after is the **TEST** set. Results are reported
   separately for TRAIN / TEST / FULL, with the **profitable-trade hit rate** as the
   headline check. **Discipline:** tune parameters on TRAIN only and read TEST *once* —
   tweaking anything after looking at TEST burns the hold-out.

The printed verdict reports the TEST hit rate with a binomial standard error (small
test samples have a wide band) and the change vs TRAIN. A hit rate that holds within
sampling error means the per-trade edge generalizes — though the return *magnitude*
can still decay (and these figures are gross of costs).

---

## Outputs (`outputs/`)

- **`trades.csv`** — per-trade log: pair, sector, direction, open/close dates, entry/exit z, β, holding days, gross return, and **`split`** (train/test).
- **`pair_diagnostics.csv`** — every candidate considered: split, coint p-value, β, SSD, ADF p, half-life, and pass/fail decision (the full funnel).
- **`equity_curve.csv`** + **`equity_curve.png`** — cumulative committed-capital (and employed) gross return, with the TRAIN/TEST boundary marked.
- **`summary.json`** + printed table — profitable hit rate, cumulative & annualized return, Sharpe (rf=0), max drawdown, total trades, avg holding days, reported separately for **TRAIN / TEST / FULL** and for **committed** vs **employed** capital.

**Committed vs employed capital (RLF).** *Committed* = sum of nominated-pair returns
÷ number nominated (counts idle slots → conservative). *Employed* = sum ÷ number of
pairs that actually opened ≥1 trade.

---

## Known caveats

- **GROSS only.** No costs/taxes yet — returns are upper bounds. `apply_costs()` in
  `backtest.py` is a wired no-op for later.
- **Per-trade return** is the log-spread change summed over the trade (RLF eq. 4–5),
  a clean approximation for a β-weighted market-neutral $1 pair.
- **Multiple testing.** Many pairs are cointegration-tested per window; some
  "cointegrated" pairs are false positives. No familywise/FDR correction yet
  (deferred). The same-sector screen and Stage-B verification mitigate this.
- **yfinance data** quality varies; tickers lacking full history in a window are
  dropped by the eligibility rules.

---

## Roadmap (deferred — not built)

- Transaction costs, market impact, short-borrow, **taxes** (populate `apply_costs`).
- RLF overlapping monthly portfolios (6 concurrent books).
- Copula and distance methods.
- Johansen / multivariate cointegration; Kalman-filter dynamic hedge ratio.
- Multiple-testing correction (FDR) across the candidate set.
