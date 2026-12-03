"""improvements.md test queue (tests 2+). TRAIN only unless stated.

    uv run --project ~/quant python -m research.run_tests t2 t3 ...

Each test prints a table and writes outputs/improvement_tests/<name>.csv. The selection
funnel for the default universe/geometry is cached in the scratch pickle given by
$STATARB_PREP (rebuilt if absent).
"""
from __future__ import annotations

import os
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu, spearmanr

from pairs import config as cfg
from research import harness as H

OUT = cfg.ROOT / "outputs" / "improvement_tests"
PREP = Path(os.environ.get("STATARB_PREP", cfg.ROOT / "outputs" / "improvement_tests" / "prep_train.pkl"))
FNO = None


def base_prep():
    if PREP.exists():
        return pickle.load(open(PREP, "rb"))
    P = H.prepare(splits=("train",))
    PREP.parent.mkdir(parents=True, exist_ok=True)
    pickle.dump(P, open(PREP, "wb"))
    return P


def save(name, rows, cols=None):
    OUT.mkdir(parents=True, exist_ok=True)
    df, txt = H.table(rows, cols)
    df.to_csv(OUT / f"{name}.csv", index=False)
    print(f"\n=== {name}\n{txt}")
    return df


def crossings(f):
    s = np.asarray(f.spread) - f.mu_e
    return int((np.sign(s[1:]) != np.sign(s[:-1])).sum())


def rank_ssd_crossings(cand):
    """Do & Faff (2010) style: sum of SSD rank (ascending) and mean-crossings rank (descending)."""
    if not cand:
        return cand
    ssd_r = {id(f): i for i, f in enumerate(sorted(cand, key=lambda f: f.ssd))}
    cr_r = {id(f): i for i, f in enumerate(sorted(cand, key=lambda f: -crossings(f)))}
    return sorted(cand, key=lambda f: (ssd_r[id(f)] + cr_r[id(f)], f.ssd))


RANK = None          # adopted ranking (set after t13)


def run(P, label, pool=None, rank=None, weights=None, split="train", **kv):
    rank = RANK if rank is None else rank
    with H.overrides(**kv):
        m, t, d = H.evaluate(P, split, pool=pool, rank=rank, weights=weights)
    return {"config": label, **m}, t, d


def fno():
    global FNO
    if FNO is None:
        FNO = set(pd.read_csv(cfg.FNO_CSV)["ticker"])
    return FNO


def pool_one_shortable(w):
    s = fno()
    return [f for f in w["verified"] if f.t_i in s or f.t_j in s]


def pool_both_shortable(w):
    s = fno()
    return [f for f in w["verified"] if f.t_i in s and f.t_j in s]


# ---------------------------------------------------------------- tests
def t2(P):
    """A2: return basis. Same trades; P&L per Rs 1 gross instead of per Rs 1 in leg i."""
    rows = [run(P, "leg (current)")[0], run(P, "gross", RETURN_BASIS="gross")[0]]
    save("t2_return_basis", rows)


def t3(P):
    """A3: shortability. Short leg must be an F&O stock (current NSE list)."""
    rows = []
    for label, pool in [("no constraint", None), ("direction gate, full pool", None),
                        ("direction gate, pool >=1 shortable leg", pool_one_shortable),
                        ("direction gate, pool both legs shortable", pool_both_shortable)]:
        req = label != "no constraint"
        rows.append(run(P, label, pool=pool, RETURN_BASIS="gross", REQUIRE_SHORTABLE=req)[0])
    s = fno()
    nom = [f for w in P for f in H.nominate(w)]
    print(f"TRAIN nominations {len(nom)}: both legs F&O {sum(f.t_i in s and f.t_j in s for f in nom)}, "
          f"one leg {sum((f.t_i in s) != (f.t_j in s) for f in nom)}, "
          f"neither {sum(f.t_i not in s and f.t_j not in s for f in nom)}")
    save("t3_shortability", rows)


def t4():
    """A4: point-in-time size screen (formation-window median turnover), TRAIN."""
    rows = []
    for n in (0, 200, 150, 100):
        with H.overrides(PIT_TURNOVER_TOP_N=n):
            P = H.prepare(splits=("train",))
        rows.append(run(P, f"PIT top {n or 'off'}", **CURRENT)[0])
    save("t4_pit_universe", rows)


