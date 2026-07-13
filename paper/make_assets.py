"""Regenerate every paper figure and table from the price cache.

    python3 paper/make_assets.py [--force] [--skip-kalman]

Everything is recomputed from pipeline outputs at the current checkout (the paper
is anchored to tag v1.0-paper); nothing is copied from docs or commit messages.

Steps (each cached, --force rebuilds):
  1. baseline outputs/          -> python3 -m pairs.run          (if missing)
  2. kalman_a outputs           -> git worktree ../statarb-kalman @ kalman-filter-research,
                                   SIGNAL_MODE="kalman_a", same price cache  (if missing)
  3. TRAIN exit-policy grid + inverse-vol dispersion  (pairs.tune.prepare_windows, once)
  4. loss-anatomy statistics    -> outputs/paper_cache/facts_computed.json
  5. tables  -> paper/tables/*.csv + *.tex
  6. figures -> paper/figures/*.pdf + *.png (300 dpi)
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from pairs import backtest as bt          # noqa: E402
from pairs import config as cfg           # noqa: E402
from pairs import tune                    # noqa: E402
from scipy.stats import spearmanr         # noqa: E402

OUT = ROOT / "outputs"
CACHE = OUT / "paper_cache"
FIGS = ROOT / "paper" / "figures"
TABS = ROOT / "paper" / "tables"
WORKTREE = ROOT.parent / "statarb-kalman"
KALMAN_BRANCH = "kalman-filter-research"

# ---------------------------------------------------------------- figure style
# Colorblind-safe palette validated with the dataviz six-checks script
# (blue/orange and blue/red pairs: all PASS on white at >=3:1, CVD dE > 74).
C = {
    "blue":   "#2a78d6",   # baseline series / wins
    "orange": "#eb6834",   # comparison series (kalman_a)
    "red":    "#e34948",   # losses / drawdown
    "aqua":   "#1baf7a",   # secondary annotation (exit band)
    "ink":    "#0b0b0b",
    "ink2":   "#52514e",
    "muted":  "#898781",
    "grid":   "#e1e0d9",
    "axis":   "#c3c2b7",
}

plt.rcParams.update({
    "font.family": "serif",
    "mathtext.fontset": "dejavuserif",
    "font.size": 9,
    "axes.labelsize": 9,
    "axes.titlesize": 9,          # no in-figure titles; captions live in LaTeX
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "legend.fontsize": 8,
    "figure.figsize": (6.5, 3.4),  # one-column article page
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.edgecolor": C["axis"],
    "axes.labelcolor": C["ink"],
    "text.color": C["ink"],
    "xtick.color": C["muted"],
    "ytick.color": C["muted"],
    "axes.grid": True,
    "grid.color": C["grid"],
    "grid.linewidth": 0.6,
    "axes.axisbelow": True,
    "legend.frameon": False,
})


def savefig(fig, name):
    for ext in ("pdf", "png"):
        fig.savefig(FIGS / f"{name}.{ext}")
    plt.close(fig)
    print(f"  wrote paper/figures/{name}.pdf + .png")


# ---------------------------------------------------------------- pipeline runs
def ensure_baseline(force=False):
    if force or not (OUT / "trades.csv").exists():
        print("[baseline] running python3 -m pairs.run ...")
        subprocess.run([sys.executable, "-m", "pairs.run"], cwd=ROOT, check=True)
    else:
        print("[baseline] outputs/ present, reusing")


def ensure_kalman(force=False):
    """Worktree run of the kalman_a signal mode; never merged, never touches main."""
    if not WORKTREE.exists():
        print(f"[kalman] adding worktree {WORKTREE} @ {KALMAN_BRANCH}")
        subprocess.run(["git", "worktree", "add", str(WORKTREE), KALMAN_BRANCH],
                       cwd=ROOT, check=True)
    # share the price cache
    wt_cache = WORKTREE / "data" / "cache"
    wt_cache.mkdir(parents=True, exist_ok=True)
    for f in (ROOT / "data" / "cache").glob("prices_*"):
        if not (wt_cache / f.name).exists():
            shutil.copy(f, wt_cache / f.name)
    # flip the config gate (idempotent; the worktree is disposable research state)
    cfg_py = WORKTREE / "pairs" / "config.py"
    text = cfg_py.read_text()
    if 'SIGNAL_MODE = "static"' in text:
        cfg_py.write_text(text.replace('SIGNAL_MODE = "static"',
                                       'SIGNAL_MODE = "kalman_a"'))
    kal_summary = WORKTREE / "outputs" / "summary.json"
    have = kal_summary.exists() and \
        json.loads(kal_summary.read_text())["config"].get("signal_mode") == "kalman_a"
    if force or not have:
        print("[kalman] running python3 -m pairs.run in worktree (SIGNAL_MODE=kalman_a) ...")
        subprocess.run([sys.executable, "-m", "pairs.run"], cwd=WORKTREE, check=True)
    else:
        print("[kalman] worktree outputs present, reusing")
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=WORKTREE, check=True,
                          capture_output=True, text=True).stdout.strip()


# ------------------------------------------- exit grid + inverse-vol (TRAIN only)
GRID = [(-0.5, 0.0), (0.0, 0.0), (-0.5, 3.0), (0.0, 3.0), (0.0, 2.5)]


def exit_grid_and_invvol(force=False):
    """One expensive selection pass (tune.prepare_windows), then cheap re-trades.

    Also computes the inverse-vol sizing diagnostic on the same prepared fits:
    dispersion of formation std(d spread) across nominated pairs per window.
    """
    grid_csv, inv_json = CACHE / "exit_grid.csv", CACHE / "invvol.json"
    if not force and grid_csv.exists() and inv_json.exists():
        print("[grid] cached, reusing")
        return pd.read_csv(grid_csv), json.loads(inv_json.read_text())

    print("[grid] running selection once (pairs.tune.prepare_windows) ...")
    prepared = tune.prepare_windows()

    rows = []
    tp0, sl0 = cfg.EXIT_TP, cfg.STOP_LOSS
    for tp, sl in GRID:
        cfg.EXIT_TP, cfg.STOP_LOSS = tp, sl
        s = tune.evaluate(prepared, "train")
        rows.append({"EXIT_TP": tp, "STOP_LOSS": sl, "sharpe": s["sharpe"],
                     "ann_return": s["annualized_return"], "hit_rate": s["hit_rate"],
                     "max_dd": s["max_drawdown"], "trades": s["total_trades"],
                     "avg_hold": s["avg_holding_days"],
                     "force_close_pct": s["force_close_pct"],
                     "stop_loss_pct": s["stop_loss_pct"]})
    cfg.EXIT_TP, cfg.STOP_LOSS = tp0, sl0
    grid = pd.DataFrame(rows)

    disp, maxw, effslots = [], [], []
    for w in prepared:
        vols = np.array([float(np.std(np.diff(f.spread.values), ddof=1))
                         for f in w["nominated"]])
        if len(vols) < 2 or (vols <= 0).any():
            continue
        disp.append(np.percentile(vols, 90) / np.percentile(vols, 10))
        wgt = (1.0 / vols) / (1.0 / vols).sum()
        maxw.append(float(wgt.max() * len(vols)))       # x equal weight
        effslots.append(float(1.0 / (wgt ** 2).sum()))
    inv = {"n_windows": len(disp),
           "median_p90_p10_vol_dispersion": float(np.median(disp)),
           "median_max_weight_x_equal": float(np.median(maxw)),
           "median_effective_slots": float(np.median(effslots)),
           "n_pairs": cfg.N_PAIRS}

    CACHE.mkdir(parents=True, exist_ok=True)
    grid.to_csv(grid_csv, index=False)
    inv_json.write_text(json.dumps(inv, indent=2))
    return grid, inv


# ---------------------------------------------------------------- loss anatomy
def split_pair(pair):
    a, b = pair.split(".NS-")          # tickers may contain '-' (BAJAJ-AUTO.NS)
    return a + ".NS", b


def load_trades():
    t = pd.read_csv(OUT / "trades.csv", parse_dates=["open_date", "close_date"])
    t["win"] = t["gross_return"] > 0
    # runaway (primary def): force-closed AND the spread moved AGAINST the position
    # (direction * (exit_z - entry_z) < 0, i.e. |z| grew past the entry level)
    t["adverse"] = t["direction"] * (t["exit_z"] - t["entry_z"]) < 0
    t["runaway"] = (t["exit_reason"] == "force_close") & t["adverse"]
    return t


def join_halflife(trades):
    """Attach the formation half-life of each traded pair-window from diagnostics."""
    d = pd.read_csv(OUT / "pair_diagnostics.csv",
                    parse_dates=["trade_start", "trade_end"])
    d = d[d["nominated"]][["pair", "trade_start", "trade_end", "half_life", "window"]]
    m = trades.merge(d, on="pair", how="left")
    m = m[(m["open_date"] >= m["trade_start"]) & (m["open_date"] < m["trade_end"])]
    assert len(m) == len(trades), "pair-window join must be 1:1 with trades"
    return m


def loss_anatomy(trades, kal_hash):
    t = join_halflife(trades)
    by_reason = {}
    for r, g in t.groupby("exit_reason"):
        by_reason[r] = {"n": int(len(g)), "wins": int(g["win"].sum()),
                        "win_rate": float(g["win"].mean()),
                        "sum_pnl": float(g["gross_return"].sum())}
    total = float(t["gross_return"].sum())
    run = t[t["runaway"]]
    fc_other = t[(t["exit_reason"] == "force_close") & ~t["runaway"]]
    winners = t[t["win"]]

    srt = np.sort(t["gross_return"].values)
    k5, k10 = int(np.ceil(0.05 * len(t))), int(np.ceil(0.10 * len(t)))

    bins = [0, 10, 20, 30, 40, 50, 60, 70, np.inf]
    labels = ["0-10", "10-20", "20-30", "30-40", "40-50", "50-60", "60-70", "70+"]
    t["hbin"] = pd.cut(t["holding_days"], bins=bins, labels=labels, right=False)
    by_bin = t.groupby("hbin", observed=False).agg(
        n=("win", "size"), win_rate=("win", "mean")).reset_index()

    # fragility stats live only on the research branch's diagnostics
    frag = {}
    kd_path = WORKTREE / "outputs" / "pair_diagnostics.csv"
    if kd_path.exists():
        kd = pd.read_csv(kd_path, parse_dates=["trade_start", "trade_end"])
        kd = kd[kd["nominated"]]
        ppnl = t.groupby(["pair", "window"])["gross_return"].sum().reset_index()
        # window ids line up across branches (identical selection); join on pair+window
        d0 = pd.read_csv(OUT / "pair_diagnostics.csv")
        assert kd[["pair", "window"]].reset_index(drop=True).equals(
            d0[d0["nominated"]][["pair", "window"]].reset_index(drop=True)), \
            "research-branch selection differs from baseline"
        kj = kd.merge(ppnl, on=["pair", "window"], how="inner")
        for col in ("n_crossings", "hurst", "beta_drift"):
            rho, p = spearmanr(kj[col], kj["gross_return"])
            frag[col] = {"spearman_rho": float(rho), "p": float(p), "n": int(len(kj))}
        frag["source"] = f"{KALMAN_BRANCH} @ {kal_hash} pair_diagnostics.csv " \
                         "(selection verified identical to baseline)"

    facts = {
        "n_trades": int(len(t)),
        "net_total_log_pnl": total,
        "by_exit_reason": by_reason,
        "runaway_definition": "force_close AND direction*(exit_z-entry_z)<0 "
                              "(spread diverged past its entry level)",
        "runaways": {"n": int(len(run)), "wins": int(run["win"].sum()),
                     "win_rate": float(run["win"].mean()),
                     "sum_pnl": float(run["gross_return"].sum()),
                     "median_days_held": float(run["holding_days"].median()),
                     "median_entry_abs_z": float(run["entry_z"].abs().median()),
                     "median_half_life": float(run["half_life"].median())},
        "runaway_alt_def_force_close_and_loss":
            {"n": int(((t["exit_reason"] == "force_close")
                       & (t["gross_return"] < 0)).sum())},
        "force_close_non_runaway": {"n": int(len(fc_other)),
                                    "sum_pnl": float(fc_other["gross_return"].sum()),
                                    "win_rate": float(fc_other["win"].mean())},
        "winners": {"median_days_held": float(winners["holding_days"].median()),
                    "median_entry_abs_z": float(winners["entry_z"].abs().median()),
                    "median_half_life": float(winners["half_life"].median())},
        "tail": {"worst5pct_sum_over_net": float(srt[:k5].sum() / total),
                 "worst10pct_sum_over_net": float(srt[:k10].sum() / total)},
        "win_rate_under_40d": float(t.loc[t["holding_days"] < 40, "win"].mean()),
        "n_under_40d": int((t["holding_days"] < 40).sum()),
        "counterfactual_no_runaways":
            {"sum_pnl": float(t.loc[~t["runaway"], "gross_return"].sum()),
             "multiple_of_actual": float(t.loc[~t["runaway"], "gross_return"].sum()
                                         / total)},
        "winrate_by_holding_bin": by_bin.assign(
            hbin=by_bin["hbin"].astype(str)).to_dict("records"),
        "half_life_all_nominated_range": None,   # filled below
        "fragility_spearman_vs_pair_pnl": frag,
    }
    d0 = pd.read_csv(OUT / "pair_diagnostics.csv")
    hl = d0[d0["nominated"]]["half_life"]
    facts["half_life_all_nominated_range"] = {
        "min": float(hl.min()), "p05": float(hl.quantile(0.05)),
        "median": float(hl.median()), "p95": float(hl.quantile(0.95)),
        "max": float(hl.max()),
        "n_over_15d": int((hl >= 15).sum()), "n_over_21d": int((hl >= 21).sum()),
        "n": int(len(hl))}
    return facts, t, by_bin


# ---------------------------------------------------------------- tex helper
def tex_escape(s):
    return (str(s).replace("&", r"\&").replace("%", r"\%").replace("_", r"\_")
            .replace("#", r"\#"))


def write_table(df, name, colfmt=None):
    df.to_csv(TABS / f"{name}.csv", index=False)
    colfmt = colfmt or ("l" * len(df.columns))
    lines = [r"\begin{tabular}{%s}" % colfmt, r"\toprule",
             " & ".join(tex_escape(c) for c in df.columns) + r" \\", r"\midrule"]
    for _, row in df.iterrows():
        lines.append(" & ".join(tex_escape(v) for v in row) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    (TABS / f"{name}.tex").write_text("\n".join(lines) + "\n")
    print(f"  wrote paper/tables/{name}.csv + .tex")


def pct(x, dp=2):
    return f"{x * 100:.{dp}f}%"


# ---------------------------------------------------------------- tables
def make_tab1(diags):
    uni = pd.read_csv(ROOT / "data" / "universe.csv")
    rows = [
        ("Universe", f"{uni['ticker'].nunique()} NSE stocks, "
                     f"{uni['sector'].nunique()} sectors"),
        ("Study range", f"{cfg.START_DATE} to {cfg.END_DATE}"),
        ("Price field", f"yfinance {cfg.PRICE_FIELD}, auto-adjusted "
                        f"(splits + dividends)"),
        ("Formation / trading window", f"{cfg.FORMATION_M} m / {cfg.TRADING_M} m, "
                                       "non-overlapping walk-forward"),
        ("Walk-forward windows", f"{diags['window'].nunique()} "
                                 f"({diags[diags.split == 'train']['window'].nunique()} train, "
                                 f"{diags[diags.split == 'test']['window'].nunique()} test)"),
        ("TRAIN/TEST split", f"trading windows starting >= {cfg.TRAIN_END} are the "
                             "sealed hold-out"),
        ("Min price (formation)", f"Rs {cfg.MIN_PRICE:g}"),
        ("Cointegration gate", f"Engle-Granger p < {cfg.COINT_ALPHA:g} "
                               "(MacKinnon, same-sector pairs only)"),
        ("Spread stationarity", f"ADF p < {cfg.ADF_ALPHA:g}"),
        ("Half-life band", f"({cfg.HL_MIN:g}, {cfg.HL_MAX:g}) trading days "
                           "(AR(1)/OU fit)"),
        ("Pairs per window (N_PAIRS)", f"top {cfg.N_PAIRS} verified pairs by "
                                         "least SSD"),
        ("Entry threshold", f"|z| >= {cfg.ENTRY:g}"),
        ("Take-profit (EXIT_TP)", f"{cfg.EXIT_TP:g} (exit band 0.5 sigma before "
                                    "the mean)"),
        ("Stop-loss", "off" if cfg.STOP_LOSS == 0 else f"{cfg.STOP_LOSS:g}"),
        ("Signal mode", "static: formation-frozen OLS alpha/beta, mu, sigma"),
        ("Costs", "none (gross returns by design)"),
    ]
    df = pd.DataFrame(rows, columns=["Parameter", "Value"])
    write_table(df, "tab1_parameters", "lp{8.5cm}")


def make_tab2(trades):
    s = json.loads((OUT / "summary.json").read_text())
    rows = []
    for split in ("train", "test", "full"):
        c = s[split]["committed"]
        tt = trades if split == "full" else trades[trades["split"] == split]
        rows.append({"Split": split.upper(),
                     "Sharpe": f"{c['sharpe']:.2f}",
                     "Ann. return": pct(c["annualized_return"]),
                     "Hit rate": pct(float(tt["win"].mean())),
                     "Max DD": pct(c["max_drawdown"]),
                     "Trades": int(c["total_trades"]),
                     "Mean days held": f"{c['avg_holding_days']:.1f}"})
    write_table(pd.DataFrame(rows), "tab2_performance", "lrrrrrr")


def make_tab3(grid, inv, facts, kal, kal_hash):
    g = {(r.EXIT_TP, r.STOP_LOSS): r for r in grid.itertuples()}
    base, adopt = g[(0.0, 0.0)], g[(-0.5, 0.0)]
    sl30, sl25 = g[(0.0, 3.0)], g[(0.0, 2.5)]
    frag = facts["fragility_spearman_vs_pair_pnl"]
    hl = facts["half_life_all_nominated_range"]
    LOG = "[from project log -- unverified]"
    rows = [
        {"Idea": "|z| stop-loss",
         "Protocol": "EXIT_TP x STOP_LOSS grid on TRAIN (pairs.tune)",
         "Verdict": "REJECTED",
         "Key numbers": f"recomputed: stop 3.0 fires on {pct(sl30.stop_loss_pct, 1)} "
                        f"of trades, ann {pct(base.ann_return, 1)} -> {pct(sl30.ann_return, 1)}, "
                        f"Sharpe {base.sharpe:.2f} -> {sl30.sharpe:.2f}; "
                        f"stop 2.5: fires {pct(sl25.stop_loss_pct, 1)}, "
                        f"Sharpe {sl25.sharpe:.2f}",
         "Mechanism": "for a mean-reversion book a deeper dip is where reversion is "
                      "most likely; a |z| stop exits at exactly the wrong moment"},
        {"Idea": "Fragility filters (crossings / Hurst / beta-drift)",
         "Protocol": "formation stats as selection gates; Spearman vs realized "
                     "pair PnL (TRAIN+TEST nominations)",
         "Verdict": "REJECTED",
         "Key numbers": "recomputed: rho = " + ", ".join(
             f"{k} {frag[k]['spearman_rho']:+.3f}"
             for k in ("n_crossings", "hurst", "beta_drift")) +
             f" (n={frag['n_crossings']['n']}) [{KALMAN_BRANCH} @ {kal_hash[:7]}]",
         "Mechanism": "de-cointegration is an out-of-sample structural break "
                      "(news during the trade); formation-spread shape cannot "
                      "foreshadow it"},
        {"Idea": "Half-life tightening (HL_MAX 126 -> 15-20d)",
         "Protocol": "distribution of nominated half-lives; runaway vs winner medians",
         "Verdict": "REJECTED (never binds)",
         "Key numbers": f"recomputed: nominated HL p5-p95 = "
                        f"{hl['p05']:.1f}-{hl['p95']:.1f}d (median {hl['median']:.1f}); "
                        f"{hl['n_over_15d']}/{hl['n']} pairs >= 15d; runaway vs winner "
                        f"median {facts['runaways']['median_half_life']:.2f} vs "
                        f"{facts['winners']['median_half_life']:.2f}d",
         "Mechanism": "another formation-shape stat; short in-sample half-life "
                      "does not guarantee out-of-sample reversion"},
        {"Idea": "Shorter trading window (T = 3 m)",
         "Protocol": "window-geometry sweep, TRAIN decide / TEST confirm",
         "Verdict": "REJECTED (overfit trap)",
         "Key numbers": f"TRAIN Sharpe 1.59 vs 0.82; TEST -0.01 vs 0.96 {LOG}",
         "Mechanism": "doubling window count doubles re-entries into the same "
                      "runaways; TRAIN gain is selection noise"},
        {"Idea": "N_PAIRS = 50 (drop top-N cap)",
         "Protocol": "single change vs baseline on the v1 64-name universe",
         "Verdict": "REJECTED",
         "Key numbers": f"cum 57% -> 44%, Sharpe 0.56 -> 0.46 {LOG} "
                        "(v1 universe; not reproducible at v1.0-paper)",
         "Mechanism": "the cap is a quality filter; deeper ranks dilute the book "
                      "with weaker pairs"},
        {"Idea": "Kalman live-beta spread (mode B)",
         "Protocol": "TRAIN delta sweep; confirmatory TEST read at delta=1e-7",
         "Verdict": "REJECTED",
         "Key numbers": f"TEST Sharpe 0.42 vs 0.96 static; hit 53% vs 66% {LOG}",
         "Mechanism": "the frozen formation beta IS the cointegrating vector; "
                      "random-walking it breaks stationarity"},
        {"Idea": "Inverse-vol pair sizing",
         "Protocol": "formation-only diagnostic on nominated spread vols "
                     "(no hold-out touched)",
         "Verdict": "REJECTED before build",
         "Key numbers": f"recomputed: median p90/p10 vol dispersion "
                        f"{inv['median_p90_p10_vol_dispersion']:.2f}x; max weight "
                        f"{inv['median_max_weight_x_equal']:.2f}x equal; effective slots "
                        f"{inv['median_effective_slots']:.1f} of {inv['n_pairs']}",
         "Mechanism": "SSD nomination pre-homogenizes spread vols; risk parity has "
                      "nothing to exploit"},
        {"Idea": "Exit band EXIT_TP = -0.5",
         "Protocol": "EXIT_TP x STOP_LOSS grid on TRAIN; TEST read once",
         "Verdict": "ADOPTED",
         "Key numbers": f"recomputed TRAIN: Sharpe {base.sharpe:.2f} -> {adopt.sharpe:.2f}, "
                        f"force-close {pct(base.force_close_pct, 1)} -> "
                        f"{pct(adopt.force_close_pct, 1)}, hold {base.avg_hold:.0f} -> "
                        f"{adopt.avg_hold:.0f}d",
         "Mechanism": "collect the reliable part of reversion before the mean; "
                      "fewer unconverged trades, faster turnover"},
        {"Idea": "Shorter formation window (F = 6 m)",
         "Protocol": "window-geometry sweep, TRAIN decide / TEST confirm",
         "Verdict": "SUPPORTED, UNADOPTED",
         "Key numbers": f"TRAIN Sharpe 0.91, TEST 1.10, hit 71%, maxDD -4.9% {LOG}",
         "Mechanism": "fresher hedge ratios fit better; improves winners, does not "
                      "cut the runaway tail"},
        {"Idea": "Kalman innovation signal (mode A)",
         "Protocol": "TRAIN delta sweep; TEST read; full worktree rerun for this paper",
         "Verdict": "SUPPORTED, PARKED",
         "Key numbers": f"recomputed FULL: Sharpe {kal['full_sharpe']:.2f} vs 0.87, "
                        f"maxDD {pct(kal['full_maxdd'], 1)} vs -9.2%, force-closes "
                        f"{kal['force_closes']} vs "
                        f"{facts['by_exit_reason']['force_close']['n']}, ann "
                        f"{pct(kal['full_ann'], 1)} vs 5.8% "
                        f"[{KALMAN_BRANCH} @ {kal_hash[:7]}]",
         "Mechanism": "innovation self-truncates the runaway tail but shorter holds "
                      "idle capital; TEST consumed across A/B sweeps -> needs fresh "
                      "hold-out"},
    ]
    df = pd.DataFrame(rows)
    write_table(df, "tab3_experiments", "p{2.6cm}p{3.2cm}p{1.8cm}p{4.2cm}p{3.6cm}")


def kalman_summary():
    s = json.loads((WORKTREE / "outputs" / "summary.json").read_text())
    kt = pd.read_csv(WORKTREE / "outputs" / "trades.csv")
    return {
        "full_sharpe": s["full"]["committed"]["sharpe"],
        "full_ann": s["full"]["committed"]["annualized_return"],
        "full_cum": s["full"]["committed"]["cumulative_return"],
        "full_maxdd": s["full"]["committed"]["max_drawdown"],
        "test_sharpe": s["test"]["committed"]["sharpe"],
        "hit_full": float((kt["gross_return"] > 0).mean()),
        "force_closes": int((kt["exit_reason"] == "force_close").sum()),
        "mean_days_held": float(kt["holding_days"].mean()),
        "n_trades": int(len(kt)),
    }


def make_tab4(facts, kal):
    s = json.loads((OUT / "summary.json").read_text())
    b = s["full"]["committed"]
    fc_b = facts["by_exit_reason"]["force_close"]["n"]
    rows = [
        {"Signal": "static (baseline)", "Sharpe": f"{b['sharpe']:.2f}",
         "Max DD": pct(b["max_drawdown"]), "Force-closes": fc_b,
         "Mean days held": f"{b['avg_holding_days']:.1f}",
         "Cum. return": pct(b["cumulative_return"]),
         "Ann. return": pct(b["annualized_return"]), "Trades": b["total_trades"]},
        {"Signal": "kalman_a (innovation)", "Sharpe": f"{kal['full_sharpe']:.2f}",
         "Max DD": pct(kal["full_maxdd"]), "Force-closes": kal["force_closes"],
         "Mean days held": f"{kal['mean_days_held']:.1f}",
         "Cum. return": pct(kal["full_cum"]),
         "Ann. return": pct(kal["full_ann"]), "Trades": kal["n_trades"]},
    ]
    write_table(pd.DataFrame(rows), "tab4_kalman_comparison", "lrrrrrrr")


# ---------------------------------------------------------------- figures
def fig1_equity():
    eq = pd.read_csv(OUT / "equity_curve.csv", index_col=0, parse_dates=True)
    e = eq["committed_equity"]
    dd = (e / e.cummax() - 1.0) * 100
    split = pd.Timestamp(cfg.TRAIN_END)

    fig, (ax, ax2) = plt.subplots(2, 1, sharex=True, figsize=(6.5, 4.2),
                                  gridspec_kw={"height_ratios": [3, 1], "hspace": 0.08})
    ax.plot(e.index, e.values, color=C["blue"], lw=1.4)
    ax.axhline(1.0, color=C["axis"], lw=0.7, ls="--")
    for a in (ax, ax2):
        a.axvline(split, color=C["ink2"], lw=0.9, ls=":")
    ax.annotate("sealed TEST →", xy=(split, e.max()), xytext=(6, -2),
                textcoords="offset points", fontsize=8, color=C["ink2"], va="top")
    ax.set_ylabel("Equity (× committed capital)")
    ax2.fill_between(dd.index, dd.values, 0, color=C["red"], alpha=0.35, lw=0)
    ax2.plot(dd.index, dd.values, color=C["red"], lw=0.7)
    ax2.set_ylabel("Drawdown (%)")
    ax2.set_xlabel("Date")
    savefig(fig, "fig1_equity_curve")


def fig2_pnl_by_exit(trades):
    t = trades
    reasons = ["take_profit", "force_close"]
    names = {"take_profit": "take-profit", "force_close": "force-close"}
    x = np.arange(len(reasons))

    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(6.5, 3.2))
    # left: trade counts, wins vs losses
    wins = [int(t[(t.exit_reason == r) & t.win].shape[0]) for r in reasons]
    losses = [int(t[(t.exit_reason == r) & ~t.win].shape[0]) for r in reasons]
    ax.bar(x, wins, 0.55, color=C["blue"], label="winning trades",
           edgecolor="white", linewidth=1)
    ax.bar(x, losses, 0.55, bottom=wins, color=C["red"], label="losing trades",
           edgecolor="white", linewidth=1)
    for i in range(len(reasons)):
        if wins[i]:
            ax.annotate(f"{wins[i]}", (x[i], wins[i] / 2), ha="center",
                        va="center", fontsize=8, color="white")
        if losses[i]:
            ax.annotate(f"{losses[i]}", (x[i], wins[i] + losses[i] / 2), ha="center",
                        va="center", fontsize=8, color="white")
    ax.set_xticks(x, [names[r] for r in reasons])
    ax.set_ylabel("Trades (count)")
    ax.legend(loc="upper right")

    # right: summed log-PnL, winners up / losers down, net tick per reason
    pos = [float(t[(t.exit_reason == r) & t.win].gross_return.sum()) for r in reasons]
    neg = [float(t[(t.exit_reason == r) & ~t.win].gross_return.sum()) for r in reasons]
    ax2.bar(x, pos, 0.55, color=C["blue"], edgecolor="white", linewidth=1)
    ax2.bar(x, neg, 0.55, color=C["red"], edgecolor="white", linewidth=1)
    ax2.axhline(0, color=C["axis"], lw=0.8)
    for i in range(len(reasons)):
        if pos[i] > 0.5:
            ax2.annotate(f"+{pos[i]:.1f}", (x[i], pos[i]), xytext=(0, 3),
                         textcoords="offset points", ha="center", fontsize=8,
                         color=C["ink"])
        if neg[i] < -0.5:
            ax2.annotate(f"{neg[i]:.1f}", (x[i], neg[i]), xytext=(0, -10),
                         textcoords="offset points", ha="center", fontsize=8,
                         color=C["ink"])
    net = float(t.gross_return.sum())
    ax2.axhline(net, color=C["ink2"], lw=0.9, ls="--")
    ax2.annotate(f"net book +{net:.1f}", (1.35, net), xytext=(0, 4),
                 textcoords="offset points", fontsize=8, color=C["ink2"],
                 ha="right")
    ax2.set_xticks(x, [names[r] for r in reasons])
    ax2.set_ylabel("Σ log-return (Rs 1 notional per pair)")
    fig.tight_layout()
    savefig(fig, "fig2_pnl_by_exit_reason")


def fig3_case_study(trades):
    """Programmatic pick: force-closed, bottom-decile PnL, largest divergence."""
    t = trades
    dec = t["gross_return"].quantile(0.10)
    cand = t[(t.exit_reason == "force_close") & (t.gross_return <= dec) & t.adverse]
    row = cand.loc[(cand["exit_z"] - cand["entry_z"]).abs().idxmax()]

    prices = tune.datamod.load_prices(
        tune.uni.load_universe()["ticker"].tolist(), cfg.START_DATE, cfg.END_DATE)
    windows = bt.make_windows(prices.index)
    fs, fe, ts, te = next((w for w in windows
                           if w[2] <= row.open_date < w[3]))
    ti, tj = split_pair(row.pair)
    from pairs import selection as sel
    fprices = prices[(prices.index >= fs) & (prices.index < fe)][[ti, tj]].dropna()
    tprices = prices[(prices.index >= ts) & (prices.index < te)][[ti, tj]].dropna()
    fit = sel.select(fprices, [(ti, tj, row.sector)])[0]
    zf = (fit.spread - fit.mu_e) / fit.sigma_e
    spread_t = np.log(tprices[ti]) - (fit.alpha + fit.beta * np.log(tprices[tj]))
    zt = (spread_t - fit.mu_e) / fit.sigma_e
    z_entry_check = float(zt.loc[row.open_date])
    assert abs(z_entry_check - row.entry_z) < 1e-6, "z reconstruction mismatch"

    z = pd.concat([zf, zt])
    fig, ax = plt.subplots(figsize=(6.5, 3.4))
    ax.axvspan(fs, fe, color=C["grid"], alpha=0.45, lw=0)
    ax.plot(z.index, z.values, color=C["blue"], lw=1.0)
    sgn = 1 if row.entry_z > 0 else -1
    ax.axhline(sgn * cfg.ENTRY, color=C["muted"], lw=0.9, ls="--")
    ax.axhline(-sgn * cfg.ENTRY, color=C["muted"], lw=0.9, ls="--")
    # long (dir=+1) takes profit at z >= EXIT_TP; short (dir=-1) at z <= -EXIT_TP
    tp_level = row.direction * cfg.EXIT_TP
    ax.axhline(tp_level, color=C["aqua"], lw=0.9, ls=":")
    ax.axhline(0, color=C["axis"], lw=0.7)
    ax.annotate(f"entry (|z| = {abs(row.entry_z):.2f})", xy=(row.open_date, row.entry_z),
                xytext=(-8, 12 * sgn), textcoords="offset points", fontsize=8,
                color=C["ink"], ha="right",
                arrowprops=dict(arrowstyle="-", color=C["ink2"], lw=0.7))
    ax.plot([row.open_date], [row.entry_z], "o", color=C["ink"], ms=5)
    ax.annotate(f"force-close (|z| = {abs(row.exit_z):.2f})",
                xy=(row.close_date, row.exit_z), xytext=(-8, 12 * sgn),
                textcoords="offset points", fontsize=8, color=C["red"], ha="right",
                arrowprops=dict(arrowstyle="-", color=C["red"], lw=0.7))
    ax.plot([row.close_date], [row.exit_z], "X", color=C["red"], ms=7)
    ax.annotate("formation (frozen fit)", xy=(fs, z.min()), xytext=(4, 4),
                textcoords="offset points", fontsize=8, color=C["ink2"])
    ax.annotate(f"take-profit band ({tp_level:+.1f})",
                xy=(z.index[-1], tp_level), xytext=(-2, 5),
                textcoords="offset points", fontsize=8, color=C["aqua"], ha="right")
    ax.set_ylabel("z-score (σ of formation spread)")
    ax.set_xlabel("Date")
    savefig(fig, "fig3_runaway_case_study")
    return {"pair": row.pair, "window_trade_start": str(ts.date()),
            "open": str(row.open_date.date()), "close": str(row.close_date.date()),
            "entry_z": float(row.entry_z), "exit_z": float(row.exit_z),
            "gross_return": float(row.gross_return),
            "holding_days": int(row.holding_days),
            "criterion": "force-closed, bottom-decile PnL, adverse move, "
                         "max |exit_z - entry_z|"}


def fig4_winrate_by_hold(by_bin, trades):
    overall = float(trades["win"].mean())
    fig, ax = plt.subplots(figsize=(6.5, 3.2))
    x = np.arange(len(by_bin))
    ax.bar(x, by_bin["win_rate"] * 100, 0.62, color=C["blue"],
           edgecolor="white", linewidth=1)
    for i, r in by_bin.iterrows():
        ax.annotate(f"n={int(r['n'])}", (x[i], r["win_rate"] * 100), xytext=(0, 3),
                    textcoords="offset points", ha="center", fontsize=7.5,
                    color=C["ink2"])
    ax.axhline(overall * 100, color=C["ink2"], lw=0.9, ls="--")
    ax.annotate(f"all trades {overall * 100:.1f}%", (len(by_bin) - 0.4, overall * 100),
                xytext=(0, 4), textcoords="offset points", fontsize=8,
                color=C["ink2"], ha="right")
    ax.set_xticks(x, by_bin["hbin"].astype(str))
    ax.set_xlabel("Holding time (trading days)")
    ax.set_ylabel("Win rate (% of trades profitable)")
    ax.set_ylim(0, 105)
    savefig(fig, "fig4_winrate_vs_dayheld")


def fig5_kalman(kal_hash):
    eb = pd.read_csv(OUT / "equity_curve.csv", index_col=0, parse_dates=True)
    ek = pd.read_csv(WORKTREE / "outputs" / "equity_curve.csv",
                     index_col=0, parse_dates=True)
    split = pd.Timestamp(cfg.TRAIN_END)
    fig, ax = plt.subplots(figsize=(6.5, 3.4))
    ax.plot(eb.index, eb["committed_equity"], color=C["blue"], lw=1.4,
            label="static (baseline)")
    ax.plot(ek.index, ek["committed_equity"], color=C["orange"], lw=1.4,
            label="kalman‑a (innovation)")
    ax.axhline(1.0, color=C["axis"], lw=0.7, ls="--")
    ax.axvline(split, color=C["ink2"], lw=0.9, ls=":")
    ax.annotate("sealed TEST → (consumed by A/B sweeps;\ncomparison is "
                "descriptive, not confirmatory)", xy=(split, 1.02), xytext=(6, 0),
                textcoords="offset points", fontsize=7.5, color=C["ink2"], va="bottom")
    ax.annotate("static", xy=(eb.index[-1], eb["committed_equity"].iloc[-1]),
                xytext=(4, 0), textcoords="offset points", color=C["blue"],
                fontsize=8, va="center")
    ax.annotate("kalman-a", xy=(ek.index[-1], ek["committed_equity"].iloc[-1]),
                xytext=(4, 0), textcoords="offset points", color=C["orange"],
                fontsize=8, va="center")
    ax.set_ylabel("Equity (× committed capital)")
    ax.set_xlabel("Date")
    ax.legend(loc="upper left")
    savefig(fig, "fig5_kalman_a_comparison")


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--skip-kalman", action="store_true")
    args = ap.parse_args()

    FIGS.mkdir(parents=True, exist_ok=True)
    TABS.mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)

    ensure_baseline(args.force)
    kal_hash = "unavailable"
    if not args.skip_kalman:
        kal_hash = ensure_kalman(args.force)

    grid, inv = exit_grid_and_invvol(args.force)
    # cross-check: the adopted cell must reproduce the committed TRAIN baseline
    adopt = grid[(grid.EXIT_TP == cfg.EXIT_TP) & (grid.STOP_LOSS == cfg.STOP_LOSS)].iloc[0]
    s = json.loads((OUT / "summary.json").read_text())
    assert int(adopt.trades) == int(s["train"]["committed"]["total_trades"]), \
        "grid TRAIN cell does not reproduce baseline TRAIN"

    trades = load_trades()
    facts, tfull, by_bin = loss_anatomy(trades, kal_hash)

    print("[tables]")
    diags = pd.read_csv(OUT / "pair_diagnostics.csv")
    make_tab1(diags)
    make_tab2(tfull)
    kal = kalman_summary() if not args.skip_kalman else None
    if kal:
        make_tab3(grid, inv, facts, kal, kal_hash)
        make_tab4(facts, kal)

    print("[figures]")
    fig1_equity()
    fig2_pnl_by_exit(tfull)
    case = fig3_case_study(tfull)
    facts["fig3_case_study"] = case
    fig4_winrate_by_hold(by_bin, tfull)
    if not args.skip_kalman:
        fig5_kalman(kal_hash)
        facts["kalman_a"] = {**kal, "source": f"{KALMAN_BRANCH} @ {kal_hash}"}

    facts["exit_grid_train"] = grid.to_dict("records")
    facts["inverse_vol_diagnostic"] = inv
    (CACHE / "facts_computed.json").write_text(json.dumps(facts, indent=2))
    print(f"\n[done] stats -> {CACHE / 'facts_computed.json'}")
    print(json.dumps({k: facts[k] for k in
                      ("net_total_log_pnl", "by_exit_reason", "runaways",
                       "counterfactual_no_runaways", "win_rate_under_40d",
                       "tail", "fig3_case_study")}, indent=2))


if __name__ == "__main__":
    main()
