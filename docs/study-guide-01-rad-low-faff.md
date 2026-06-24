# Study Guide 1 — "The Profitability of Pairs Trading Strategies: Distance, Cointegration, and Copula Methods"

*Rad, Low & Faff. Study of the US equity market 1962–2014 comparing three pairs-trading strategies with time-varying transaction costs.*

---

## Part 0 — The big idea: statistical arbitrage

**Statistical arbitrage** = any strategy that uses a statistical model to exploit *apparent* mispricing between assets while staying **market-neutral** (no net bet on market direction).

**Pairs trading** is the simplest form. Take two stocks that historically move together. Their price gap ("spread") tends to stay roughly constant. When it widens:
- **Short the winner** (relatively expensive),
- **Buy the loser** (relatively cheap),
- **wait for the gap to close**, then unwind both legs for profit.

Long $1 / short $1 simultaneously ⇒ profit on the *relative* move regardless of overall market direction ⇒ **market-neutral**.

History: invented 1980s by Gerry Bamberger & Nunzio Tartaglia's quant group at Morgan Stanley; famously used by LTCM.

**The three methods differ in ONE thing: how they define "the two stocks have diverged."**
- **Distance Method (DM)** — raw price gap is wide (≥ 2 std deviations).
- **Cointegration** — a statistically-justified equilibrium spread is wide.
- **Copula** — a probability model says one stock is mispriced relative to the other.

Everything else (the trading machinery) is shared.

---

## Part 1 — Universal skeleton of a pairs trade

**Two stages:**
- **Formation period (12 months):** decide *which* pairs to trade + estimate "normal" parameters.
- **Trading period (6 months):** watch live, open on divergence, close on re-convergence.

Shared conventions:
- **Normalized price:** cumulative total-return index (dividends reinvested, splits adjusted), scaled to **$1 at start of period**. Makes a $5 and a $500 stock comparable; bakes in dividends. Renormalize to $1 again at start of trading period.
- **Top 20 pairs** selected per formation period.
- **Overlapping portfolios:** start a fresh 6-month trading period *every month* ⇒ **6 portfolios run in parallel**; reported monthly return = equal-weighted average of the 6.
- **Multiple round-trips:** within one trading period a pair can open/close/re-open several times.

---

## Part 2 — Method 1: Distance Method (DM) [benchmark]

**Selection (formation):**
1. Normalize each stock to $1 at formation start.
2. For every candidate pair: `SSD = Σ_t (P1_norm(t) − P2_norm(t))²`.
3. **Lower SSD = tighter co-movement = better.** Pick 20 lowest-SSD pairs.
4. Record spread std **σ** during formation.

**Trading:**
1. Renormalize to $1 at trading start.
2. Track spread = P1 − P2.
3. **Open** when |spread| diverges ≥ **2σ**. Long cheap, short expensive, $1 each (self-financing).
4. **Close** when spread returns to **0**.
5. Re-monitor.

**Weakness:** the 2σ threshold for low-volatility pairs is a tiny absolute move ⇒ trade can "converge" at a net loss after costs. Tested fix = **MTDM** (open at `2σ + transaction costs`): same mean return, higher volatility ⇒ slightly worse risk-adjusted.

*Build this first — it's the skeleton the other two reuse.*

---

## Part 3 — Method 2: Cointegration Method

**Concept 1 — Stationarity:**
- **I(0) (stationary):** stable mean/variance, mean-reverting.
- **I(1):** non-stationary, but *first difference* is stationary. Stock prices ≈ I(1) (random walk); returns ≈ I(0).
You can't trade a random walk's level — no fair value to revert to.

**Concept 2 — Cointegration:** two I(1) series are cointegrated if some linear combination is stationary:
```
X2,t − β·X1,t = u_t      (u_t stationary)      ... (eq.1)
```
`u_t` = the **spread**; `β` = cointegration coefficient. Stronger than correlation — a long-run *equilibrium*.