def t5(P):
    """z-calibration diagnostic + EWMA scale."""
    import numpy as np
    ratios = []
    for w in P:
        for f in H.nominate(w):
            sub = w["tprices"][[f.t_i, f.t_j]].dropna()
            sp = np.log(sub[f.t_i]) - (f.alpha + f.beta * np.log(sub[f.t_j]))
            ratios.append({"level_sd_ratio": float(sp.std() / f.sigma_e),
                           "incr_sd_ratio": float(sp.diff().std() / np.diff(np.asarray(f.spread)).std()),
                           "mean_shift_sd": float(abs(sp.mean() - f.mu_e) / f.sigma_e)})
    r = pd.DataFrame(ratios)
    print("trading/formation ratios over TRAIN nominations (median, p75, p90):")
    print(r.quantile([0.5, 0.75, 0.9]).round(2).to_string())
    rows = [run(P, "formation sigma", **CURRENT)[0]]
    for hl in (10, 20, 60):
        rows.append(run(P, f"ewma scale hl={hl}", Z_SCALE="ewma", Z_EWMA_HALFLIFE=hl, **CURRENT)[0])
    save("t5_z_scale", rows)


def t5b(P):
    """Level drift: EWMA equilibrium level with beta frozen (from the t5 diagnostic)."""
    rows = [run(P, "frozen mu_e", **CURRENT)[0]]
    for hl in (20, 40, 60, 120):
        rows.append(run(P, f"ewma level hl={hl}", Z_LEVEL="ewma", Z_LEVEL_HALFLIFE=hl, **CURRENT)[0])
    save(os.environ.get("T5B_NAME", "t5b_z_level"), rows)


def t6(P):
    """A5: cost layer. Cash long leg, futures short leg (rolled)."""
    rows = [run(P, "gross (no costs)", **CURRENT)[0]]
    for cash, fut in ((10, 5), (17, 8), (25, 12)):
        rows.append(run(P, f"cash {cash}bp / fut {fut}bp per side",
                        **{**CURRENT, "COST_CASH_BPS": cash, "COST_FUT_BPS": fut})[0])
    save("t6_costs", rows)


def t7(P):
    """Time-stop family, net of costs, with/without cool-down."""
    rows = [run(P, "baseline", **CURRENT)[0]]
    grid = [("time 60", dict(EXIT_MAX_DAYS=60)),
            ("time 60 + cooldown", dict(EXIT_MAX_DAYS=60, EXIT_COOLDOWN=True)),
            ("time 40 + cooldown", dict(EXIT_MAX_DAYS=40, EXIT_COOLDOWN=True)),
            ("time 80 + cooldown", dict(EXIT_MAX_DAYS=80, EXIT_COOLDOWN=True))]
    grid += [(f"hl x{k} + cooldown", dict(EXIT_MAX_HL_MULT=k, EXIT_COOLDOWN=True)) for k in (4, 6, 8, 10, 12)]
    grid += [("hl x8", dict(EXIT_MAX_HL_MULT=8))]
    grid += [(f"noprog {d} + cooldown", dict(EXIT_NOPROG_DAYS=d, EXIT_COOLDOWN=True)) for d in (20, 30, 40)]
    grid += [("noprog 20", dict(EXIT_NOPROG_DAYS=20))]
    for label, kv in grid:
        rows.append(run(P, label, **{**CURRENT, **kv})[0])
    save("t7_time_stops", rows)


