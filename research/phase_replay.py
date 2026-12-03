"""Replay every idea of the project in the order it was tried, and plot how Sharpe,
annualized return and max drawdown moved phase by phase.

Each phase is one idea. It is evaluated against the configuration that was adopted at
that moment in the project, using TODAY's pipeline code (re-arm gate, holding-day fix,
etc. are always on). Adopted ideas move the baseline forward; rejected / parked ones are
shown as an excursion from it.

HOLD-OUT DISCIPLINE. By default only the TRAIN split (trading windows before
cfg.TRAIN_END) is evaluated, so running this never reads the sealed TEST set -- several
recent levers (volume gate, regime exit, time stop) have never had TEST read, and the
time stop's TEST read is still pending. `--split test|full` exists, but phases whose TEST
was never read are refused (left blank) rather than silently burning the hold-out.

Run from the project root (first run ~10-20 min; results are cached):
    uv run --project ~/quant python -m research.phase_replay
    uv run --project ~/quant python -m research.phase_replay --replot     # plot from cache
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from pairs import backtest as bt
from pairs import config as cfg
from pairs import data as datamod
from pairs import metrics as met
from pairs import regime as reg
from pairs import selection as sel
from pairs import signal as sig
from pairs import universe as uni
from pairs import volume as vol

HERE = Path(__file__).resolve().parent
OUT_DIR = cfg.ROOT / "outputs" / "phase_replay"
UNIVERSE_V1 = HERE / "universe_v1_64.csv"          # the 64-name universe of the first commit
KALMAN_WORKTREE = cfg.ROOT.parent / "statarb-kalman"  # branch kalman-filter-research @ a695076


# --------------------------------------------------------------------------- phases
@dataclass
class Phase:
    key: str
    label: str                 # short x-axis label
    date: str                  # when it was tried (commit / ADR)
    status: str                # adopted | rejected | parked | pending | protocol
    ref: str                   # ADR / commit
    setup: str                 # which prepared selection to use (see PREPS)
    overrides: dict = field(default_factory=dict)   # cfg overrides for the trading step
    n_pairs: int = 26
    hl_max: float | None = None
    sizing: str = "equal"      # equal | inverse_vol
    regime: bool = False
    test_read: bool = True     # has TEST already been read for this idea?
    source: str = "main"       # main | worktree (kalman-filter-research)
    note: str = ""


# Settings every pre-December phase ran under (config defaults have since moved on).
V10 = {"EXECUTION_LAG": 0, "RETURN_BASIS": "leg", "REQUIRE_SHORTABLE": False,
       "COST_CASH_BPS": 0.0, "COST_FUT_BPS": 0.0, "Z_LEVEL": "formation", "RANK_BY": "ssd",
       "Z_SIGNAL": "spread", "PIT_TURNOVER_TOP_N": 0}
V0 = {**V10, "EXIT_TP": 0.0, "STOP_LOSS": 0.0}     # the original exit-at-the-mean rule
V1 = {**V10, "EXIT_TP": -0.5, "STOP_LOSS": 0.0}    # adopted exit band
# December 2026 improvement round (ADR-0016..0026), cumulative as adopted.
L1 = {**V1, "EXECUTION_LAG": 1}
G1 = {**L1, "RETURN_BASIS": "gross"}
S1 = {**G1, "REQUIRE_SHORTABLE": True}
C1 = {**S1, "COST_CASH_BPS": 17.0, "COST_FUT_BPS": 8.0}
E1 = {**C1, "Z_LEVEL": "ewma", "Z_LEVEL_HALFLIFE": 40}
R1 = {**E1, "RANK_BY": "ssd_crossings"}
P1 = {**R1, "PIT_TURNOVER_TOP_N": 200}   # applied in prepare() via the "u243_pit200" setup

PHASES = [
    Phase("v0", "1. First build\n64 names, N=20", "2026-06-24", "adopted", "4d34746 / ADR-0001",
          "u64", V0, n_pairs=20),
    Phase("stop", "2. |z| stop-loss\n(3.0)", "2026-06-24", "rejected", "cef897f / ADR-0005",
          "u64", {**V0, "STOP_LOSS": 3.0}, n_pairs=20),
    Phase("n50", "3. N_PAIRS=50\n(no cap)", "2026-06-24", "rejected", "59dbf0d / ADR-0006",
          "u64", V0, n_pairs=50),
    Phase("end", "4. Extend data\nto 2026-05", "2026-06-24", "protocol", "d23ece2",
          "u64", V0, n_pairs=20, note="adds TEST windows only; TRAIN unchanged by design"),
    Phase("band", "5. Exit band\nEXIT_TP=-0.5", "2026-06-24", "adopted", "c42fade / ADR-0004",
          "u64", V1, n_pairs=20),
    Phase("u243", "6. 243 names\n+ N_PAIRS=26", "2026-07-03", "adopted", "a949301 / ADR-0007",
          "u243", V1),
    Phase("frag", "7. Fragility\nfilters", "2026-07", "rejected", "ADR-0008",
          "u243", V1, source="worktree",
          note="illustrative gate: drop worst 15% per stat per window (rejected via Spearman)"),
    Phase("hl15", "8. Half-life\ncap 15d", "2026-07", "rejected", "ADR-0009",
          "u243", V1, hl_max=15.0, test_read=False),
    Phase("t3", "9. Trading\nwindow 3m", "2026-07", "rejected", "ADR-0010", "u243_t3", V1),
    Phase("f6", "10. Formation\nwindow 6m", "2026-07", "parked", "ADR-0010", "u243_f6", V1),
    Phase("kb", "11. Kalman B\nlive beta", "2026-07", "rejected", "ADR-0011",
          "u243", V1, source="worktree"),
    Phase("ka", "12. Kalman A\ninnovation", "2026-07", "parked", "ADR-0011",
          "u243", V1, source="worktree"),
    Phase("ivol", "13. Inverse-vol\nsizing", "2026-07-10", "rejected", "ADR-0012",
          "u243", V1, sizing="inverse_vol", test_read=False,
          note="never built in the project; built here for the replay"),
    Phase("vgate", "14. Volume gate\n(A-L, 2.0x)", "2026-07", "rejected", "ADR-0014",
          "u243", {**V1, "VW_MAX_REL_VOL": 2.0}, test_read=False),
    Phase("regime", "15. Markov regime\nexit P>=0.9", "2026-07", "rejected", "ADR-0015",
          "u243", {**V1, "REGIME_EXIT_PROB": 0.9}, regime=True, test_read=False),
    Phase("time60", "16. Time stop\n60 days", "2026-07", "rejected", "ADR-0015 / ADR-0021",
          "u243", {**V1, "EXIT_MAX_DAYS": 60}, test_read=False),
    Phase("lag1", "17. 1-day\nexecution lag", "2026-12-03", "adopted", "ADR-0016", "u243", L1),
    Phase("gross", "18. Returns per\nRs gross", "2026-12-03", "adopted", "ADR-0017", "u243", G1,
          test_read=False),
    Phase("short", "19. Shortable\n(F&O) legs", "2026-12-03", "adopted", "ADR-0019", "u243", S1,
          test_read=False),
    Phase("costs", "20. Costs\n17/8 bp", "2026-12-03", "adopted", "ADR-0020", "u243", C1,
          test_read=False),
    Phase("zvol", "21. EWMA vol\nz-scale", "2026-12-03", "rejected", "ADR-0018", "u243",
          {**C1, "Z_SCALE": "ewma", "Z_EWMA_HALFLIFE": 10}, test_read=False),
    Phase("zlev", "22. EWMA level\n(beta frozen)", "2026-12-03", "adopted", "ADR-0018", "u243", E1,
          test_read=False),
    Phase("hl8", "23. Time stop\nhl x8 + cooldown", "2026-12-03", "rejected", "ADR-0021", "u243",
          {**E1, "EXIT_MAX_HL_MULT": 8, "EXIT_COOLDOWN": True}, test_read=False),
    Phase("cusum", "24. CUSUM\nbreak exit", "2026-12-03", "rejected", "ADR-0022", "u243",
          {**E1, "EXIT_CUSUM_H": 12, "EXIT_COOLDOWN": True}, test_read=False),
    Phase("ka_net", "25. Kalman A\nnet of costs", "2026-12-03", "parked", "ADR-0024", "u243",
          {**R1, "Z_SIGNAL": "kalman_a"}, test_read=False),
    Phase("rank", "26. Rank SSD\n+ crossings", "2026-12-03", "adopted", "ADR-0026", "u243", R1,
          test_read=False),
    Phase("pit", "27. PIT universe\ntop-200 turnover", "2026-12-03", "adopted", "ADR-0019 / 0027",
          "u243_pit200", P1),
]

# Selection setups: which universe and window geometry the funnel runs on.
PREPS = {
    "u64": {"universe": UNIVERSE_V1, "FORMATION_M": 12, "TRADING_M": 6},
    "u243": {"universe": cfg.UNIVERSE_CSV, "FORMATION_M": 12, "TRADING_M": 6},
    "u243_t3": {"universe": cfg.UNIVERSE_CSV, "FORMATION_M": 12, "TRADING_M": 3},
    "u243_f6": {"universe": cfg.UNIVERSE_CSV, "FORMATION_M": 6, "TRADING_M": 6},
    "u243_pit200": {"universe": cfg.UNIVERSE_CSV, "FORMATION_M": 12, "TRADING_M": 6, "pit": 200},
}


@contextlib.contextmanager
def cfg_overrides(**kv):
    """Temporarily set config attributes, restoring them afterwards."""
    old = {k: getattr(cfg, k) for k in kv}
    try:
        for k, v in kv.items():
            setattr(cfg, k, v)
        yield
    finally:
        for k, v in old.items():
            setattr(cfg, k, v)


# --------------------------------------------------------------------------- selection
def prepare(setup: str, splits: set[str]):
    """Run Stage A/B once per window; keep ALL verified fits ranked by SSD so that
    N_PAIRS and half-life variants are just slices of the same funnel."""
    p = PREPS[setup]
    with cfg_overrides(UNIVERSE_CSV=p["universe"], FORMATION_M=p["FORMATION_M"],
                       TRADING_M=p["TRADING_M"]):
        universe = uni.load_universe()
        tickers = universe["ticker"].tolist()
        prices = datamod.load_prices(tickers, cfg.START_DATE, cfg.END_DATE)
        relvol, volumes = None, None
        if setup in ("u243", "u243_pit200"):
            volumes = datamod.load_volumes(tickers, cfg.START_DATE, cfg.END_DATE)
            relvol = vol.relative_volume(volumes)
        prepared = []
        for fs, fe, ts, te in bt.make_windows(prices.index):
            split = "test" if pd.Timestamp(ts) >= pd.Timestamp(cfg.TRAIN_END) else "train"
            if split not in splits:
                continue
            fpr = prices[(prices.index >= fs) & (prices.index < fe)]
            tpr = prices[(prices.index >= ts) & (prices.index < te)]
            if len(fpr) < 60 or len(tpr) < 10:
                continue
            elig = uni.eligible_tickers(fpr, tpr, universe)
            if p.get("pit"):
                with cfg_overrides(PIT_TURNOVER_TOP_N=p["pit"]):
                    elig = uni.pit_turnover_filter(elig, fpr, volumes)
            fits = sel.select(fpr, uni.candidate_pairs(elig, universe))
            for f in fits:
                sig.verify(f)
            verified = sorted([f for f in fits if f.verified], key=lambda f: f.ssd)
            prepared.append({"verified": verified, "tprices": tpr, "fprices": fpr, "split": split,
                             "trelvol": relvol.reindex(tpr.index) if relvol is not None else None,
                             "regime_cache": {}})
        print(f"  prepared {setup}: {len(prepared)} windows ({', '.join(sorted(splits))})")
        return prepared


# --------------------------------------------------------------------------- trading + metrics
def evaluate(prepared, phase: Phase, split: str) -> dict:
    """Trade one split under the phase's settings; committed-capital metrics."""
    daily_parts, trades = [], []
    with cfg_overrides(**phase.overrides):
        for w in prepared:
            if split != "full" and w["split"] != split:
                continue
            pool = w["verified"]
            if phase.hl_max is not None:
                pool = [f for f in pool if f.half_life < phase.hl_max]
            nominated = sel.rank_verified(pool)[:phase.n_pairs]
            if not nominated:
                continue
            if phase.sizing == "inverse_vol":
                raw = np.array([1.0 / np.std(np.diff(np.asarray(f.spread, float)), ddof=1)
                                for f in nominated])
                weights = raw / raw.mean()            # mean weight 1 -> same gross as equal
            else:
                weights = np.ones(len(nominated))
            cols = {}
            for f, wt in zip(nominated, weights):
                name = f"{f.t_i}-{f.t_j}"
                treg = None
                if phase.regime:
                    if name not in w["regime_cache"]:
                        sub = w["tprices"][[f.t_i, f.t_j]].dropna()
                        tsp = np.log(sub[f.t_i]) - (f.alpha + f.beta * np.log(sub[f.t_j]))
                        w["regime_cache"][name] = reg.broken_prob(f.spread, tsp)
                    treg = w["regime_cache"][name]
                tr, dp = bt.trade_pair(f, w["tprices"], w["trelvol"], treg, form_prices=w["fprices"])
                cols[name] = dp * wt
                trades.extend(vars(t) for t in tr)
            daily_parts.append(pd.DataFrame(cols).fillna(0.0).sum(axis=1) / len(nominated))
    daily = pd.concat(daily_parts).sort_index() if daily_parts else pd.Series(dtype=float)
    tdf = pd.DataFrame(trades)
    return _metrics(daily, tdf)


