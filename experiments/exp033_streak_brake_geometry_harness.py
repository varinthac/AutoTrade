#!/usr/bin/env python3
"""EXP-033 harness -- STREAK-BRAKE GEOMETRY: what does the consecutive-loss
brake cost, and what does it still protect, at settings OTHER than the deployed
3 losses / 24 hours?

**THIS FILE CANNOT PRODUCE AN ADOPT.** `max_consecutive_losses` is a config key
but the spec row that defines the mechanism -- `trading_system_summary_v2.md`
Appendix A §3.3, "แพ้ติดกัน 3 ไม้ | หยุด 24 ชั่วโมง" -- carries **no
`[adjustable]` tag**, and `consecutive_loss_halt_hours` is **not a config key at
all** (it is the `CircuitBreaker.__init__` default 24.0; `scripts/
run_shadow_loop.py:375` never passes it). Moving either number is therefore a
SPEC AMENDMENT the user decides, plus a `src/` change, per rule 10 and EXP-032
§6.2. What this harness produces is a COST/PROTECTION MAP for that decision --
never the decision. See the log's EXP-033 §6, binding regardless of the numbers.

Family: **"circuit-breaker parity"** (CONTINUATION of EXP-032). EXP-032 priced
the deployed brake and found a premium/claim shape: it costs money in every
ordinary year (y1 -$406, y3 -$576, y4 -$158) and pays out in the one disaster
year (y2 -$22.38 -> +$379.30, maxDD 26.12% -> 18.45%). The user's question --
"is 3 losses / 24 hours right? would 5 losses and a shorter halt be better?" --
has NO data behind it in either direction: EXP-032 deliberately varied no
threshold. This experiment supplies the missing surface.

------------------------------------------------------------------- THE GRID
One coupled pair, one 2D grid (rule 3):

        h=6h      h=12h     h=24h     h=48h
  n=2     .          .      n2_h24       .        <- falsification (TIGHTER)
  n=3   n3_h6     n3_h12   n3_h24*    n3_h48      <- * = DEPLOYED BASELINE
  n=4   n4_h6     n4_h12   n4_h24       .
  n=5   n5_h6     n5_h12   n5_h24       .
  n=6   n6_h6     n6_h12   n6_h24       .

  + C0 = no brake at all = the n->infinity / h->0 LIMIT, carried as a REFERENCE
    ANCHOR (never a candidate), so "the surface is drifting toward no brake"
    is a measurable statement rather than an opinion.

14 candidate cells (13 of them genuinely new; `n3_h24` is a re-run of EXP-032's
DL arm and is the BASELINE every other cell is measured against), plus C0.

WHY THE TWO FALSIFICATION CELLS EXIST, and why the grid the user proposed was
extended rather than shrunk: the user's 4x3 block explores LOOSENING ONLY. On a
loosen-only grid, "looser is better" is unfalsifiable -- and it is also the
EXPECTED reading of EXP-032's own result (the brake costs money in 3 of 4
years), so a loosen-only grid can do little except re-derive a fact already in
the log while looking like a discovery. `n2_h24` (tighter count) and `n3_h48`
(longer halt) are the baseline's missing neighbours on the OTHER side. They
give the deployed cell neighbours in both directions on both axes, which is what
rule 5's plateau test actually requires, and they arm the noise detector in the
log's §4(d3): **if tightening and loosening BOTH look better than the deployed
cell on Train, the surface is noise and no cell may be presented.**

--------------------------------------------- THE TRAP SPECIFIC TO THIS GRID
`max_consecutive_losses -> infinity` IS "no brake". `consecutive_loss_halt_hours
-> 0` IS "no brake". So a surface that improves MONOTONICALLY as n rises or as h
falls is not showing an optimum -- it is sliding toward the C0 limit, i.e.
restating EXP-032's finding that the brake charges a premium in ordinary years.
EXP-031 rejected exactly this shape ("a cell that is best only at an endpoint --
or drifting monotonically toward the OFF anchor -- cannot demonstrate an
interior plateau and is REJECTED on that ground alone"). The same rule binds
here, is checked mechanically in `--mode pool`, and is why C0 is on the surface.

---------------------------------------------- WHAT IS REUSED, AND WHY VERBATIM
Everything that decides a number is EXP-032's, unmodified:
 * the INJECTION -- `exp032.ArmRun`, with its `_close_trade` close-funnel wrapper
   and its `dataclasses.replace(signal_fn=...)` veto wrapper. This file does not
   define an arm of its own; it constructs EXP-032's arm "DL" (both entry gates
   armed = live parity) and swaps only the THRESHOLDS the real `CircuitBreaker`
   is constructed with;
 * the REAL `autotrade.risk.circuit_breaker.CircuitBreaker`, driven, never
   reimplemented;
 * the anomaly-journal stub (a backtest must never Telegram a human or write a
   row into the production journal -- EXP-032 counted 133 would-be events);
 * `halt_timeline`, `follow_blocked_signal`, `blocked_summary`,
   `portfolio_metrics`, `group_stats`, `_trade_key`, `g4_invariants`, and
   `load_window` (which refuses `y5*` unconditionally).

HOW THE THRESHOLDS ARE SWAPPED, and why it is done by patching rather than by
copying code: `exp032._cb_kwargs(cfg)` is the single place the production
thresholds enter -- `ArmRun.__init__`, `_replay_gate_states` and therefore
`halt_timeline` all call it. `cell_thresholds(cell)` patches that ONE function
for the duration of a cell, so every reused code path sees the cell's numbers
while the reused code itself stays byte-identical to the version that passed
EXP-032's gates. The patch is not trusted: after construction the harness
ASSERTS the real breaker's own `_max_consecutive_losses` /
`_consecutive_loss_halt_hours` equal the cell, and reports them in the row.

--------------------------------------------------------------- FIDELITY GATES
G1/G2/G3/G4 are EXP-032's and are re-run here by DELEGATION (`exp032.
mode_fidelity`), not re-implemented -- C0 anchors 266/254/233/254, the field-by-
field null-injection identity, production circuit-breaker semantics, and the
decision-instant invariants (flatness, equity reconciliation, close-funnel
completeness). Two gates are added because this experiment varies what EXP-032
pinned:
 * **G3C -- PARAMETERISED SEMANTICS, per cell.** For every (n, h) on the grid,
   driven against the REAL class on a synthetic close sequence: (n-1) losses do
   NOT trip, the n-th does, it is still halted 1s before h hours, it is released
   exactly AT h hours, a further loss inside the halt extends it, and a win
   resets the counter. Plus the identity that makes the baseline cell legitimate
   at all: passing `consecutive_loss_halt_hours=24.0` EXPLICITLY must behave
   identically to production's not passing it (constructor default).
 * **G5 -- BASELINE-CELL REPRODUCTION.** Cell `n3_h24` must reproduce EXP-032's
   DL arm for the window, to the recorded trade count / net$ / PF / maxDD. If
   the deployed cell does not reproduce, the grid is measured against a moving
   baseline and the experiment STOPS.
Any gate failure stops the experiment; no deciding number is read before them.

------------------------------------------------------------ THE DAILY GATE
`daily_loss_limit_pct` 2.0 stays ARMED in every cell (and in C0's own reference
row it is off, because C0 means "no brake"), for parity with live. EXP-032
measured it INERT at the deployed setting -- all 42 signals it ever blocked were
already blocked by the streak gate, 0 of 42 blocked by the daily limit alone, so
arms L and DL were byte-identical. That nesting is a property of the DEPLOYED
geometry, not a law: as the streak gate is loosened it covers less calendar
time, and the daily gate may start binding on its own. Each row therefore
reports the veto reason split, so "did the nesting break?" is measured. It is a
BY-PRODUCT, not a decision metric.

--------------------------------------------------------------- SCOPE / MODES
SCOPE: Train (y1/y2/y3) FIRST and Validation (y4) ONLY AFTERWARDS, for the <=3
cells the Train surface declares eligible -- `--mode sweep` REFUSES a Val window
unless `--cells` names them, so the full 14-cell grid can never be shopped on
Validation. **The Test year 2025-07-22 -> 2026-07-21 is NOT touched under any
outcome**; `load_window` refuses `y5*` and there is no escape hatch.

  --mode fidelity --window W   G1/G2/G3/G4 by delegation to EXP-032, plus G3C
                               (all cells) and G5 (the baseline cell) for W
  --mode sweep --window W      every candidate cell + the C0 reference on W;
        [--cells a,b,c]        full portfolio metrics, halt census, veto-reason
                               split, blocked-signal census, per-cell elapsed
                               time. `--cells` is REQUIRED for a Val window.
  --mode pool --infile F       pools Train (and Val, if present) and evaluates
                               the log's §4 criteria (a)-(f) MECHANICALLY --
                               cost recovery, y2 protection, per-year
                               consistency, the interior-plateau/drift-to-C0
                               test, sample floors and Gate-1 exposure, and the
                               1.7 SE bar -- so the verdict cannot be argued
                               into existence after the fact.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import math
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import autotrade.risk.circuit_breaker as cb_mod  # noqa: E402
from autotrade.backtest.clock import SimulatedClock  # noqa: E402
from autotrade.common.config import load_yaml_config  # noqa: E402
from autotrade.risk.circuit_breaker import CircuitBreaker  # noqa: E402

import exp022_minlot_harness as e22  # noqa: E402
import exp027_entry_blackout_harness as e27  # noqa: E402
import exp032_circuit_breaker_parity_harness as e32  # noqa: E402

SYMBOL = e32.SYMBOL
EQUITY = e32.EQUITY
TRAIN = e32.TRAIN
VAL = e32.VAL

load_window = e32.load_window          # refuses y5* unconditionally
portfolio_metrics = e32.portfolio_metrics
group_stats = e32.group_stats

# ----------------------------------------------------------------- the grid
GRID_N = (3, 4, 5, 6)
GRID_H = (24.0, 12.0, 6.0)
# The baseline's missing neighbours on the TIGHTER side. Without them the
# deployed cell sits on a grid corner and rule 5's plateau test is unanswerable,
# and "looser is better" cannot be falsified. See the module docstring.
FALSIFICATION_CELLS = ((2, 24.0), (3, 48.0))
BASELINE_CELL = (3, 24.0)
REFERENCE_C0 = "C0"


def cell_id(n: int, h: float) -> str:
    return f"n{n}_h{int(h)}"


def build_grid() -> list[tuple[int, float]]:
    cells = [(n, h) for n in GRID_N for h in GRID_H]
    for c in FALSIFICATION_CELLS:
        if c not in cells:
            cells.append(c)
    return cells


GRID = build_grid()
GRID_IDS = [cell_id(*c) for c in GRID]
BASELINE_ID = cell_id(*BASELINE_CELL)
ALL_ROW_IDS = [REFERENCE_C0] + GRID_IDS

# ------------------------------------------------------------------ anchors
# Cited from the log BEFORE any run -- an anchor is only an anchor if it is
# named first. C0: EXP-032 §G1 (itself EXP-031/EXP-030's G1). DL == this grid's
# BASELINE cell n3_h24: EXP-032 RESULTS, the per-window table.
ANCHORS_C0 = e32.ANCHORS_C0                       # window -> (trades, PF, maxDD%)
ANCHORS_DL_3_24 = {                               # window -> (trades, net$, PF, maxDD%)
    "y1_2021-22": (220, -342.45, 0.8941, 20.83),
    "y2_2022-23": (219, 379.30, 1.0974, 18.45),
    "y3_2023-24": (193, 197.51, 1.0638, 19.44),
    "y4_VAL_2024-25": (218, 194.53, 1.0597, 13.31),
}
# EXP-032's y2 numbers, the two quantities criterion (b) is defined against.
Y2_C0_NET = -22.38
Y2_C0_MAXDD = 26.12
Y2_BASE_NET = 379.30
Y2_BASE_MAXDD = 18.45

# ------------------------------------------------- pre-registered thresholds
# Every number here is written BEFORE the run and is quoted verbatim in the
# log's EXP-033 §4. `pool` evaluates them mechanically; nothing may be adjusted
# after seeing a result.
COST_RECOVERY_FLOOR = 0.25      # (a) >=25% of the Train gap between baseline and C0
Y2_MIN_NET = 0.0                # (b1) y2 net$ must stay strictly positive
# (b2) y2 maxDD% ceiling. 22.3 = the MIDPOINT between the unprotected 26.12% and
# the protected 18.45%, i.e. HALF of the measured 7.67pp benefit may be given
# back. This is the system owner's risk decision of 2026-08-20, taken after
# EXP-032's numbers were known and BEFORE any EXP-033 number existed. A cell
# that clears it has sold back half the protection -- see B2_MANDATED_WORDING.
Y2_MAXDD_CEILING = 22.3
B2_MANDATED_WORDING = (
    "gives back HALF the measured y2 drawdown protection (26.12% unprotected / 18.45% fully "
    "protected / 22.3% ceiling) -- it must be described as 'half the protection sold back', "
    "NOT as 'y2 is still protected'")
TRAIN_WINDOWS_MUST_BEAT = 2     # (c) beats baseline in >=2 of 3 Train windows
PLATEAU_BAND = 0.15             # (d1) rule 5's +-15% neighbourhood
SE_BAR = 1.7                    # (f) rule 7: sqrt(ln 18) = 1.700 (see §5)
RULE6_TRADE_FLOOR = 100         # rule 6
GATE1_TRADE_FLOOR = 200         # READ ONLY -- rule 8, never moved
GATE1_DD_CEILING = 15.0         # READ ONLY -- rule 8, never moved


# ------------------------------------------------------- threshold injection
def cell_cb_kwargs(cfg, cell: tuple[int, float]) -> dict:
    """The production kwargs with THIS CELL's streak geometry substituted.

    `daily_loss_limit_pct` and `max_drawdown_halt_pct` are read from
    `config/base.yaml` and are NEVER varied -- only the coupled pair under test
    moves (rule 3). `consecutive_loss_halt_hours` is passed EXPLICITLY here
    because it has to be; G3C proves that passing 24.0 explicitly is identical
    to production's omitting it."""
    n, h = cell
    kw = dict(e32._cb_kwargs(cfg))
    kw["max_consecutive_losses"] = int(n)
    kw["consecutive_loss_halt_hours"] = float(h)
    return kw


