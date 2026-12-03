# Study Guide 3 — "Statistical Arbitrage in the U.S. Equities Market"

*Avellaneda & Lee, July 11 2008 (47 pp). Mean-reversion on **factor residuals** across the
whole U.S. equity universe, 1996–2007. PCA-based signals: Sharpe **1.44** after costs
1997–2007. This is the generalization of pairs trading — a stock is traded against its
**factors**, not against one partner stock.*

---

## Part 0 — The big idea: stop looking for partners

Rad/Low/Faff and Krauss both ask *"which two stocks move together?"*. Avellaneda & Lee
(A-L) ask a different question: **what's left of a stock after you remove everything the
market explains?** That leftover — the residual — is what you trade.

Their definition of statistical arbitrage: (i) signals are systematic/rules-based, not
fundamental; (ii) the book is **market-neutral** (zero beta); (iii) the excess-return
mechanism is **statistical** — many small bets with positive expectation, diversified
across stocks, producing low-volatility returns uncorrelated with the market.

**Why this matters more than the method details.** Classical pairs trading gives you ~20
bets. A-L give you **one bet per stock in the universe** — every stock has a residual, so
every stock is a potential signal. Sharpe scales roughly with √(number of independent
bets), so this is primarily a **breadth** play, not a better-mousetrap play.

**"Generalized pairs trading."** Take biotech. Regress every biotech stock on the biotech
sector ETF. Some residuals say *cheap vs sector*, some *expensive*, most *fair*. The book
is a collection of stock-vs-ETF pair trades. Because longs and shorts net out, the ETF
position is small and the book looks like a long/short single-stock portfolio.

---

## Part 1 — Market neutrality, stated properly

Decompose each stock's return into systematic + idiosyncratic:

```
R_i = Σ_j β_ij F_j + R̃_i           ... (5)   j = 1..m factors
```

A portfolio with dollar amounts `Q_i` is **market-neutral** iff every portfolio beta vanishes:

```
β_j = Σ_i β_ij Q_i = 0    for all j = 1..m       ... (6)
```

Then the algebra collapses to the punchline:

```
Σ_i Q_i R_i = Σ_i Q_i R̃_i          ... (7)
```

**A market-neutral portfolio is driven *only* by idiosyncratic returns.** That is the whole
thesis: neutralize the factors, then trade what's left.

Empirical facts they lean on: G8 stock returns are explained by roughly **m = 15 factors**
(range 10–20), and the systematic part explains about **50% of return variance** (40–60%).
So the residual is half the variance — a big, tradeable object.

---

## Part 2 — Where do the factors come from? Two answers

### 2a. PCA / eigenportfolios

Take `N` stocks × `M` days of returns. Standardize (some stocks are just more volatile):

```
Y_ik = (R_ik − R̄_i) / σ_i
ρ_ij = 1/(M−1) Σ_k Y_ik Y_jk          ... (8)   the correlation matrix, ρ_ii = 1
```

Eigen-decompose `ρ`, rank `λ_1 > λ_2 ≥ ... ≥ λ_N`. A few large eigenvalues sit **detached**
from the "bulk spectrum" (the noise). Keep the top `m`. Each gives an **eigenportfolio**:

```
Q_i^(j) = v_i^(j) / σ_i              (dollar amounts — note the 1/σ: inverse-vol weighting)
F_jk    = Σ_i (v_i^(j)/σ_i) R_ik      ... (9)   the factor returns
```

Eigenportfolio returns are **uncorrelated by construction** — that's the advantage over ETFs.

**Interpreting the eigenvectors** (this part is lovely):
- **1st eigenvector: all coefficients positive** ⇒ it *is* the market portfolio. Weights `∝ 1/σ_i`, and since big caps have low vol, it's a good proxy for cap-weighting.
- **2nd, 3rd, ...**: must contain negatives (orthogonality). Sort coefficients descending and you find **coherence** — neighbours are in the same industry. The 2nd eigenvector's top 10 is oil & gas, bottom 10 is real estate/financials/airlines. The 3rd is utilities vs semiconductors.
- ⇒ **the eigenportfolios are industry long-short portfolios that the data discovered on its own.** No sector labels required.
- Descend far enough and coherence dies — that's the noise spectrum, by definition.

Choosing `m`: either **fixed** (~number of sectors) or **variable** (enough eigenvalues to
explain a set % of variance). Both are tested; see Part 8.

### 2b. Sector ETFs

