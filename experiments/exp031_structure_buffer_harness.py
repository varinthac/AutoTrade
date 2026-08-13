#!/usr/bin/env python3
"""EXP-031 harness -- the STRUCTURE-INVALIDATION TRIGGER GEOMETRY: should the
structure exit fire EARLIER (before the entry swing is fully broken), LATER, or
exactly where it fires today?

Family: **"loss-cutting exit"** (EXP-017). Deliberately NOT declared a new
family: EXP-017 asked the same hypothesis class ("a losing trade bleeds too long
before an existing exit fires") from the same trigger (a single live
structure_invalidation loss), and was REJECTED. This experiment inherits that
family's cumulative multiple-testing count and its unspent Test budget.

WHAT IS ALREADY CLOSED, CITED BEFORE ANY NUMBER EXISTS:
 * **Structure invalidation ON vs OFF is MEASURED, and it is BENEFICIAL.**
   EXP-008 §6.1 isolated its marginal effect (`StructOnly - OFF`): +121 / +374 /
   +14 / -118 per year = **+$392 aggregate**, better in 3 of 4 years, and it is
   what softened the Y2 disaster (-499 -> -125). "Just switch it off" is not an
   open question and is NOT proposed here. The OFF cell in this grid is a
   REFERENCE ANCHOR (it re-prices EXP-008's finding in the deployed context,
   which EXP-008 predates), never a candidate.
 * **Cutting a deep loser earlier by a floating-R rule is MEASURED, and it is
   HARMFUL.** EXP-017 swept X in {0.5,0.7}R x Y in {4,8,12}h: REJECT all 6. Its
   recorded mechanism is the one that matters here -- *"the rule cuts trades that
   would have recovered past structure_invalidation's own exit, gutting the best
   year (y3)"* -- and its closing line answers the trigger event directly:
   *"Today's -0.90R trade is within normal variance, not evidence of a systemic
   early-exit gap."* This experiment was triggered by a -0.96R structure exit on
   2026-08-13, i.e. the SAME event class, 3 weeks later.
 * **Early-exit mechanisms as a family** (breakeven, trailing, deep-loss timeout,
   weekend force-close): EXP-006 §2, EXP-008 Stage 1/2, EXP-017, EXP-021 -- all
   rejected, all by the same "cuts trades that carry the edge" mechanism.

WHAT IS GENUINELY NEW, AND IS THE ONLY CONTENT OF THIS FILE: the structure
trigger's own GEOMETRY has never been swept, because it has no parameter to
sweep. `watchman/exit_conditions.check_structure_invalidation` fires iff a closed
H1 bar closes beyond `entry_swing_level` EXACTLY -- no buffer, no tolerance, no
config key (EXP-008 §0a recorded this: *"structure-invalidation -- HAS NO CONFIG
GATE ... cannot be selectively cut without an engine code change"*). EXP-017
tested an ADDITIONAL rule alongside it; nobody has ever moved the existing
rule's own threshold. That is one parameter, it nests the current behaviour
exactly at 0.0, and it spans both directions of the user's question.

THE PARAMETER (harness-only; `src/` and `config/` are NOT touched by this file):
    b = `structure_buffer_atr`, in ATR units at the evaluation bar
        BUY  triggers when close <  entry_swing_level + b * ATR
        SELL triggers when close >  entry_swing_level - b * ATR
    b > 0  -> the trigger sits INSIDE the swing  -> fires EARLIER (the user's
              hypothesis: get out before the loss reaches -1R)
    b = 0  -> EXACTLY today's rule (gate G2 proves this bit-for-bit)
    b < 0  -> the trigger sits BEYOND the swing -> fires LATER (requires a
              decisive break, ignores a marginal one-tick violation)
    b = OFF -> the b -> -inf limit; the EXP-008 reference anchor, not a candidate
The continuum matters for rule 5: OFF is the grid's own lower endpoint, so an
"improvement" that is really just monotone drift toward OFF is visible as an
edge optimum instead of masquerading as a plateau.

HOW THE BUFFER IS INJECTED, AND WHY THIS IS THE MINIMAL POSSIBLE INTERVENTION:
the wrapper does NOT reimplement the structure check. It rewrites ONE field of
the `PositionMetadata` it is handed -- `entry_swing_level` -- to the buffered
level, and then calls the REAL `evaluate_watchman`, which runs the real
`check_structure_invalidation`, the real time-stop and the real SL logic in the
real precedence order. Every mechanism except the one number under test is the
production code path.
  NOTE (backtest/live parity, recorded because it is load-bearing here):
  `backtest/engine.py`'s `_build_position_metadata` sets `entry_swing_index` and
  leaves `entry_swing_level` as `None`, so the engine exercises
  `check_structure_invalidation`'s LEGACY positional path, while live positions
  (since the 2026-07-29 frame-shift fix) carry the level. In the backtest the
  frame is fixed, contiguous and append-only, which is exactly the contract the
  legacy path requires, so both paths resolve to the same number -- the wrapper
  resolves the base level with the SAME two expressions the legacy path uses
  (`df["low"].iloc[i]` for BUY, `df["high"].iloc[i]` for SELL) and G2 proves the
  b=0 equivalence rather than asserting it.

SCOPE: Train (y1/y2/y3) + Val (y4) ONLY. **The Test year 2025-07-22 ->
2026-07-21 is NOT touched under any outcome by this file** -- `load_window`
(inherited from the EXP-027 harness) refuses `y5*` unconditionally and there is
no `--allow-test` escape hatch.

CONVENTION: **C0** (news mechanisms OFF on both sides), the log's universal
baseline lineage, so every cell is comparable to the anchors 266/254/233/254.
Declared limitation, same as EXP-030 §2: live runs mode A, whose news protection
closes some trades before either the structure trigger or the SL is reached, so
a C0 sweep slightly OVERSTATES how many trades reach a structure decision at
all. It does not bias the COMPARISON -- the same overlay is absent from every
cell -- and the full-parity EP path is refused here for the same reason EXP-030
refused it: it moves two mechanisms at once (rule 3).

---------------------------------------------------------------- MODES
  --mode fidelity --window W   G1 the C0 anchors with the wrapper installed at
                               b=0, and G2 the zero-buffer IDENTITY check (the
                               wrapper at b=0 must reproduce the unwrapped
                               baseline trade-for-trade, field-for-field)
  --mode census --window W     PART 1, a MEASUREMENT that selects nothing: for
                               every structure exit the baseline actually took,
                               walk that ONE trade's price path forward and
                               record what it would have done if left open
                               (SL / TP / still open at the horizon), so
                               "should it have exited earlier or later?" is
                               answered per-trade, not just per-portfolio
  --mode sweep --window W      the b grid, full portfolio metrics + the exit mix
                               + hold distribution + the structure-exit census
                               counts per cell
  --mode pool --infile         pool the sweep rows into Train / Val with SEs
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import math
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import autotrade.backtest.engine as engine_mod  # noqa: E402
from autotrade.backtest.cost_model import CostModelConfig, SwapModelConfig  # noqa: E402
from autotrade.backtest.engine import BacktestConfig, run_backtest  # noqa: E402
from autotrade.common.config import load_yaml_config  # noqa: E402
from autotrade.watchman.evaluate import evaluate_watchman as _REAL_EVALUATE_WATCHMAN  # noqa: E402

import exp022_minlot_harness as e22  # noqa: E402
import exp027_entry_blackout_harness as e27  # noqa: E402

SYMBOL = e27.SYMBOL
EQUITY = e27.EQUITY
COMMISSION = e27.COMMISSION
TRAIN = e27.TRAIN
VAL = e27.VAL

# `None` is the OFF reference anchor (the b -> -inf limit, EXP-008's
# `StructOnly - OFF` re-priced in the deployed context), NOT a candidate.
# 0.0 is the baseline == today's live behaviour.
#
# THE GRID IS ASYMMETRIC ON PURPOSE, and the reason was read from
# `council/order_construction.build_order_plan` BEFORE any run (gate G3
# quantifies it): for a BUY the stop is placed at `swing - sl_buffer_atr * atr`
# with `sl_buffer_atr` = 0.2, so the structure trigger sits only ~0.2 ATR ABOVE
# the stop in the unclamped regime. A negative buffer walks the trigger DOWN
# into the stop, and once it reaches it the rule is structurally DEAD -- the SL
# fires first (intrabar, and with priority in the engine's own same-bar
# convention). So the LATER direction has ~0.2 ATR of room in total:
#   -0.1  the only genuinely feasible "fire later" value
#   -0.5  a DEMONSTRATION cell, expected to be dead or near-dead for most
#         positions, run once so the bound enters the log as a measured number
#         rather than an assertion (same role EXP-030's tp 1.25 cell played)
# The EARLIER direction (the user's actual hypothesis) is unbounded above and
# gets the three real candidate values.
BUFFER_GRID = (None, -0.5, -0.1, 0.0, 0.25, 0.5, 1.0)
BASELINE_B = 0.0

# How far forward the Part-1 census follows a single trade before giving up and
# recording "still open". 200 H1 bars ~ 8 trading days, comfortably past the
# 48h time stop, so a trade that has resolved neither way by then was never
# going to be resolved by THIS trade's own levels.
CENSUS_HORIZON_BARS = 200

# Anchors CITED BEFORE ANY RUN (EXP-030 §5 G1 is the most recent reproduction).
ANCHORS_C0 = {
    "y1_2021-22": (266, 1.0159, 14.4879),
    "y2_2022-23": (254, 0.9949, 26.12),
    "y3_2023-24": (233, 1.2020, 12.2659),
    "y4_VAL_2024-25": (254, 1.0961, 9.9895),
}
ANCHOR_C0_Y4_NET = 352.60

load_window = e27.load_window
group_stats = e27.group_stats
portfolio_metrics = e27.portfolio_metrics
_mix = e27._mix


# ------------------------------------------------------------------ setup
def build_cfg(cfg) -> BacktestConfig:
    """C0 context, EXP-022..030's account context, verbatim. NOTHING in the
    BacktestConfig varies across this experiment's cells -- the swept quantity
    lives entirely in the `evaluate_watchman` wrapper, because the parameter
    under test does not exist in any config object (that absence is the whole
    point of the experiment)."""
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


def _base_swing_level(md, df) -> float:
    """The unbuffered trigger level, resolved with the SAME expressions
    `check_structure_invalidation` uses, so b=0 is an identity and not an
    approximation. Prefers the level when present (live-shaped metadata),
    falls back to the positional lookup (backtest-shaped metadata)."""
    if getattr(md, "entry_swing_level", None) is not None:
        return float(md.entry_swing_level)
    if md.direction == "BUY":
        return float(df["low"].iloc[md.entry_swing_index])
    return float(df["high"].iloc[md.entry_swing_index])


def make_buffered_evaluate(buffer_atr: float | None, census: list | None = None,
                           counter: dict | None = None):
    """Returns a drop-in replacement for `engine_mod.evaluate_watchman` that
    shifts ONLY the structure trigger level and then delegates to the real
    function. `buffer_atr=None` is the OFF cell: the level is pushed to the
    unreachable side (-inf for BUY, +inf for SELL) so the real structure check
    can never be true, while the real time-stop and the real SL logic still run
    -- i.e. OFF here means "structure invalidation off", NOT `watchman_cfg=None`
    (which EXP-008 §0a showed also disables everything else).

    When `census` is given, every structure CLOSE is appended to it with the
    state needed to follow that one trade forward in Part 1."""

    def _buffered(**kw):
        md = kw["position_metadata"]
        df = kw["df"]
        atr = kw["current_atr"]
        base = _base_swing_level(md, df)
        if buffer_atr is None:
            level = float("-inf") if md.direction == "BUY" else float("inf")
        elif md.direction == "BUY":
            level = base + buffer_atr * atr
        else:
            level = base - buffer_atr * atr
        if counter is not None:
            # THE CONFOUND METER for the negative cells: how often is the
            # buffered trigger at or beyond the stop, i.e. unreachable because
            # the SL fires first? A cell whose trigger is dead most of the time
            # is a demonstration of the geometry bound, not a candidate -- and
            # this makes that visible per cell instead of silent.
            counter["calls"] = counter.get("calls", 0) + 1
            dead = (level <= kw["current_sl"]) if md.direction == "BUY" else (level >= kw["current_sl"])
            if dead:
                counter["trigger_beyond_sl"] = counter.get("trigger_beyond_sl", 0) + 1
        kw["position_metadata"] = dataclasses.replace(md, entry_swing_level=level)
        decision = _REAL_EVALUATE_WATCHMAN(**kw)
        if census is not None and decision.action == "CLOSE" and decision.reason.startswith("structure"):
            census.append({
                "exit_index": kw["as_of_index"],
                "direction": md.direction,
                "entry_price": float(md.entry_price),
                "initial_stop_distance": float(md.initial_stop_distance),
                "current_sl": float(kw["current_sl"]),
                "exit_price": float(kw["current_price"]),
                "unbuffered_level": base,
                "trigger_level": level,
                "atr": float(atr),
            })
        return decision

    return _buffered


def _run(df, bt, buffer_atr, *, census: list | None = None, counter: dict | None = None) -> list:
    """Runs the REAL `run_backtest` with the wrapper patched into the engine's
    own module namespace -- the same "patch the engine's imported name, restore
    it in a finally" technique EXP-030 used for its counting Shield, and for the
    same reason: the production call site, its arguments and its precedence are
    left exactly as they are."""
    real = engine_mod.evaluate_watchman
    engine_mod.evaluate_watchman = make_buffered_evaluate(buffer_atr, census, counter)
    try:
        return run_backtest(df, SYMBOL, e22._SPEC, bt)
    finally:
        engine_mod.evaluate_watchman = real


def _trade_key(t) -> tuple:
    """Every field that a behaviour change could plausibly move. Used by G2 --
    an identity check that compared only counts would pass while silently
    trading a different book."""
    return (str(t.entry_time), str(t.exit_time), round(float(t.entry_price), 8),
            round(float(t.exit_price), 8), t.exit_reason, round(float(t.net_pnl), 8),
            round(float(t.r_multiple), 8), round(float(t.lot_size), 8))


def _q(vals: list, q: float):
    if not vals:
        return None
    v = sorted(vals)
    return v[min(len(v) - 1, int(q * len(v)))]


# ------------------------------------------------------------------ part 1
def follow_forward(df, ev: dict, tp_r: float) -> dict:
    """PART 1's core, and its limitation is declared in the same breath as its
    result: this follows ONE trade's own price path forward from the bar the
    structure trigger closed it on, holding that trade's own SL and its own TP
    fixed, and records which level the path reaches first. It answers *"would
    THIS trade have recovered?"*.

    It is NOT a portfolio counterfactual and must never be read as one: leaving
    the trade open would have kept the single position slot occupied, which
    changes which LATER trades exist at all (EXP-029 Part A measured exactly how
    much that matters -- the skipped population is worse by 0.39R/episode). The
    portfolio-level counterfactual is the OFF cell of the sweep, not this.

    Simplifications, all in the conservative direction for the "should have held"
    reading: intrabar SL-before-TP precedence on a bar that touches both (the
    engine's own same-bar convention), no gap-through modelling beyond the bar's
    own high/low, and costs excluded (the R quoted here is gross geometry, so a
    "recovered to TP" verdict is if anything flattered)."""
    d = ev["direction"]
    sl = ev["current_sl"]
    sd = ev["initial_stop_distance"]
    tp = ev["entry_price"] + tp_r * sd if d == "BUY" else ev["entry_price"] - tp_r * sd
    realized_r = ((ev["exit_price"] - ev["entry_price"]) if d == "BUY"
                  else (ev["entry_price"] - ev["exit_price"])) / sd
    end = min(ev["exit_index"] + CENSUS_HORIZON_BARS, len(df) - 1)
    for i in range(ev["exit_index"] + 1, end + 1):
        hi = float(df["high"].iloc[i])
        lo = float(df["low"].iloc[i])
        hit_sl = lo <= sl if d == "BUY" else hi >= sl
        hit_tp = hi >= tp if d == "BUY" else lo <= tp
        if hit_sl:
            cf = ((sl - ev["entry_price"]) if d == "BUY" else (ev["entry_price"] - sl)) / sd
            return {"outcome": "stop_loss", "bars_after_exit": i - ev["exit_index"],
                    "realized_r": round(realized_r, 4), "counterfactual_r": round(cf, 4)}
        if hit_tp:
            return {"outcome": "take_profit", "bars_after_exit": i - ev["exit_index"],
                    "realized_r": round(realized_r, 4), "counterfactual_r": round(tp_r, 4)}
    last = float(df["close"].iloc[end])
    cf = ((last - ev["entry_price"]) if d == "BUY" else (ev["entry_price"] - last)) / sd
    return {"outcome": "still_open_at_horizon", "bars_after_exit": end - ev["exit_index"],
            "realized_r": round(realized_r, 4), "counterfactual_r": round(cf, 4)}


def census_summary(rows: list) -> dict:
    """Aggregates `follow_forward` verdicts into the one number the user's
    question actually turns on: across every structure exit, how much R did
    exiting there GAIN or LOSE versus the same trade left alone."""
    if not rows:
        return {"n": 0}
    deltas = [r["realized_r"] - r["counterfactual_r"] for r in rows]
    out = {
        "n": len(rows),
        "mean_realized_r": round(sum(r["realized_r"] for r in rows) / len(rows), 4),
        "mean_counterfactual_r": round(sum(r["counterfactual_r"] for r in rows) / len(rows), 4),
        "mean_r_saved_by_exiting": round(sum(deltas) / len(deltas), 4),
        "median_r_saved_by_exiting": round(_q(deltas, 0.5), 4),
        "exits_that_helped": sum(1 for d in deltas if d > 0),
        "exits_that_hurt": sum(1 for d in deltas if d < 0),
        "by_outcome": {},
    }
    for outcome in sorted({r["outcome"] for r in rows}):
        sub = [r for r in rows if r["outcome"] == outcome]
        out["by_outcome"][outcome] = {
            "n": len(sub),
            "share_pct": round(100.0 * len(sub) / len(rows), 1),
            "median_bars_after_exit": _q([r["bars_after_exit"] for r in sub], 0.5),
            "mean_realized_r": round(sum(r["realized_r"] for r in sub) / len(sub), 4),
            "mean_counterfactual_r": round(sum(r["counterfactual_r"] for r in sub) / len(sub), 4),
        }
    return out


# ------------------------------------------------------------------ modes
def g3_stop_geometry(cfg) -> dict:
    """G3 -- the STOP-GEOMETRY BOUND, pure arithmetic through the REAL
    `build_order_plan`, no backtest and no price data, reported BEFORE any
    deciding number is read. It answers: how far above the stop does the
    structure trigger actually sit, in ATR units, and therefore how negative can
    `b` go before the rule is dead?

    Read the output as a GEOMETRY probe, not as a frequency: the raw swing
    distance is swept on a uniform grid, whereas the real distribution of swing
    distances is empirical and unknown here. The empirical version of the same
    quantity is `trigger_beyond_sl_pct`, reported per cell by the sweep."""
    order = cfg["order"]
    from autotrade.council.order_construction import build_order_plan  # local: probe-only
    regimes = {"raw_swing": 0, "widened_by_sl_min": 0, "capped_by_sl_max": 0}
    gaps: list[float] = []
    for atr in (2.0, 5.0, 9.0, 14.0, 20.0):
        for entry in (1800.0, 2400.0, 3100.0, 4050.0):
            d = 0.1
            while d < 4.0:
                swing = entry - d * atr
                plan = build_order_plan(
                    "BUY", entry, swing, atr,
                    sl_buffer_atr=order["sl_buffer_atr"], sl_min_atr=order["sl_min_atr"],
                    sl_max_atr=order["sl_max_atr"], tp_r_multiple=order["tp_r_multiple"],
                )
                d += 0.05
                if plan is None:
                    continue
                raw = entry - (swing - order["sl_buffer_atr"] * atr)
                if raw < order["sl_min_atr"] * atr:
                    regimes["widened_by_sl_min"] += 1
                elif raw > order["sl_max_atr"] * atr:
                    regimes["capped_by_sl_max"] += 1
                else:
                    regimes["raw_swing"] += 1
                gaps.append((swing - plan.stop_loss) / atr)
    gaps.sort()
    return {
        "sl_buffer_atr": order["sl_buffer_atr"], "sl_min_atr": order["sl_min_atr"],
        "sl_max_atr": order["sl_max_atr"], "probes": len(gaps), "clamp_regimes": regimes,
        "swing_to_sl_gap_atr": {"min": round(gaps[0], 4), "median": round(_q(gaps, 0.5), 4),
                                "max": round(gaps[-1], 4)},
        "dead_fraction_by_b": {
            str(b): round(sum(1 for g in gaps if -b >= g) / len(gaps), 4)
            for b in BUFFER_GRID if b is not None and b < 0
        },
        "already_dead_today_pct": round(100.0 * sum(1 for g in gaps if g <= 0) / len(gaps), 2),
    }


def mode_fidelity(args) -> int:
    cfg = load_yaml_config("base")
    df = load_window(args.window)
    e22.install_fast_path(df, cfg["global"]["swing_pivot_bars"])
    try:
        bt = build_cfg(cfg)
        # G2 first: unwrapped production run vs the wrapper at b=0. If these
        # differ at all, every later number in this experiment is confounded and
        # the run STOPS -- so it is measured before anything else is read.
        plain = run_backtest(df, SYMBOL, e22._SPEC, bt)
        wrapped = _run(df, bt, BASELINE_B)
        identical = ([_trade_key(t) for t in plain] == [_trade_key(t) for t in wrapped])
        m = portfolio_metrics(wrapped)
    finally:
        e22.uninstall_fast_path()

    exp_t, exp_pf, exp_dd = ANCHORS_C0[args.window]
    anchor_ok = (m["records"] == exp_t and abs(m["PF"] - exp_pf) <= 0.0006
                 and abs(m["maxDD%"] - exp_dd) <= 0.006)
    if args.window == "y4_VAL_2024-25":
        anchor_ok = anchor_ok and abs(m["net$"] - ANCHOR_C0_Y4_NET) <= 0.01
    out = {
        "window": args.window,
        "G2_zero_buffer_identity": {"trades_plain": len(plain), "trades_wrapped": len(wrapped),
                                    "byte_identical": identical},
        "G1_anchor": {"measured": m, "recorded": {"trades": exp_t, "PF": exp_pf, "maxDD%": exp_dd},
                      "match": anchor_ok},
        "G3_stop_geometry": g3_stop_geometry(cfg),
    }
    print("FIDELITY " + json.dumps(out, default=str))
    return 0 if (identical and anchor_ok) else 1


def mode_census(args) -> int:
    cfg = load_yaml_config("base")
    df = load_window(args.window)
    e22.install_fast_path(df, cfg["global"]["swing_pivot_bars"])
    events: list = []
    try:
        bt = build_cfg(cfg)
        trades = _run(df, bt, BASELINE_B, census=events)
    finally:
        e22.uninstall_fast_path()
    tp_r = cfg["order"]["tp_r_multiple"]
    rows = [dict(ev, **follow_forward(df, ev, tp_r)) for ev in events]
    out = {
        "window": args.window,
        "baseline_trades": len(trades),
        "structure_exits": len(events),
        "structure_exit_share_pct": round(100.0 * len(events) / len(trades), 1) if trades else None,
        "LIMITATION": "single-trade path following, NOT a portfolio counterfactual -- "
                      "see follow_forward's docstring; the portfolio answer is the sweep's OFF cell",
        "summary": census_summary(rows),
        "rows": rows,
    }
    print("CENSUS " + json.dumps(out, default=str))
    return 0


def mode_sweep(args) -> int:
    cfg = load_yaml_config("base")
    df = load_window(args.window)
    tp_r = cfg["order"]["tp_r_multiple"]
    e22.install_fast_path(df, cfg["global"]["swing_pivot_bars"])
    try:
        bt = build_cfg(cfg)
        for b in BUFFER_GRID:
            events: list = []
            counter: dict = {}
            trades = _run(df, bt, b, census=events, counter=counter)
            rs = [round(t.r_multiple, 6) for t in trades]
            rows = [dict(ev, **follow_forward(df, ev, tp_r)) for ev in events]
            calls = counter.get("calls", 0)
            print("SWEEP " + json.dumps({
                "window": args.window,
                "b": "OFF" if b is None else b,
                **portfolio_metrics(trades),
                "R": group_stats(rs),
                "exit_mix": _mix([t.exit_reason for t in trades]),
                "structure_exits": len(events),
                "trigger_beyond_sl_pct": (round(100.0 * counter.get("trigger_beyond_sl", 0) / calls, 2)
                                          if calls else None),
                "watchman_calls": calls,
                "census": census_summary(rows),
                "entries": sorted({str(t.entry_time) for t in trades}),
            }, default=str))
    finally:
        e22.uninstall_fast_path()
    return 0


def mode_pool(args) -> int:
    rows = [json.loads(l[6:]) for l in Path(args.infile).read_text(encoding="utf-8").splitlines()
            if l.startswith("SWEEP ")]
    base = {r["window"]: r for r in rows if r["b"] == BASELINE_B}
    out = {}
    for split, wins in (("TRAIN", TRAIN), ("VAL", VAL)):
        cells = {}
        for b in BUFFER_GRID:
            key = "OFF" if b is None else b
            rs = [r for r in rows if r["b"] == key and r["window"] in wins]
            if not rs:
                continue
            n = sum(r["R"]["n"] for r in rs)
            if n == 0:
                cells[str(key)] = {"trades": 0}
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
            # UNPAIRED SE, declared in advance: moving the structure trigger
            # changes which trades exist downstream (single-position engine), so
            # no entry is "the same trade" across cells. Conservative for a
            # REJECT, demanding for an ADOPT -- deliberately, same as EXP-030.
            dse = math.sqrt(se ** 2 + seb ** 2)
            shared = sum(len(set(r["entries"]) & set(x["entries"])) for r, x in zip(rs, bb))
            cells[str(key)] = {
                "trades": sum(r["records"] for r in rs),
                "net$": round(sum(r["net$"] for r in rs), 2),
                "avgR": round(mean, 4), "se": round(se, 4),
                "structure_exits": sum(r["structure_exits"] for r in rs),
                "trigger_beyond_sl_pct": {r["window"]: r["trigger_beyond_sl_pct"] for r in rs},
                "per_window_PF": {r["window"]: r["PF"] for r in rs},
                "per_window_net$": {r["window"]: r["net$"] for r in rs},
                "per_window_trades": {r["window"]: r["records"] for r in rs},
                "per_window_maxDD%": {r["window"]: r["maxDD%"] for r in rs},
                "per_window_win_rate": {r["window"]: r["win_rate"] for r in rs},
                "per_window_exit_mix": {r["window"]: r["exit_mix"] for r in rs},
                "vs_baseline_avgR": {"delta": round(d, 4), "se_unpaired": round(dse, 4),
                                     "t": round(d / dse, 3) if dse else None},
                "entries_shared_with_baseline_pct": round(
                    100.0 * shared / sum(r["records"] for r in rs), 1),
            }
        out[split] = cells
    print("POOL " + json.dumps(out, default=str))
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mode", required=True, choices=["fidelity", "census", "sweep", "pool"])
    p.add_argument("--window", default="y1_2021-22", choices=sorted(e27.YEARS))
    p.add_argument("--infile", default="experiments/exp031_sweep_out.txt")
    args = p.parse_args()
    return {"fidelity": mode_fidelity, "census": mode_census,
            "sweep": mode_sweep, "pool": mode_pool}[args.mode](args)


if __name__ == "__main__":
    sys.exit(main())
