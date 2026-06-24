# Study Guide 2 — Krauss (2015): "Statistical Arbitrage Pairs Trading Strategies: Review and Outlook"

*A survey of 90+ papers. Where Study Guide 1 (Rad/Low/Faff) is a deep empirical comparison of three methods, this paper is the **map of the whole field**: it sorts every pairs-trading method into five approaches and critiques each. Use it to understand the landscape and to know what's possible beyond the three core methods.*

---

## The universal definition (recap)

Pairs trading = a **two-step process** (Gatev/Goetzmann/Rouwenhorst = "GGR"):
1. **Formation period:** find two securities whose prices moved together historically.
2. **Trading period:** monitor the spread; when prices diverge, **short the winner, buy the loser**; profit when the spread reverts.

Extensions:
- **Univariate:** one stock vs one stock.
- **Quasi-multivariate:** one stock vs a *weighted portfolio* of comovers.
- **Fully multivariate / "statistical arbitrage":** groups of stocks vs groups of stocks.

GGR's key result: ~11% annualized excess return, low systematic risk, **not** explained by reversal or momentum ⇒ a genuine market anomaly that survived out-of-sample after being published.

---

## The five approaches at a glance

| Approach | Idea | Selection | Trading signal |
|---|---|---|---|
| **1. Distance** | Nonparametric distance metric | SSD on normalized prices | Threshold rule (2σ) |
| **2. Cointegration** | Econometric equilibrium relationship | Formal cointegration test (Engle–Granger / Johansen) | Mostly GGR-style threshold |
| **3. Time series** | Model the spread as a mean-reverting process | *Ignored* — assumes pairs given | Optimal rules from OU / state-space models |
| **4. Stochastic control** | Optimal capital allocation across the legs | *Ignored* | HJB / optimal policy functions |
| **5. Other** | ML, copula, PCA | varies | varies |

**Big-picture insight (key takeaway of the whole survey):** approaches 1–2 are about *finding pairs* with simple trading rules; approaches 3–4 are about *sophisticated trading/sizing* but ignore selection. **The frontier is to combine them**: select with cointegration → trade with a time-series rule → size positions with stochastic control.

---

## Approach 1 — Distance (§2)

### Baseline = GGR
Cumulative total-return index, normalized to $1; SSD over all `n(n−1)/2` pairs; trade top 20; open at 2σ divergence, close on mean reversion / period end / delisting. Strengths: model-free, easy, robust to data snooping, statistically significant risk-adjusted returns.

### The central critique of SSD (important — this motivates everything else)
Decompose the SSD:
```
SSD = V(spread)  +  (mean of spread)²        ... (eq.2)
       variance       squared drift
```
A rational trader wants **high spread variance** (big swings = big profit per trade) **and strong mean-reversion** (frequent round-trips). But minimizing SSD does the *opposite*:
- It minimizes variance + squared drift together ⇒ **selects low-variance spreads** ⇒ limited profit.
- The "perfect" zero-SSD pair has a spread of zero ⇒ **zero profit**. So the #1-ranked pair is the *worst* to trade — a sign the metric is wrong.
- GGR does **no cointegration test** ⇒ high correlation may be **spurious** ⇒ divergence risk. Do & Faff: **32% of distance pairs never converge.**