Regress each stock on ETFs spanning the economy. In practice A-L use the **simplified
single-ETF model** — each stock against the one ETF for its sector:

```
β_ij = Cov(R_i, R_Ij) / Var(R_Ij)     if stock i is in sector j, else 0     ... (11)
```

(Full multi-ETF regression is messy: ETFs are correlated, so you get big offsetting
loadings. They suggest matching-pursuit or ridge for sparsity if you go that route.)

**PCA vs ETF tradeoff:** ETFs need prior economic knowledge and are **biased toward large
caps** (that's what they hold). PCA needs no priors and has **no capitalization bias**. But
ETF loadings are more interpretable. Coherence suggests both carry similar information.

---

## Part 3 — The relative-value model (the OU core)

```
dS_i/S_i = α_i dt + Σ_j β_ij dI_j/I_j + dX_i(t)        ... (10)
```

- `Σ β_ij dI_j/I_j` — systematic component (ETF or eigenportfolio returns)
- `α_i dt` — drift of the idiosyncratic part = **excess rate of return vs its sector**
- `dX_i(t)` — the mean-reverting fluctuation: over-reactions the sector doesn't explain

Model `X_i` as an **Ornstein–Uhlenbeck** process (continuous-time AR(1)):

```
dX_i = κ_i (m_i − X_i) dt + σ_i dW_i,     κ_i > 0        ... (12)
```

Stationary distribution is **normal**:

```
E[X_i] = m_i        Var[X_i] = σ_i² / (2κ_i)             ... (14)
```

The one-day expected return of "long \$1 stock, short β_ij of ETF" is

```
α_i dt + κ_i (m_i − X_i(t)) dt
```

— negative when `X_i` is high, positive when low. **A contrarian signal falls straight out
of the model.** No threshold needs to be invented; it's implied.

**Speed of reversion** `κ`, **characteristic time** `τ = 1/κ`. They estimate on a **60-day
window** (≈ one earnings cycle) and demand **fast** reversion relative to it:

```
κ > 252/30 = 8.4   ⇔   τ < 30 days   ⇔   half-life = τ·ln2 < ~21 days
```

Empirically (2007, whole universe): median **τ = 7.5 days** (≈ 5-day half-life), 25th pct
4.9, 75th pct 11, max 30. Only **36%** of stocks qualify as "fast" on a given day.

---

## Part 4 — The s-score (the signal)

Define the **equilibrium volatility** and normalize:

```
σ_eq,i = σ_i / √(2κ_i) = σ_i √(τ_i/2)

s_i = (X_i(t) − m_i) / σ_eq,i                            ... (15)
```

This is the **s-score**: distance from equilibrium in standard deviations. It looks exactly
like a z-score — **but the denominator is the model-implied stationary std, not the sample
std of the window.** That distinction does real work (see Part 9, idea #2).

**Trading rule** (dimensionless ⇒ the same cutoffs work for every stock):

```
buy to open        if  s < −1.25          (long stock, short β·ETF)
sell to open       if  s > +1.25
close short        if  s < +0.75
close long         if  s > −0.50          ... (16)
```

Cutoffs were calibrated on **2000–2004** and held fixed. Note the asymmetry: shorts close
at 0.75, longs at 0.50 — closing shorts sooner tested slightly better.

**Mean-reversion with drift** — the "modified s-score":

```
s_mod,i = s_i − α_i/(κ_i σ_eq,i) = s_i − α_i τ_i / σ_eq,i     ... (17)
```

Since `α` is the slope of a 60-day moving average, this is a **built-in momentum overlay**:
a residual drifting up makes shorting harder, drifting down makes shorting easier. Elegant —
but they measure the typical shift at only **≈0.3 s-units** (α≈15bps, τ≈7d, σ_eq≈300bps) and
report it as **minor**. They don't even publish the backtest. *Lesson: the drift term is a
trap for effort.*

**Cross-sectional mean-centering** (eq. 18) — small change, real gain:

```
m_i ← m_i − (1/N) Σ_j m_j
```

Since stocks are correctly priced *in aggregate*, force the average residual mean to zero.
Removes model bias, consistent with market-neutrality, **"consistently better results"** —
adopted for every strategy in the paper.

---

## Part 5 — The estimation recipe (Appendix — the part you actually implement)

Per stock, per day, on a trailing 60-day window:

1. **Regress** stock returns on factor returns:
   `R^S_n = β₀ + β R^I_n + ε_n,  n = 1..60`, and set `α = β₀ × 252`.
2. **Build the auxiliary process** by cumulating residuals:
   `X_k = Σ_{j=1..k} ε_j`
   ⚠️ The regression forces residuals to mean zero ⇒ **X₆₀ = 0 always**. An artifact, and it
   simplifies the s-score below. (Fixable by estimating β on 90 days and the process on 60.)
3. **Fit AR(1)**: `X_{n+1} = a + b X_n + ζ_{n+1},  n = 1..59`.
4. **Recover OU parameters:**
   ```
   κ    = −log(b) × 252
   m    = a / (1 − b)
   σ    = √( Var(ζ) · 2κ / (1 − b²) )
   σ_eq = √( Var(ζ) / (1 − b²) )                    ... (21)
   ```
5. **s-score.** Because `X₆₀ = 0`:
   ```
   s = −m / σ_eq = −a·√(1−b²) / ((1−b)·√Var(ζ))     ... (22, before centering)
   ```
6. **Reject the stock** if `b` is too close to 1 — slow reversion. The `κ > 252/30` rule is
   exactly **`b < 0.9672`**.

---

## Part 6 — Portfolio construction and PNL

```
E_{t+Δt} = E_t + E_t r Δt + Σ Q_it R_it − (Σ Q_it) r Δt
                          + Σ Q_it D_it/S_it − Σ |Q_i(t+Δt) − Q_it| ε
```

with `Q_it = E_t Λ_t` — every active position gets the **same dollar amount**, `Λ_t` set for
target leverage (100 long + 100 short at "2+2" ⇒ `Λ = 2/100`). Includes interest on cash,
dividends `D_it`, and slippage **ε = 0.0005** (5 bps per trade, **10 bps round-trip**).

**"Bang-bang" execution:** all-or-nothing. Full size on when the signal fires, out when it
closes — **no continuous rebalancing**. Counter-intuitively this **outperforms** continuous
adjustment (it avoids paying costs to chase a noisy signal). Λ is only applied to *new*
positions, so held stock isn't churned.

---

## Part 7 — Trading time (the volume trick)

Replace calendar-time returns with volume-weighted ones:

```
R̄_t = R_t · ⟨δV⟩ / (V(t+Δt) − V(t))                  ... (20)
```

where `⟨δV⟩` is typical daily volume over a trailing window. So:
- **Low volume today** ⇒ multiplier > 1 ⇒ **amplify** the signal.
- **High volume today** ⇒ multiplier < 1 ⇒ **damp** it.

**The intuition is the whole point:** *"we believe more a print that occurs on high volume
and are less ready to bet against it."* A stock that rallies on huge volume probably repriced
for a reason — don't short it. A stock that drifts up on nothing is noise — fade it.

Result: **unequivocally improves ETF-based strategies** (Sharpe **1.51**, 2003–2007 — the
paper's best number). Barely helps PCA. Volume information is valuable even at EOD frequency.

---

## Part 8 — Results and what they teach

| Strategy | Sharpe |
|---|---|
| PCA-based, 1997–2007 | **1.44** |
| PCA-based, 2003–2007 only | 0.9 |
| ETF-based, 1997–2007 | 1.1 |
| Actual 15 ETFs, 2003–2007 | 0.6 |
| **ETF + trading time, 2003–2007** | **1.51** |

1. **Everything decays after ~2002–2003.** Same story as RLF's post-2009 dry-up: the easy
   mean-reversion has been competed away. Any modern replication should expect the 2003+
   numbers (0.6–0.9), not the headline 1.44.
2. **Actual ETFs beat synthetic ETFs** — because they're *traded*, so they carry real price
   information. Prefer a tradeable factor to a constructed one.
3. **15-PCA beats actual-ETF** after 2002. PCA's lack of cap bias appears to pay.
4. **Factor count is a Goldilocks problem.** 55%-variance ≈ slightly worse than fixed-15.
   **75% variance ⇒ steady losses** — you over-defactor, residuals shrink, and **transaction
   costs eat what's left**. **1 factor (CAPM) ⇒ poor** — under-defactored, weak reversion,
   high residual vol. *Too much cleaning is worse than too little.*
5. **The regime insight:** the number of eigenvalues needed for 55% of variance moves
   **inversely with VIX** — few factors in crises, many in calm markets. And **mean-reversion
   works better when few factors explain the variance**. So this strategy *likes* crises
   (echoing RLF's "cointegration is best in turbulence").
6. **August 2007 quant quake:** reproduced in backtest. **PCA drew down 5%, ETF 10%** — PCA
   was more resilient. Tracks Khandani–Lo almost identically after adjusting leverage,
   placing these strategies in the same "universality class" as contrarian strategies. Sector
   breakdown shows Tech/Consumer Discretionary hit *harder* than Financials — consistent with
   the **unwinding theory** (everyone exiting the same crowded book at once), not with
   fundamentals.

---

## Part 9 — What to steal for this project

Our pipeline is 243 NSE names, same-sector Engle–Granger pairs, 26 nominated slots,
z-score ±2, gross of costs. Ranked by (payoff × fit) ÷ build:

**1. Volume-weighted returns as a structural-break filter** *(small build, genuinely new
information).* Our loss tail is the "diverge and never converge" break — and a structural
break *is* a high-volume repricing event. A-L's trading time says exactly: **don't fade a
move that happened on heavy volume.** Every lever we've rejected so far (stop-loss ADR-0005,
Kalman ADR-0011, fragility filters ADR-0008) was **price-based**; volume is an information
source we have never used. `data.py` currently pulls only `Close` — yfinance returns `Volume`
in the same call, and `config.MIN_TURNOVER` is already a documented, unused hook. Apply
eq. (20) to the spread's daily changes, or gate entry on `δV_t / ⟨δV⟩`. Tune on TRAIN.

**2. Swap σₑ for σ_eq in the z-score** *(≈5 lines, high theoretical value).* Our z uses the
**sample** std of the formation spread. A-L use the **model-implied stationary** std
`σ_eq = √(Var(ζ)/(1−b²))`. `signal.py:half_life` **already fits the AR(1)** we need — it
regresses `Δs` on `s_lag` giving `λ`, and `b = 1 + λ`. So σ_eq is nearly free.
Why it matters: as `b → 1` (slow reversion), `σ_eq → ∞`, so **the s-score shrinks toward
zero and refuses to trade** — whereas our sample σₑ stays finite and the z-score happily
fires. **The s-score has a built-in continuous slow-reversion penalty that our z-score
lacks.** Note our `HL_MAX = 126` days ⇒ `b ≈ 0.9945`, versus A-L's cap `b < 0.9672` (~21-day
half-life) — we trade a *far* slower class of spread than A-L would allow. ADR-0009 rejected
*tightening the binary HL cut*; this is a **different mechanism** (continuous penalty folded
into signal scale), not a re-tread — but that ADR is the reason to expect a modest effect and
to test honestly.

**3. Build the cost layer** *(unblocks everything).* `backtest.apply_costs` is still a no-op
and every number we report is gross. A-L give the simplest usable model: **one friction
coefficient**, 5 bps per trade / 10 bps round-trip, charged on `|ΔQ|`. Their 75%-variance
result — *steady losses purely from costs eating small residuals* — is the warning: our gross
Sharpe 0.87 has an unknown haircut. This is also the stated prerequisite for the
OU-optimal-threshold lever ranked #1 in our literature review.

**4. The PCA breadth strategy** *(biggest payoff, biggest build — a parallel strategy).*
**Crucially, it needs no new data:** PCA factors come from the 243×T return matrix `data.py`
already loads. 243 residual signals vs 26 pair slots ⇒ ~3× the breadth ⇒ Sharpe ∝ √breadth.
It reuses OU machinery we already have. Caveats specific to us: A-L use N≈500–1000 stocks;
at N=243 with M=60 the correlation matrix is badly under-determined (the paper's own
`M ≫ N` complaint, worse for us), so the bulk/noise spectrum will dominate — start with a
**small fixed m** (their fixed-15 beat variance-targeting anyway) and 24 sectors is a
sensible prior. Also India lacks A-L's deep liquid sector-ETF market, which is another
argument for the PCA route over the ETF route.

**5. Cheap experiments worth an afternoon each.** (a) **Cross-sectional mean-centering** of
`μₑ` across the 26 nominated pairs per window (eq. 18) — one line, A-L call it "consistently
better". (b) **Asymmetric exits** — they close shorts at 0.75σ and longs at 0.50σ; our
`EXIT_TP` is symmetric, and an asymmetric variant is a trivial `tune.py` grid extension.
(c) **Regime dial** — count eigenvalues needed for 55% of variance and check whether our P&L
is better when that count is low (their VIX-inverse finding); India VIX exists for
validation. Descriptive only.

**Explicitly skip:** the **modified s-score with drift** (eq. 17). The authors measured a
~0.3 s-unit shift, called it minor, and didn't even publish the backtest. Don't spend the
effort.
