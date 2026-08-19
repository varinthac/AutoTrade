#!/usr/bin/env python3
"""EXP-032 harness -- CIRCUIT-BREAKER PARITY: what do the two entry-blocking
circuit-breaker gates cost (or save) once they are MODELED inside the backtest?

**THIS IS A MEASUREMENT, NOT A TUNING EXPERIMENT.** No threshold is swept. Every
arm pins `daily_loss_limit_pct` 2.0, `max_consecutive_losses` 3,
`max_drawdown_halt_pct` 8.0 and the 24-hour halt duration at their PRODUCTION
values, and differs only in which already-specified gate is switched on. No
result this file can produce is a licence to weaken the brake -- see the log's
EXP-032 §6, which is binding regardless of the numbers.

Family: **"circuit-breaker parity"** (NEW). Sibling of EXP-018 (swap parity),
EXP-024 (news-protection parity) and EXP-027 (news-entry-blackout parity): the
same class of question, which is *not* "what should this parameter be?" but
"the deployed system runs a mechanism the backtest does not model -- how big is
the resulting gap in every number this log has ever published?"

WHY IT EXISTS: every backtest number in `experiments/experiments_log.md`,
including the honest Test baseline (309 trades, PF 1.1116) that Gate 1 is judged
on, came from an engine in which the circuit breaker DOES NOT EXIST. Live has
run it since the 2026-07-23 fix, and it fired for real on 2026-08-18 (ids 22/23/
24 all losses -> 24h entry halt, released on schedule 2026-08-19 17:59:05). That
live episode is the TRIGGER for this measurement and is not evidence in it
(n=3; rule 6's floor is 100).

--------------------------------------------------------------- THE ARMS
    C0   both gates off  = the baseline == every historical number in this log
    D    gate 1 only     (daily realized loss >= 2% of equity -> block until the
                          next SERVER day)
    L    gate 2 only     (3 consecutive losing closes -> block for 24h; the gate
                          that actually fired live)
    DL   both gates      = LIVE PARITY, the deliverable
Gate 3 (drawdown >= 8% from equity peak) is DELIBERATELY NOT SIMULATED and gate
4 (>=15% below live-start -> downgrade to paper) is out of scope; see the
"GATES NOT MODELED" section below.

---------------------------------------- THE PATH-DEPENDENCE TRAP (read this)
The tempting shortcut -- and precisely what the exploratory scoping probe
(`exp032_scoping_streak_probe.py`) did before this experiment was pre-registered
-- is to take the BASELINE trade list, mark the trades whose entry falls inside a
halt window, and subtract them. **That is not the counterfactual.** It is wrong
in at least four ways, all of them measured elsewhere in this log:

 1. SLOT OCCUPANCY. This is a single-position engine. Blocking entry X does not
    delete X from an otherwise-unchanged book -- it frees the slot, so a trade
    that never existed in the baseline can now be taken. EXP-029 Part A measured
    this channel directly (the skipped population is worse by 0.39R/episode,
    t -5.9 on Train), so it is neither hypothetical nor small.
 2. THE STREAK STATE FEEDS BACK ON ITSELF. A blocked trade cannot lose, so it
    cannot extend the halt; whatever takes its slot can. The halt schedule under
    the brake is NOT the halt schedule computed from a brake-free book.
 3. EQUITY COMPOUNDING -> LOT SIZES. Realized P&L drives `compute_lot_size`; at
    $3,000 with the min-lot floor binding (EXP-022) a different equity path means
    a different SET of takeable signals, not merely different sizes.
 4. THE DAILY GATE'S OWN DENOMINATOR is that same running equity.

Hence: **every arm is a SINGLE-PASS simulation.** The breaker is fed at the
instant trades close (through the engine's own `_close_trade` funnel) and vetoes
entries at the instant a signal is evaluated (through a `signal_fn` wrapper), so
the modified book generates its own halts. The naive post-hoc subtraction is
computed too -- ONLY so the size of its error can be reported next to the honest
number (log §3(f)).

------------------------------------------------------- HOW IT IS INJECTED
`src/` is NOT modified. Two wrappers, both installed around the REAL
`run_backtest`:
 * `engine_mod._close_trade` -> the universal close funnel. Every exit path in
   the engine (SL/TP, Watchman structure/time stop, news protection, end-of-data)
   returns through it, so wrapping it is the backtest analogue of live's
   `watchman/loop.py` + `execution/demo_adapter.py` feeding
   `CircuitBreaker.record_trade_close`. Its completeness is GATED, not assumed
   (G4): closes fed must equal trades returned -- a close silently escaping the
   funnel is the exact failure class that left this gate dead from Phase 7 to
   2026-07-23.
 * `BacktestConfig.signal_fn` -> wrapped via `dataclasses.replace`, so the
   engine's own call site, arguments and precedence are untouched. The wrapper
   feeds `record_equity`, calls the REAL `CircuitBreaker.check`, and returns
   `None` when the arm's gates block -- which is exactly what live does
   (`orchestrator/shadow_loop.py` returns BEFORE `evaluate_council`).
The circuit breaker itself is the **real `autotrade.risk.circuit_breaker.
CircuitBreaker`**, imported and driven, never reimplemented. That is what makes
this a parity measurement rather than a model of one.

OBSERVATION-ONLY COUNCIL CALL: on a blocked bar the wrapper still calls the real
signal function and then DISCARDS the result, purely so the vetoed population is
describable (log §3(d)). The Council is a pure function of `(df, i, config)`, so
this cannot alter the book -- and G2's field-by-field identity check proves the
whole apparatus is behaviour-neutral when no gate is armed.

--------------------------------------------------- MODELING CHOICES (declared)
 (i)   CHECK TIME = BAR CLOSE (`bar_open + bar_span`), matching live, which
       evaluates when the H1 bar closes -- the same convention EXP-027 §3(b)
       established for news. The engine's own `clock` sits at bar OPEN; using it
       would shift every halt boundary by one bar.
 (ii)  `closed_at` = the engine's exit-bar timestamp, vs live's true broker close
       time. Sub-bar difference: it can move a halt expiry by at most one H1 bar,
       and a server-day bucket only for a close inside the midnight bar.
 (iii) FLOATING P&L AT THE DECISION INSTANT IS STRUCTURALLY 0 here, because
       `signal_fn` is only called when flat. Live's gate 1 does read floating
       loss, but the gate is recomputed every check and only blocks ENTRIES, and
       live is likewise flat at every instant an entry is possible
       (`max_positions_per_symbol` 1). G4 MEASURES this invariant instead of
       assuming it.
 (iv)  EQUITY = starting equity + realized P&L (the engine's own compounding
       equity); PEAK = its running maximum; `live_start_equity` = the window's
       starting equity. Live's peak includes floating P&L, so gate 3's
       would-have-latched timestamps reported here are, if anything, LATE.
       Each window is an independent account (`state_path=None`): no breaker
       state crosses a window boundary, matching the per-year anchored-equity
       convention every experiment in this log uses.
 (v)   THE REAL CLASS WRITES ANOMALY EVENTS ON TRIP, and
       `journal.record_anomaly_event` NOTIFIES (Telegram) *before* writing, to
       the production DB by default. This harness swaps the `journal` reference
       inside the circuit-breaker module for a counting stub during every run and
       restores it afterwards. A BACKTEST MUST NEVER EMIT A LIVE ALERT OR WRITE A
       LIVE JOURNAL ROW. G3 asserts the stub is installed and reports the
       would-be event counts instead.

------------------------------------------------------------ GATES NOT MODELED
GATE 3 (drawdown >= 8% from peak, one-way, manual restart) is NOT simulated:
 (a) it would TRUNCATE rather than measure -- it never auto-clears, so simulating
     it ends a window permanently at first touch, and recorded maxDD is 14.49 /
     26.12 / 12.27 / 9.99%, i.e. every Train window would stop early with a
     sample below rule 6's floor and non-comparable across arms;
 (b) its clearing condition is a HUMAN decision ("ต้อง manual restart เท่านั้น"),
     which has no backtest analogue -- any simulated resume policy would be an
     invented parameter;
 (c) it has never fired live.
It is still OBSERVED: honest equity/peak snapshots go to the real class and the
first instant `drawdown_halted` would have latched is reported per window and
arm, without ever being acted on. "We did not simulate gate 3" may NOT be read
as "gate 3 is safe to move" (log §6.4).
GATE 4 is an adapter-switching signal, not an entry gate; it cannot change a
trade list and is out of scope.

CONVENTION: **C0** (news mechanisms OFF on both sides), this log's universal
baseline lineage, so every arm stays comparable to the anchors 266/254/233/254.
Declared limitation, unchanged from EXP-030/EXP-031: live runs full news
modeling, which changes which trades exist and therefore which streaks form.
That does not bias the ARM COMPARISON (the same overlay is absent from every
arm), but the absolute parity number is quoted in the C0 world, not the EP world.
Modeling news here would move two mechanisms at once (rule 3) and is refused.

SCOPE: Train (y1/y2/y3) + Val (y4) ONLY. **The Test year 2025-07-22 ->
2026-07-21 is NOT touched under any outcome by this file** -- `load_window`
(inherited from the EXP-027 harness) refuses `y5*` unconditionally and there is
no `--allow-test` escape hatch.

---------------------------------------------------------------- MODES
  --mode fidelity --window W   G1 the C0 anchors with the full apparatus
                               installed and both gates off; G2 the NULL-
                               INJECTION identity (unwrapped production run vs
                               the C0 arm, compared field-by-field, not by
                               count); G3 circuit-breaker semantics parity
                               against the REAL class on a synthetic close
                               sequence + config read-back + the anomaly-journal
                               stub assertion; G4 the decision-instant
                               invariants (flatness, equity reconciliation,
                               close-funnel completeness, server-day key)
  --mode sweep --window W      the four arms, full portfolio metrics + exit mix
                               + halt census + blocked-signal census, plus (on
                               C0) the naive post-hoc subtraction whose error
                               this experiment exists to quantify
  --mode pool --infile         pool the sweep rows into Train / Val with unpaired
                               SEs, the D/L decomposition and the additivity
                               check
"""
from __future__ import annotations

