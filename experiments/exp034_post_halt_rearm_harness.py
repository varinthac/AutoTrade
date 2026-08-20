#!/usr/bin/env python3
"""EXP-034 harness -- POST-HALT RE-ARM SEMANTICS: what is the consecutive-loss
counter WORTH at the instant the 24-hour halt expires?

**THIS FILE CANNOT PRODUCE AN ADOPT.** The behaviour under test is not even a
config key or a constructor argument: `CircuitBreaker.record_trade_close`
(src/autotrade/risk/circuit_breaker.py:196-203) keeps `_consecutive_losses`
across the halt's expiry -- only a WIN resets it -- so changing the post-halt
value is a `src/` change plus a spec amendment to `trading_system_summary_v2.md`
Appendix A §3.3 (whose row carries no `[adjustable]` tag). Per rule 10 and
EXP-032 §6.2 this harness produces a COST/PROTECTION MAP for that user decision,
never the decision. See the log's EXP-034 §6, binding regardless of the numbers.

Family: **"circuit-breaker parity"** (CONTINUATION of EXP-032/EXP-033). Both
`max_consecutive_losses=3` and `consecutive_loss_halt_hours=24.0` are PINNED at
the deployed values in every arm (rule 3: EXP-033 measured that geometry's
surface and found it unreadable; this experiment varies ONE different mechanism
along ONE axis and re-opens nothing).

-------------------------------------------------------------------- THE AXIS
What happens on the FIRST trade closes after the halt expires? Today (arm A)
the counter is still >= 3, so ONE more loss re-trips a fresh 24h halt
immediately. The axis is the post-halt re-trip TOLERANCE k = how many
consecutive losses after expiry are needed to halt again:

  arm A  "A_retrip1"  k=1  counter KEPT   (production behaviour; the BASELINE)
  arm C  "C_retrip2"  k=2  counter := 1   (one loss forgiven, two in a row trip)
  arm B  "B_retrip3"  k=3  counter := 0   (full re-arm: three fresh losses)

  + C0 = no brake at all, carried as a REFERENCE ANCHOR (never a candidate).

NAMING CORRECTION, recorded because the user's proposal said "ลดลง 1 เหลือ 2":
with n=3, a post-halt counter of 2 is BEHAVIOURALLY IDENTICAL to a counter of 3
-- either value trips on the next loss (2+1=3>=3, 3+1=4>=3) and either resets to
0 on a win. The middle behaviour the user actually described ("แพ้อีกไม้เดียว
ยังไม่ติด แต่สองไม้ติด") requires counter := 1. Arms are therefore DEFINED BY
BEHAVIOUR (the tolerance k), and the counter value is derived: k = n - counter.

The axis is COMPLETE on both ends: k=0 would mean "re-trip with zero losses" =
a perpetual halt (nonsense), and k=3 (full re-arm) is the MAXIMUM this mechanism
admits -- unlike EXP-033's n->infinity or h->0, arm B does NOT approach "no
brake": it still halts 24 hours on every fresh 3-loss streak. An endpoint
optimum at B is therefore structurally meaningful and is NOT auto-rejected as
C0-drift; the noise detectors for this 3-point axis are the V-shape test and
the cross-window order-consistency test (log §4(d)), evaluated mechanically in
`--mode pool`.

WHAT IS DELIBERATELY UNCHANGED IN EVERY ARM: the in-halt extension semantics
(a loss closing DURING the halt still extends it by 24h from that loss -- the
counter is only re-valued AT expiry, of the FINAL extended deadline), the daily
2% gate (armed, production threshold), gate 3 (observed, never acted on), and
every other parameter of the system.

---------------------------------------------- WHAT IS REUSED, AND WHY VERBATIM
Everything that decides a number is EXP-032's, unmodified: `ArmRun` (arm "DL",
both entry gates armed = live parity), the REAL `CircuitBreaker` driven through
the close funnel and the veto wrapper, the anomaly-journal stub, `halt_timeline`,
`follow_blocked_signal`, `blocked_summary`, `portfolio_metrics`, `group_stats`,
`_trade_key`, and `load_window` (which refuses `y5*` unconditionally).

HOW THE ARMS ARE INJECTED, and the honesty constraint on it: arms B and C cannot
be expressed through constructor thresholds, so this harness defines
`PostHaltResetBreaker(CircuitBreaker)` -- a subclass whose ONLY addition is
`_consume_expiry`: when an event (a trade close or a `check`) arrives at or
after `_consecutive_loss_halt_until`, it re-values the counter ONCE and clears
the deadline, then delegates every decision to the REAL class's own unmodified
methods. `arm_breaker(...)` patches the ONE name (`e32.CircuitBreaker`) through
which `ArmRun.__init__` and `_replay_gate_states` (and therefore
`halt_timeline`) construct the breaker, so every reused code path sees the
arm's class while staying byte-identical to the version that passed EXP-032's
gates. The patch is never trusted: `assert_arm` reads the class and the reset
value back off the real object, and the null injection is GATED, not assumed --
G5b requires a full-window run under `PostHaltResetBreaker(post_halt_reset=
None)` to produce a trade list byte-identical to the plain class's (EXP-032's
G2 philosophy applied to the subclass). Arm A itself runs on the PLAIN
production class, un-subclassed, so the baseline row owes nothing to any code
this file adds.

--------------------------------------------------------------- FIDELITY GATES
G1/G2/G3/G4 are EXP-032's, re-run by DELEGATION (`e32.mode_fidelity`). Added:
 * **G3D -- PER-ARM RE-ARM SEMANTICS**, driven against the arm's real object on
   synthetic close sequences: 2 losses do not trip and the 3rd does (geometry
   unchanged); released exactly at 24h; after expiry, j consecutive losses
   halt iff j >= k; a post-expiry WIN re-arms the full n=3 in every arm; a loss
   DURING the halt still extends it and the re-valuation happens at the
   EXTENDED deadline; the boundary close exactly AT the deadline counts as
   post-expiry; and `PostHaltResetBreaker(post_halt_reset=None)` is
   indistinguishable from the plain class across the whole probe battery.
 * **G5a -- BASELINE REPRODUCTION.** Arm A (plain class) must reproduce
   EXP-032's DL arm for the window to the recorded trade count / net$ / PF /
   maxDD (the same anchors EXP-033's G5 verified). If the deployed behaviour
   does not reproduce, every delta is against a moving baseline: STOP.
 * **G5b -- SUBCLASS NULL INJECTION.** Same window, `post_halt_reset=None`:
   trade list byte-identical to G5a's (via `_trade_key`).
Any gate failure stops the experiment; no deciding number is read before them.

--------------------------------------------------------------- SCOPE / MODES
SCOPE: Train (y1/y2/y3) FIRST; Validation (y4) ONLY for the arms the Train
surface declares eligible (`--mode sweep` REFUSES a Val window unless `--cells`
names them). **The Test year 2025-07-22 -> 2026-07-21 is NOT touched under any
outcome**; `load_window` refuses `y5*` and there is no escape hatch.

  --mode fidelity --window W   G1..G4 by delegation to EXP-032, plus G3D (all
                               arms) and G5a/G5b (baseline) for W
  --mode sweep --window W      C0 + the three arms on W: portfolio metrics,
        [--cells a,b,c]        halt census, RE-ARM census (releases, and the
                               losses-to-retrip histogram that measures how
                               often the axis actually bit), veto-reason split,
                               blocked-signal census. `--cells` REQUIRED for Val.
  --mode pool --infile F       pools Train (and Val, if present) and evaluates
                               the log's EXP-034 §4 criteria (a)-(f)
                               MECHANICALLY -- cost recovery, y2 protection,
                               per-year consistency, the 3-point-axis structure
                               tests (order consistency + V-shape noise
                               detector), sample floors, Gate-1 exposure, and
                               the 1.73 SE bar.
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
import exp033_streak_brake_geometry_harness as e33  # noqa: E402

SYMBOL = e32.SYMBOL
EQUITY = e32.EQUITY
TRAIN = e32.TRAIN
VAL = e32.VAL

load_window = e32.load_window          # refuses y5* unconditionally
portfolio_metrics = e32.portfolio_metrics
group_stats = e32.group_stats

# ------------------------------------------------------------------ the arms
# row_id -> post-halt counter value (None = production: counter kept).
# Tolerance k (losses after expiry that re-trip) is DERIVED: k = 3 - counter,
# with "kept" == counter 3 == k 1. Behaviour, not the raw number, defines an arm
# (see the module docstring's naming correction).
ARMS: dict[str, int | None] = {"A_retrip1": None, "C_retrip2": 1, "B_retrip3": 0}
TOLERANCE = {"A_retrip1": 1, "C_retrip2": 2, "B_retrip3": 3}
BASELINE_ID = "A_retrip1"
REFERENCE_C0 = "C0"
ALL_ROW_IDS = [REFERENCE_C0] + list(ARMS)
CANDIDATE_IDS = [a for a in ARMS if a != BASELINE_ID]
AXIS_ORDER = ("A_retrip1", "C_retrip2", "B_retrip3")   # tolerance 1 -> 2 -> 3

# ------------------------------------------------------------------ anchors
# Cited BEFORE any run. The baseline arm IS EXP-032's DL arm (= EXP-033's
# n3_h24 cell), so the same anchors EXP-033's G5 already re-verified apply, and
# the same C0 / y2 quantities define criteria (a) and (b).
ANCHORS_DL_3_24 = e33.ANCHORS_DL_3_24            # window -> (trades, net$, PF, maxDD%)
ANCHORS_C0 = e32.ANCHORS_C0
TRAIN_BASE_NET = 234.36                          # EXP-033 RESULTS, Train pooled
TRAIN_C0_NET = 814.94
TRAIN_PREMIUM = 580.58                           # C0 - baseline on Train
Y2_C0_NET, Y2_C0_MAXDD = e33.Y2_C0_NET, e33.Y2_C0_MAXDD          # -22.38 / 26.12
Y2_BASE_NET, Y2_BASE_MAXDD = e33.Y2_BASE_NET, e33.Y2_BASE_MAXDD  # +379.30 / 18.45

# ------------------------------------------------- pre-registered thresholds
# Written BEFORE the run; quoted verbatim in the log's EXP-034 §4; evaluated
# mechanically by `pool`. NOTE (provenance): the Y2_MAXDD_CEILING below is the
# harness author's PROPOSAL of 2026-08-21 (two-thirds retention), submitted for
# the owner's review BEFORE any number exists. If the owner amends it, the
# amendment lands as a commit before the first sweep and is recorded in §4(b2)
# exactly as EXP-033 recorded its 21.0 -> 22.3 history.
COST_RECOVERY_FLOOR = 0.25      # (a) >= 25% of the Train premium recovered
Y2_MIN_NET = 0.0                # (b1) y2 net$ strictly positive
Y2_MAXDD_CEILING = 21.0         # (b2) retains two-thirds of the 7.67pp benefit
B2_MANDATED_WORDING = (
    "gives back up to ONE-THIRD of the measured y2 drawdown protection (26.12% unprotected / "
    "18.45% fully protected / 21.0 ceiling) -- it must be described as 'a third of the "
    "protection sold back', NOT as 'y2 is still protected'")
TRAIN_WINDOWS_MUST_BEAT = 2     # (c) beats baseline in >=2 of 3 Train windows
SE_BAR = 1.73                   # (f) rule 7: sqrt(ln 20) = 1.7308 (log §5)
RULE6_TRADE_FLOOR = 100         # rule 6
GATE1_TRADE_FLOOR = 200         # READ ONLY -- rule 8, never moved
GATE1_DD_CEILING = 15.0         # READ ONLY -- rule 8, never moved


# ------------------------------------------------------------- the mechanism
class PostHaltResetBreaker(CircuitBreaker):
    """The REAL breaker plus ONE addition: at the first event (trade close or
    `check`) at or after the halt deadline, re-value the counter to
    `post_halt_reset` and clear the deadline -- then delegate everything to the
    unmodified parent. With `post_halt_reset=None` the addition is inert and
    G5b gates that the run is byte-identical to the plain class."""

    def __init__(self, *args, post_halt_reset: int | None = None, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._post_halt_reset = post_halt_reset
        self.expiries_consumed: list[str] = []

    def _consume_expiry(self, at: datetime) -> None:
        if (self._post_halt_reset is None
                or self._consecutive_loss_halt_until is None
                or at < self._consecutive_loss_halt_until):
            return
        self.expiries_consumed.append(self._consecutive_loss_halt_until.isoformat())
        self._consecutive_losses = self._post_halt_reset
        self._consecutive_loss_halt_until = None
        self._save_state()

    def record_trade_close(self, pnl: float, closed_at: datetime) -> None:
        self._consume_expiry(closed_at)
        super().record_trade_close(pnl, closed_at)

    def check(self, clock):
        self._consume_expiry(clock.now())
        return super().check(clock)


def _make_breaker(kw: dict, reset: int | None, force_subclass: bool = False):
    if reset is None and not force_subclass:
        return CircuitBreaker(state_path=None, journal_db_path=None, **kw)
    return PostHaltResetBreaker(state_path=None, journal_db_path=None,
                                post_halt_reset=reset, **kw)


@contextlib.contextmanager
def arm_breaker(reset: int | None, force_subclass: bool = False):
    """Patch the ONE name through which every reused EXP-032 code path
    constructs the breaker (`ArmRun.__init__`, `_replay_gate_states`, and
    therefore `halt_timeline`). Arm A (reset None, not forced) leaves the name
    UNTOUCHED so the baseline runs on the plain production class."""
    if reset is None and not force_subclass:
        yield
        return
    real = e32.CircuitBreaker

    def factory(**kw):
        state_path = kw.pop("state_path", None)
        journal_db_path = kw.pop("journal_db_path", None)
        return PostHaltResetBreaker(state_path=state_path, journal_db_path=journal_db_path,
                                    post_halt_reset=reset, **kw)

    e32.CircuitBreaker = factory
    try:
        yield
    finally:
        e32.CircuitBreaker = real


def assert_arm(cfg, run, row_id: str) -> dict:
    """Read the class and the reset value back off the REAL object rather than
    trusting the patch, and pin the untouched thresholds. A silent fallback to
    production semantics would make an arm a duplicate of the baseline."""
    reset = ARMS[row_id]
    cb = run.cb
    if reset is None:
        type_ok = type(cb) is CircuitBreaker
        got_reset: int | str | None = None
    else:
        type_ok = isinstance(cb, PostHaltResetBreaker)
        got_reset = cb._post_halt_reset if type_ok else "WRONG_CLASS"
    pinned_ok = (int(cb._max_consecutive_losses) == 3
                 and float(cb._consecutive_loss_halt_hours) == 24.0
                 and cb._daily_loss_limit_pct == cfg["cfo"]["daily_loss_limit_pct"]
                 and cb._max_drawdown_halt_pct == cfg["cfo"]["max_drawdown_halt_pct"])
    if not (type_ok and got_reset == reset and pinned_ok):
        raise SystemExit(
            f"REFUSED: arm {row_id} constructed as {type(cb).__name__} with reset={got_reset}, "
            f"n={cb._max_consecutive_losses}, h={cb._consecutive_loss_halt_hours} -- injection "
            f"failed; the row would not measure the declared arm.")
    return {"class": type(cb).__name__, "post_halt_reset": reset,
            "retrip_tolerance": TOLERANCE[row_id],
            "max_consecutive_losses": int(cb._max_consecutive_losses),
            "consecutive_loss_halt_hours": float(cb._consecutive_loss_halt_hours),
            "daily_loss_limit_pct": cb._daily_loss_limit_pct,
            "max_drawdown_halt_pct": cb._max_drawdown_halt_pct,
            "verified_off_the_real_object": True}


# ------------------------------------------------------------------ G3D gate
def _probe_halted(cb, clock, at: datetime) -> bool:
    clock.set(at)
    return cb.check(clock).consecutive_loss_halted


def g3d_arm_semantics(cfg, row_id: str) -> dict:
    """Per-arm re-arm semantics against the REAL object on synthetic close
    sequences (no price data, no backtest). EXP-032's G3 proved the class at
    3/24; EXP-033's G3C proved it across (n, h); this proves the POST-EXPIRY
    behaviour each arm claims -- which is the one thing this grid varies."""
    reset = ARMS[row_id]
    k = TOLERANCE[row_id]
    kw = e32._cb_kwargs(cfg)
    t0 = datetime(2024, 3, 4, 10, 0, 0)
    stub = e32._StubJournal()
    real_journal = cb_mod.journal
    cb_mod.journal = stub
    try:
        stub_installed = getattr(cb_mod.journal, "_is_harness_stub", False)

        # --- battery 1: trip geometry unchanged; post-expiry tolerance = k
        cb = _make_breaker(kw, reset)
        clock = SimulatedClock(t0)
        cb.record_equity(equity=EQUITY, peak_equity=EQUITY, live_start_equity=EQUITY, as_of=t0)
        cb.record_trade_close(pnl=-10.0, closed_at=t0)
        cb.record_trade_close(pnl=-10.0, closed_at=t0 + timedelta(hours=1))
        two_losses_no_trip = not _probe_halted(cb, clock, t0 + timedelta(hours=1, seconds=1))
        third = t0 + timedelta(hours=2)
        cb.record_trade_close(pnl=-10.0, closed_at=third)
        third_trips = _probe_halted(cb, clock, third + timedelta(seconds=1))
        still_before = _probe_halted(cb, clock, third + timedelta(hours=24, seconds=-1))
        expiry = third + timedelta(hours=24)
        released = not _probe_halted(cb, clock, expiry)
        # post-expiry: j losses halt iff j >= k
        post = []
        for j in range(1, 4):
            cb.record_trade_close(pnl=-10.0, closed_at=expiry + timedelta(hours=j))
            halted = _probe_halted(cb, clock, expiry + timedelta(hours=j, seconds=1))
            post.append(halted)
            if halted:
                break
        tolerance_respected = (len(post) == k and post[-1] is True
                               and all(x is False for x in post[:-1]))

        # --- battery 2: a post-expiry WIN re-arms the full n=3 in every arm
        cb2 = _make_breaker(kw, reset)
        clock2 = SimulatedClock(t0)
        cb2.record_equity(equity=EQUITY, peak_equity=EQUITY, live_start_equity=EQUITY, as_of=t0)
        for j in range(3):
            cb2.record_trade_close(pnl=-10.0, closed_at=t0 + timedelta(hours=j))
        exp2 = t0 + timedelta(hours=2) + timedelta(hours=24)
        ts = exp2
        for _ in range(k - 1):        # k-1 post-expiry losses: still below tolerance
            ts += timedelta(hours=1)
            cb2.record_trade_close(pnl=-10.0, closed_at=ts)
        below_tolerance_ok = not _probe_halted(cb2, clock2, ts + timedelta(seconds=1))
        ts += timedelta(hours=1)
        cb2.record_trade_close(pnl=+5.0, closed_at=ts)          # the win
        for j in range(2):            # two losses after the win: no trip yet
            ts += timedelta(hours=1)
            cb2.record_trade_close(pnl=-10.0, closed_at=ts)
        win_rearms = not _probe_halted(cb2, clock2, ts + timedelta(seconds=1))
        ts += timedelta(hours=1)
        cb2.record_trade_close(pnl=-10.0, closed_at=ts)          # the 3rd
        full_streak_trips_after_win = _probe_halted(cb2, clock2, ts + timedelta(seconds=1))

        # --- battery 3: in-halt extension unchanged; re-valuation at the
        #     EXTENDED deadline; tolerance counts from that release
        cb3 = _make_breaker(kw, reset)
        clock3 = SimulatedClock(t0)
        cb3.record_equity(equity=EQUITY, peak_equity=EQUITY, live_start_equity=EQUITY, as_of=t0)
        for j in range(3):
            cb3.record_trade_close(pnl=-10.0, closed_at=t0 + timedelta(hours=j))
        trip_at = t0 + timedelta(hours=2)
        inhalt = trip_at + timedelta(hours=12)
        cb3.record_trade_close(pnl=-10.0, closed_at=inhalt)      # inside the halt
        extended = _probe_halted(cb3, clock3, trip_at + timedelta(hours=24, seconds=1))
        ext_expiry = inhalt + timedelta(hours=24)
        ext_released = not _probe_halted(cb3, clock3, ext_expiry)
        cb3.record_trade_close(pnl=-10.0, closed_at=ext_expiry + timedelta(hours=1))
        after_ext_one_loss = _probe_halted(cb3, clock3, ext_expiry + timedelta(hours=1, seconds=1))
        ext_tolerance_ok = after_ext_one_loss is (k == 1)

        # --- battery 4: the boundary close exactly AT the deadline is
        #     post-expiry (halted afterwards iff k == 1)
        cb4 = _make_breaker(kw, reset)
        clock4 = SimulatedClock(t0)
        cb4.record_equity(equity=EQUITY, peak_equity=EQUITY, live_start_equity=EQUITY, as_of=t0)
        for j in range(3):
            cb4.record_trade_close(pnl=-10.0, closed_at=t0 + timedelta(hours=j))
        bexp = t0 + timedelta(hours=2) + timedelta(hours=24)
        cb4.record_trade_close(pnl=-10.0, closed_at=bexp)
        boundary_ok = _probe_halted(cb4, clock4, bexp + timedelta(seconds=1)) is (k == 1)

        # --- battery 5 (baseline arm only): subclass(None) is indistinguishable
        #     from the plain class across a mixed sequence and many probe instants
        null_identity = None
        if row_id == BASELINE_ID:
            plain = _make_breaker(kw, None)
            nulled = _make_breaker(kw, None, force_subclass=True)
            cp, cn = SimulatedClock(t0), SimulatedClock(t0)
            for c in (plain, nulled):
                c.record_equity(equity=EQUITY, peak_equity=EQUITY, live_start_equity=EQUITY, as_of=t0)
            seq = [-10.0, -10.0, -10.0, -10.0, +5.0, -10.0, -10.0, -10.0, +5.0, -10.0]
            same = True
            for j, pnl in enumerate(seq):
                ts5 = t0 + timedelta(hours=7 * j)     # spans several expiries
                plain.record_trade_close(pnl=pnl, closed_at=ts5)
                nulled.record_trade_close(pnl=pnl, closed_at=ts5)
                for probe_h in (1, 6, 12, 23, 24, 25, 48):
                    at = ts5 + timedelta(hours=probe_h)
                    same = same and (_probe_halted(plain, cp, at) == _probe_halted(nulled, cn, at))
            null_identity = same
    finally:
        cb_mod.journal = real_journal

    checks = {
        "two_losses_do_not_trip": two_losses_no_trip,
        "third_loss_trips": third_trips,
        "still_halted_1s_before_24h": still_before,
        "released_exactly_at_24h": released,
        f"post_expiry_tolerance_is_{k}": tolerance_respected,
        "below_tolerance_probe_not_halted": below_tolerance_ok,
        "post_expiry_win_rearms_full_n3": win_rearms,
        "full_3_streak_trips_after_the_win": full_streak_trips_after_win,
        "in_halt_loss_still_extends": extended,
        "extension_releases_24h_after_that_loss": ext_released,
        "tolerance_counts_from_extended_release": ext_tolerance_ok,
        "boundary_close_at_deadline_is_post_expiry": boundary_ok,
        "anomaly_journal_stub_installed_during_probe": stub_installed,
        "real_journal_restored_after_probe": not getattr(cb_mod.journal, "_is_harness_stub", False),
    }
    if null_identity is not None:
        checks["subclass_None_identical_to_plain_class"] = null_identity is True
    return {"arm": row_id, "post_halt_reset": ARMS[row_id], "retrip_tolerance": k,
            "checks": checks, "all_pass": all(checks.values()),
            "would_be_anomaly_events_during_G3D": len(stub.events)}


# ------------------------------------------------------------- re-arm census
def rearm_census(closes: list[tuple[datetime, float]], cfg, reset: int | None) -> dict:
    """BY-PRODUCT, decides nothing: replays the arm's OWN fixed close sequence
    through a fresh breaker of the arm's class and measures how often the
    re-arm axis actually BIT -- halts, releases, and for each release how many
    consecutive losses followed before the next trip (the histogram that says
    whether this mechanism had any room to matter). This replays the arm's own
    single-pass book; it subtracts nothing (EXP-032's post-hoc warning)."""
    kw = e32._cb_kwargs(cfg)
    stub = e32._StubJournal()
    real_journal = cb_mod.journal
    cb_mod.journal = stub
    try:
        cb = _make_breaker(kw, reset)
        if not closes:
            return {"trips": 0, "releases": 0, "losses_to_retrip_hist": {},
                    "retrip_watch_disarmed_by_win": 0}
        clock = SimulatedClock(closes[0][0])
        cb.record_equity(equity=EQUITY, peak_equity=EQUITY, live_start_equity=EQUITY,
                         as_of=closes[0][0])
        trips = releases = disarmed = 0
        watch: int | None = None
        hist: dict[int, int] = {}
        prev_halted = False
        for ts, pnl in closes:
            halted_before = _probe_halted(cb, clock, ts)
            if prev_halted and not halted_before:
                releases += 1
                watch = 0
            cb.record_trade_close(pnl=pnl, closed_at=ts)
            halted_after = _probe_halted(cb, clock, ts + timedelta(seconds=1))
            if halted_after and not halted_before:
                trips += 1
                if watch is not None:
                    hist[watch + 1] = hist.get(watch + 1, 0) + 1
                    watch = None
            elif watch is not None:
                if pnl < 0:
                    watch += 1
                else:
                    disarmed += 1
                    watch = None
            prev_halted = halted_after
        return {"trips": trips, "releases": releases,
                "losses_to_retrip_hist": {str(x): hist[x] for x in sorted(hist)},
                "retrip_watch_disarmed_by_win": disarmed}
    finally:
        cb_mod.journal = real_journal


# ------------------------------------------------------------------ one row
def run_row(cfg, df: pd.DataFrame, window: str, row_id: str) -> dict:
    """Runs ONE row through EXP-032's `ArmRun` -- its close funnel, its veto
    wrapper, its journal stub, its `run_backtest` call. This function
    contributes only WHICH breaker class the arm was built with."""
    t_start = time.time()
    bt = e32.build_cfg(cfg)
    if row_id == REFERENCE_C0:
        run = e32.ArmRun(cfg, df, "C0")
        trades = run.run(df, bt)
        constructed: dict = {"NOTE": "reference anchor: no brake at all (arm C0)"}
        halt: dict = {"NOTE": "no gate armed; halt timeline not meaningful for the reference row"}
        census: dict = {"NOTE": "no brake, no halts, no re-arm axis"}
    else:
        reset = ARMS[row_id]
        with arm_breaker(reset):
            run = e32.ArmRun(cfg, df, "DL")       # both gates armed, live parity
            constructed = assert_arm(cfg, run, row_id)
            trades = run.run(df, bt)
            # INSIDE the patch on purpose: the halt census must replay this
            # arm's semantics, not production's.
            halt = e32.halt_timeline(df, run.closes, cfg)
        census = rearm_census(run.closes, cfg, reset)

    reasons: dict[str, int] = {}
    for b in run.blocked:
        reasons[b["reason"]] = reasons.get(b["reason"], 0) + 1
    rs = [round(t.r_multiple, 6) for t in trades]
    return {
        "window": window,
        "row_id": row_id,
        "is_reference_anchor": row_id == REFERENCE_C0,
        "is_baseline_arm": row_id == BASELINE_ID,
        "post_halt_reset": None if row_id == REFERENCE_C0 else ARMS[row_id],
        "retrip_tolerance": None if row_id == REFERENCE_C0 else TOLERANCE[row_id],
        "cb_constructed": constructed,
        **portfolio_metrics(trades),
        "R": group_stats(rs),
        "exit_mix": e32._mix([t.exit_reason for t in trades]),
        "halt": halt,
        "rearm_census": census,
        "signal_calls": len(run.decisions),
        "signal_calls_blocked": run.blocked_bars,
        "signals_vetoed_with_a_real_plan": run.blocked_with_signal,
        "veto_reason_split": reasons,
        "daily_gate_only_vetoes": reasons.get("daily_loss", 0),
        "blocked_census": e32.blocked_summary(run.blocked),
        "gate3_would_have_latched_at": run.gate3_would_latch_at,
        "would_be_anomaly_events": len(run.anomaly_events),
        "entries": sorted({str(t.entry_time) for t in trades}),
        "elapsed_s": round(time.time() - t_start, 1),
    }


# ------------------------------------------------------------------ modes
def mode_fidelity(args) -> int:
    """G1/G2/G3/G4 by delegation to EXP-032, then G3D per arm and G5a/G5b for
    the baseline on this window."""
    cfg = load_yaml_config("base")
    delegated = e32.mode_fidelity(argparse.Namespace(window=args.window))

    g3d = [g3d_arm_semantics(cfg, rid) for rid in ARMS]
    g3d_pass = all(x["all_pass"] for x in g3d)

    df = load_window(args.window)
    e22.install_fast_path(df, cfg["global"]["swing_pivot_bars"])
    try:
        bt = e32.build_cfg(cfg)
        # G5a: arm A on the PLAIN class reproduces EXP-032's DL arm
        run_a = e32.ArmRun(cfg, df, "DL")
        assert_arm(cfg, run_a, BASELINE_ID)
        trades_a = run_a.run(df, bt)
        m_a = portfolio_metrics(trades_a)
        exp_t, exp_net, exp_pf, exp_dd = ANCHORS_DL_3_24[args.window]
        g5a_ok = (m_a["records"] == exp_t
                  and abs(m_a["net$"] - exp_net) <= 0.01
                  and abs(m_a["PF"] - exp_pf) <= 0.0006
                  and abs(m_a["maxDD%"] - exp_dd) <= 0.006)
        # G5b: same window under PostHaltResetBreaker(post_halt_reset=None) --
        # the subclass's null injection must be byte-identical
        with arm_breaker(None, force_subclass=True):
            run_n = e32.ArmRun(cfg, df, "DL")
            if not isinstance(run_n.cb, PostHaltResetBreaker):
                raise SystemExit("REFUSED: G5b did not construct the subclass")
            trades_n = run_n.run(df, bt)
        g5b_ok = ([e32._trade_key(t) for t in trades_a]
                  == [e32._trade_key(t) for t in trades_n])
    finally:
        e22.uninstall_fast_path()

    out = {
        "window": args.window,
        "G1_G2_G3_G4_delegated_to_EXP032_mode_fidelity": {
            "exit_code": delegated, "pass": delegated == 0,
            "NOTE": "full JSON printed above by EXP-032's own fidelity mode",
        },
        "G3D_per_arm_rearm_semantics": {"arms": g3d, "all_pass": g3d_pass},
        "G5a_baseline_reproduces_EXP032_DL": {
            "measured": {k: m_a[k] for k in ("records", "net$", "PF", "maxDD%")},
            "recorded_EXP032_DL": {"trades": exp_t, "net$": exp_net, "PF": exp_pf, "maxDD%": exp_dd},
            "match": g5a_ok,
            "WHY_IT_MATTERS": "if the deployed behaviour does not reproduce, every delta is "
                              "against a moving baseline and no number means anything",
        },
        "G5b_subclass_null_injection_byte_identical": {
            "trades_plain": len(trades_a), "trades_subclass_None": len(trades_n),
            "byte_identical": g5b_ok,
            "WHY_IT_MATTERS": "arms B/C run on the subclass; this gates that the subclass with "
                              "the mechanism DISABLED changes nothing, so any B/C delta is the "
                              "re-arm semantics and not an artefact of the injection",
        },
    }
    print("FIDELITY034 " + json.dumps(out, default=str))
    return 0 if (delegated == 0 and g3d_pass and g5a_ok and g5b_ok) else 1


def mode_sweep(args) -> int:
    cfg = load_yaml_config("base")
    if args.cells:
        wanted = [c.strip() for c in args.cells.split(",") if c.strip()]
        unknown = [c for c in wanted if c not in ALL_ROW_IDS]
        if unknown:
            raise SystemExit(f"REFUSED: unknown row id(s) {unknown}; rows are {ALL_ROW_IDS}")
    else:
        wanted = list(ALL_ROW_IDS)

    # rule 2 / EXP-034 §4 Val protocol, enforced by the tool
    if args.window in VAL and not args.cells:
        raise SystemExit(
            "REFUSED: the Validation window may not be swept with all rows. Per EXP-034 §4's Val "
            "protocol, Train selects the eligible arms (at most 2) and Validation is then run for "
            "those arms plus the baseline, named explicitly with --cells. Sweeping everything on "
            "y4 and choosing afterwards is selection on Validation.")

    df = load_window(args.window)
    e22.install_fast_path(df, cfg["global"]["swing_pivot_bars"])
    try:
        for row_id in wanted:
            print("SWEEP034 " + json.dumps(run_row(cfg, df, args.window, row_id), default=str))
    finally:
        e22.uninstall_fast_path()
    return 0


# ------------------------------------------------------------------- pooling
def _pool_split(rows: list[dict], windows: tuple) -> dict:
    """Pool one split's rows per row_id, unpaired SE against the BASELINE ARM
    (not C0): the question is 'versus what we deploy'. Same arithmetic as
    EXP-032/033."""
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
            "post_halt_reset": rs[0]["post_halt_reset"],
            "retrip_tolerance": rs[0]["retrip_tolerance"],
            "per_window_net$": {r["window"]: r["net$"] for r in rs},
            "per_window_PF": {r["window"]: r["PF"] for r in rs},
            "per_window_maxDD%": {r["window"]: r["maxDD%"] for r in rs},
            "per_window_pf_ex5": {r["window"]: r["pf_ex5"] for r in rs},
            "per_window_trades": {r["window"]: r["records"] for r in rs},
            "per_window_vetoed": {r["window"]: r["signals_vetoed_with_a_real_plan"] for r in rs},
            "per_window_daily_only_vetoes": {r["window"]: r["daily_gate_only_vetoes"] for r in rs},
            "per_window_halted_pct_of_bars": {
                r["window"]: (r["halt"].get("halted_bars_pct_of_available_bars")
                              if isinstance(r["halt"], dict) else None) for r in rs},
            "per_window_rearm_census": {r["window"]: r["rearm_census"] for r in rs},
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
            cell["vs_baseline_arm_avgR"] = {
                "delta": round(d, 4), "se_unpaired": round(dse, 4),
                "t": round(d / dse, 3) if dse else None,
                "bar": SE_BAR, "clears_bar": bool(dse and abs(d / dse) > SE_BAR),
            }
            cell["vs_baseline_arm_net$"] = round(
                cell["net$"] - round(sum(x["net$"] for x in bb), 2), 2)
            cell["entries_shared_with_baseline_pct"] = round(
                100.0 * shared / max(cell["trades"], 1), 1)
        out[row_id] = cell
    return out


def _axis_shape(net_a: float, net_c: float, net_b: float) -> str:
    """Classify the pooled Train net$ profile along the tolerance axis
    A(1) -> C(2) -> B(3). Strict comparisons; any tie reads as no structure."""
    if net_a < net_c < net_b:
        return "monotone_looser_better"
    if net_a > net_c > net_b:
        return "monotone_tighter_better"
    if net_c > net_a and net_c > net_b:
        return "interior_max_at_C"
    if net_c < net_a and net_c < net_b:
        return "V_noise"
    return "flat_or_tied"


def _eligibility(train: dict) -> dict:
    """Evaluate the log's EXP-034 §4 criteria (a)-(f) MECHANICALLY on the Train
    surface. Written before any number exists. Selects nothing, adopts nothing
    -- produces the list of arms that may be PRESENTED for a spec decision."""
    if BASELINE_ID not in train or REFERENCE_C0 not in train:
        return {"ERROR": "baseline arm and C0 reference must both be present in the Train pool"}
    base = train[BASELINE_ID]
    base_net = base["net$"]
    c0_net = train[REFERENCE_C0]["net$"]
    gap = c0_net - base_net
    cost_floor = base_net + COST_RECOVERY_FLOOR * gap

    # (d1) ORDER CONSISTENCY across Train windows: at least two of the three
    # windows must rank the three arms identically, else the axis is unreadable.
    windows = sorted(base["per_window_net$"])
    rankings = {}
    for w in windows:
        vals = {a: train[a]["per_window_net$"].get(w) for a in AXIS_ORDER if a in train}
        if all(v is not None for v in vals.values()):
            rankings[w] = tuple(sorted(vals, key=lambda a: vals[a], reverse=True))
    pairs_agreeing = sum(
        1 for i, w1 in enumerate(windows) for w2 in windows[i + 1:]
        if w1 in rankings and w2 in rankings and rankings[w1] == rankings[w2])
    d1_order_consistent = pairs_agreeing >= 1

    # (d2) axis shape on pooled Train net$
    shape = _axis_shape(base_net,
                        train.get("C_retrip2", {}).get("net$", base_net),
                        train.get("B_retrip3", {}).get("net$", base_net))
    d2_noise = shape in ("V_noise", "flat_or_tied")

    verdicts = {}
    for arm in CANDIDATE_IDS:
        if arm not in train:
            continue
        c = train[arm]
        pw_net = c["per_window_net$"]
        pw_dd = c["per_window_maxDD%"]
        base_pw = base["per_window_net$"]
        a = c["net$"] > base_net and c["net$"] >= cost_floor
        y2 = "y2_2022-23"
        b1 = y2 in pw_net and pw_net[y2] > Y2_MIN_NET
        b2 = y2 in pw_dd and pw_dd[y2] is not None and pw_dd[y2] <= Y2_MAXDD_CEILING
        beats = sum(1 for w in base_pw if w in pw_net and pw_net[w] > base_pw[w])
        no_flip = all(not (base_pw[w] > 0 and pw_net.get(w, 0.0) <= 0) for w in base_pw)
        c_ok = beats >= TRAIN_WINDOWS_MUST_BEAT and no_flip
        verdicts[arm] = {
            "retrip_tolerance": c["retrip_tolerance"], "train_net$": c["net$"],
            "vs_baseline_net$": c.get("vs_baseline_arm_net$"),
            "premium_recovered_pct": round(100.0 * (c["net$"] - base_net) / gap, 1) if gap else None,
            "a_materially_cheaper_on_train": a,
            "a_detail": {"floor": round(cost_floor, 2), "baseline": base_net, "C0": c0_net},
            "b1_y2_net_still_positive": b1, "b2_y2_maxDD_within_ceiling": b2,
            "b_detail": {"y2_net$": pw_net.get(y2), "y2_maxDD%": pw_dd.get(y2),
                         "ceiling": Y2_MAXDD_CEILING,
                         "baseline_y2": (Y2_BASE_NET, Y2_BASE_MAXDD),
                         "C0_y2": (Y2_C0_NET, Y2_C0_MAXDD),
                         "protection_given_back_pp": (
                             None if pw_dd.get(y2) is None
                             else round(pw_dd[y2] - Y2_BASE_MAXDD, 2)),
                         "protection_given_back_pct_of_benefit": (
                             None if pw_dd.get(y2) is None
                             else round(100.0 * (pw_dd[y2] - Y2_BASE_MAXDD)
                                        / (Y2_C0_MAXDD - Y2_BASE_MAXDD), 1))},
            "b2_MANDATED_WORDING": B2_MANDATED_WORDING if b2 else None,
            "c_per_year_consistency": c_ok,
            "c_detail": {"train_windows_beating_baseline": beats,
                         "required": TRAIN_WINDOWS_MUST_BEAT,
                         "no_positive_window_flipped": no_flip},
            "e_rule6_floor_met": c["rule6_100_trade_floor_met"],
            "f_clears_SE_bar": (c.get("vs_baseline_arm_avgR") or {}).get("clears_bar"),
            "f_detail": c.get("vs_baseline_arm_avgR"),
            "ELIGIBLE_FOR_PRESENTATION": bool(
                a and b1 and b2 and c_ok and c["rule6_100_trade_floor_met"]
                and d1_order_consistent and not d2_noise),
        }

    eligible = [a for a, v in verdicts.items() if v["ELIGIBLE_FOR_PRESENTATION"]]
    return {
        "baseline_arm": BASELINE_ID, "baseline_train_net$": base_net,
        "C0_reference_train_net$": c0_net, "train_premium_charged_by_baseline": round(gap, 2),
        "cost_recovery_floor_net$": round(cost_floor, 2),
        "per_arm": verdicts,
        "d1_order_consistency": {
            "per_window_ranking_of_arms": {w: list(r) for w, r in rankings.items()},
            "window_pairs_agreeing_on_full_ranking": pairs_agreeing,
            "PASS_needs_at_least_1_agreeing_pair": d1_order_consistent,
            "RULE": "if no two Train windows rank the three arms the same way, the axis is "
                    "unreadable and NO arm may be presented",
        },
        "d2_axis_shape": {
            "shape": shape,
            "IS_NOISE": d2_noise,
            "RULE": "a V (the half-step hurts while the full step helps, or vice versa) or a "
                    "tie is not structure; NO arm may be presented from such a surface",
        },
        "ELIGIBLE_ARMS": [] if (d2_noise or not d1_order_consistent) else eligible,
        "VAL_PROTOCOL": "Validation is run ONLY for the eligible arms (max 2) plus the baseline. "
                        "If the list is empty, Validation is NOT run at all and the family's Val "
                        "touch stays unspent.",
    }


def mode_pool(args) -> int:
    rows = [json.loads(l[9:]) for l in Path(args.infile).read_text(encoding="utf-8").splitlines()
            if l.startswith("SWEEP034 ")]
    if not rows:
        raise SystemExit(f"no SWEEP034 rows in {args.infile}")
    out: dict = {}
    train = _pool_split(rows, TRAIN)
    if train:
        out["TRAIN"] = train
        out["ELIGIBILITY_TRAIN"] = _eligibility(train)
    val_rows = [r for r in rows if r["window"] in VAL]
    if val_rows:
        out["VAL"] = _pool_split(rows, VAL)
        out["VAL_NOTE"] = ("Validation rows present. They are only interpretable if they are the "
                           "arms the TRAIN surface declared eligible; a Val number for an arm "
                           "Train rejected is not evidence and must not be quoted as such.")
    out["_READING"] = (
        "NO ADOPT IS AVAILABLE FROM THIS FILE. The post-halt counter value is src/ behaviour, not "
        "a config key -- spec Appendix A §3.3 carries no [adjustable] tag -- so any change is a "
        "USER spec amendment plus a src/ change (rule 10, EXP-032 §6.2). This output is a "
        "cost/protection MAP for that decision. EXP-032's lesson binds: the money in this "
        "mechanism lives in the TRADE COUNT, not in a detectable per-trade expectancy shift -- a "
        "dollar difference that does not clear the 1.73 SE bar describes ONE path's arithmetic "
        "and is not evidence of an edge. A loosening that improves Gate-1 exposure (trade count, "
        "maxDD) is NOT thereby justified: that is tuning the strategy to the referee by the back "
        "door (rule 8). And nothing here reopens EXP-033: the 3/24 geometry stays pinned.")
    print("POOL034 " + json.dumps(out, default=str))
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mode", required=True, choices=["fidelity", "sweep", "pool"])
    p.add_argument("--window", default="y1_2021-22", choices=sorted(e27.YEARS))
    p.add_argument("--cells", default=None,
                   help="comma-separated row ids (e.g. C0,A_retrip1,B_retrip3). REQUIRED for Val.")
    p.add_argument("--infile", default="experiments/exp034_sweep_out.txt")
    args = p.parse_args()
    return {"fidelity": mode_fidelity, "sweep": mode_sweep, "pool": mode_pool}[args.mode](args)


if __name__ == "__main__":
    sys.exit(main())