@contextlib.contextmanager
def cell_thresholds(cfg, cell: tuple[int, float]):
    """Patch the ONE function through which thresholds reach every reused
    EXP-032 code path (`ArmRun.__init__`, `_replay_gate_states`, and therefore
    `halt_timeline`), so the reused code stays byte-identical to the version
    that passed EXP-032's fidelity gates while seeing this cell's numbers.

    Restores in a `finally`. The patch is never trusted: callers assert the
    constructed breaker's own private fields afterwards."""
    kw = cell_cb_kwargs(cfg, cell)
    real = e32._cb_kwargs
    e32._cb_kwargs = lambda _cfg: dict(kw)
    try:
        yield kw
    finally:
        e32._cb_kwargs = real


def assert_constructed(run, cell: tuple[int, float]) -> dict:
    """Read the geometry back off the REAL object rather than trusting the
    patch. A silent fallback to the production 3/24 would make every cell a
    duplicate of the baseline and the whole grid meaningless."""
    n, h = cell
    got_n = run.cb._max_consecutive_losses
    got_h = run.cb._consecutive_loss_halt_hours
    ok = (int(got_n) == int(n) and float(got_h) == float(h))
    if not ok:
        raise SystemExit(f"REFUSED: cell {cell} constructed as ({got_n}, {got_h}) -- threshold "
                         f"injection failed; every number would be a duplicate of another cell.")
    return {"max_consecutive_losses": int(got_n), "consecutive_loss_halt_hours": float(got_h),
             "daily_loss_limit_pct": run.cb._daily_loss_limit_pct,
             "max_drawdown_halt_pct": run.cb._max_drawdown_halt_pct,
             "verified_off_the_real_object": ok}