import argparse
import dataclasses
import inspect
import json
import math
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import autotrade.backtest.engine as engine_mod  # noqa: E402
import autotrade.risk.circuit_breaker as cb_mod  # noqa: E402
from autotrade.backtest.clock import SimulatedClock  # noqa: E402
from autotrade.backtest.cost_model import CostModelConfig, SwapModelConfig  # noqa: E402
from autotrade.backtest.engine import BacktestConfig, run_backtest  # noqa: E402
from autotrade.common.config import load_yaml_config  # noqa: E402
from autotrade.risk.circuit_breaker import CircuitBreaker  # noqa: E402

import exp022_minlot_harness as e22  # noqa: E402
import exp027_entry_blackout_harness as e27  # noqa: E402

SYMBOL = e27.SYMBOL
EQUITY = e27.EQUITY
COMMISSION = e27.COMMISSION
TRAIN = e27.TRAIN
VAL = e27.VAL

# (model gate 1 = daily loss, model gate 2 = consecutive losses). Thresholds are
# NEVER varied -- they are read from config/base.yaml and pinned. The arms differ
# only in WHICH already-specified gate is allowed to veto.
ARMS = ("C0", "D", "L", "DL")
_ARM_GATES = {"C0": (False, False), "D": (True, False), "L": (False, True), "DL": (True, True)}
BASELINE_ARM = "C0"

