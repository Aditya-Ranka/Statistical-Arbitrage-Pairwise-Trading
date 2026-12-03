"""Round-3 test runner (ADR-0030). TRAIN only; every lever judged on the 6-book average
(offsets 0..5 months, ADR-0023) and must improve both TRAIN halves (2016-18, 2019-21).

    uv run --project ~/quant python -m research.round3 <test> [<test> ...]
Tests: base d1 d2 f1 c5 c7a c7b e1 d3
"""
from __future__ import annotations

import pickle
import sys

import numpy as np
import pandas as pd

from pairs import backtest as bt
from pairs import config as cfg
from pairs import metrics as met
from pairs import selection as sel
from pairs import universe as uni
from research import harness as H

OUT = cfg.ROOT / "outputs" / "round3"
OFFSETS = range(6)
H1, END = pd.Timestamp("2019-01-01"), pd.Timestamp(cfg.TRAIN_END)
_PREP = {}


def prep(offset, tag="base", **kv):
    key = (offset, tag)
    if key in _PREP:
        return _PREP[key]
    f = OUT / f"prep_{tag}_off{offset}.pkl"
    if f.exists():
        _PREP[key] = pickle.load(open(f, "rb"))
        return _PREP[key]
    with H.overrides(WINDOW_OFFSET_M=offset, **kv):
        P = H.prepare(splits=("train",))
    OUT.mkdir(parents=True, exist_ok=True)
    pickle.dump(P, open(f, "wb"))
    _PREP[key] = P
    return P


def six(label, tag="base", prep_kv=None, **ev):
    """6-book average daily (common span) + per-book Sharpe + halves."""
    books, per, trades = [], [], 0
    for o in OFFSETS:
        P = prep(o, tag, **(prep_kv or {}))
        with H.overrides(WINDOW_OFFSET_M=o):
            m, tdf, d = H.evaluate(P, "train", **ev)
        books.append(d.rename(o))
        per.append(m["sharpe"])
        trades += m["trades"]
    D = pd.concat(books, axis=1)
    D = D[D.index < END].loc[D.dropna().index.min():]
    avg = D.fillna(0.0).mean(axis=1)
    eq = met.equity_curve(avg)
    row = {"config": label, "sharpe6": met.sharpe(avg), "h16_18": met.sharpe(avg[avg.index < H1]),
           "h19_21": met.sharpe(avg[avg.index >= H1]), "ann": met.annualized_return(eq, len(avg)),
           "max_dd": met.max_drawdown(eq), "min_book": min(per), "max_book": max(per),
           "book0": per[0], "trades": trades / 6}
    print(f"{label:48s} 6-book {row['sharpe6']:.3f} ({row['h16_18']:.3f} / {row['h19_21']:.3f}) "
          f"books {row['min_book']:.2f}..{row['max_book']:.2f} ann {row['ann']:.2%} dd {row['max_dd']:.2%}",
          flush=True)
    return row, avg


def run_cfg(label, kv, **ev):
    with H.overrides(**kv):
        return six(label, **ev)


def save(name, rows):
    df = pd.DataFrame(rows)
    df.to_csv(OUT / f"{name}.csv", index=False)
    return df


# ------------------------------------------------------------------------- tests
def t_base():
    return save("base", [run_cfg("adopted (round-1 config)", {})[0]])


def t_d1():
    from research.opens import load_opens
    opens = load_opens(uni.load_universe()["ticker"].tolist())
    rows = [run_cfg("close fills, lag 1 (adopted)", {})[0],
            run_cfg("next-OPEN fills (signal close t, fill open t+1)", {"FILL_AT_OPEN": True},
                    opens=opens)[0],
            run_cfg("close fills, lag 0 (reference, unrealistic)", {"EXECUTION_LAG": 0})[0]]
    return save("d1_open_fills", rows)