# ------------------------------------------------------------------ G3C gate
def g3c_cell_semantics(cfg, cell: tuple[int, float]) -> dict:
    """G3C -- PARAMETERISED SEMANTICS for one cell, against the REAL class on a
    synthetic close sequence (no price data, no backtest).

    EXP-032's G3 proved the class behaves as specified at 3/24. This proves the
    class behaves as specified at (n, h) -- which is a different claim, and the
    one every number in this grid depends on."""
    n, h = cell
    kw = cell_cb_kwargs(cfg, cell)
    t0 = datetime(2024, 3, 4, 10, 0, 0)
    stub = e32._StubJournal()
    real_journal = cb_mod.journal
    cb_mod.journal = stub
    try:
        stub_installed = getattr(cb_mod.journal, "_is_harness_stub", False)

        cb = CircuitBreaker(state_path=None, journal_db_path=None, **kw)
        clock = SimulatedClock(t0)
        cb.record_equity(equity=EQUITY, peak_equity=EQUITY, live_start_equity=EQUITY, as_of=t0)
        # n-1 losses must NOT trip
        for k in range(n - 1):
            cb.record_trade_close(pnl=-10.0, closed_at=t0 + timedelta(hours=k))
        clock.set(t0 + timedelta(hours=n - 1, minutes=1))
        after_n_minus_1 = cb.check(clock).consecutive_loss_halted
        # the n-th does
        nth = t0 + timedelta(hours=n)
        cb.record_trade_close(pnl=-10.0, closed_at=nth)
        clock.set(nth + timedelta(seconds=1))
        after_n = cb.check(clock).consecutive_loss_halted
        clock.set(nth + timedelta(hours=h, seconds=-1))
        just_before = cb.check(clock).consecutive_loss_halted
        clock.set(nth + timedelta(hours=h))
        at_expiry = cb.check(clock).consecutive_loss_halted
        # a further loss INSIDE the halt extends it by h from that loss
        further = nth + timedelta(hours=h / 2.0)
        cb.record_trade_close(pnl=-10.0, closed_at=further)
        clock.set(nth + timedelta(hours=h, seconds=1))
        extended = cb.check(clock).consecutive_loss_halted
        clock.set(further + timedelta(hours=h, seconds=1))
        extension_also_expires = not cb.check(clock).consecutive_loss_halted

        # a win resets the counter: n-1 losses, a win, then n-1 more losses
        cb2 = CircuitBreaker(state_path=None, journal_db_path=None, **kw)
        clock2 = SimulatedClock(t0)
        cb2.record_equity(equity=EQUITY, peak_equity=EQUITY, live_start_equity=EQUITY, as_of=t0)
        seq = [-10.0] * (n - 1) + [+5.0] + [-10.0] * (n - 1)
        for k, pnl in enumerate(seq):
            cb2.record_trade_close(pnl=pnl, closed_at=t0 + timedelta(hours=k))
        clock2.set(t0 + timedelta(hours=len(seq)))
        win_resets = not cb2.check(clock2).consecutive_loss_halted
        cb2.record_trade_close(pnl=-10.0, closed_at=t0 + timedelta(hours=len(seq)))
        clock2.set(t0 + timedelta(hours=len(seq), seconds=1))
        trips_after_reset = cb2.check(clock2).consecutive_loss_halted

        # THE IDENTITY THAT LEGITIMISES THE BASELINE CELL: explicit 24.0 must be
        # indistinguishable from production's omission of the argument.
        default_identity = None
        if cell == BASELINE_CELL:
            prod = CircuitBreaker(state_path=None, journal_db_path=None, **e32._cb_kwargs(cfg))
            expl = CircuitBreaker(state_path=None, journal_db_path=None, **kw)
            cp, ce = SimulatedClock(t0), SimulatedClock(t0)
            for c in (prod, expl):
                c.record_equity(equity=EQUITY, peak_equity=EQUITY, live_start_equity=EQUITY, as_of=t0)
            same = True
            for k in range(6):
                ts = t0 + timedelta(hours=k)
                prod.record_trade_close(pnl=-10.0, closed_at=ts)
                expl.record_trade_close(pnl=-10.0, closed_at=ts)
                for probe in (1, 6, 12, 23, 24, 25, 48):
                    cp.set(ts + timedelta(hours=probe))
                    ce.set(ts + timedelta(hours=probe))
                    same = same and (prod.check(cp).consecutive_loss_halted
                                     == expl.check(ce).consecutive_loss_halted)
            default_identity = same
    finally:
        cb_mod.journal = real_journal

    checks = {
        "n_minus_1_losses_do_not_trip": after_n_minus_1 is False,
        "nth_loss_trips": after_n is True,
        "still_halted_1s_before_h_hours": just_before is True,
        "released_exactly_at_h_hours": at_expiry is False,
        "further_loss_extends_halt": extended is True,
        "extension_expires_h_after_that_loss": extension_also_expires is True,
        "a_win_resets_the_counter": win_resets is True,
        "trips_again_n_losses_after_the_reset": trips_after_reset is True,
        "daily_and_drawdown_thresholds_untouched": (
            kw["daily_loss_limit_pct"] == cfg["cfo"]["daily_loss_limit_pct"]
            and kw["max_drawdown_halt_pct"] == cfg["cfo"]["max_drawdown_halt_pct"]),
        "anomaly_journal_stub_installed_during_probe": stub_installed,
        "real_journal_restored_after_probe": not getattr(cb_mod.journal, "_is_harness_stub", False),
    }
    if default_identity is not None:
        checks["explicit_24h_identical_to_constructor_default"] = default_identity is True
    return {"cell": cell_id(*cell), "constructed_with": kw, "checks": checks,
            "all_pass": all(checks.values()),
            "would_be_anomaly_events_during_G3C": len(stub.events)}