# Anchors CITED BEFORE ANY RUN (EXP-031 §5 G1, itself a reproduction of EXP-030
# §5 G1). An anchor is only an anchor if it is named first.
ANCHORS_C0 = {
    "y1_2021-22": (266, 1.0159, 14.4879),
    "y2_2022-23": (254, 0.9949, 26.12),
    "y3_2023-24": (233, 1.2020, 12.2659),
    "y4_VAL_2024-25": (254, 1.0961, 9.9895),
}
ANCHOR_C0_Y4_NET = 352.60

# How far forward a VETOED signal is followed in the blocked-signal census
# before it is recorded as unresolved. 200 H1 bars ~ 8 trading days, well past
# the 48h time stop.
CENSUS_HORIZON_BARS = 200

load_window = e27.load_window          # refuses y5* unconditionally
group_stats = e27.group_stats
portfolio_metrics = e27.portfolio_metrics
_mix = e27._mix


# ------------------------------------------------------------------ setup
def build_cfg(cfg) -> BacktestConfig:
    """C0 context, EXP-022..031's account context, verbatim. NOTHING in the
    BacktestConfig varies across this experiment's arms except `signal_fn`,
    which is replaced by the veto wrapper -- the swept quantity is not a config
    value at all, it is which safety gate is allowed to act."""
    rv_cfg, wm_cfg, sh_cfg, order = e22.build_cfgs(cfg)
    return BacktestConfig(
        starting_equity=EQUITY,
        risk_per_trade_pct=cfg["cfo"]["risk_per_trade_pct"],
        cost_model=CostModelConfig(
            commission_per_lot=COMMISSION, slippage_points=None,
            swap_model=SwapModelConfig(long_per_lot_per_night=e22.SWAP_LONG,
                                       short_per_lot_per_night=e22.SWAP_SHORT),
        ),
        risk_voice_cfg=rv_cfg, watchman_cfg=wm_cfg, shield_cfg=sh_cfg,
        pivot_bars=cfg["global"]["swing_pivot_bars"],
        min_lot_risk_cap_pct=cfg["cfo"]["min_lot_risk_cap_pct"],
        **order,
    )


def _cb_kwargs(cfg) -> dict:
    """The EXACT three arguments `scripts/run_shadow_loop.py:375` passes, read
    from `config/base.yaml` at run time. `consecutive_loss_halt_hours` and
    `live_downgrade_pct` are deliberately NOT passed, because production does
    not pass them either -- they take the constructor defaults (24.0 / 15.0),
    and G3 asserts that this is still true rather than trusting this comment."""
    return {
        "daily_loss_limit_pct": cfg["cfo"]["daily_loss_limit_pct"],
        "max_consecutive_losses": cfg["cfo"]["max_consecutive_losses"],
        "max_drawdown_halt_pct": cfg["cfo"]["max_drawdown_halt_pct"],
    }


class _StubJournal:
    """Stands in for `autotrade.store.journal` inside the circuit-breaker module
    for the duration of a run. `record_anomaly_event` NOTIFIES (Telegram) before
    it writes, and defaults to the PRODUCTION db path -- a backtest that tripped
    a gate would otherwise alert a human and pollute the live journal with
    events that never happened. Counting them here turns that hazard into a
    reported measurement."""

    _is_harness_stub = True

    def __init__(self) -> None:
        self.events: list[dict] = []

    def record_anomaly_event(self, timestamp=None, event_type=None, details=None, db_path=None, **_kw) -> None:
        self.events.append({"timestamp": str(timestamp), "event_type": event_type, "details": details})


def _bar_span_minutes(df: pd.DataFrame) -> float:
    """The engine's own `_infer_bar_span_minutes`, reused rather than assumed to
    be 60, so the bar-CLOSE check convention (modeling choice (i)) is derived
    from the same source the engine uses for its news clock."""
    return engine_mod._infer_bar_span_minutes(df)