**Better selection (the paper's prescription):** pick pairs with *low spread drift* + *high spread variance*, then *test for cointegration* while controlling the familywise error rate. Huck & Afawubo confirm: cointegrated pairs have ~2× the spread volatility of distance pairs.

### SSD vs Pearson correlation
```
V(R_i − R_j) = V(R_i) + V(R_j) − 2·corr·√V(R_i)·√V(R_j)    ... (eq.4)
```
- Constraining for high *return* correlation (Chen et al.) is **looser** than min-SSD, which demands similar variance *and* high correlation on *prices*.
- For *standardized* prices, **min SSD ⇔ max Pearson correlation** (Perlin, eq.6) — they pick the same pairs.
- **Quasi-multivariate beats univariate:** trading a stock against a 50-comover portfolio raised monthly returns to ~1.70% (Chen) vs GGR's ~0.9%; idiosyncratic divergences from a diversified basket are more likely to revert.

### Where do the profits come from? (sources of profitability)
- **Liquidity / uninformed demand shocks** (Andrade): compensation for providing liquidity to uninformed buyers.
- **Accounting-event underreaction** (Papadakis & Wysocki) — but not robust (Do & Faff couldn't replicate).
- **Information diffusion speed** (Engelberg, Chen, Jacobs & Weber): common info absorbed faster by one leg ⇒ lead-lag ⇒ profitable. Idiosyncratic shocks are *bad* (make divergence permanent).
- **Limits to arbitrage** and investor attention/distraction on "high-divergence days."
- Profitability **declines over time** and barely loads on systematic risk.

### Other distance findings
- **High frequency** (Nath on bonds; Bowen on FTSE 100): profitable gross, but **transaction costs + execution delay can wipe it out entirely**.
- **Out-of-sample:** confirmed in commodities, REITs (homogeneous ⇒ stable pairs), Finland, UK.
- **Nath's divergence risk:** without re-normalizing at trading-period start, a pair already diverging in formation opens immediately and can run to a big loss — GGR's re-normalization avoids this.

---

## Approach 2 — Cointegration (§3)

More econometrically rigorous: identify a *real equilibrium relationship*, not a spurious correlation.

### Vidyamurthy (2004) — most-cited framework (theory, no large empirics)
Three steps:
1. **Preselection** via a common-factor (APT) model. Spread of log prices:
   ```
   m_ijt = p_it − γ·p_jt        ... (eq.8)
   ```
   Two stocks are cointegrated if their **factor loadings are equal up to a scalar γ** (the common factor returns then cancel, leaving a stationary spread). Rank pairs by the absolute correlation of their common-factor returns.
2. **Tradability test:** instead of a strict unit-root test, use **zero-crossing frequency** as a proxy for mean-reversion strength.
3. **Trading rule:** open at k·σ, close on reversion. Vidyamurthy tries to *optimize* k by counting threshold exceedances × delta-to-mean — but this is **flawed** (it throws away time ordering; an "optimal" threshold hit on the last day yields zero profit).

Caveats: needs 10–30 statistical factors to explain even 50% of US stock variance ⇒ the "idiosyncratic" half is suspiciously large; parameter choices undefined.

### Lin et al. (2006) — minimum-profit trading rule
For a cointegrated pair (γ < 0), holding `n` long of j and `n/|γ|` short of i:
```
Total profit per trade = (n/|γ|)·(ε_open − ε_close) > K     ... (eq.14)
```
Set a minimum profit `K`, choose entry/exit thresholds, solve for share count `n`. Weaknesses: profit set in *absolute* terms (low return on capital); tested on only one pair / <2 years; **optimizing profit-per-trade ≠ optimizing total profit** (higher per-trade target ⇒ fewer trades). Puspaningrum et al. (2010) fix this by fitting an AR(1) to the spread and optimizing total profit over the period.

### Empirical applications
- **Spread/futures trading:** crack spread (oil vs refined products), crush spread (soybeans), spark spread (gas vs electricity) — all have a *fundamental* reason to be cointegrated ⇒ work well. Gold–silver less reliable.
- **ADRs** (Hong & Susmel): big returns but possibly currency-driven.
- **Time-varying β:** Dunis et al. estimate γ with a **Kalman filter**; in-sample ADF t-stat predicts out-of-sample performance ⇒ trade only the top pairs by that signal.
- **Caldeira & Moura (Brazil):** test all 1225 pairs (Engle–Granger + Johansen), ~90 cointegrated, rank by in-sample Sharpe, trade top 20. **Multiple-comparison warning:** at 5% significance, ~61 of 1225 are *false positives* ⇒ control the **familywise error rate**.
- **Granger leader/follower** (Gutierrez & Tse): most profit comes from the lagging stock.
- **Huck & Afawubo (2015):** cointegration **significantly outperforms** distance after costs and risk loadings ⇒ econometrically sound pairs are better.

### Multivariate cointegration
- **Index tracking / enhanced indexation** (Dunis & Ho, Alexander): build cointegrated baskets to track an index, or an artificial "plus"/"minus" benchmark for "double alpha." **Danger:** artificial-benchmark cointegration is fragile — a tiny added return can break the relationship.
- **Active stat arb** (Galenko et al.): a cointegration-weighted return process is mean-reverting ⇒ positive expected profit. (But their empirics data-mine the lag parameter.)
- **Adjacent:** Burgess combines cointegration + neural nets + genetic algorithms; fractional cointegration; Bayesian cointegration.

---

## Approach 3 — Time series (§4)

Here the **formation period is ignored** — assume pairs are given. Focus entirely on *modeling the mean-reverting spread* and deriving **optimal trading thresholds**.

### Elliott et al. (2005) — state-space model (most cited)
Model the spread as a mean-reverting Gaussian process observed in noise:
- **State equation** (latent mean-reverting variable):
  ```
  x_{k+1} − x_k = (a − b·x_k)·τ + σ·√τ·ε      ... (eq.16)
  ```
  reverts to mean μ = a/b with speed b. Continuous-time = **Ornstein–Uhlenbeck (OU) process**:
  ```
  dx_t = ρ(μ − x_t)dt + σ·dW_t                ... (eq.18)
  ```
- **Measurement equation:** `y_k = x_k + noise` (observed spread = state + Gaussian noise).
- **Estimate** with the **Kalman filter + EM algorithm** (maximum likelihood).
- **Trade** when the spread is `c` scaled std-devs from the mean; close at OU first-passage time.

Strengths: fully tractable; forecasts holding time & expected return; built on mean-reversion. Critiques: **Gaussian OU conflicts with fat tails**; assumes *return parity* ⇒ realistically only dual-listed stocks / cross-listings. (Avellaneda & Lee later apply a variant to *synthetic* spreads ⇒ broadens applicability.) Do et al. (2006) adapt it to the **return level** with APT inputs.

### Bertram (2010) — analytic optimal thresholds
Spread = zero-mean OU process. Define a trade cycle (enter at `a`, exit at `m`). Using **renewal theory + first-passage-time** results, derive **closed-form** expected return and Sharpe *per unit time*, then optimize for **optimal entry a\* and exit m\***. Cummins & Bucca applied this to 861 energy-futures spreads: daily returns 0.07–0.55%, **Sharpe often > 2** (with rigorous data-snooping control). Big advantage: closed-form ⇒ usable in high-frequency.

### Others
Markov regime-switching (Bock & Mestel); renko/kagi nonparametric charts (Bogomolov); three-regime TAR-GARCH (Chen et al.).

---

## Approach 4 — Stochastic control (§5)

Question: given a mean-reverting opportunity *and* other assets (riskfree, market), what's the **optimal amount of capital** to put in each leg? Solved with **stochastic control theory** → the **Hamilton–Jacobi–Bellman (HJB)** equation.

### Jurek & Yang (2007) — highest impact
Arbitrageur allocates between an OU-spread and a riskfree asset, under CRRA or Epstein–Zin utility, finite horizon. Solve HJB → closed-form value & policy functions. Insights:
- Optimal demand splits into **myopic demand** (react to current mispricing) + **intertemporal hedging demand** (hedge state-variable risk).
- A **"stabilization region"**: inside it the arbitrageur trades *against* divergence; outside it he *cuts* positions to avoid blow-up.
- Outperforms GGR's threshold rule for *highly* mean-reverting spreads — but **daily rebalancing ⇒ high transaction costs** (untested caveat).

### Liu & Timmermann (2013) — cointegration + non-delta-neutral
Allow positions that are **not** dollar-neutral. Surprising results: it can be optimal to hold **both legs long (or short)** at once, or **only one** leg — directly contradicting standard delta-neutral pairs trades. Lei & Xu (2015) add transaction costs, which materially change the optimal policy.

Others: optimal **liquidation with stop-loss** thresholds (Ekström, Larsson, Song & Zhang, etc.).

---

## Approach 5 — Other (§6)

### 5a. Machine learning / combined forecasts
**Huck (2009, 2010):** Forecast → outrank → trade.
1. **Elman neural networks** produce one-week-ahead return forecasts for each ordered pair.
2. **ELECTRE III** (a multi-criteria decision method) ranks stocks; anticipated spread `x_ij = forecast_i − forecast_j`.
3. **Trade** the top-m (buy) and bottom-m (short); **no equilibrium model at all** — purely ranking-driven.
Critiques: survivorship bias in the data; the value-add of the complex MCDM is unclear (a rational investor would just buy highest-forecast stocks).
Also: NN/HONN/RNN, genetic algorithms, support-vector regression applied to various spreads.

### 5b. Copula approach (Ferreira; Liew & Wu; Stander et al.)
*(Compare carefully with Study Guide 1's copula method — same engine, different trade trigger.)*
1. Fit marginal CDFs `F_i, F_j` to log returns; probability-integral-transform ⇒ uniforms `U = F_i(r_i)`, `V = F_j(r_j)`.
2. Fit the best copula (Stander: 22 Archimedean + Kolmogorov–Smirnov; Liew & Wu: 5 common copulas + information criteria).
3. **Conditional probabilities** = partial derivatives (eq.31):
   ```
   P(U ≤ u | V = v) = ∂C/∂v       P(V ≤ v | U = u) = ∂C/∂u
   ```
   `> 0.5` ⇒ relatively **overvalued**; `< 0.5` ⇒ **undervalued**.
4. **Trade** when conditional probs are deep in the tails (below 5% / above 95%), i.e. extreme mispricing.
5. **Exit:** when profitable / after a week (Stander) or when probs cross 0.5 again (Liew & Wu).

**Key weakness:** the copula method **loses the time structure** — new returns are compared to confidence bands built from *all* past formation returns. Fixes: **GARCH-filter** the returns first (remove conditional heteroscedasticity); use **time-varying copula models** (Patton 2012).

*(Note: Study Guide 1's version uses a cumulative-mispricing-index trigger and an SSD pre-filter; this survey's version uses tail-region triggers. Both are legitimate copula trading rules.)*

### 5c. PCA approach (Avellaneda & Lee 2010)
Decompose each stock's returns into **systematic + idiosyncratic**:
```
R_i = β_i·F + ε_i           (F = sector ETF return)        ... (eq.32)
R_i = Σ β_ij·F_j + ε_i       (F_j = PCA eigenportfolios)    ... (eq.33)
```
Model the idiosyncratic residual `X_it` as an **OU process** (eq.34) and trade it like Elliott et al. Results: annualized **Sharpe ~1.44 (PCA), ~1.1 (ETF)**, 1997–2007. Caveats: data-mining of thresholds; PCA has more matrix entries than data points (use asymptotic PCA); cointegration may be more appropriate for stationary residuals.

---

## Conclusion & research frontier (§7) — what to take into your project

- **Distance:** simple, robust, but SSD is suboptimal (low-variance spreads, no cointegration test). Improve the selection metric; combine with cointegration.
- **Cointegration:** econometrically sounder, outperforms distance after costs; biggest open issue is **controlling false positives** (familywise error) in large-scale testing.
- **Time series:** powerful *trading* rules (OU/state-space) but ignore *selection*. **Bridge the gap.**
- **Stochastic control:** optimal *sizing* but needs realistic transaction-cost testing.
- **Other:** copula (handle time structure), PCA, ML all promising but thin on large-scale evidence.

**The headline recommendation — a three-stage combined strategy:**
> **Select** pairs with cointegration → **generate signals** with a time-series (OU) model → **size positions** with Jurek–Yang / Liu–Timmermann stochastic control.

This is the most ambitious architecture a project could aim for; a realistic project implements stage 1 well and borrows pieces of 2–3.
