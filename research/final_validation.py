"""Final validation of the adopted configuration (improvements.md A6).

1. Deflated Sharpe ratio (Bailey & Lopez de Prado 2014) of the adopted config's TRAIN daily
   returns, with N = every configuration evaluated on TRAIN during the improvement tests
   (rows of outputs/improvement_tests/*.csv) plus the configurations recorded in the ADRs.
2. Fresh hold-out: one walk-forward window never seen before -- formation 2025-06..2026-05,
   trading 2026-06-01..2026-12-01 -- downloaded fresh. Read ONCE. Compared against the
   v1.0-paper settings and the lag-1 baseline on the same window, for context only (the
   decision was already made on TRAIN).

    uv run --project ~/quant python -m research.final_validation
"""
from __future__ import annotations

import glob
import json

import numpy as np
import pandas as pd
from scipy.stats import kurtosis, norm, skew

from pairs import config as cfg
from pairs import data as datamod
from pairs import universe as uni
from research import harness as H

OUT = cfg.ROOT / "outputs" / "improvement_tests"
ADR_TRIALS = 80          # configs evaluated before this round (ADR-0004..0016 grids/sweeps), rough
V10 = dict(EXECUTION_LAG=0, RETURN_BASIS="leg", REQUIRE_SHORTABLE=False, COST_CASH_BPS=0.0,
           COST_FUT_BPS=0.0, Z_LEVEL="formation", RANK_BY="ssd", PIT_TURNOVER_TOP_N=0)
LAG1 = dict(V10, EXECUTION_LAG=1)


def deflated_sharpe(daily, trial_sharpes_ann, n_trials):
    r = daily.fillna(0.0).values
    T = len(r)
    sr = r.mean() / r.std(ddof=1)                                   # per-period
    var_sr = np.var(np.asarray(trial_sharpes_ann) / np.sqrt(cfg.TRADING_DAYS_PER_YEAR), ddof=1)
    g = 0.5772156649
    sr0 = np.sqrt(var_sr) * ((1 - g) * norm.ppf(1 - 1 / n_trials) + g * norm.ppf(1 - 1 / (n_trials * np.e)))
    sk, ku = skew(r), kurtosis(r, fisher=False)
    z = (sr - sr0) * np.sqrt(T - 1) / np.sqrt(1 - sk * sr + (ku - 1) / 4 * sr ** 2)
    return {"sharpe_ann": sr * np.sqrt(cfg.TRADING_DAYS_PER_YEAR),
            "expected_max_sharpe_ann_under_null": sr0 * np.sqrt(cfg.TRADING_DAYS_PER_YEAR),
            "n_trials": n_trials, "T": T, "skew": sk, "kurtosis": ku, "DSR": float(norm.cdf(z)),
            "PSR_vs_0": float(norm.cdf(sr * np.sqrt(T - 1) / np.sqrt(1 - sk * sr + (ku - 1) / 4 * sr ** 2)))}


def main():
    # ---- 1. deflated Sharpe on TRAIN
    P = H.prepare(splits=("train",))
    m, _, daily = H.evaluate(P, "train")
    sharpes = []
    for f in glob.glob(str(OUT / "t[0-9]*.csv")):   # TRAIN test grids only (not test_attribution.csv)
        df = pd.read_csv(f)
        if "sharpe" in df:
            sharpes += df["sharpe"].dropna().tolist()
    n = len(sharpes) + ADR_TRIALS
    dsr = deflated_sharpe(daily, sharpes, n)
    print("TRAIN adopted:", {k: round(v, 4) if isinstance(v, float) else v for k, v in m.items()})
    print("Deflated Sharpe:", {k: round(v, 4) if isinstance(v, float) else v for k, v in dsr.items()})

    # ---- 2. fresh hold-out window
    universe = uni.load_universe()
    tickers = universe["ticker"].tolist()
    # first bar must be on or before 2026-06-01 - 12m so that the 6-month trade window ends
    # on or before the last bar (2026-12-01); make_windows starts at the first trading day.
    start, end = "2025-05-29", "2026-12-02"
    prices = datamod.load_prices(tickers, start, end)
    volumes = datamod.load_volumes(tickers, start, end)
    rows = []
    for label, kv in (("v1.0-paper settings", V10), ("lag-1 baseline", LAG1), ("ADOPTED", {})):
        with H.overrides(START_DATE=start, END_DATE=end, **kv):
            Pf = H.prepare(splits=("test",), prices=prices, volumes=volumes, universe=universe)
            mf, tf, _ = H.evaluate(Pf, "test")
        span = (str(Pf[0]["trade_start"].date()) if Pf else "n/a")
        rows.append({"config": label, "window_start": span, **mf})
    df, txt = H.table(rows)
    print("\nFRESH HOLD-OUT (read once):\n" + txt)
    df.to_csv(OUT / "final_fresh_holdout.csv", index=False)
    json.dump({"train": m, "dsr": dsr}, open(OUT / "final_dsr.json", "w"), indent=2, default=float)


if __name__ == "__main__":
    main()