def _features_at(t, P, day):
    """For trades still open after `day` bars: |z|, divergence progress, CUSUM, label runaway."""
    from pairs import backtest as bt
    rows = []
    by_pair = {}
    for w in P:
        for f in H.nominate(w):
            by_pair[(f"{f.t_i}-{f.t_j}", w["trade_start"])] = (f, w)
    for _, tr in t[t.holding_days > day].iterrows():
        f, w = by_pair[(tr.pair, tr.window_start)]
        sub = w["tprices"][[f.t_i, f.t_j]].dropna()
        sp = np.log(sub[f.t_i]) - (f.alpha + f.beta * np.log(sub[f.t_j]))
        z = (sp - f.mu_e) / f.sigma_e
        k0 = sp.index.get_loc(pd.Timestamp(tr.open_date))
        kd = k0 + day - cfg.EXECUTION_LAG             # last bar known at decision time
        a, b, sd = bt.ou_params(f.spread)
        e = (sp.diff() - (a + b * sp.shift(1))).iloc[k0 + 1 - cfg.EXECUTION_LAG:kd + 1] / sd
        c = 0.0
        for x in e:
            c = max(0.0, c + (-tr.direction * x) - 0.5)
        runaway = tr.exit_reason == "force_close" and abs(tr.exit_z) > abs(tr.entry_z)
        rows.append({"absz": abs(z.iloc[kd]), "progress": abs(z.iloc[kd]) - abs(tr.entry_z),
                     "cusum": c, "runaway": runaway})
    return pd.DataFrame(rows)


def _auc(x, y):
    pos, neg = x[y], x[~y]
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    u = mannwhitneyu(pos, neg).statistic
    return float(u / (len(pos) * len(neg)))


def t8(P):
    """Break-detector bake-off: CUSUM of adverse OU innovations vs simple features."""
    _, t, _ = run(P, "baseline", **CURRENT)
    rows = []
    for day in (10, 20, 30):
        F = _features_at(t, P, day)
        rows.append({"config": f"day {day} (n={len(F)}, runaways={int(F.runaway.sum())})",
                     "auc_absz": _auc(F.absz.values, F.runaway.values),
                     "auc_progress": _auc(F.progress.values, F.runaway.values),
                     "auc_cusum": _auc(F.cusum.values, F.runaway.values)})
    print(pd.DataFrame(rows).round(3).to_string(index=False))
    pd.DataFrame(rows).to_csv(OUT / "t8_detector_auc.csv", index=False)
    prow = [run(P, "baseline", **CURRENT)[0]]
    for h in (4, 6, 8, 12):
        prow.append(run(P, f"cusum h={h} + cooldown", **{**CURRENT, "EXIT_CUSUM_H": h, "EXIT_COOLDOWN": True})[0])
    save("t8_cusum_pnl", prow)


def t9():
    """Overlapping books: 6 walk-forward grids offset by 0..5 months (RLF/GGR)."""
    rows, dailies = [], []
    for off in range(6):
        with H.overrides(WINDOW_OFFSET_M=off):
            P = H.prepare(splits=("train",))
            r, _, d = run(P, f"offset {off}m", **CURRENT)
        rows.append(r)
        dailies.append(d.rename(off))
    D = pd.concat(dailies, axis=1)
    D = D[D.index < pd.Timestamp(cfg.TRAIN_END)].loc[D.dropna().index.min():]
    avg = D.fillna(0.0).mean(axis=1)
    rows.append({"config": "average of 6 books (common span)", **H.metrics(avg, pd.DataFrame())})
    save("t9_overlapping_books", rows, ["config", "sharpe", "ann", "max_dd", "trades"])


def t10(P):
    """Engle-Granger order dependence among TRAIN candidates (first 4 windows)."""
    from statsmodels.tsa.stattools import coint
    from pairs import universe as uni
    flips = n = agree_acc = 0
    for w in P[:4]:
        fpr = w["fprices"]
        elig = uni.eligible_tickers(fpr, w["tprices"], uni.load_universe())
        for a, b, _ in uni.candidate_pairs(elig, uni.load_universe()):
            ya, yb = np.log(fpr[a].values), np.log(fpr[b].values)
            p1, p2 = coint(ya, yb)[1], coint(yb, ya)[1]
            acc1, acc2 = p1 < cfg.COINT_ALPHA, p2 < cfg.COINT_ALPHA
            n += 1
            flips += acc1 != acc2
            agree_acc += acc1 and acc2
    print(f"candidates {n}: accepted in both orders {agree_acc}, decision flips with order {flips} "
          f"({flips / n:.1%}); flips as share of all accepted-either {flips / max(1, flips + agree_acc):.1%}")


