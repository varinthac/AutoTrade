# PRE-REGISTRATION — Post-news re-entry through a freed slot (2026-11-01)

**Status of this file: written and frozen BEFORE any Part 1 / Part 2 / live number existed.** The harness records this
file's SHA-256 in every output it writes and refuses to run a deciding mode if the file is missing. Results live in
`experiments/post_news_reentry_2026-11-01.md`, never here.

**Where this differs from agent rule 4:** rule 4 says pre-register in `experiments/experiments_log.md`. This engagement
may write only new files named `experiments/post_news_reentry_2026-11-01.*`, so the pre-registration lives here. The log
has NOT been touched. If the result is ever used, this entry must be copied into the log first. Commits are not allowed in
this engagement, so the SHA-256 is the only tamper evidence.

## 1. Family, kind of thing
NEW family **"post-news slot holding"**. Configs evaluated: **2 / 2** (P1a, P1b; P0 is the baseline). A measurement of two
hypothetical entry-side arms implemented only as a harness subclass. `config/`, `src/`, the VPS: untouched. **No adopt is
possible from this file.** Test year 2025-07-22 → 2026-07-21: never run, under any outcome.

## 2. Hypothesis (owner's, recorded verbatim in substance)
News protection closes a winner at ≥ +0.5R. When the half-lot rounds below `volume_min` the whole position closes, so the
slot empties before that position would really have ended. A same-direction signal the single slot would normally have
blocked can then enter. EXP-029 Part A measured the slot-blocked population at −0.39R/episode (t −5.9, 4/4 years), 92%
same-direction. So part of the cost of news protection may not be truncated profit but **the add-on trade the freed slot
lets in**. The log has never separated these two components; EXP-023/025/026 were sequence-fixed, which EXP-032 later
showed is invalid for slot-changing mechanisms.

Known weakness of the prior, stated before the run: EXP-029's measurement is itself on Train (C0 book, forward-walk
convention, no breaker), so Train is not fresh for this hypothesis. The 67-trade live cut generated the hypothesis and is
never pooled into any deciding number.

## 3. Definitions, fixed now
* **P0** = arm DL × news EP (both breaker gates, news protection, Risk Voice blackout on the real calendar, Shield,
  Watchman, min-lot cap 1.5, commission 0, EXP-018 swap, slippage = 1 spread). `live_parity_2026-10-24.py::ParityRun`
  with `deposit=0, gate=False`, $3,000 anchored per year. **C0+EP** = same with no breaker.
* **Ghost.** A ghost is created at bar `c` for every `_step_news_protection` result that leaves the slot empty
  (`still_open == False`). Two kinds, both count, both are the same slot-freeing mechanism:
  * `whole` — no earlier half-close (typical 0.01-lot case);
  * `remainder` — the final remainder of a position half-closed by an earlier news event (its stop is at breakeven).
  A half-close that leaves a remainder open creates no ghost: the slot stays occupied.
  **Scope note:** the remainder of a half-close stopped out at breakeven also frees the slot early. That is not a
  `news_protection` close and is outside this hypothesis. Not treated.
* **Ghost replay.** From the position's state at the close (same `plan`, `current_sl`, `metadata`, `lot_size`), through the
  real `check_exit` and `evaluate_watchman`, with **no news protection**. Bar `c`: `check_exit` already failed in the
  engine and news protection consumed that bar's Watchman step, so Watchman only. Bars `c+1…`: `check_exit` then Watchman.
  End of frame = `end_of_data`. Ghost exit bar = `g`. Ghosts never touch the breaker, equity or Shield.
* **Ghost alive at signal bar `k`** ⇔ `c ≤ k < g`. This is exactly when the engine would still have been busy at the end
  of bar `k`, because the engine evaluates a signal at bar `k` only if the slot is empty after processing bar `k`.
* **Tag of a position** with signal bar `s = entry_idx − 1`: (ก) a same-direction ghost is alive at `s`; (ข) a ghost is
  alive but none same-direction; (ค) no ghost alive. A position's own news close never tags itself.

## 4. Arms (single-pass)
* **P1a:** a signal at bar `k` is refused if a same-direction ghost is alive at `k`.
* **P1b:** a signal at bar `k` is refused if any ghost is alive at `k` (the slot is held).
Refusal happens at the signal instant after the breaker check, before Shield, so the book generates its own ghosts, halts,
equity and lots. Each arm's ghosts come from its own book.