def t_d1r():
    """D1 robustness: open fills with +10 bp/side slippage, and a day-TWAP proxy fill at
    sqrt(open*close) of the fill day (does not rely on the opening print)."""
    from pairs import data as datamod
    from research.opens import load_opens
    t = uni.load_universe()["ticker"].tolist()
    opens = load_opens(t)
    px = datamod.load_prices(t, cfg.START_DATE, cfg.END_DATE)
    twap = np.sqrt(opens.reindex_like(px) * px)
    rows = [run_cfg("next-OPEN fills +10bp/side slippage",
                    {"FILL_AT_OPEN": True, "COST_CASH_BPS": cfg.COST_CASH_BPS + 10,
                     "COST_FUT_BPS": cfg.COST_FUT_BPS + 10}, opens=opens)[0],
            run_cfg("day-TWAP proxy fill sqrt(O*C) of t+1", {"FILL_AT_OPEN": True}, opens=twap)[0],
            run_cfg("close fills lag 1 +10bp/side (reference)",
                    {"COST_CASH_BPS": cfg.COST_CASH_BPS + 10, "COST_FUT_BPS": cfg.COST_FUT_BPS + 10})[0]]
    return save("d1r_open_robust", rows)


def t_d2():
    return save("d2_long_futures", [run_cfg("long cash (adopted)", {})[0],
                                    run_cfg("long via futures when F&O", {"LONG_VIA_FUTURES": True})[0]])


# F1: OU-optimal entry per pair (Bertram 2010 / Leung-Li 2015 style), net of costs.
def _ou_entry(fit, cost_sd_units, grid=np.arange(1.25, 3.01, 0.25)):
    """Pick the entry a (in sigma_eq units) maximising expected NET return per unit time for
    an OU spread, exit at EXIT_TP. Expected trade length ~ mean first-passage time from a
    to the exit level, approximated by the OU formula T(a->e) = (1/theta) * integral; we use
    the standard approximation T ~ (sqrt(pi)/theta) * int_e^a exp(u^2/2) Phi(u) du... simplified
    to the numerically integrated Ricciardi form below."""
    hl = max(fit.half_life, 1.0)
    theta = np.log(2) / hl
    e = abs(cfg.EXIT_TP)                      # exit band (z units, exit at -0.5 means past mean)
    best, best_val = cfg.ENTRY, -np.inf
    from scipy.stats import norm
    for a in grid:
        u = np.linspace(-e, a, 400)            # passage from +a down to -e (z units)
        # mean first-passage time of OU (unit stationary sd) from a to level -e:
        # T = sqrt(2*pi)/theta * int_{-e}^{a} exp(u^2/2) * Phi(u) du   (Ricciardi-Sato)
        T = np.sqrt(2 * np.pi) / theta * np.trapz(np.exp(u ** 2 / 2) * norm.cdf(u), u)
        val = ((a + e) - 2 * cost_sd_units) / max(T, 1.0)
        if val > best_val:
            best, best_val = a, val
    return float(best)


def t_f1():
    def hook(f, w):
        sd = float(np.std(f.spread)) if hasattr(f, "spread") else 0.05
        scale = bt._basis_scale(f.beta)
        side, _ = bt.trade_cost_rates(+1, f.beta, f.t_i, f.t_j)
        f.entry_override = _ou_entry(f, (side / scale) / max(sd, 1e-6))
    def clear(f, w):
        f.entry_override = None
    rows = [run_cfg("fixed ENTRY 2.0 (adopted)", {}, fit_hook=clear)[0],
            run_cfg("OU-optimal entry per pair, net of costs", {}, fit_hook=hook)[0]]
    return save("f1_ou_entry", rows)


def _peer_hook():
    univ = uni.load_universe().set_index("ticker")["sector"]
    cache = {}
    def hook(f, w):
        key = id(w)
        if key not in cache:
            tp = w["tprices"]
            r5 = np.log(tp).diff(5)
            div = pd.DataFrame(index=tp.index, columns=tp.columns, dtype=float)
            sec = univ.reindex(tp.columns)
            for s, cols in sec.groupby(sec).groups.items():
                cols = list(cols)
                sub = r5[cols]
                n = sub.notna().sum(axis=1)
                tot = sub.sum(axis=1)
                for c in cols:
                    loo = (tot - sub[c].fillna(0)) / (n - sub[c].notna().astype(int)).replace(0, np.nan)
                    div[c] = sub[c] - loo
            cache[key] = div
        div = cache[key]
        f.peer_div = pd.DataFrame({"div_i": div[f.t_i], "div_j": div[f.t_j]})
    return hook


