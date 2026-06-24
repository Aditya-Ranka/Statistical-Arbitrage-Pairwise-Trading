"""Cointegration-selected, time-series-verified pairs-trading backtest.

Two-stage method:
  Stage A  selection      — Engle-Granger cointegration  (Krauss "cointegration approach")
  Stage B  verification   — ADF + OU/AR(1) half-life      (Krauss "time series approach")

Provisional / GROSS of costs (no transaction costs, market impact, short-borrow or taxes).
See README.md.
"""
