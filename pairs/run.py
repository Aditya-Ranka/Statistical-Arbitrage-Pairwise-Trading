"""End-to-end orchestration: load data -> walk forward -> Stage A -> Stage B ->
trade nominated pairs -> aggregate -> write outputs and print a summary.

Results are split into a TRAIN (development) period and a SEALED TEST (out-of-sample)
period at config.TRAIN_END, and reported separately. The headline check is whether
the PROFITABLE-TRADE HIT RATE holds up on the test set.

Run from the project root:
    python -m pairs.run
"""
from __future__ import annotations

import json

import matplotlib
matplotlib.use("Agg")              # headless backend (no display needed)
import matplotlib.pyplot as plt
import pandas as pd

from . import backtest as bt
from . import config as cfg
from . import data as datamod
from . import metrics as met
from . import selection as sel
from . import signal as sig
from . import universe as uni


def _split_of(trade_start) -> str:
    """TRAIN if the trading window starts before TRAIN_END, else TEST (hold-out)."""
    return "test" if pd.Timestamp(trade_start) >= pd.Timestamp(cfg.TRAIN_END) else "train"


def run():
    cfg.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    universe = uni.load_universe()
    tickers = universe["ticker"].tolist()
    print(f"[1/5] Loading adjusted prices: {len(tickers)} tickers, "
          f"{cfg.START_DATE} -> {cfg.END_DATE}")
    prices = datamod.load_prices(tickers, cfg.START_DATE, cfg.END_DATE)

    windows = bt.make_windows(prices.index)
    n_test = sum(_split_of(ts) == "test" for _, _, ts, _ in windows)
    print(f"[2/5] {len(windows)} walk-forward windows "
          f"(formation {cfg.FORMATION_M}m / trade {cfg.TRADING_M}m); "
          f"split at {cfg.TRAIN_END} -> {len(windows) - n_test} train / {n_test} test")
    print("[3/5] Funnel per window: candidates -> cointegrated -> verified -> nominated -> traded")

    all_trades = []
    all_diags = []
    # daily portfolio returns kept per capital-measure and per split
    daily = {"committed": {"train": [], "test": []},
             "employed": {"train": [], "test": []}}

    for w, (fs, fe, ts, te) in enumerate(windows, 1):
        split = _split_of(ts)
        fprices = prices[(prices.index >= fs) & (prices.index < fe)]
        tprices = prices[(prices.index >= ts) & (prices.index < te)]
        if len(fprices) < 60 or len(tprices) < 10:
            continue

        elig = uni.eligible_tickers(fprices, tprices, universe)
        candidates = uni.candidate_pairs(elig, universe)

        fits = sel.select(fprices, candidates)
        for fit in fits:
            sig.verify(fit)

        verified = [f for f in fits if f.verified]
        verified.sort(key=lambda f: f.ssd)             # RLF: rank by least SSD
        nominated = verified[:cfg.N_PAIRS]
        nominated_ids = set(id(f) for f in nominated)

        # diagnostics: one row per candidate considered (the full funnel)
        for f in fits:
            is_nom = id(f) in nominated_ids
            all_diags.append({
                "window": w, "split": split,
                "trade_start": ts.date(), "trade_end": te.date(),
                "pair": f"{f.t_i}-{f.t_j}", "sector": f.sector,
                "coint_p": f.coint_p, "beta": f.beta, "ssd": f.ssd,
                "adf_p": f.adf_p, "half_life": f.half_life,
                "n_crossings": f.n_crossings, "hurst": f.hurst,
                "beta_drift": f.beta_drift,
                "cointegrated": f.cointegrated, "verified": f.verified,
                "nominated": is_nom,
                "decision": "nominated" if is_nom else (f.reject_reason or "not_top_n"),
            })

        # trade the nominated pairs
        pnl_cols = {}
        traded_count = 0
        for f in nominated:
            trades, daily_pnl = bt.trade_pair(f, fprices, tprices)
            trades = bt.apply_costs(trades)
            pnl_cols[f"{f.t_i}-{f.t_j}"] = daily_pnl
            if len(trades) > 0:
                traded_count += 1
            for tr in trades:
                row = vars(tr).copy()
                row["split"] = split
                all_trades.append(row)

        n_nom = len(nominated)
        n_coint = sum(f.cointegrated for f in fits)
        print(f"  win {w:>2} [{split:<5}] {ts.date()}->{te.date()}: "
              f"cand={len(candidates):>4} coint={n_coint:>3} "
              f"verified={len(verified):>3} nominated={n_nom:>2} traded={traded_count:>2}")

        if n_nom == 0:
            continue

        row_sum = pd.DataFrame(pnl_cols).fillna(0.0).sum(axis=1)
        daily["committed"][split].append(row_sum / n_nom)
        daily["employed"][split].append(row_sum / traded_count if traded_count > 0 else row_sum * 0.0)

    # -------------------------------------------------------------- aggregate
    trades_df = pd.DataFrame(all_trades, columns=bt.TRADE_COLUMNS) if all_trades \
        else pd.DataFrame(columns=bt.TRADE_COLUMNS)
    diags_df = pd.DataFrame(all_diags)

    def _series(parts):
        return pd.concat(parts).sort_index() if parts else pd.Series(dtype=float)

    def _summ(measure, split):
        parts = daily[measure][split] if split != "full" \
            else daily[measure]["train"] + daily[measure]["test"]
        s = _series(parts)
        tdf = trades_df if split == "full" else trades_df[trades_df["split"] == split]
        pairs = tdf["pair"].nunique() if len(tdf) else 0
        return met.summarize(s, tdf, pairs, f"{measure}-{split}")

    summaries = {}                 # summaries[measure][split] = (dict, equity)
    for measure in ("committed", "employed"):
        summaries[measure] = {sp: _summ(measure, sp) for sp in ("train", "test", "full")}

    def hit_rate(split):
        tdf = trades_df if split == "full" else trades_df[trades_df["split"] == split]
        return float((tdf["gross_return"] > 0).mean()) if len(tdf) else 0.0

    # -------------------------------------------------------------- write outputs
    print("[4/5] Writing outputs/ ...")
    trades_df.to_csv(cfg.OUTPUT_DIR / "trades.csv", index=False)
    diags_df.to_csv(cfg.OUTPUT_DIR / "pair_diagnostics.csv", index=False)

    com_full_eq = summaries["committed"]["full"][1]
    emp_full_eq = summaries["employed"]["full"][1]
    com_full_eq.to_frame("committed_equity").to_csv(cfg.OUTPUT_DIR / "equity_curve.csv")
    _plot_equity(com_full_eq, emp_full_eq)

    summary = {
        "provisional_gross_no_costs": True,
        "out_of_sample": {
            "train_end": cfg.TRAIN_END,
            "note": "TEST is the sealed hold-out; tune on TRAIN only and read TEST once.",
            "hit_rate_train": hit_rate("train"),
            "hit_rate_test": hit_rate("test"),
        },
        "config": {
            "universe_size": len(tickers),
            "date_range": [cfg.START_DATE, cfg.END_DATE],
            "formation_m": cfg.FORMATION_M, "trading_m": cfg.TRADING_M,
            "coint_alpha": cfg.COINT_ALPHA, "adf_alpha": cfg.ADF_ALPHA,
            "entry": cfg.ENTRY, "exit_tp": cfg.EXIT_TP, "stop_loss": cfg.STOP_LOSS,
            "hl_min": cfg.HL_MIN, "hl_max": cfg.HL_MAX, "n_pairs": cfg.N_PAIRS,
            "min_price": cfg.MIN_PRICE,
            "signal_mode": cfg.SIGNAL_MODE,
            "kalman_delta": cfg.KALMAN_DELTA, "roll_window": cfg.ROLL_WINDOW,
        },
        "train": {m: summaries[m]["train"][0] for m in ("committed", "employed")},
        "test": {m: summaries[m]["test"][0] for m in ("committed", "employed")},
        "full": {m: summaries[m]["full"][0] for m in ("committed", "employed")},
    }
    with open(cfg.OUTPUT_DIR / "summary.json", "w") as fh:
        json.dump(summary, fh, indent=2, default=str)

    print("[5/5] Done.\n")
    _print_oos(summaries, diags_df, trades_df, hit_rate)


