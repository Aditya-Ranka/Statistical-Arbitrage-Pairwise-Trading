"""Round-3 breadth-book tests (ADR-0030). The breadth-reversal family is CLOSED (ADR-0029)
and its 2022-25 window is spent, so these are TRAIN decisions; later years are descriptive.

  C6  A-L volume conditioning: fade residual moves made on LOW volume, shrink those on high
      volume (Avellaneda-Lee 2010 'trading time'; Llorente et al. 2002).
  D1b where the K1 edge is earned: overnight (close->open) vs intraday (open->close), and the
      same book filled at the NEXT OPEN instead of the next close (Lou-Polk-Skouras 2019).
  D1c intraday-only residual reversal (signal built from open->close residuals only).

    uv run --project ~/quant python -m research.breadth_round3
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from pairs import config as cfg
from research import breadth as B
from research import combos as C
from research import final_stack as F
from research.opens import load_opens

OUT = cfg.ROOT / "outputs" / "round3"
LOOKS = F.LOOKS
PERIODS = [("TRAIN 16-18", "2016-01-01", "2019-01-01"), ("TRAIN 19-21", "2019-01-01", cfg.TRAIN_END),
           ("TRAIN 16-21", "2016-01-01", cfg.TRAIN_END),
           ("2022-25 descriptive", cfg.TRAIN_END, "2026-01-01")]


def k1_weights(res, elig, sector, mult=None):
    tgt = B.scale(sum(C.zscore_target(res, elig, sector, L) for L in LOOKS))
    if mult is not None:
        tgt = B.scale(tgt * mult)
    return C.band_trade(tgt, 0.25, 1.0)


def costs(W_fill):
    dW = W_fill.diff().fillna(W_fill)
    buys, sells = dW.clip(lower=0).sum(axis=1), (-dW.clip(upper=0)).sum(axis=1)
    roll = W_fill.clip(upper=0).abs().sum(axis=1) * 2 * cfg.COST_FUT_BPS / 1e4 / cfg.FUT_ROLL_DAYS
    return (buys * cfg.COST_CASH_BPS + sells * cfg.COST_FUT_BPS) / 1e4 + roll


def row(name, g, n):
    out = {"book": name}
    for lab, lo, hi in PERIODS:
        out[f"gross {lab}"] = F.stats(g, lo, hi)["sharpe"]
        out[f"net {lab}"] = F.stats(n, lo, hi)["sharpe"]
    return out


def main():
    px, vol, sector = B.load_panel()
    op = load_opens(px.columns.tolist(), cfg.START_DATE, cfg.END_DATE).reindex(index=px.index, columns=px.columns)
    elig, r_sig, r = B.eligibility(px, vol)
    jumps = r.abs() > 0.25
    on = np.log(op / px.shift(1)).where(~jumps)            # overnight close(t-1) -> open(t)
    intra = np.log(px / op).where(~jumps)                   # intraday open(t) -> close(t)
    on, intra = on.where(op.notna(), 0.0), intra.where(op.notna(), r)   # no open: all in intraday
    res, beta = B.residuals(r_sig, sector)
    rows = []

    # baseline K1 (close fills, lag 1) and its overnight/intraday P&L split
    W = k1_weights(res, elig, sector)
    g, n, _ = B.book_returns(W, r)
    rows.append(row("K1 close fill lag1 (baseline)", g, n))
    Wh = W.shift(2)                                          # weight earning day t's return
    rows.append(row("  K1 P&L earned OVERNIGHT", (Wh * on.fillna(0)).sum(axis=1),
                    (Wh * on.fillna(0)).sum(axis=1)))
    rows.append(row("  K1 P&L earned INTRADAY", (Wh * intra.fillna(0)).sum(axis=1),
                    (Wh * intra.fillna(0)).sum(axis=1)))

    # D1b: signal at close t, fill at OPEN t+1 (half a bar earlier than lag 1)
    Wo = W.shift(1)                                          # held from open t (signal close t-1)
    g_open = (W.shift(2) * on.fillna(0)).sum(axis=1) + (Wo * intra.fillna(0)).sum(axis=1)
    rows.append(row("K1 next-OPEN fill", g_open, g_open - costs(Wo)))

    # D1c: reversal built from intraday residuals only
    res_i, _ = B.residuals(intra, sector)
    Wi = k1_weights(res_i, elig, sector)
    gi, ni, _ = B.book_returns(Wi, r)
    rows.append(row("K1 on INTRADAY residuals only", gi, ni))

    # C6: A-L volume conditioning (5d volume vs trailing 60d median, known at t)
    rv = (vol.rolling(5, min_periods=3).mean() / vol.rolling(60, min_periods=40).median()).clip(0.3, 5)
    for lab, mult in (("C6 soft: weight / rel-volume", 1.0 / rv.clip(0.5, 3)),
                      ("C6 hard: drop names with rel-volume > 2", (rv <= 2).astype(float)),
                      ("C6 inverse (control): weight x rel-volume", rv.clip(0.5, 3))):
        Wv = k1_weights(res, elig, sector, mult=mult.fillna(1.0))
        gv, nv, _ = B.book_returns(Wv, r)
        rows.append(row(lab, gv, nv))

    df = pd.DataFrame(rows)
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / "breadth_round3.csv", index=False)
    with pd.option_context("display.width", 250):
        print(df.round(2).to_string(index=False))


if __name__ == "__main__" and len(__import__("sys").argv) == 1:
    main()


# ----------------------------------------------------------------------------- combo
def fills(W, r, on, intra, how):
    """P&L of signal weights W (decided at close t) under a fill rule on day t+1.
    close: lag-1 close fill (B.book_returns). open / twap: fill at the open / at the
    midpoint of log(open) and log(close) of t+1 (day-TWAP proxy)."""
    if how == "close":
        g, n, _ = B.book_returns(W, r)
        return g, n
    f = 1.0 if how == "open" else 0.5          # share of the intraday move earned after fill
    on, intra = on.fillna(0.0), intra.fillna(0.0)
    g = (W.shift(2) * (on + (1 - f) * intra)).sum(axis=1) + (W.shift(1) * (f * intra)).sum(axis=1)
    return g, g - costs(W.shift(1))


def combo_book(px, vol, sector, op, how, volcond=True):
    elig, r_sig, r = B.eligibility(px, vol)
    jumps = r.abs() > 0.25
    on = np.log(op / px.shift(1)).where(~jumps)
    intra = np.log(px / op).where(~jumps)
    on, intra = on.where(op.notna(), 0.0), intra.where(op.notna(), r)
    res, _ = B.residuals(r_sig, sector)
    mult = None
    if volcond:
        rv = (vol.rolling(5, min_periods=3).mean() / vol.rolling(60, min_periods=40).median()).clip(0.3, 5)
        mult = (1.0 / rv.clip(0.5, 3)).fillna(1.0)
    W = k1_weights(res, elig, sector, mult=mult)
    return fills(W, r, on, intra, how)


def combo_main():
    px, vol, sector = B.load_panel()
    op = load_opens(px.columns.tolist(), cfg.START_DATE, cfg.END_DATE).reindex(index=px.index, columns=px.columns)
    pxf, volf, secf = B.load_panel("2025-01-01", "2026-12-02")
    opf = load_opens(pxf.columns.tolist(), "2025-01-01", "2026-12-02").reindex(index=pxf.index, columns=pxf.columns)
    rows, streams = [], {}
    for lab, how, vc in (("K1 close (round 2)", "close", False), ("K1 + volume cond., close", "close", True),
                         ("K1 + volume cond., TWAP fill", "twap", True),
                         ("K1 + volume cond., OPEN fill", "open", True), ("K1, OPEN fill", "open", False)):
        g, n = combo_book(px, vol, sector, op, how, vc)
        gf, nf = combo_book(pxf, volf, secf, opf, how, vc)
        rr = row(lab, g, n)
        rr["gross fresh Jun-Nov26"] = F.stats(gf, "2026-06-01", "2026-12-02")["sharpe"]
        rr["net fresh Jun-Nov26"] = F.stats(nf, "2026-06-01", "2026-12-02")["sharpe"]
        rows.append(rr)
        streams[lab] = n
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "breadth_combo.csv", index=False)
    pd.DataFrame(streams).to_csv(OUT / "breadth_combo_streams.csv")
    df.columns = [c.replace("TRAIN ", "").replace(" descriptive", "") for c in df.columns]
    with pd.option_context("display.width", 250):
        print(df.round(2).to_string(index=False))


if __name__ == "__main__" and len(__import__("sys").argv) > 1 and __import__("sys").argv[1] == "combo":
    combo_main()