def _metrics(daily, tdf) -> dict:
    eq = met.equity_curve(daily)
    n = len(tdf)
    return {
        "sharpe": met.sharpe(daily),
        "ann_return": met.annualized_return(eq, len(daily)),
        "max_dd": met.max_drawdown(eq),
        "hit_rate": float((tdf["net_return"] > 0).mean()) if n else float("nan"),
        "trades": int(n),
        "force_close_pct": float((tdf["exit_reason"] == "force_close").mean()) if n else float("nan"),
        "avg_hold": float(tdf["holding_days"].mean()) if n else float("nan"),
    }


# --------------------------------------------------------------------------- worktree phases
def run_worktree(split: str) -> dict:
    """Kalman A/B and the fragility gates live only on branch kalman-filter-research.
    Run them there in a subprocess (its own `pairs` package), with no file changes."""
    if not KALMAN_WORKTREE.exists():
        print(f"  ! {KALMAN_WORKTREE} not found -- Kalman/fragility phases skipped")
        return {}
    env = {**os.environ, "PYTHONPATH": str(KALMAN_WORKTREE)}
    cmd = [sys.executable, str(HERE / "_worktree_worker.py"), split]
    print(f"  running worktree phases in {KALMAN_WORKTREE.name} ...")
    out = subprocess.run(cmd, cwd=KALMAN_WORKTREE, env=env, capture_output=True, text=True)
    if out.returncode != 0:
        print(out.stderr[-3000:])
        raise RuntimeError("worktree worker failed")
    return json.loads(out.stdout.strip().splitlines()[-1])