def t11(P):
    """ENTRY x EXIT_TP grid, net of costs (with the adopted exit management)."""
    rows = []
    for e in (1.5, 1.75, 2.0, 2.25, 2.5):
        for tp in (-1.0, -0.75, -0.5, -0.25, 0.0):
            rows.append(run(P, f"entry {e} / exit {tp}", **{**CURRENT, "ENTRY": e, "EXIT_TP": tp})[0])
    df = save("t11_entry_exit", rows)
    print(df.pivot_table(index=df.config.str.extract(r"entry ([\d.]+)")[0],
                         columns=df.config.str.extract(r"exit (-?[\d.]+)")[0], values="sharpe").round(3))


def t13(P):
    """Ranking by SSD + crossings (Do-Faff style); book vol targeting."""
    def crossings(f):
        s = np.asarray(f.spread) - f.mu_e
        return int((np.sign(s[1:]) != np.sign(s[:-1])).sum())

    def rank_combo(cand):
        if not cand:
            return cand
        ssd_r = {id(f): i for i, f in enumerate(sorted(cand, key=lambda f: f.ssd))}
        cr_r = {id(f): i for i, f in enumerate(sorted(cand, key=lambda f: -crossings(f)))}
        return sorted(cand, key=lambda f: ssd_r[id(f)] + cr_r[id(f)])

    rows = [run(P, "SSD rank (current)", **CURRENT)[0],
            run(P, "SSD + crossings rank", rank=rank_combo, **CURRENT)[0],
            run(P, "crossings rank only", rank=lambda c: sorted(c, key=lambda f: -crossings(f)), **CURRENT)[0]]
    for tv in (0.04, 0.06, 0.08):
        rows.append(run(P, f"book vol target {tv:.0%}", **{**CURRENT, "BOOK_VOL_TARGET": tv})[0])
    save("t13_rank_voltarget", rows)


def t13b(P):
    """Partial cointegration (Clegg-Krauss) proxy: local level + AR(1) fit on formation
    spread -> R2_MR; does it separate runaways (AUC) and predict pair P&L (Spearman)?"""
    import warnings
    from statsmodels.tsa.statespace.structural import UnobservedComponents
    _, t, _ = run(P, "baseline", **CURRENT)
    recs = []
    for w in P:
        for f in H.nominate(w):
            y = np.asarray(f.spread, float)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                try:
                    r = UnobservedComponents(y, level="llevel", autoregressive=1).fit(disp=False)
                    p = dict(zip(r.model.param_names, r.params))
                    rho, s2m, s2r = p["ar.L1"], p["sigma2.ar"], p["sigma2.level"]
                    r2 = 2 * s2m / (2 * s2m + (1 + rho) * s2r)
                except Exception:
                    r2 = np.nan
            recs.append({"pair": f"{f.t_i}-{f.t_j}", "window_start": w["trade_start"], "r2_mr": r2})
    R = pd.DataFrame(recs)
    t = t.copy()
    t["runaway"] = (t.exit_reason == "force_close") & (t.exit_z.abs() > t.entry_z.abs())
    M = t.merge(R, on=["pair", "window_start"])
    pp = M.groupby(["pair", "window_start"]).agg(pnl=("net_return", "sum"), r2=("r2_mr", "first")).dropna()
    print(f"R2_MR over nominations: median {R.r2_mr.median():.3f}, p10 {R.r2_mr.quantile(.1):.3f}, "
          f"share > 0.5: {(R.r2_mr > 0.5).mean():.1%}")
    print(f"AUC(low R2_MR -> runaway) = {_auc(-M.r2_mr.values, M.runaway.values):.3f}; "
          f"Spearman(R2_MR, pair-window P&L) = {spearmanr(pp.r2, pp.pnl)}")
    R.to_csv(OUT / "t13b_partial_coint.csv", index=False)


def t10b(P):
    """EG order: keep only pairs that are cointegrated in BOTH regression orders."""
    from statsmodels.tsa.stattools import coint
    cache = {}

    def both(w):
        out = []
        for f in w["verified"]:
            key = (f.t_i, f.t_j, w["trade_start"])
            if key not in cache:
                fp = w["fprices"]
                cache[key] = coint(np.log(fp[f.t_j].values), np.log(fp[f.t_i].values))[1] < cfg.COINT_ALPHA
            if cache[key]:
                out.append(f)
        return out
    rows = [run(P, "one order (current)", **CURRENT)[0], run(P, "both orders required", pool=both, **CURRENT)[0]]
    save("t10b_eg_both_orders", rows)