# ------------------------------------------------------------------ one arm
class ArmRun:
    """Drives ONE arm: owns the real `CircuitBreaker`, the close funnel wrapper
    and the signal veto wrapper, and records everything needed for the fidelity
    gates and the censuses. Holds no strategy logic of its own."""

    def __init__(self, cfg, df: pd.DataFrame, arm: str) -> None:
        assert arm in _ARM_GATES, arm
        self.arm = arm
        self.use_daily, self.use_streak = _ARM_GATES[arm]
        self.cb = CircuitBreaker(state_path=None, journal_db_path=None, **_cb_kwargs(cfg))
        self.clock = SimulatedClock(pd.Timestamp(df["time"].iloc[0]).to_pydatetime())
        self.span = _bar_span_minutes(df)

        self.realized = 0.0
        self.equity = EQUITY
        self.peak = EQUITY
        self.closes_fed = 0
        self.closes: list[tuple[datetime, float]] = []
        self.decisions: list[dict] = []
        self.blocked: list[dict] = []
        self.blocked_bars = 0
        self.blocked_with_signal = 0
        self.gate3_would_latch_at: str | None = None
        self.anomaly_events: list[dict] = []

    # ---- injection point 1: the universal close funnel
    def wrap_close(self, real_close):
        def _wrapped(*a, **kw):
            trade = real_close(*a, **kw)
            self.realized += float(trade.net_pnl)
            self.equity = EQUITY + self.realized
            self.peak = max(self.peak, self.equity)
            self.closes_fed += 1
            closed_at = pd.Timestamp(trade.exit_time).to_pydatetime()
            self.closes.append((closed_at, float(trade.net_pnl)))
            self.cb.record_trade_close(pnl=float(trade.net_pnl), closed_at=closed_at)
            return trade
        return _wrapped

    # ---- injection point 2: the entry decision
    def wrap_signal(self, real_signal_fn, spec, cost_model):
        def _wrapped(frame, i, **kw):
            bar_time = pd.Timestamp(frame["time"].iloc[i]).to_pydatetime()
            check_at = bar_time + timedelta(minutes=self.span)
            self.cb.record_equity(
                equity=self.equity, peak_equity=self.peak, live_start_equity=EQUITY,
                as_of=check_at, floating_pnl=0.0,   # structurally 0 here; G4 proves it
            )
            self.clock.set(check_at)
            state = self.cb.check(self.clock)
            if state.drawdown_halted and self.gate3_would_latch_at is None:
                # OBSERVED, NEVER ACTED ON -- see "GATES NOT MODELED".
                self.gate3_would_latch_at = str(check_at)
            blocked = ((self.use_daily and state.daily_loss_halted)
                       or (self.use_streak and state.consecutive_loss_halted))
            self.decisions.append({
                "bar_time": str(bar_time), "check_at": str(check_at),
                "equity_fed": round(self.equity, 6), "blocked": blocked,
                "daily": state.daily_loss_halted, "streak": state.consecutive_loss_halted,
            })
            plan = real_signal_fn(frame, i, **kw)
            if not blocked:
                return plan
            # Live returns BEFORE the Council; the call above is OBSERVATION
            # ONLY (the Council is a pure function of (df, i, config)) and its
            # result is discarded here, so the vetoed population is describable
            # at all. G2 proves the apparatus is behaviour-neutral when no gate
            # is armed.
            self.blocked_bars += 1
            if plan is not None:
                self.blocked_with_signal += 1
                self.blocked.append({
                    "bar_time": str(bar_time),
                    "reason": ("daily_loss" if state.daily_loss_halted else "")
                              + ("+" if state.daily_loss_halted and state.consecutive_loss_halted else "")
                              + ("consecutive_loss" if state.consecutive_loss_halted else ""),
                    "direction": plan.direction,
                    **follow_blocked_signal(frame, i, plan, spec, cost_model),
                })
            return None
        return _wrapped

    def run(self, df: pd.DataFrame, bt: BacktestConfig) -> list:
        """Runs the REAL `run_backtest` with both wrappers installed and the
        anomaly journal stubbed, restoring every patched name in a `finally`."""
        stub = _StubJournal()
        real_close = engine_mod._close_trade
        real_journal = cb_mod.journal
        wrapped_cfg = dataclasses.replace(
            bt, signal_fn=self.wrap_signal(bt.signal_fn, e22._SPEC, bt.cost_model)
        )
        engine_mod._close_trade = self.wrap_close(real_close)
        cb_mod.journal = stub
        try:
            trades = run_backtest(df, SYMBOL, e22._SPEC, wrapped_cfg)
        finally:
            engine_mod._close_trade = real_close
            cb_mod.journal = real_journal
        self.anomaly_events = stub.events
        return trades


# ------------------------------------------------------- blocked-signal census
def follow_blocked_signal(df: pd.DataFrame, i: int, plan, spec, cost_model) -> dict:
    """DESCRIPTIVE ONLY. Follows ONE vetoed signal forward from the bar it would
    have filled on (next bar's open, through the engine's own
    `_fill_entry_price`, so spread/slippage are priced exactly as a real entry),
    holding its own SL and TP fixed, and records which it reaches first with the
    engine's same-bar SL-before-TP precedence.

    ITS LIMITATIONS ARE PART OF ITS RESULT, and are stated wherever it is quoted:
    it ignores slot occupancy (EXP-029 Part A: 0.39R/episode), the Watchman's
    structure and time-stop exits, Shield, lot sizing and swap/commission. It
    therefore OVERSTATES both tails. **The portfolio-level answer to "what did
    the brake cost" is the arm comparison, never this census.**"""
    if i + 1 >= len(df):
        return {"outcome": "no_fill_bar", "bars_to_outcome": None, "r": None}
    entry_price, _ = engine_mod._fill_entry_price(
        plan.direction, float(df["open"].iloc[i + 1]), float(df["spread"].iloc[i + 1]), spec, cost_model
    )
    sl, tp = float(plan.stop_loss), float(plan.take_profit)
    sd = abs(entry_price - sl)
    if sd <= 0:
        return {"outcome": "degenerate_stop", "bars_to_outcome": None, "r": None}
    end = min(i + CENSUS_HORIZON_BARS, len(df) - 1)
    for j in range(i + 1, end + 1):
        hi, lo = float(df["high"].iloc[j]), float(df["low"].iloc[j])
        hit_sl = lo <= sl if plan.direction == "BUY" else hi >= sl
        hit_tp = hi >= tp if plan.direction == "BUY" else lo <= tp
        if hit_sl:
            r = ((sl - entry_price) if plan.direction == "BUY" else (entry_price - sl)) / sd
            return {"outcome": "stop_loss", "bars_to_outcome": j - i, "r": round(r, 4)}
        if hit_tp:
            r = ((tp - entry_price) if plan.direction == "BUY" else (entry_price - tp)) / sd
            return {"outcome": "take_profit", "bars_to_outcome": j - i, "r": round(r, 4)}
    last = float(df["close"].iloc[end])
    r = ((last - entry_price) if plan.direction == "BUY" else (entry_price - last)) / sd
    return {"outcome": "unresolved_at_horizon", "bars_to_outcome": end - i, "r": round(r, 4)}


