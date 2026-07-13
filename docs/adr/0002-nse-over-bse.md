# ADR-0002 — NSE (.NS) data source over BSE (.BO)

**Context.** The universe expansion (ADR-0007) began as "top ~200 by market
cap"; Yahoo Finance offers Indian listings under both BSE (`.BO`) and NSE
(`.NS`) suffixes. The pipeline's eligibility screen requires *complete* data in
both the formation and trading windows and never forward-fills
(`universe.eligible_tickers`; see `docs/modules/data.md`).

**Decision.** Use **NSE `.NS` symbols exclusively**. Four names with unusable
Yahoo feeds were dropped (Tata Motors after its 2025 demerger, LTIMindtree,
Piramal/PEL, Akzo Nobel); symbol quirks were resolved (CityUnionBank = `CUB`,
MaxFinancial = `MFSL`).

**Protocol / Evidence.** A BSE `.BO` build failed operationally: Yahoo's `.BO`
feed has sporadic missing days, so the per-window completeness screen dropped
essentially every ticker — 0 eligible names, 0 candidate pairs, every window.
The NSE feed shares a clean common trading calendar (243/247 eligible in a
typical window). `[from project log — the failed .BO build was not preserved]`

**Status.** ADOPTED.

**Mechanism / lesson.** The failure was in the *interaction* between a
data-quality rule (no forward-fill, complete windows) and a feed's gap
structure — not in either alone. When a screen is strict by design, the data
source must be chosen to satisfy it; relaxing the screen (filling gaps) to
accommodate a dirty feed would have quietly corrupted the cointegration tests.
