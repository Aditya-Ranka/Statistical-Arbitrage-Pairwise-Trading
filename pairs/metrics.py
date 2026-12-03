"""Performance metrics: equity curve, Sharpe, drawdown, annualization, and the
two RLF return measures (committed vs employed capital).

All inputs are daily portfolio returns (gross, no costs). rf = 0.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as cfg


def equity_curve(daily_returns: pd.Series) -> pd.Series:
    """Cumulative wealth (starts at 1.0) from a daily return series."""
    return (1.0 + daily_returns.fillna(0.0)).cumprod()


def max_drawdown(equity: pd.Series) -> float:
    if len(equity) == 0:
        return 0.0
    peak = equity.cummax()
    return float((equity / peak - 1.0).min())


def annualized_return(equity: pd.Series, n_days: int) -> float:
    if len(equity) == 0 or n_days <= 0:
        return 0.0
    total = float(equity.iloc[-1])
    years = n_days / cfg.TRADING_DAYS_PER_YEAR
    if years <= 0 or total <= 0:
        return 0.0
    return float(total ** (1.0 / years) - 1.0)


def sharpe(daily_returns: pd.Series) -> float:
    r = daily_returns.fillna(0.0)
    sd = r.std(ddof=1)
    if sd == 0 or np.isnan(sd):
        return 0.0
    return float((r.mean() - cfg.RISK_FREE) / sd * np.sqrt(cfg.TRADING_DAYS_PER_YEAR))


def summarize(daily_returns: pd.Series, trades_df: pd.DataFrame,
              pairs_traded: int, label: str):
    """Return (summary_dict, equity_curve) for one capital measure."""
    eq = equity_curve(daily_returns)
    has_trades = trades_df is not None and len(trades_df) > 0
    summary = {
        "label": label,
        "cumulative_return": float(eq.iloc[-1] - 1.0) if len(eq) else 0.0,
        "annualized_return": annualized_return(eq, len(daily_returns)),
        "sharpe": sharpe(daily_returns),
        "max_drawdown": max_drawdown(eq),
        "total_trades": int(len(trades_df)) if has_trades else 0,
        "win_rate": float((trades_df["net_return"] > 0).mean()) if has_trades else 0.0,
        "avg_holding_days": float(trades_df["holding_days"].mean()) if has_trades else 0.0,
        "pairs_traded": int(pairs_traded),
    }
    return summary, eq


def vol_target(daily_returns: pd.Series) -> pd.Series:
    """Scale the whole book to BOOK_VOL_TARGET annualized vol using trailing realized vol,
    lagged one bar (no lookahead), leverage capped at BOOK_MAX_LEVERAGE (ADR-0025).
    Identity when BOOK_VOL_TARGET == 0."""
    if cfg.BOOK_VOL_TARGET <= 0 or len(daily_returns) == 0:
        return daily_returns
    r = daily_returns.fillna(0.0)
    vol = r.rolling(cfg.BOOK_VOL_LOOKBACK, min_periods=20).std(ddof=1) \
        * np.sqrt(cfg.TRADING_DAYS_PER_YEAR)
    lev = (cfg.BOOK_VOL_TARGET / vol).shift(1).clip(upper=cfg.BOOK_MAX_LEVERAGE).fillna(1.0)
    return r * lev