def _plot_equity(com_eq, emp_eq):
    plt.figure(figsize=(10, 5))
    if len(com_eq):
        plt.plot(com_eq.index, com_eq.values, label="Committed capital")
    if len(emp_eq):
        plt.plot(emp_eq.index, emp_eq.values, label="Employed capital", alpha=0.7)
    plt.axhline(1.0, color="gray", lw=0.8, ls="--")
    split = pd.Timestamp(cfg.TRAIN_END)
    plt.axvline(split, color="crimson", lw=1.2, ls=":")
    ymax = max(com_eq.max() if len(com_eq) else 1.0, emp_eq.max() if len(emp_eq) else 1.0)
    plt.text(split, ymax, "  TEST (out-of-sample) ->", color="crimson",
             va="top", ha="left", fontsize=9)
    plt.title("Pairs trading: cumulative gross return (NO costs, provisional)")
    plt.xlabel("Date")
    plt.ylabel("Equity (x initial)")
    plt.legend()
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
    plt.savefig(cfg.OUTPUT_DIR / "equity_curve.png", dpi=120)
    plt.close()


def _print_oos(summaries, diags, trades_df, hit_rate):
    com, emp = summaries["committed"], summaries["employed"]

    def pct(x):
        return f"{x * 100:6.2f}%"

    print("=" * 66)
    print("  OUT-OF-SAMPLE VALIDATION  (GROSS -- no costs, no taxes)")
    print("=" * 66)
    if cfg.SIGNAL_MODE == "kalman_a":
        print(f"  Signal: KALMAN-A innovation z=e/sqrt(Q)  (delta={cfg.KALMAN_DELTA})")
    elif cfg.SIGNAL_MODE == "kalman_b":
        print(f"  Signal: KALMAN-B live hedge ratio + rolling z "
              f"(delta={cfg.KALMAN_DELTA}, roll_window={cfg.ROLL_WINDOW})")
    else:
        print("  Signal: STATIC frozen hedge ratio (formation OLS)")
    print(f"  Exit policy: EXIT_TP={cfg.EXIT_TP}  STOP_LOSS={cfg.STOP_LOSS}  (ENTRY={cfg.ENTRY})")
    print(f"  Split at {cfg.TRAIN_END}:  TRAIN = develop/tune   TEST = sealed hold-out")
    if len(diags):
        for sp in ("train", "test"):
            d = diags[diags["split"] == sp]
            if not len(d):
                continue
            # exact walk-forward trading span for this split + actual traded date range
            w0, w1, nwin = d["trade_start"].min(), d["trade_end"].max(), d["window"].nunique()
            period = f"    {sp.upper():<5} {w0} -> {w1}  ({nwin} windows)"
            t = trades_df[trades_df["split"] == sp] if len(trades_df) else trades_df
            if len(t):
                o = pd.Timestamp(t["open_date"].min()).date()
                c = pd.Timestamp(t["close_date"].max()).date()
                period += f"  | traded {o} -> {c}"
            print(period)
            line = (f"          funnel: candidates {len(d):>4} -> cointegrated "
                    f"{int(d['cointegrated'].sum()):>3} -> nominated {int(d['nominated'].sum()):>3}")
            if len(t):
                mix = t["exit_reason"].value_counts().to_dict()
                line += "  | exits: " + ", ".join(f"{k}={v}" for k, v in mix.items())
            print(line)
    print("-" * 66)
    print(f"  {'metric':<24}{'TRAIN':>13}{'TEST':>13}{'FULL':>13}")
    print("-" * 66)

    # headline: profitable-trade hit rate
    print(f"  {'PROFITABLE HIT RATE':<24}"
          f"{pct(hit_rate('train')):>13}{pct(hit_rate('test')):>13}{pct(hit_rate('full')):>13}   <-- key")
    print(f"  {'total trades':<24}"
          f"{com['train'][0]['total_trades']:>13}{com['test'][0]['total_trades']:>13}"
          f"{com['full'][0]['total_trades']:>13}")
    print(f"  {'avg holding days':<24}"
          f"{com['train'][0]['avg_holding_days']:>13.1f}{com['test'][0]['avg_holding_days']:>13.1f}"
          f"{com['full'][0]['avg_holding_days']:>13.1f}")

    for measure, tag in (("committed", "committed capital"), ("employed", "employed capital")):
        s = summaries[measure]
        print(f"  --- {tag} " + "-" * (66 - 8 - len(tag)))
        for label, key, is_pct in (
            ("cumulative return", "cumulative_return", True),
            ("annualized return", "annualized_return", True),
            ("Sharpe (rf=0)", "sharpe", False),
            ("max drawdown", "max_drawdown", True),
        ):
            tr, ts_, fu = s["train"][0][key], s["test"][0][key], s["full"][0][key]
            if is_pct:
                print(f"  {label:<24}{pct(tr):>13}{pct(ts_):>13}{pct(fu):>13}")
            else:
                print(f"  {label:<24}{tr:>13.2f}{ts_:>13.2f}{fu:>13.2f}")

    print("=" * 66)
    test_n = com["test"][0]["total_trades"]
    _verdict(hit_rate("train"), hit_rate("test"), test_n)
    print("=" * 66)
    print("  outputs/: trades.csv (with split col), pair_diagnostics.csv, equity_curve.*")
    print("=" * 66)


def _verdict(train_hr, test_hr, test_n):
    change = test_hr - train_hr                      # +ve => improved out-of-sample
    # binomial standard error of the test hit rate -- small samples have a wide band
    se = (test_hr * (1 - test_hr) / test_n) ** 0.5 if test_n > 0 else 0.0
    print(f"  TEST hit rate {test_hr * 100:.1f}% +/- {se * 100:.1f}pp (n={test_n} trades); "
          f"change vs TRAIN {change * 100:+.1f}pp")
    if test_hr >= 0.55 and change >= -0.05:
        print("  => holds up out-of-sample (edge generalizes; magnitude may still decay).")
    elif test_hr >= 0.50 and change >= -0.10:
        print("  => partially holds; some decay (watch costs & regime).")
    else:
        print("  => degrades out-of-sample (likely overfit / regime-dependent).")


if __name__ == "__main__":
    run()