def t_c5():
    rows = [run_cfg("no peer confirmation (adopted)", {})[0],
            run_cfg("peer-confirmed divergence (intra-industry)", {"PEER_CONFIRM": True},
                    fit_hook=_peer_hook())[0]]
    return save("c5_peer_confirm", rows)


def t_c7a():
    rows = [run_cfg("no news filter (adopted)", {})[0]]
    for sig, rv in ((3.0, 2.0), (4.0, 2.0), (3.0, 0.0)):
        rows.append(run_cfg(f"news filter jump>{sig}sd relvol>{rv}",
                            {"NEWS_FILTER_SIGMA": sig, "NEWS_FILTER_RELVOL": rv})[0])
    return save("c7a_news_filter", rows)


def t_c7b():
    """Walk-forward meta-label: logistic model on entry features trained only on trades
    from earlier windows of the same book; veto bets with P(profit) < 0.5."""
    from sklearn.linear_model import LogisticRegression
    feats_log = []

    def feat(ctx):
        f, k, lag, z = ctx["fit"], ctx["k"], ctx["lag"], ctx["z"]
        ks = k - lag
        zv = float(z.iloc[ks] - z.iloc[max(0, ks - 5)]) * ctx["pos"]   # divergence speed
        mkt = np.log(ctx["sub"]).diff().iloc[max(0, ks - 21):ks + 1].std().mean()
        return [abs(float(z.iloc[ks])), np.log(max(f.half_life, 1)), abs(f.beta), zv, ks / len(z),
                sel.mean_crossings(f), float(mkt) if np.isfinite(mkt) else 0.0]

    rows = []
    for o in OFFSETS:
        P = prep(o)
        recs = []
        # pass 1: record features + outcomes of every bet (no veto)
        for wi, w in enumerate(P):
            for f in H.nominate(w):
                cur = []
                def g(ctx, cur=cur):
                    cur.append(feat(ctx)); return True
                tr, _ = bt.trade_pair(f, w["tprices"], w["trelvol"], form_prices=w["fprices"], entry_gate=g)
                for x, t in zip(cur, tr):
                    recs.append((wi, x, t.net_return > 0))
        model_by_w = {}
        for wi in range(len(P)):
            past = [(x, y) for (j, x, y) in recs if j < wi]
            if len(past) >= 150:
                X, y = np.array([p[0] for p in past]), np.array([p[1] for p in past])
                mu, sd = X.mean(0), X.std(0) + 1e-9
                m = LogisticRegression(C=0.5, max_iter=500).fit((X - mu) / sd, y)
                model_by_w[wi] = (m, mu, sd)
        feats_log.append(len(recs))
        _PREP[("meta", o)] = (P, model_by_w)

    def gate_for(w):
        o = gate_for.o
        P, models = _PREP[("meta", o)]
        wi = next(i for i, x in enumerate(P) if x is w)
        if wi not in models:
            return None
        m, mu, sd = models[wi]
        return lambda ctx: m.predict_proba(((np.array(feat(ctx)) - mu) / sd)[None])[0, 1] >= 0.5

    base_row, _ = run_cfg("no meta-label (adopted)", {})
    books, per = [], []
    for o in OFFSETS:
        gate_for.o = o
        m, _, d = H.evaluate(prep(o), "train", entry_gate=gate_for)
        books.append(d.rename(o)); per.append(m["sharpe"])
    D = pd.concat(books, axis=1)
    D = D[D.index < END].loc[D.dropna().index.min():]
    avg = D.fillna(0.0).mean(axis=1)
    eq = met.equity_curve(avg)
    row = {"config": "walk-forward meta-label veto P<0.5", "sharpe6": met.sharpe(avg),
           "h16_18": met.sharpe(avg[avg.index < H1]), "h19_21": met.sharpe(avg[avg.index >= H1]),
           "ann": met.annualized_return(eq, len(avg)), "max_dd": met.max_drawdown(eq),
           "min_book": min(per), "max_book": max(per), "book0": per[0]}
    print(row, flush=True)
    return save("c7b_meta_label", [base_row, row])