# --------------------------------------------------------------------------- driver
def compute(split: str) -> pd.DataFrame:
    splits = {"train", "test"} if split == "full" else {split}
    allowed = [p for p in PHASES if split == "train" or p.test_read]
    refused = [p.key for p in PHASES if p not in allowed]
    if refused:
        print(f"  TEST never read for {refused}: refused (left blank) to keep the hold-out sealed")

    results = {}
    cache = {}
    for p in allowed:
        if p.source != "main":
            continue
        if p.setup not in cache:
            cache[p.setup] = prepare(p.setup, splits)
        results[p.key] = evaluate(cache[p.setup], p, split)
        r = results[p.key]
        print(f"  {p.key:<7} sharpe={r['sharpe']:.3f} ann={r['ann_return']:.2%} "
              f"dd={r['max_dd']:.2%} trades={r['trades']}")
    if any(p.source == "worktree" for p in allowed):
        wt = run_worktree(split)
        base = results.get("u243")
        if wt and base and abs(wt["static"]["sharpe"] - base["sharpe"]) > 1e-6:
            print(f"  ! worktree static baseline {wt['static']['sharpe']:.4f} != "
                  f"main {base['sharpe']:.4f} -- worktree phases may not be comparable")
        for k in ("frag", "kb", "ka"):
            if k in wt and any(p.key == k for p in allowed):
                results[k] = wt[k]

    rows = []
    for p in PHASES:
        r = results.get(p.key, {})
        rows.append({"phase": p.key, "label": p.label.replace("\n", " "), "date": p.date,
                     "status": p.status, "ref": p.ref, "note": p.note, **r})
    return pd.DataFrame(rows)