def blocked_summary(rows: list) -> dict:
    if not rows:
        return {"n": 0}
    scored = [r for r in rows if r.get("r") is not None]
    out = {
        "n": len(rows),
        "n_scored": len(scored),
        "direction_mix": _mix([r["direction"] for r in rows]),
        "reason_mix": _mix([r["reason"] for r in rows]),
        "outcome_mix": _mix([r["outcome"] for r in rows]),
        "LIMITATION": "single-signal path following, gross of costs, no Watchman/Shield/slot effects -- "
                      "DESCRIPTIVE ONLY; the portfolio answer is the arm comparison",
    }
    if scored:
        out["mean_r_if_taken"] = round(sum(r["r"] for r in scored) / len(scored), 4)
    return out


# ------------------------------------------------------------- halt timeline
def _replay_gate_states(df: pd.DataFrame, closes: list[tuple[datetime, float]], cfg) -> tuple[list[dict], int]:
    """Replays a FIXED close sequence through a fresh REAL `CircuitBreaker`, bar
    by bar, and returns each bar's gate state. It exists because the engine only
    asks for a signal when flat, so the arm's own decision log is sparse and
    cannot say how much of the WINDOW was halted.

    DESCRIPTIVE bookkeeping over a book that is already fixed: it changes
    nothing, decides nothing, and is never used to construct a counterfactual --
    it only reports on a book some arm actually produced."""
    stub = _StubJournal()
    real_journal = cb_mod.journal
    cb_mod.journal = stub
    states: list[dict] = []
    try:
        cb = CircuitBreaker(state_path=None, journal_db_path=None, **_cb_kwargs(cfg))
        clock = SimulatedClock(pd.Timestamp(df["time"].iloc[0]).to_pydatetime())
        span = _bar_span_minutes(df)
        pending = sorted(closes, key=lambda c: c[0])
        k = 0
        equity, peak = EQUITY, EQUITY
        for t in df["time"]:
            bar_ts = pd.Timestamp(t)
            check_at = bar_ts.to_pydatetime() + timedelta(minutes=span)
            while k < len(pending) and pending[k][0] <= check_at:
                equity += pending[k][1]
                peak = max(peak, equity)
                cb.record_trade_close(pnl=pending[k][1], closed_at=pending[k][0])
                k += 1
            cb.record_equity(equity=equity, peak_equity=peak, live_start_equity=EQUITY,
                             as_of=check_at, floating_pnl=0.0)
            clock.set(check_at)
            st = cb.check(clock)
            states.append({"bar": str(bar_ts), "check_at": check_at,
                           "daily": st.daily_loss_halted, "streak": st.consecutive_loss_halted,
                           "blocked": st.daily_loss_halted or st.consecutive_loss_halted})
    finally:
        cb_mod.journal = real_journal
    return states, len(stub.events)


def halt_timeline(df: pd.DataFrame, closes: list[tuple[datetime, float]], cfg) -> dict:
    """Summarises `_replay_gate_states` into "how much of this window was the
    brake up?".

    Halted time is reported against BOTH calendar hours and available H1 bars,
    deliberately: the two differ by weekends and by any missing-bar data gap
    (tracked as a SEPARATE work item, log §6.7), and a percentage quoted against
    only one of them can be silently inflated by that gap."""
    states, events = _replay_gate_states(df, closes, cfg)
    intervals: list[list[datetime]] = []
    prev = False
    for s in states:
        if s["blocked"] and not prev:
            intervals.append([s["check_at"], s["check_at"]])
        elif s["blocked"]:
            intervals[-1][1] = s["check_at"]
        prev = s["blocked"]
    n_bars = len(states)
    span_h = (pd.Timestamp(df["time"].iloc[-1]) - pd.Timestamp(df["time"].iloc[0])).total_seconds() / 3600.0
    halted_h = sum((b - a).total_seconds() / 3600.0 for a, b in intervals)
    longest = max(((b - a).total_seconds() / 3600.0 for a, b in intervals), default=0.0)
    either = sum(1 for s in states if s["blocked"])
    return {
        "halt_intervals": len(intervals),
        "halted_bars": either,
        "halted_bars_pct_of_available_bars": round(100.0 * either / n_bars, 2) if n_bars else None,
        "halted_hours_span": round(halted_h, 1),
        "halted_pct_of_calendar_hours": round(100.0 * halted_h / span_h, 2) if span_h else None,
        "longest_halt_hours": round(longest, 1),
        "bars_blocked_by_daily_gate": sum(1 for s in states if s["daily"]),
        "bars_blocked_by_streak_gate": sum(1 for s in states if s["streak"]),
        "would_be_anomaly_events": events,
        "NOTE": "descriptive replay over this arm's own fixed book; not a counterfactual",
    }