# ------------------------------------------------------------------ one cell
def run_cell(cfg, df: pd.DataFrame, window: str, row_id: str) -> dict:
    """Runs ONE grid row through EXP-032's `ArmRun` -- its close funnel, its
    veto wrapper, its journal stub, its `run_backtest` call. The only thing this
    function contributes is WHICH thresholds the real breaker was built with."""
    t_start = time.time()
    bt = e32.build_cfg(cfg)
    if row_id == REFERENCE_C0:
        # The n->infinity / h->0 limit. Both gates off, exactly EXP-032's C0 arm.
        run = e32.ArmRun(cfg, df, "C0")
        trades = run.run(df, bt)
        constructed = {"NOTE": "reference anchor: no brake at all (arm C0), thresholds irrelevant"}
        cell = None
    else:
        cell = next(c for c in GRID if cell_id(*c) == row_id)
        with cell_thresholds(cfg, cell):
            run = e32.ArmRun(cfg, df, "DL")       # daily gate ARMED, live parity
            constructed = assert_constructed(run, cell)
            trades = run.run(df, bt)
            # INSIDE the patch on purpose: the halt census must replay this
            # cell's geometry, not production's 3/24.
            halt = e32.halt_timeline(df, run.closes, cfg)
    if row_id == REFERENCE_C0:
        halt = {"NOTE": "no gate armed; halt timeline not meaningful for the reference row"}

    reasons: dict[str, int] = {}
    for b in run.blocked:
        reasons[b["reason"]] = reasons.get(b["reason"], 0) + 1
    rs = [round(t.r_multiple, 6) for t in trades]
    row = {
        "window": window,
        "row_id": row_id,
        "is_reference_anchor": row_id == REFERENCE_C0,
        "is_baseline_cell": row_id == BASELINE_ID,
        "n_losses": None if cell is None else cell[0],
        "halt_hours": None if cell is None else cell[1],
        "cb_constructed": constructed,
        **portfolio_metrics(trades),
        "R": group_stats(rs),
        "exit_mix": e32._mix([t.exit_reason for t in trades]),
        "halt": halt,
        "signal_calls": len(run.decisions),
        "signal_calls_blocked": run.blocked_bars,
        "signals_vetoed_with_a_real_plan": run.blocked_with_signal,
        # BY-PRODUCT (log §3(g)): EXP-032 found the daily gate NESTED inside the
        # streak gate at 3/24 (0 of 42 vetoes were daily-only). As the streak
        # gate loosens it may stop covering the daily gate. Measured, not assumed.
        "veto_reason_split": reasons,
        "daily_gate_only_vetoes": reasons.get("daily_loss", 0),
        "blocked_census": e32.blocked_summary(run.blocked),
        "gate3_would_have_latched_at": run.gate3_would_latch_at,
        "would_be_anomaly_events": len(run.anomaly_events),
        "entries": sorted({str(t.entry_time) for t in trades}),
        "elapsed_s": round(time.time() - t_start, 1),
    }
    return row


