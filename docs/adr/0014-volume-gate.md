# ADR-0014 — Avellaneda-Lee volume gate ("trading time"): rejected, kept inert

**Context.** Our loss tail is the OOS structural-break trade that diverges and never
converges, and a structural break *is* a high-volume repricing event. Every lever we had
tried against it was **price-based** and had failed: stop-loss (ADR-0005), fragility
filters (ADR-0008), Kalman β (ADR-0011). Avellaneda & Lee (2008) sec. 6 offered the first
genuinely new information source — **trading volume**. They measure mean-reversion in
"trading time" by weighting returns `R̄_t = R_t · ⟨δV⟩ / δV_t` (eq. 20), damping moves made
on heavy volume: *"we believe more a print that occurs on high volume and [are] less ready
to bet against it."* They report it improves ETF-signal strategies unequivocally (Sharpe
1.51, 2003–2007). See `docs/study-guide-03-avellaneda-lee.md`.

**Decision.** Implemented as an **entry gate**, not as a port of eq. (20). **REJECTED** on
the TRAIN evidence below; kept in the tree **config-gated and inert**
(`VW_MAX_REL_VOL = 0.0`, reproducing the baseline exactly — Kalman precedent, ADR-0011).
`data.load_volumes()` and the volume cache are retained regardless: they finally unblock
the `MIN_TURNOVER` liquidity floor, a no-op hook since inception.

**Why not eq. (20) literally.** A-L re-fit **every day** on a fresh 60-day window whose
cumulated residual is pinned to zero by construction (`X₆₀ = 0`), so weighting noise resets
daily and never accumulates. We **freeze** α, β, μₑ, σₑ for 6 months. Rebuilding the spread
from volume-weighted increments across our 18-month information span accumulates a
divergence from the real spread of **4.06 σₑ (median), 10.59 σₑ (p90)** — and still
**2.84 σₑ** even clipped to [½, 2]. That exceeds `ENTRY = 2.0`: the signal would be
dominated by accumulated weighting noise rather than mispricing. Measured on 141 real
same-sector pairs, not assumed. **A faithful eq. (20) port is structurally incompatible
with a frozen-window architecture.**

**Protocol / Evidence.** TRAIN only (ADR-0003 intact; TEST never read).
Gate sweep at `EXIT_TP=−0.5, STOP_LOSS=0`:

| VW_MAX_REL_VOL | Sharpe | ann.ret | hit | maxDD | trades | force-close% |
|---|---|---|---|---|---|---|
| **off** | **0.822** | **5.74%** | **68.31%** | −9.19% | 549 | 42.62% |
| 1.5 | 0.776 | 4.93% | 65.65% | −7.62% | 460 | 48.04% |
| 2.0 | 0.832 | 5.43% | 66.94% | −7.02% | 490 | 45.92% |
| 2.5 | 0.817 | 5.43% | 67.59% | −8.85% | 506 | 44.47% |
| 3.0 | 0.795 | 5.32% | 67.19% | −8.78% | 512 | 43.95% |
| 4.0 | 0.772 | 5.28% | 68.04% | −9.84% | 525 | 42.80% |

Sharpe never escapes noise (best +0.010, non-monotonic: 1.5 is worse than both 2.0 and
2.5). Return and hit rate fall at **every** setting. Force-close share **rises**, 42.62% →
45.92% — backwards from the hypothesis.

**The decisive diagnostic** (549 TRAIN trades, entry-day relative volume vs outcome):

| horizon | Spearman vs return | p | Spearman vs force_close | p |
|---|---|---|---|---|
| 1-day | +0.056 | 0.19 | +0.025 | 0.56 |
| 5-day | +0.093 | 0.030 | −0.046 | 0.29 |
| 20-day | +0.091 | 0.033 | −0.042 | 0.33 |

High-vol entries (rv>2, n=326): mean return **+0.0166**, hit 66.9%. Normal (rv≤2, n=223):
**+0.0158**, hit 70.4%. Welch **t = +0.07, p = 0.944** — indistinguishable.

**Status.** REJECTED. Supported, unadopted, default off.

**Mechanism / lesson.** Three things, in order of how much they should change our priors.

1. **Volume is collinear with divergence, so it carries no incremental information.**
   **326 of 549 entries (59%) already occur on days with `rv > 2`** — a |z| ≥ 2 divergence
   *is* a volume event. That is why the gate at 2.0 removed 59 trades of which only ~9 were
   force-closes: it stripped ~50 **converged winners** and left the loss tail intact.
2. **The weak signal is inverted relative to A-L.** Every correlation with return is
   **positive** — heavy-volume entries are, if anything, marginally *better* to fade, the
   opposite of A-L's prescription. (The p≈0.03 hits are not real: 6 correlations tested ⇒
   Bonferroni ≈ 0.18. Read as "no signal, with a hint of an inverted one".)
3. **The diagnostic is upstream of the threshold, so no variant can rescue this.** The
   feature is empty; a gate, a weight, or a continuous penalty built on it all inherit that.
   Do not retry with a different threshold, a different horizon, or a cancel-instead-of-defer
   rule.

**Why A-L's result does not transfer** (conjecture, not established): they trade
single-stock-vs-sector residuals at ~5–7 day half-lives on US large caps, where a
high-volume residual move is plausibly idiosyncratic news. We trade same-sector
**cointegrated pairs** at ~42-day holds on NSE, where a high-volume divergence looks more
like one leg absorbing flow — which is precisely what reverts. Consistent with A-L's own
finding that trading time helped **ETF** signals but **not** PCA ones: the effect was
already fragile in their paper.

**Cost of the experiment:** ~2 hours, because the diagnostic was run before the tuning was
believed. That ordering is the reusable part.