def naive_post_hoc_subtraction(df: pd.DataFrame, trades: list, cfg) -> dict:
    """THE WRONG METHOD, computed on purpose (log §3(f)). Marks the baseline
    trades whose ENTRY falls inside a halt interval derived from the baseline's
    own (brake-free) book and deletes them -- exactly what the exploratory
    scoping probe did before this experiment was pre-registered. Reported next
    to the single-pass arms so the SIZE of its error is a measured number
    instead of an argument."""
    closes = [(pd.Timestamp(t.exit_time).to_pydatetime(), float(t.net_pnl)) for t in trades]
    tl = halt_timeline(df, closes, cfg)
    states, _ = _replay_gate_states(df, closes, cfg)
    blocked_times = {s["bar"] for s in states if s["blocked"]}
    kept = [t for t in trades if str(pd.Timestamp(t.entry_time)) not in blocked_times]
    dropped = [t for t in trades if str(pd.Timestamp(t.entry_time)) in blocked_times]
    return {
        "WARNING": "NOT a counterfactual -- assumes the rest of the book is unchanged, which the "
                   "single-pass arms disprove; reported only to size the error",
        "timeline": tl,
        "dropped_trades": len(dropped),
        "dropped_net$": round(sum(t.net_pnl for t in dropped), 2),
        "dropped_avgR": round(sum(t.r_multiple for t in dropped) / len(dropped), 4) if dropped else None,
        "kept": portfolio_metrics(kept) if kept else {"records": 0},
    }


# ------------------------------------------------------------------ gates
def _trade_key(t) -> tuple:
    """Every field a behaviour change could plausibly move. G2 compares these,
    not counts -- equal counts would pass while silently trading a different
    book."""
    return (str(t.entry_time), str(t.exit_time), round(float(t.entry_price), 8),
            round(float(t.exit_price), 8), t.exit_reason, round(float(t.net_pnl), 8),
            round(float(t.r_multiple), 8), round(float(t.lot_size), 8))


def g3_cb_semantics(cfg) -> dict:
    """G3 -- CIRCUIT-BREAKER SEMANTICS PARITY against the REAL class, on a
    synthetic close sequence. No price data, no backtest: this checks that the
    object this harness drives behaves the way the spec and the live wiring say
    it does, BEFORE any deciding number is read."""
    kw = _cb_kwargs(cfg)
    t0 = datetime(2024, 3, 4, 10, 0, 0)
    stub = _StubJournal()
    real_journal = cb_mod.journal
    cb_mod.journal = stub
    try:
        # The stub must be the object the REAL class reaches for while these
        # gates trip, or a probe that trips a gate would notify a human and
        # write a live journal row for an event that never happened.
        stub_installed = getattr(cb_mod.journal, "_is_harness_stub", False)
        # (i)-(iv) the consecutive-loss gate
        cb = CircuitBreaker(state_path=None, journal_db_path=None, **kw)
        clock = SimulatedClock(t0)
        cb.record_equity(equity=EQUITY, peak_equity=EQUITY, live_start_equity=EQUITY, as_of=t0)
        cb.record_trade_close(pnl=-10.0, closed_at=t0)
        cb.record_trade_close(pnl=-10.0, closed_at=t0 + timedelta(hours=1))
        clock.set(t0 + timedelta(hours=1, minutes=1))
        after_two = cb.check(clock).consecutive_loss_halted
        third = t0 + timedelta(hours=2)
        cb.record_trade_close(pnl=-10.0, closed_at=third)
        clock.set(third + timedelta(seconds=1))
        after_three = cb.check(clock).consecutive_loss_halted
        clock.set(third + timedelta(hours=24, seconds=-1))
        just_before_expiry = cb.check(clock).consecutive_loss_halted
        clock.set(third + timedelta(hours=24))
        at_expiry = cb.check(clock).consecutive_loss_halted
        # extension: a further loss while halted pushes the expiry out
        fourth = third + timedelta(hours=5)
        cb.record_trade_close(pnl=-10.0, closed_at=fourth)
        clock.set(third + timedelta(hours=24, seconds=1))
        extended = cb.check(clock).consecutive_loss_halted
        # a win resets the counter
        cb2 = CircuitBreaker(state_path=None, journal_db_path=None, **kw)
        clock2 = SimulatedClock(t0)
        cb2.record_equity(equity=EQUITY, peak_equity=EQUITY, live_start_equity=EQUITY, as_of=t0)
        for h, pnl in ((0, -10.0), (1, -10.0), (2, +5.0), (3, -10.0), (4, -10.0)):
            cb2.record_trade_close(pnl=pnl, closed_at=t0 + timedelta(hours=h))
        clock2.set(t0 + timedelta(hours=5))
        win_resets = not cb2.check(clock2).consecutive_loss_halted

        # (v) the daily-loss gate and its server-day reset
        cb3 = CircuitBreaker(state_path=None, journal_db_path=None, **kw)
        clock3 = SimulatedClock(t0)
        loss = -(EQUITY * kw["daily_loss_limit_pct"] / 100.0) - 1.0
        cb3.record_trade_close(pnl=loss, closed_at=t0)
        cb3.record_equity(equity=EQUITY + loss, peak_equity=EQUITY, live_start_equity=EQUITY, as_of=t0)
        clock3.set(t0 + timedelta(minutes=1))
        daily_trips = cb3.check(clock3).daily_loss_halted
        clock3.set(t0 + timedelta(days=1))
        daily_clears_next_day = not cb3.check(clock3).daily_loss_halted
    finally:
        cb_mod.journal = real_journal

    sig = inspect.signature(CircuitBreaker.__init__).parameters
    checks = {
        "two_losses_do_not_trip": after_two is False,
        "third_loss_trips": after_three is True,
        "still_halted_1s_before_24h": just_before_expiry is True,
        "released_exactly_at_24h": at_expiry is False,
        "further_loss_extends_halt": extended is True,
        "a_win_resets_the_counter": win_resets is True,
        "daily_gate_trips_at_limit": daily_trips is True,
        "daily_gate_clears_next_server_day": daily_clears_next_day is True,
        "thresholds_match_config": kw == {
            "daily_loss_limit_pct": cfg["cfo"]["daily_loss_limit_pct"],
            "max_consecutive_losses": cfg["cfo"]["max_consecutive_losses"],
            "max_drawdown_halt_pct": cfg["cfo"]["max_drawdown_halt_pct"],
        },
        "halt_hours_is_constructor_default_24": sig["consecutive_loss_halt_hours"].default == 24.0,
        "halt_hours_is_NOT_a_config_key": "consecutive_loss_halt_hours" not in cfg["cfo"],
        "anomaly_journal_stub_installed_during_probe": stub_installed,
        "real_journal_restored_after_probe": not getattr(cb_mod.journal, "_is_harness_stub", False),
    }
    return {
        "constructed_with": kw,
        "cfo_config_keys": sorted(cfg["cfo"].keys()),
        "checks": checks,
        "all_pass": all(checks.values()),
        "would_be_anomaly_events_during_G3": len(stub.events),
    }