def t12(P):
    """Kalman-A innovation signal vs the adopted spread signal, same costs/lag/basis."""
    rows = [run(P, "adopted (ewma-level spread)", **CURRENT)[0],
            run(P, "frozen-level spread", **{**CURRENT, "Z_LEVEL": "formation"})[0]]
    for d in (1e-7, 1e-6):
        rows.append(run(P, f"kalman_a delta={d:g}", **{**CURRENT, "Z_SIGNAL": "kalman_a", "KALMAN_DELTA": d})[0])
    save("t12_kalman_a_net", rows)


def t9b():
    """Are the adopted levers robust to timing luck? Evaluate the cumulative configs on all
    six offset books (and with the PIT-200 screen), averaging daily returns across books."""
    from pairs import selection as sel
    base = {"RETURN_BASIS": "gross", "REQUIRE_SHORTABLE": True, "COST_CASH_BPS": 17.0,
            "COST_FUT_BPS": 8.0, "EXECUTION_LAG": 1}
    configs = {"costs, frozen level, SSD": {**base, "Z_LEVEL": "formation", "RANK_BY": "ssd"},
               "+ EWMA level": {**base, "Z_LEVEL": "ewma", "Z_LEVEL_HALFLIFE": 40, "RANK_BY": "ssd"},
               "+ SSD+crossings rank": {**base, "Z_LEVEL": "ewma", "Z_LEVEL_HALFLIFE": 40,
                                        "RANK_BY": "ssd_crossings"}}
    rows, daily = [], {}
    for pit in (0, 200):
        for off in range(6):
            with H.overrides(WINDOW_OFFSET_M=off, PIT_TURNOVER_TOP_N=pit):
                P = H.prepare(splits=("train",))
            for name, kv in configs.items():
                with H.overrides(**kv):
                    m, _, d = H.evaluate(P, "train", rank=sel.rank_verified)
                rows.append({"config": f"PIT {pit or 'off'} | off {off} | {name}", **m})
                daily.setdefault((pit, name), []).append(d)
    summ = []
    for (pit, name), ds in daily.items():
        D = pd.concat(ds, axis=1)
        D = D[D.index < pd.Timestamp(cfg.TRAIN_END)].loc[D.dropna().index.min():]
        per = [r["sharpe"] for r in rows if r["config"].startswith(f"PIT {pit or 'off'} |")
               and r["config"].endswith(name)]
        summ.append({"config": f"PIT {pit or 'off'} | 6-book avg | {name}",
                     **H.metrics(D.fillna(0.0).mean(axis=1), pd.DataFrame()),
                     "min_book_sharpe": min(per), "max_book_sharpe": max(per),
                     "books_improved_vs_prev": None})
    save("t9b_offsets_detail", rows, ["config", "sharpe", "ann", "max_dd", "trades"])
    df = save("t9b_offsets_summary", summ, ["config", "sharpe", "ann", "max_dd",
                                             "min_book_sharpe", "max_book_sharpe"])
    # per-book step gains
    R = pd.DataFrame(rows)
    for pit in ("off", 200):
        sub = R[R.config.str.startswith(f"PIT {pit} |")]
        piv = sub.assign(book=sub.config.str.extract(r"off (\d)")[0],
                         cfg_=sub.config.str.split(" \\| ").str[-1]).pivot(index="book", columns="cfg_", values="sharpe")
        print(f"\nPIT {pit}: per-book Sharpe\n{piv.round(3).to_string()}")


# Adopted settings accumulate here as tests conclude (mirrors config.py once adopted).
CURRENT = {"RETURN_BASIS": "gross", "REQUIRE_SHORTABLE": True,   # t2, t3 adopted
           "COST_CASH_BPS": 17.0, "COST_FUT_BPS": 8.0,                # t6 adopted (central estimate)
           "Z_LEVEL": "ewma", "Z_LEVEL_HALFLIFE": 40}                  # t5b adopted


RANK = rank_ssd_crossings   # t13 adopted


if __name__ == "__main__":
    P = None
    for name in sys.argv[1:]:
        fn = globals()[name]
        if fn.__code__.co_argcount:
            P = P or base_prep()
            fn(P)
        else:
            fn()