# ------------------------------------------------------------------ modes
def mode_fidelity(args) -> int:
    """G1/G2/G3/G4 by delegation to EXP-032 (not re-implemented), then G3C for
    every cell and G5 for the baseline cell."""
    cfg = load_yaml_config("base")
    delegated = e32.mode_fidelity(argparse.Namespace(window=args.window))

    g3c = [g3c_cell_semantics(cfg, c) for c in GRID]
    g3c_pass = all(x["all_pass"] for x in g3c)

    df = load_window(args.window)
    e22.install_fast_path(df, cfg["global"]["swing_pivot_bars"])
    try:
        base_row = run_cell(cfg, df, args.window, BASELINE_ID)
    finally:
        e22.uninstall_fast_path()
    exp_t, exp_net, exp_pf, exp_dd = ANCHORS_DL_3_24[args.window]
    g5_ok = (base_row["records"] == exp_t
             and abs(base_row["net$"] - exp_net) <= 0.01
             and abs(base_row["PF"] - exp_pf) <= 0.0006
             and abs(base_row["maxDD%"] - exp_dd) <= 0.006)

    out = {
        "window": args.window,
        "G1_G2_G3_G4_delegated_to_EXP032_mode_fidelity": {
            "exit_code": delegated,
            "pass": delegated == 0,
            "NOTE": "full JSON printed above by EXP-032's own fidelity mode",
        },
        "G3C_parameterised_semantics": {"cells": g3c, "all_pass": g3c_pass},
        "G5_baseline_cell_reproduces_EXP032_DL": {
            "measured": {k: base_row[k] for k in ("records", "net$", "PF", "maxDD%")},
            "recorded_EXP032_DL": {"trades": exp_t, "net$": exp_net, "PF": exp_pf, "maxDD%": exp_dd},
            "match": g5_ok,
            "WHY_IT_MATTERS": "if the deployed cell does not reproduce, the whole grid is measured "
                              "against a moving baseline and no delta means anything",
        },
    }
    print("FIDELITY033 " + json.dumps(out, default=str))
    return 0 if (delegated == 0 and g3c_pass and g5_ok) else 1