def g4_invariants(df: pd.DataFrame, trades: list, run: ArmRun) -> dict:
    """G4 -- the decision-instant invariants, measured on the C0 run:
     (i) no `signal_fn` call happens while a position is open, which is the
         empirical proof that gate 1's floating-P&L term is structurally 0 at
         the only instants the gate can act;
     (ii) the equity fed to the breaker reconciles exactly with an INDEPENDENT
         recomputation from the returned trade list -- which is simultaneously
         the close-funnel completeness check (a close escaping the funnel is the
         failure class that left this gate dead from Phase 7 to 2026-07-23);
     (iii) the day key used for the daily-loss bucket is the bar timestamp's
         date, i.e. broker SERVER day."""
    spans = [(pd.Timestamp(t.entry_time), pd.Timestamp(t.exit_time)) for t in trades]
    inside = 0
    worst_equity_mismatch = 0.0
    closes = sorted((pd.Timestamp(t.exit_time), float(t.net_pnl)) for t in trades)
    for d in run.decisions:
        bar_time = pd.Timestamp(d["bar_time"])
        if any(a <= bar_time < b for a, b in spans):
            inside += 1
        expected = EQUITY + sum(p for x, p in closes if x <= bar_time)
        worst_equity_mismatch = max(worst_equity_mismatch, abs(expected - d["equity_fed"]))
    times = pd.to_datetime(df["time"])
    return {
        "signal_calls": len(run.decisions),
        "signal_calls_inside_an_open_position": inside,
        "closes_fed_to_breaker": run.closes_fed,
        "trades_returned_by_engine": len(trades),
        "close_funnel_complete": run.closes_fed == len(trades),
        "worst_equity_reconciliation_error": round(worst_equity_mismatch, 9),
        "bar_span_minutes_used_for_check_time": run.span,
        "day_key_source": "bar timestamp .date() == broker SERVER day (UTC+3)",
        "window_first_bar": str(times.iloc[0]),
        "window_last_bar": str(times.iloc[-1]),
        "timestamps_tz_naive_server_time": times.dt.tz is None,
        "all_pass": (inside == 0 and run.closes_fed == len(trades) and worst_equity_mismatch < 1e-6),
    }


# ------------------------------------------------------------------ modes
def mode_fidelity(args) -> int:
    cfg = load_yaml_config("base")
    df = load_window(args.window)
    e22.install_fast_path(df, cfg["global"]["swing_pivot_bars"])
    try:
        bt = build_cfg(cfg)
        # G2 first: if the observation apparatus perturbs the book at all, every
        # later number is confounded and the experiment STOPS here.
        plain = run_backtest(df, SYMBOL, e22._SPEC, bt)
        run = ArmRun(cfg, df, BASELINE_ARM)
        c0 = run.run(df, bt)
        identical = [_trade_key(t) for t in plain] == [_trade_key(t) for t in c0]
        m = portfolio_metrics(c0)
        g4 = g4_invariants(df, c0, run)
    finally:
        e22.uninstall_fast_path()

    exp_t, exp_pf, exp_dd = ANCHORS_C0[args.window]
    anchor_ok = (m["records"] == exp_t and abs(m["PF"] - exp_pf) <= 0.0006
                 and abs(m["maxDD%"] - exp_dd) <= 0.006)
    if args.window == "y4_VAL_2024-25":
        anchor_ok = anchor_ok and abs(m["net$"] - ANCHOR_C0_Y4_NET) <= 0.01
    g3 = g3_cb_semantics(cfg)
    out = {
        "window": args.window,
        "G1_anchor": {"measured": m, "recorded": {"trades": exp_t, "PF": exp_pf, "maxDD%": exp_dd},
                      "match": anchor_ok},
        "G2_null_injection_identity": {"trades_plain": len(plain), "trades_c0_arm": len(c0),
                                       "byte_identical": identical},
        "G3_cb_semantics": g3,
        "G4_decision_instant_invariants": g4,
        "anomaly_events_emitted_during_run": len(run.anomaly_events),
    }
    print("FIDELITY " + json.dumps(out, default=str))
    return 0 if (identical and anchor_ok and g3["all_pass"] and g4["all_pass"]) else 1


