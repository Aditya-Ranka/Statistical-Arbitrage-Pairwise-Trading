# ADR-0012 — Inverse-volatility pair sizing rejected before building

**Context.** The 26 slots are equal-weighted. Naive risk parity — size each
pair by the inverse of its formation spread volatility — is the standard first
sizing upgrade, and it can be assessed from formation data alone (no hold-out
exposure).

**Decision.** **Do not build inverse-vol / risk-parity sizing** while
nomination ranks by SSD.

**Protocol / Evidence.** Formation-only diagnostic, recomputed for this paper
on the same prepared fits as the exit grid
(`facts:inverse_vol_diagnostic`, 20 windows): within-window dispersion of
std(Δspread) across the 26 nominated pairs has median p90/p10 = **1.81×**;
the largest raw inverse-vol weight is **1.64×** equal weight (a 2× cap would
never bind); effective slot count under inverse-vol ≈ **24.5 of 26**, so the
maximum available diversification gain is √(26/24.5) ≈ **+3% relative Sharpe**
(0.87 → ~0.90) — inside backtest noise.

**Status.** REJECTED (before implementation).

**Mechanism / lesson.** The SSD nomination step systematically selects the
tightest-tracking twins, so spread volatilities (and half-lives, clustered
4–10 d — ADR-0009) arrive **pre-homogenized**: risk parity has almost nothing
to reweight. General rule this created: before building any sizing or
filtering idea, first check whether the selection funnel has already
neutralized its input signal — a 30-minute diagnostic can kill a week-long
build honestly.
