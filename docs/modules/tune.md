# `pairs/tune.py` — TRAIN-only exit-policy grid search

**Purpose.** Tune the exit policy (`EXIT_TP` × `STOP_LOSS`) without touching the
hold-out, and do it cheaply.

**Key functions.**
- `prepare_windows()` — runs the *expensive*, exit-independent part once:
  selection + verification per window, returning
  `{nominated fits, trade prices, split}` per window. Cointegration never needs
  re-running while sweeping exits.
- `evaluate(prepared, split)` — re-trades the prepared windows of one split with
  the **current** `cfg.EXIT_TP` / `cfg.STOP_LOSS` (module-global mutation, cheap
  per cell), returning the standard summary + hit rate + exit-reason shares.
- `grid_search(exit_tps, stop_losses, objective)` — full TRAIN table ranked by
  the objective; `__main__` prints it with the (0.0, off) baseline highlighted.

**Design decisions.**
- **The split argument is the discipline.** `grid_search` only ever calls
  `evaluate(prepared, "train")`; reading TEST is a deliberate separate act
  (set the chosen values in `config.py`, run `pairs.run` once)
  ([ADR-0003](../adr/0003-sealed-train-test-split.md)). This module produced the
  evidence for adopting `EXIT_TP=−0.5` and rejecting the stop-loss
  ([ADR-0004](../adr/0004-exit-band.md), [ADR-0005](../adr/0005-stop-loss-rejected.md)).
- **Selection/exit factorization**: Stage A/B results do not depend on exit
  parameters, so a 25-cell grid costs one selection pass plus 25 cheap re-trades
  (~5 min total instead of ~25 pipeline runs).
- `paper/make_assets.py` reuses exactly this machinery (`prepare_windows` +
  `evaluate`) to *recompute* the tuning evidence cited in the paper, and
  piggybacks the inverse-vol dispersion diagnostic on the same prepared fits
  ([ADR-0012](../adr/0012-inverse-vol-rejected.md)).