def mode_sweep(args) -> int:
    cfg = load_yaml_config("base")
    df = load_window(args.window)
    e22.install_fast_path(df, cfg["global"]["swing_pivot_bars"])
    try:
        bt = build_cfg(cfg)
        for arm in ARMS:
            run = ArmRun(cfg, df, arm)
            trades = run.run(df, bt)
            rs = [round(t.r_multiple, 6) for t in trades]
            row = {
                "window": args.window,
                "arm": arm,
                "gates": {"daily_loss": run.use_daily, "consecutive_loss": run.use_streak,
                          "drawdown_gate3": "observed, NOT acted on", "downgrade_gate4": "out of scope"},
                **portfolio_metrics(trades),
                "R": group_stats(rs),
                "exit_mix": _mix([t.exit_reason for t in trades]),
                "halt": halt_timeline(df, run.closes, cfg),
                "signal_calls": len(run.decisions),
                "signal_calls_blocked": run.blocked_bars,
                "signals_vetoed_with_a_real_plan": run.blocked_with_signal,
                "blocked_census": blocked_summary(run.blocked),
                "blocked_rows": run.blocked,
                "gate3_would_have_latched_at": run.gate3_would_latch_at,
                "would_be_anomaly_events": len(run.anomaly_events),
                "entries": sorted({str(t.entry_time) for t in trades}),
            }
            if arm == BASELINE_ARM:
                row["naive_post_hoc_subtraction"] = naive_post_hoc_subtraction(df, trades, cfg)
            print("SWEEP " + json.dumps(row, default=str))
    finally:
        e22.uninstall_fast_path()
    return 0


def mode_pool(args) -> int:
    rows = [json.loads(l[6:]) for l in Path(args.infile).read_text(encoding="utf-8").splitlines()
            if l.startswith("SWEEP ")]
    base = {r["window"]: r for r in rows if r["arm"] == BASELINE_ARM}
    out = {}
    for split, wins in (("TRAIN", TRAIN), ("VAL", VAL)):
        cells = {}
        for arm in ARMS:
            rs = [r for r in rows if r["arm"] == arm and r["window"] in wins]
            if not rs:
                continue
            n = sum(r["R"]["n"] for r in rs)
            if n == 0:
                cells[arm] = {"trades": 0}
                continue
            s = sum(r["R"]["sum"] for r in rs)
            s2 = sum(r["R"]["sum2"] for r in rs)
            mean = s / n
            se = math.sqrt(max((s2 - n * mean * mean) / (n - 1), 0.0) / n)
            bb = [base[r["window"]] for r in rs]
            nb = sum(x["R"]["n"] for x in bb)
            sb = sum(x["R"]["sum"] for x in bb)
            s2b = sum(x["R"]["sum2"] for x in bb)
            mb = sb / nb
            seb = math.sqrt(max((s2b - nb * mb * mb) / (nb - 1), 0.0) / nb)
            d = mean - mb
            # UNPAIRED SE, declared in advance (log §3(a)): the brake changes
            # which trades exist, so no entry is "the same trade" across arms.
            dse = math.sqrt(se ** 2 + seb ** 2)
            shared = sum(len(set(r["entries"]) & set(x["entries"])) for r, x in zip(rs, bb))
            cells[arm] = {
                "trades": sum(r["records"] for r in rs),
                "net$": round(sum(r["net$"] for r in rs), 2),
                "avgR": round(mean, 4), "se": round(se, 4),
                "vs_baseline_avgR": {"delta": round(d, 4), "se_unpaired": round(dse, 4),
                                     "t": round(d / dse, 3) if dse else None,
                                     "bar": 1.6, "clears_bar": bool(dse and abs(d / dse) > 1.6)},
                "per_window_trades": {r["window"]: r["records"] for r in rs},
                "per_window_PF": {r["window"]: r["PF"] for r in rs},
                "per_window_net$": {r["window"]: r["net$"] for r in rs},
                "per_window_maxDD%": {r["window"]: r["maxDD%"] for r in rs},
                "per_window_win_rate": {r["window"]: r["win_rate"] for r in rs},
                "per_window_exit_mix": {r["window"]: r["exit_mix"] for r in rs},
                "per_window_halt": {r["window"]: r["halt"] for r in rs},
                "per_window_vetoed_signals": {r["window"]: r["signals_vetoed_with_a_real_plan"] for r in rs},
                "per_window_gate3_would_latch": {r["window"]: r["gate3_would_have_latched_at"] for r in rs},
                "entries_shared_with_baseline_pct": round(100.0 * shared / sum(r["records"] for r in rs), 1),
                # Rule 6 / rule 8 reporting, NOT a gate that may be moved:
                "rule6_100_trade_floor_met": all(r["records"] >= 100 for r in rs),
                "gate1_200_trade_floor_met_per_window": {r["window"]: r["records"] >= 200 for r in rs},
                "gate1_15pct_dd_ceiling_breached_per_window": {
                    r["window"]: (r["maxDD%"] is not None and r["maxDD%"] > 15.0) for r in rs},
            }
        if all(a in cells for a in ARMS):
            # Additivity: does the full brake equal the sum of its two gates?
            cells["_additivity_net$_DL_minus_D_plus_L_minus_C0"] = round(
                cells["DL"]["net$"] - (cells["D"]["net$"] + cells["L"]["net$"] - cells["C0"]["net$"]), 2)
        out[split] = cells
    out["_READING"] = ("MEASUREMENT ONLY. No arm is a candidate and no threshold was varied. "
                       "Gate-1/rule-6 fields are reported as findings; per log EXP-032 §6 none of them "
                       "may be moved to make a result pass.")
    print("POOL " + json.dumps(out, default=str))
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mode", required=True, choices=["fidelity", "sweep", "pool"])
    p.add_argument("--window", default="y1_2021-22", choices=sorted(e27.YEARS))
    p.add_argument("--infile", default="experiments/exp032_sweep_out.txt")
    args = p.parse_args()
    return {"fidelity": mode_fidelity, "sweep": mode_sweep, "pool": mode_pool}[args.mode](args)


if __name__ == "__main__":
    sys.exit(main())