def mode_sweep(args) -> int:
    cfg = load_yaml_config("base")
    if args.cells:
        wanted = [c.strip() for c in args.cells.split(",") if c.strip()]
        unknown = [c for c in wanted if c not in ALL_ROW_IDS]
        if unknown:
            raise SystemExit(f"REFUSED: unknown cell id(s) {unknown}; grid is {ALL_ROW_IDS}")
    else:
        wanted = list(ALL_ROW_IDS)

    # VALIDATION DISCIPLINE, enforced by the tool rather than by good intentions
    # (rule 2 / log §4 "Val protocol"): Train decides which cells are eligible;
    # Validation is read ONCE, for those named cells only. Running the whole
    # grid on y4 and then picking the winner is selecting on Validation.
    if args.window in VAL and not args.cells:
        raise SystemExit(
            "REFUSED: the Validation window may not be swept with the full grid. Per EXP-033 §4's "
            "Val protocol, Train selects at most 3 eligible cells and Validation is then run for "
            "those cells plus the baseline, named explicitly with --cells. Sweeping all 15 rows on "
            "y4 and choosing afterwards is selection on Validation.")

    df = load_window(args.window)
    e22.install_fast_path(df, cfg["global"]["swing_pivot_bars"])
    try:
        for row_id in wanted:
            print("SWEEP033 " + json.dumps(run_cell(cfg, df, args.window, row_id), default=str))
    finally:
        e22.uninstall_fast_path()
    return 0


# ------------------------------------------------------------------- pooling
def _pool_split(rows: list[dict], windows: tuple) -> dict:
    """Pool one split's rows per grid row_id, with the unpaired SE against the
    BASELINE CELL (not against C0): the question is 'versus what we deploy'."""
    out: dict = {}
    base = {r["window"]: r for r in rows if r["row_id"] == BASELINE_ID and r["window"] in windows}
    for row_id in ALL_ROW_IDS:
        rs = [r for r in rows if r["row_id"] == row_id and r["window"] in windows]
        if not rs:
            continue
        n = sum(r["R"]["n"] for r in rs)
        if n == 0:
            out[row_id] = {"trades": 0}
            continue
        s = sum(r["R"]["sum"] for r in rs)
        s2 = sum(r["R"]["sum2"] for r in rs)
        mean = s / n
        se = math.sqrt(max((s2 - n * mean * mean) / (n - 1), 0.0) / n)
        cell = {
            "trades": sum(r["records"] for r in rs),
            "net$": round(sum(r["net$"] for r in rs), 2),
            "avgR": round(mean, 4), "se": round(se, 4),
            "n_losses": rs[0]["n_losses"], "halt_hours": rs[0]["halt_hours"],
            "per_window_net$": {r["window"]: r["net$"] for r in rs},
            "per_window_PF": {r["window"]: r["PF"] for r in rs},
            "per_window_maxDD%": {r["window"]: r["maxDD%"] for r in rs},
            "per_window_pf_ex5": {r["window"]: r["pf_ex5"] for r in rs},
            "per_window_trades": {r["window"]: r["records"] for r in rs},
            "per_window_vetoed": {r["window"]: r["signals_vetoed_with_a_real_plan"] for r in rs},
            "per_window_daily_only_vetoes": {r["window"]: r["daily_gate_only_vetoes"] for r in rs},
            "per_window_halted_pct_of_bars": {
                r["window"]: r["halt"].get("halted_bars_pct_of_available_bars") for r in rs},
            # rule 6 (a floor on CONCLUSIONS) and rule 8 (read, never moved)
            "rule6_100_trade_floor_met": all(r["records"] >= RULE6_TRADE_FLOOR for r in rs),
            "gate1_200_trade_floor_met_per_window": {
                r["window"]: r["records"] >= GATE1_TRADE_FLOOR for r in rs},
            "gate1_15pct_dd_breached_per_window": {
                r["window"]: (r["maxDD%"] is not None and r["maxDD%"] > GATE1_DD_CEILING) for r in rs},
        }
        bb = [base[r["window"]] for r in rs if r["window"] in base]
        if bb and row_id != BASELINE_ID:
            nb = sum(x["R"]["n"] for x in bb)
            sb = sum(x["R"]["sum"] for x in bb)
            s2b = sum(x["R"]["sum2"] for x in bb)
            mb = sb / nb
            seb = math.sqrt(max((s2b - nb * mb * mb) / (nb - 1), 0.0) / nb)
            d = mean - mb
            dse = math.sqrt(se ** 2 + seb ** 2)      # UNPAIRED (EXP-032 §3(a))
            shared = sum(len(set(r["entries"]) & set(x["entries"]))
                         for r, x in zip(rs, bb) if r["window"] == x["window"])
            cell["vs_baseline_cell_avgR"] = {
                "delta": round(d, 4), "se_unpaired": round(dse, 4),
                "t": round(d / dse, 3) if dse else None,
                "bar": SE_BAR, "clears_bar": bool(dse and abs(d / dse) > SE_BAR),
            }
            cell["vs_baseline_cell_net$"] = round(
                cell["net$"] - round(sum(x["net$"] for x in bb), 2), 2)
            cell["entries_shared_with_baseline_pct"] = round(
                100.0 * shared / max(cell["trades"], 1), 1)
        out[row_id] = cell
    return out