def t_e1():
    """Candidate pairs from formation-window return-correlation clusters instead of sectors
    (Sarmento-Horta 2020 / Han-He-Toh 2023 idea; price-only and point-in-time)."""
    from scipy.cluster.hierarchy import fcluster, linkage
    from scipy.spatial.distance import squareform
    import research.harness as HH
    real_cp, real_sel = HH.uni.candidate_pairs, HH.sel.select

    def clustered_select(k):
        def cp(elig, universe):
            return list(elig)                    # defer until formation prices are known
        def sl(fpr, elig):
            r = np.log(fpr[elig]).diff().iloc[1:]
            C = r.corr().fillna(0).values
            Dm = np.clip(1 - C, 0, 2); np.fill_diagonal(Dm, 0)
            lab = fcluster(linkage(squareform(Dm, checks=False), "average"), t=k, criterion="maxclust")
            pairs = [(elig[i], elig[j], f"c{lab[i]}") for i in range(len(elig))
                     for j in range(i + 1, len(elig)) if lab[i] == lab[j]]
            return real_sel(fpr, pairs)
        return cp, sl

    rows = [run_cfg("sector candidates (adopted)", {})[0]]
    for k in (20, 35):
        HH.uni.candidate_pairs, HH.sel.select = clustered_select(k)
        try:
            rows.append(six(f"correlation clusters k={k}", tag=f"e1k{k}")[0])
        finally:
            HH.uni.candidate_pairs, HH.sel.select = real_cp, real_sel
    return save("e1_corr_clusters", rows)


def t_d3():
    rows = []
    for n in (6, 10, 15, 20, 26):
        rows.append(six(f"N_PAIRS={n}", n_pairs=n)[0])
    return save("d3_npairs_capacity", rows)


def _twap():
    from pairs import data as datamod
    from research.opens import load_opens
    t = uni.load_universe()["ticker"].tolist()
    px = datamod.load_prices(t, cfg.START_DATE, cfg.END_DATE)
    op = load_opens(t)
    return np.sqrt(op.reindex_like(px) * px), op


def t_combo():
    """Survivors combined (TRAIN 6-book). Pre-stated choice rule: among rows that beat the
    adopted book in BOTH halves, pick the simplest whose 6-book Sharpe is within 0.05 of the best."""
    twap, op = _twap()
    T = {"FILL_AT_OPEN": True, "LONG_VIA_FUTURES": True}
    rows = [run_cfg("adopted (round 1)", {})[0],
            run_cfg("TWAP fill + long futures", T, opens=twap)[0]]
    for n in (8, 10, 12):
        rows.append(run_cfg(f"TWAP fill + long futures + N={n}", T, opens=twap, n_pairs=n)[0])
    rows.append(run_cfg("OPEN fill + long futures + N=10 (optimistic)", T, opens=op, n_pairs=10)[0])
    rows.append(run_cfg("TWAP + futures + N=10 + news 4sd", dict(T, NEWS_FILTER_SIGMA=4.0),
                        opens=twap, n_pairs=10)[0])
    rows.append(run_cfg("TWAP + futures + N=10, costs x1.5", dict(T, COST_CASH_BPS=1.5 * cfg.COST_CASH_BPS,
                        COST_FUT_BPS=1.5 * cfg.COST_FUT_BPS), opens=twap, n_pairs=10)[0])
    return save("combo", rows)


TESTS = {"combo": t_combo, "base": t_base, "d1": t_d1, "d1r": t_d1r, "d2": t_d2, "f1": t_f1, "c5": t_c5, "c7a": t_c7a,
         "c7b": t_c7b, "e1": t_e1, "d3": t_d3}

if __name__ == "__main__":
    for t in sys.argv[1:]:
        print(f"\n=== {t}", flush=True)
        print(TESTS[t]().round(3).to_string(index=False), flush=True)
