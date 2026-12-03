# ADR-0020 — Cost layer: cash long leg, futures short leg

**Context.** Everything before was gross (ADR-0013). improvements.md A5.

**Decision.** Costs accrue inside `trade_pair` (daily P&L and the trade log: `cost`,
`net_return`). Long leg = cash delivery at `COST_CASH_BPS` per side; short leg = single-stock
futures at `COST_FUT_BPS` per side, rolled every `FUT_ROLL_DAYS = 21` bars at a futures round
trip. **ADOPTED central estimate: 17 bp cash / 8 bp futures per side** — cash: STT 10 bp each
side + stamp ~1.5 bp (buy) + exchange/SEBI/GST ~1 bp + slippage 5 bp; futures: STT 5 bp on
sells (~2.5 avg; the April-2026 rate, sources conflict) + fees ~0.5 bp + slippage 5 bp.
Brokerage assumed ~0 (discount broker). Hit rate is now on `net_return`.

**Evidence (TRAIN, gross basis + shortability, frozen level).**

| cost (cash/fut bp per side) | Sharpe | ann | hit |
|---|---|---|---|
| 0 / 0 | 0.518 | 1.73% | 67.9% |
| 10 / 5 | 0.348 | 1.14% | 66.8% |
| **17 / 8** | **0.239** | **0.76%** | 66.8% |
| 25 / 12 | 0.103 | 0.29% | 65.0% |

**Mechanism / lesson.** At ~90 round trips a year across 26 slots, costs remove more than half
the gross edge of the v1 signal. Every later lever was judged **net** of this layer, which is
why turnover-heavy variants (no-progress stops, CUSUM, Kalman δ=1e-6) lose. Not modelled:
short-borrow beyond futures basis, market impact for size, taxes on gains, margin interest.