def _eligibility(train: dict) -> dict:
    """Evaluate the log's §4 criteria (a)-(f) MECHANICALLY on the Train surface.

    Written before any number exists so the verdict cannot be argued into
    existence afterwards. This function selects nothing and adopts nothing --
    it produces the list of cells that may be PRESENTED to the user for a spec
    decision, which is the only output this experiment is allowed to have."""
    if BASELINE_ID not in train or REFERENCE_C0 not in train:
        return {"ERROR": "baseline cell and C0 reference must both be present in the Train pool"}
    base_net = train[BASELINE_ID]["net$"]
    c0_net = train[REFERENCE_C0]["net$"]
    gap = c0_net - base_net                     # the premium the brake charges on Train
    cost_floor = base_net + COST_RECOVERY_FLOOR * gap

    verdicts = {}
    for row_id in GRID_IDS:
        if row_id not in train or row_id == BASELINE_ID:
            continue
        c = train[row_id]
        n, h = c["n_losses"], c["halt_hours"]
        pw_net = c["per_window_net$"]
        pw_dd = c["per_window_maxDD%"]
        base_pw = train[BASELINE_ID]["per_window_net$"]

        # (a) materially cheaper on Train
        a = c["net$"] > base_net and c["net$"] >= cost_floor
        # (b) y2 -- THE DISASTER YEAR -- must still be protected
        y2 = "y2_2022-23"
        b1 = y2 in pw_net and pw_net[y2] > Y2_MIN_NET
        b2 = y2 in pw_dd and pw_dd[y2] is not None and pw_dd[y2] <= Y2_MAXDD_CEILING
        # (c) per-year consistency: beats baseline in >=2 of 3 Train windows and
        #     flips no baseline-positive Train window into a loss
        beats = sum(1 for w in base_pw if w in pw_net and pw_net[w] > base_pw[w])
        no_flip = all(not (base_pw[w] > 0 and pw_net.get(w, 0.0) <= 0) for w in base_pw)
        c_ok = beats >= TRAIN_WINDOWS_MUST_BEAT and no_flip
        # (d1) rule 5 neighbourhood, +-1 grid step in BOTH axes where they exist
        nb_ids = [cell_id(nn, h) for nn in GRID_N if abs(nn - n) == 1 and cell_id(nn, h) in train]
        hs = sorted(set(GRID_H) | {hh for _, hh in FALSIFICATION_CELLS})
        idx = hs.index(h) if h in hs else None
        if idx is not None:
            for j in (idx - 1, idx + 1):
                if 0 <= j < len(hs) and cell_id(n, hs[j]) in train:
                    nb_ids.append(cell_id(n, hs[j]))
        nb = {i: train[i]["net$"] for i in nb_ids}
        within = {i: abs(v - c["net$"]) <= PLATEAU_BAND * abs(c["net$"]) for i, v in nb.items()}
        d1 = bool(nb) and all(within.values())
        # (d2) DRIFT-TO-C0: n->inf and h->0 are both "no brake". A surface that
        #      improves monotonically toward either limit is not an optimum.
        n_row = [train[cell_id(nn, h)]["net$"] for nn in GRID_N if cell_id(nn, h) in train]
        h_col = [train[cell_id(n, hh)]["net$"] for hh in (24.0, 12.0, 6.0) if cell_id(n, hh) in train]
        mono_n = len(n_row) >= 3 and all(x < y for x, y in zip(n_row, n_row[1:]))
        mono_h = len(h_col) >= 3 and all(x < y for x, y in zip(h_col, h_col[1:]))
        d2 = not (mono_n or mono_h)
        verdicts[row_id] = {
            "n_losses": n, "halt_hours": h,
            "train_net$": c["net$"], "vs_baseline_net$": c.get("vs_baseline_cell_net$"),
            "gap_to_C0_recovered_pct": round(100.0 * (c["net$"] - base_net) / gap, 1) if gap else None,
            "a_materially_cheaper_on_train": a,
            "a_detail": {"floor": round(cost_floor, 2), "baseline": base_net, "C0": c0_net},
            "b1_y2_net_still_positive": b1, "b2_y2_maxDD_within_ceiling": b2,
            "b_detail": {"y2_net$": pw_net.get(y2), "y2_maxDD%": pw_dd.get(y2),
                         "ceiling": Y2_MAXDD_CEILING, "baseline_y2": (Y2_BASE_NET, Y2_BASE_MAXDD),
                         "C0_y2": (Y2_C0_NET, Y2_C0_MAXDD),
                         "protection_given_back_pp": (
                             None if pw_dd.get(y2) is None
                             else round(pw_dd[y2] - Y2_BASE_MAXDD, 2)),
                         "protection_given_back_pct_of_benefit": (
                             None if pw_dd.get(y2) is None
                             else round(100.0 * (pw_dd[y2] - Y2_BASE_MAXDD)
                                        / (Y2_C0_MAXDD - Y2_BASE_MAXDD), 1))},
            # A cell that clears (b2) has SOLD BACK protection, and the results
            # section must say so in those words (log EXP-033 §4(b2)).
            "b2_MANDATED_WORDING": B2_MANDATED_WORDING if b2 else None,
            "c_per_year_consistency": c_ok,
            "c_detail": {"train_windows_beating_baseline": beats,
                         "required": TRAIN_WINDOWS_MUST_BEAT, "no_positive_window_flipped": no_flip},
            "d1_interior_plateau": d1, "d1_detail": {"neighbours": nb, "within_15pct": within},
            "d2_not_drifting_to_C0": d2,
            "d2_detail": {"net$_along_n_axis": n_row, "monotone_toward_more_losses": mono_n,
                          "net$_along_h_axis_24_12_6": h_col, "monotone_toward_shorter_halt": mono_h},
            "e_rule6_floor_met": c["rule6_100_trade_floor_met"],
            "f_clears_SE_bar": (c.get("vs_baseline_cell_avgR") or {}).get("clears_bar"),
            "f_detail": c.get("vs_baseline_cell_avgR"),
            "ELIGIBLE_FOR_PRESENTATION": bool(a and b1 and b2 and c_ok and d1 and d2
                                              and c["rule6_100_trade_floor_met"]),
        }

    # (d3) THE NOISE DETECTOR: if the TIGHTER falsification cells beat the
    # deployed cell on Train at the same time as the looser cells do, the
    # surface has no interior structure and NOTHING may be presented.
    tighter = [cell_id(*c) for c in FALSIFICATION_CELLS if cell_id(*c) in train]
    tighter_better = [i for i in tighter if train[i]["net$"] > base_net]
    looser_better = [i for i in GRID_IDS
                     if i in train and i != BASELINE_ID and i not in tighter
                     and train[i]["net$"] > base_net]
    both_directions = bool(tighter_better) and bool(looser_better)

    eligible = [i for i, v in verdicts.items() if v["ELIGIBLE_FOR_PRESENTATION"]]
    return {
        "baseline_cell": BASELINE_ID, "baseline_train_net$": base_net,
        "C0_reference_train_net$": c0_net, "train_premium_charged_by_baseline": round(gap, 2),
        "cost_recovery_floor_net$": round(cost_floor, 2),
        "per_cell": verdicts,
        "d3_noise_detector": {
            "tighter_cells_beating_baseline": tighter_better,
            "looser_cells_beating_baseline": looser_better,
            "BOTH_DIRECTIONS_LOOK_BETTER": both_directions,
            "RULE": "if both directions improve, the Train surface is noise and NO cell may be "
                    "presented, whatever the individual criteria say",
        },
        "ELIGIBLE_CELLS": [] if both_directions else eligible,
        "VAL_PROTOCOL": "Validation is run ONLY for the eligible cells (max 3, best Train net$ "
                        "first) plus the baseline cell. If the list is empty, Validation is NOT "
                        "run at all and the family's Val touch stays unspent.",
    }