**Concept 3 — Error Correction Model (ECM):**
```
ΔX2,t = α2·(X2,t-1 − β·X1,t-1) + noise        ... (eq.2)
```
"Today's change is partly a correction proportional to yesterday's disequilibrium." `α` = speed of correction ⇒ guarantees mean reversion. Also: holding 1 share of stock 2 short β shares of stock 1 ⇒ profit = change in spread.

**Selection (efficient 2-step):**
1. Pre-sort by SSD (cheap).
2. Walk the list, run a cointegration test on each, keep going until **20 cointegrated** pairs with smallest SSD. Discard non-cointegrated.

**Engle–Granger 2-step:** Step 1 OLS regress X2 on X1 → β + residuals (spread). Step 2 ADF-test residuals for stationarity / fit ECM.

**Trading:**
1. `spread_t = X2,t − β·X1,t`; compute formation mean `μe`, std `σe`.
2. Z-score: `spread_norm = (spread − μe)/σe`.
3. **Open** when |spread_norm| > 2. β-weighted sizing:
   - below −2 → buy $1 of stock 2, short $β of stock 1.
   - above +2 → short $(1/β) of stock 2, buy $1 of stock 1.
4. **Close** at spread_norm = 0.

**Result:** ≈ identical to DM (slightly lower return, slightly higher Sharpe). **Best strategy in crises.**

*Tools: `statsmodels` OLS + `adfuller` (or `coint`).*

---

## Part 4 — Method 3: Copula Method [capstone]

**Why:** DM & cointegration assume linear, symmetric dependence. Equities have **asymmetric tail dependence** (crash together harder than rally). Copulas model any dependence shape including fat tails.

**Concept 1 — Sklar's theorem:** a copula is a joint distribution with Uniform(0,1) marginals.
```
F(x1,x2) = C( F1(x1), F2(x2) )        ... (eq.8)
```
Splits a joint distribution into (a) marginals `F1,F2` (each stock alone) and (b) copula `C` (pure dependence). Key trick: `U = F(X)` is Uniform(0,1). Model marginals and dependence independently.

**Concept 2 — IFM (Inference for Margins) 2-step fit, per top-20 SSD pair:**
- **Step 1 — marginals:** fit each stock's daily returns to best of {Extreme Value, Generalized Extreme Value, Logistic, Normal}. *Logistic wins 86%.*
- **Step 2 — copula:** transform to uniforms, fit best of {Clayton, Rotated Clayton, Gumbel, Rotated Gumbel, Student-t} by max log-likelihood → lowest AIC/BIC. *Student-t wins 62% ⇒ fat tails matter.* (Clayton = lower-tail, Gumbel = upper-tail, Student-t = symmetric fat tails.)

**Concept 3 — trading signal (conditional probability):**
```
h1(u1|u2) = ∂C/∂u2 = P(U1 ≤ u1 | U2 = u2)     ... (eq.11)
h2(u2|u1) = ∂C/∂u1 = P(U2 ≤ u2 | U1 = u1)
```
- `h1 = 0.5` → stock 1 where expected.
- `h1 > 0.5` → overvalued (room to fall).
- `h1 < 0.5` → undervalued (room to rise).

**Mispricing index** (reset to 0 at trading start, accumulate daily):
```
m1 = h1 − 0.5     M1,t = M1,t-1 + m1        ... (eqs.12,13)
m2 = h2 − 0.5     M2,t = M2,t-1 + m2
```

**Trading:**
- **Open** when one cumulative index > **+0.5** while the other < **−0.5**. Long undervalued, short overvalued.
- **Close** when both M1, M2 return to **0**.

**Behavior:** signal based on *probability of mispricing*, not the price spread ⇒
- **60% unconverged trades** (big weakness, drags return to ~5 bps after costs),
- but converged trades competitive (~3.95%), unconverged trades have best risk profile, and **trade frequency stable over time**. A **stop-loss** would fix most of the weakness.

*Tools: `scipy.stats` (marginals), a copula library (`copulas`/`copulae`) or hand-coded log-likelihoods + Table 2 h-functions.*