## 5. Metrics, fixed now
* `net$`, `PF`, `maxDD%`, `pf_ex5`, records: `e32.portfolio_metrics` (record level, includes `end_of_data`). These are the
  log's anchors.
* `avgR`, `SE`: position level (net / full initial risk, half-closes merged, `end_of_data` excluded), the 2026-10-24 NOTE's
  definition: P0 pooled Train −0.007 ± 0.041, n 747.
* Halts: `e32.halt_timeline(...)["halt_intervals"]`.

## 6. Decision rule (owner's, pinned)
An arm **PASSES Train** iff all three hold:
 1. `net$(arm) > net$(P0)` in y1 AND y2 AND y3.
 2. Pooled Train `avgR(arm) − avgR(P0)` ≥ **+1.6 × SE**, where SE = `sqrt(se_arm² + se_P0²)`, **unpaired**.
 3. `maxDD%(arm) − maxDD%(P0)` ≤ **+1.0** percentage point in every year.

**Pin on "paired/SE".** No same-trade paired test exists here: a shared entry has the same R in both arms, so the paired
difference is ~0 and all effect lives in composition (EXP-029 §4(b), EXP-032 §3(a)). The log's standard for a
composition-changing arm is the unpaired SE, so (2) uses it.

**SECONDARY, no verdict power:** a calendar-month paired block on `net$` and ΣR (arm − P0 by exit month, 36 blocks, SE of
the total = `sd × sqrt(n)`). The unpaired SE overstates the true SE for two heavily overlapping books.
**Power caveat, written before the run:** with both pooled SEs ≈ 0.041 the unpaired SE ≈ 0.058, so criterion 2 needs
≈ +0.093R/position. Refusing ~100 positions averaging −0.4R from ~750 moves avgR by only ≈ +0.06, so criterion 2 can fail
even if the hypothesis is true. If that happens the verdict is still **FAIL as declared**; the report then states the
secondary number and leaves the criterion question to the owner. There is no rescue in the verdict.

**Validation veto (y4), only for an arm that passed Train, once:** the arm is vetoed if `net$(arm) < net$(P0)` or
`maxDD%(arm) − maxDD%(P0) > 1.0` on y4. If no arm passes Train, **y4 is not run** (the harness refuses it). Veto only:
passing it creates no claim.

**Test:** not run under any outcome. A passing report must state that a log pre-registration is required before any Test
budget is spent.

**Live window 2026-07-22 → 2026-10-22:** direction only, no verdict power, n below rule 6's floor.

## 7. Rule notes
* Rule 1: full cost model in every run. Rule 3: one binary mechanism, two arms. Rule 8: nothing touched.
* Rule 5 (plateau): the arms have no numeric neighbour, so the rule cannot be evaluated. Per-year consistency carries that
  weight.
* Rule 6: any subset below 100 is labelled **MEASUREMENT WITH WIDE ERROR BARS** and supports no conclusion alone.
* Rule 7: N = 2 here. Adjacent news-protection families have tested more, but N stays far below the 20 trigger either way;
  bar 1.6 stands.
* Live window warm-up: `load_frame` reads 1,500 bars from 2026-04-21 inside the Test year, as indicator warm-up only.
  `ParityRun.wrap_signal` returns before the Council for those bars, so no Test-year signal, trade or P&L exists. The
  harness asserts no entry precedes 2026-07-22.

## 8. Fidelity, run and read before any deciding number; any failure stops the work
* **F1** apparatus on, no policy: P0 per year reproduces the recorded `REF` lines of
  `live_parity_2026-10-24_reference_out.txt` exactly (records, record net$, the position-level R list).
* **F2** same run is trade-key identical to a plain `ParityRun` (no ghost code path).
* **F3** C0+EP reproduces EXP-027 / the 2026-09-18 NOTE: 380/371/360 records, net −60/−392/+476 (rounded), PF
  0.9830/0.8905/1.1315.
* **F4** ghost replay accuracy: for every `whole` ghost whose entry also exists in the same book with news protection OFF
  (cell E × DL), ghost exit time / reason / price must equal the engine's. Reported as matched / identical.
* **F5** fast path vs slow path on a 2,500-bar slice with P1b armed, byte-identical.
* **F6** journal stub in place during every run and real journal restored afterwards; closes fed = records; ghost replay
  feeds nothing into the breaker. Asserted in code on every run.
* **F7** (runtime, inside the arm modes, in code) no P1b entry has a signal bar inside any ghost interval; no P1a entry has
  a signal bar inside a same-direction ghost interval.