def mode_pool(args) -> int:
    rows = [json.loads(l[9:]) for l in Path(args.infile).read_text(encoding="utf-8").splitlines()
            if l.startswith("SWEEP033 ")]
    if not rows:
        raise SystemExit(f"no SWEEP033 rows in {args.infile}")
    out: dict = {}
    train = _pool_split(rows, TRAIN)
    if train:
        out["TRAIN"] = train
        out["ELIGIBILITY_TRAIN"] = _eligibility(train)
    val_rows = [r for r in rows if r["window"] in VAL]
    if val_rows:
        out["VAL"] = _pool_split(rows, VAL)
        out["VAL_NOTE"] = ("Validation rows present. They are only interpretable if they are the "
                           "cells the TRAIN surface declared eligible; a Val number for a cell "
                           "Train rejected is not evidence and must not be quoted as such.")
    out["_READING"] = (
        "NO ADOPT IS AVAILABLE FROM THIS FILE. Spec Appendix A §3.3's 'แพ้ติดกัน 3 ไม้ | หยุด 24 "
        "ชั่วโมง' row carries no [adjustable] tag and consecutive_loss_halt_hours is not a config "
        "key, so any change is a USER spec amendment plus a src/ change (rule 10, EXP-032 §6.2). "
        "This output is a cost/protection MAP for that decision. Note also EXP-032's lesson: the "
        "money in this mechanism lives in the TRADE COUNT, not in a detectable per-trade "
        "expectancy shift -- so a dollar difference that does not clear the SE bar describes ONE "
        "path's arithmetic and is not evidence of an edge. And a loosening that improves Gate-1 "
        "exposure (trade count, maxDD) is NOT thereby justified: that is tuning the strategy to "
        "the referee by the back door (rule 8).")
    print("POOL033 " + json.dumps(out, default=str))
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mode", required=True, choices=["fidelity", "sweep", "pool"])
    p.add_argument("--window", default="y1_2021-22", choices=sorted(e27.YEARS))
    p.add_argument("--cells", default=None,
                   help="comma-separated row ids (e.g. C0,n3_h24,n5_h12). REQUIRED for a Val window.")
    p.add_argument("--infile", default="experiments/exp033_sweep_out.txt")
    args = p.parse_args()
    return {"fidelity": mode_fidelity, "sweep": mode_sweep, "pool": mode_pool}[args.mode](args)


if __name__ == "__main__":
    sys.exit(main())