---

## Part 5 — Transaction costs (decisive)

Time-varying (a flat fee over 50 yrs is unrealistic):
- **Commissions:** 70 bps (1962) → 9 bps (recent).
- **Market impact:** 30 bps (1962–1988), 20 bps (1989+).
- **Short cost:** ignored (liquid large stocks only).
- A complete pairs trade = **two round-trips** ⇒ **double** the costs.

This is why after-cost (38/33/5 bps) ≪ before-cost (91/85/43 bps).

---

## Part 6 — Performance measurement

**Two return definitions:**
```
Return on EMPLOYED  capital = Σ pair returns / (pairs that actually traded)
Return on COMMITTED capital = Σ pair returns / 20   (all nominated)
```
Committed = more conservative (charges for idle capital), closer to hedge-fund reporting. Paper reports mostly *employed*. (Idle capital earns no interest ⇒ returns slightly underestimated.)

**Risk-adjusted (returns aren't normal ⇒ Sharpe understates risk):**
- Lower partial moments (downside only): **Omega, Sortino, Kappa 3.**
- Drawdown: **Max Drawdown, Calmar, Sterling, Burke.**
Report at least a Sortino + a Calmar, not just Sharpe.

---

## Part 7 — Key empirical findings

| Method | Before costs (monthly) | After costs (monthly) |
|---|---|---|
| Distance | 91 bps | 38 bps |
| Cointegration | 85 bps | 33 bps |
| Copula | 43 bps | 5 bps |

1. **DM ≈ Cointegration** on nearly everything; cointegration marginally better Sharpe + best in crises; DM marginally better after costs.
2. **Copula underperforms** — entirely due to 60% unconverged trades; its converged trades are competitive.
3. **Copula trade frequency is stable over time;** DM & cointegration trades dried up since ~2009 (DM −40%, coint −35%, copula −15% from 2007–11 to 2012–14). Simple arbitrage has been competed away.
4. **Student-t copula chosen 62%** ⇒ real equity dependence has fat tails.
5. All strategies do **better in crisis periods** ⇒ genuine market-neutral diversifiers.

---

## Part 8 — Risk-factor analysis ("is it real alpha?")

Regress monthly returns on factor models (Newey–West SEs, 6 lags, to handle overlap autocorrelation):
- FF 3-factor (Market, SMB, HML) + Momentum + Liquidity.
- FF 5-factor (adds RMW = profitability, CMA = investment).

Findings:
- **Large significant alphas survive** all models ⇒ profit is real, not disguised factor risk.
- **No significant market beta** ⇒ market-neutral confirmed.
- **Negative loading on liquidity & momentum** for DM/coint; copula not explained by liquidity (distinct).

Template for your project's "is it real?" section.

---

## Part 9 — Build order for the project

1. **Data layer** — daily prices (CRSP / `yfinance` / Nasdaq Data Link / WRDS). Dividend-adjusted, normalized-to-$1 index. Filter illiquid/penny stocks (drop bottom-decile mktcap, price < $1, non-trading days).
2. **DM engine + backtester** — SSD selection → 2σ/0 trading loop → trade ledger. Reusable skeleton.
3. **Transaction-cost module** — time-varying commission + market impact, doubled per pairs trade.
4. **Performance/reporting** — returns (employed+committed), Sharpe/Sortino/Calmar/maxDD, cumulative-return plot, converged vs unconverged.
5. **Cointegration engine** — Engle–Granger (OLS β + ADF) → z-scored spread → β-weighted trading loop.
6. **Copula engine** — marginal fit → copula fit (AIC/BIC) → h-functions → mispricing index → trading loop.
7. **Analysis** — factor regressions, crisis-vs-normal, threshold sensitivity, sub-period trends.

Realistic student scope: a few hundred liquid stocks (e.g., S&P 500) over ~10–20 years. Stack: Python (`pandas`, `numpy`, `statsmodels`, `scipy`, a copula lib).