def adopted_path(df: pd.DataFrame) -> pd.Series:
    """Baseline in force at each phase: last adopted (or protocol) result so far."""
    out, cur = [], {}
    for _, r in df.iterrows():
        if r["status"] in ("adopted", "protocol") and pd.notna(r.get("sharpe")):
            cur = r
        out.append(cur)
    return out


def plot(df: pd.DataFrame, split: str, path: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    colors = {"adopted": "#1b9e77", "protocol": "#7f7f7f", "rejected": "#d95f02",
              "parked": "#e6ab02", "pending": "#386cb0"}
    names = {"adopted": "Adopted", "protocol": "Protocol change", "rejected": "Rejected",
             "parked": "Supported, parked", "pending": "Promising, TEST pending"}
    panels = [("sharpe", "Sharpe (rf = 0)", 1.0, "{:.2f}"),
              ("ann_return", "Annualized return (%)", 100.0, "{:.1f}"),
              ("max_dd", "Max drawdown (%)", 100.0, "{:.1f}")]
    x = np.arange(1, len(df) + 1)
    base = adopted_path(df)

    fig, axes = plt.subplots(3, 1, figsize=(max(26, len(df) * 1.05), 12), sharex=True)
    for ax, (col, ylab, scale, fmt) in zip(axes, panels):
        by = np.array([b.get(col, np.nan) if len(b) else np.nan for b in base], float) * scale
        ax.step(x, by, where="post", color="#333333", lw=1.6, label="Adopted baseline")
        for i, r in df.iterrows():
            v = r.get(col, np.nan)
            if pd.isna(v):
                ax.text(x[i], np.nanmean(by), "TEST\nsealed", ha="center", va="center",
                        fontsize=7, color="#999999")
                continue
            v *= scale
            c = colors[r["status"]]
            if r["status"] not in ("adopted", "protocol") and not np.isnan(by[i]):
                ax.plot([x[i], x[i]], [by[i], v], color=c, lw=1, ls="--", alpha=0.7)
            ax.scatter(x[i], v, s=90, color=c, edgecolor="black", lw=0.6, zorder=3)
            ax.annotate(fmt.format(v), (x[i], v), textcoords="offset points",
                        xytext=(0, 8), ha="center", fontsize=8)
        # Accounting-basis changes: drops here are measurement, not ideas failing.
        for key, txt in (("lag1", "lag 1 from here"), ("gross", "per Rs gross from here"),
                         ("costs", "net of costs from here"),
                         ("b1", "ROUND 2: residual book, all F&O names"),
                         ("r3a", "ROUND 3: execution, sizing, filters")):
            hit = np.where(df["phase"].values == key)[0]
            if len(hit):
                ax.axvline(x[hit[0]] - 0.5, color="#555555", lw=0.9, ls=":")
                if col == "sharpe":
                    ax.text(x[hit[0]] - 0.45, 0.02, txt, transform=ax.get_xaxis_transform(),
                            fontsize=7.5, color="#555555", rotation=90, va="bottom")
        ax.set_ylabel(ylab)
        ax.grid(alpha=0.3)
    handles = [plt.Line2D([], [], marker="o", ls="", color=c, markeredgecolor="black",
                          markersize=9, label=names[s]) for s, c in colors.items()]
    handles.append(plt.Line2D([], [], color="#333333", lw=1.6, label="Adopted baseline"))
    axes[0].legend(handles=handles, loc="upper left", ncol=3, fontsize=9)
    axes[-1].set_xticks(x)
    axes[-1].set_xticklabels(df["label_wrapped"], fontsize=7)
    scope = {"train": "TRAIN windows only (sealed TEST untouched)",
             "test": "TEST windows (only ideas whose TEST was already read)",
             "full": "FULL period (only ideas whose TEST was already read)"}[split]
    fig.suptitle(f"Project replay: one idea per phase, in chronological order — {scope}\n"
                 "Dotted lines = accounting changes (lag 1 · per Rs gross · net of costs): drops there are measurement, not ideas failing · committed capital", fontsize=12)
    fig.tight_layout()
    fig.savefig(path, dpi=140)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["train", "test", "full"], default="train")
    ap.add_argument("--replot", action="store_true", help="plot from cached results")
    a = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    csv = OUT_DIR / f"phase_results_{a.split}.csv"
    if a.replot and csv.exists():
        df = pd.read_csv(csv)
    else:
        print(f"Replaying {len(PHASES)} phases on split={a.split} ...")
        df = compute(a.split)
        df.to_csv(csv, index=False)
    df["label_wrapped"] = [p.label for p in PHASES]
    extra = OUT_DIR / f"extra_phases_{a.split}.csv"     # round-2 phases (research/round2_phases.py)
    if extra.exists():
        ex = pd.read_csv(extra)
        ex["label_wrapped"] = ex["label"].str.replace("|", "\n", regex=False)
        ex["label"] = ex["label"].str.replace("|", " ", regex=False)
        df = pd.concat([df, ex], ignore_index=True)
    png = OUT_DIR / f"phase_timeline_{a.split}.png"
    plot(df, a.split, png)
    show = df[["label", "status", "sharpe", "ann_return", "max_dd", "hit_rate", "trades"]]
    print(show.to_string(index=False, float_format=lambda v: f"{v:.4f}"))
    print(f"\nwrote {png}\n      {csv}")


if __name__ == "__main__":
    main()
