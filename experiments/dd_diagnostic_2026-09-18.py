#!/usr/bin/env python3
"""DRAWDOWN ANATOMY DIAGNOSTIC (2026-09-18) -- Train windows only.

**THIS IS A DIAGNOSTIC, NOT AN EXPERIMENT.** It selects nothing, proposes
nothing, and cannot change a config value. Its output feeds
`experiments/dd_diagnostic_2026-09-18.md` §1-§2 and, through that, the EXP-035
pre-registration. Everything it prints is exploratory under rule 4 and
multiple-comparisons-unsafe by construction.

WHY IT EXISTS: the owner's chosen direction (2026-09-18) is "keep the XAUUSD H1
system and reduce its drawdown, specifically the y2-type drawdown". Before a
lever can be pre-registered, the drawdown has to be described: WHEN it accrued,
WHAT it was made of, and WHAT (if anything) about the market differed while it
was accruing. Nulls are part of the deliverable.

SCOPE / SAFETY
 * Train only: y1 2021-07-22->2022-07-21, y2 2022-07-22->2023-07-21,
   y3 2023-07-22->2024-07-21. `load_window` is EXP-027's, which refuses `y5*`
   unconditionally; this file additionally refuses y4 (Validation is veto-only
   in this engagement and a diagnostic is not a veto).
 * The market-state frame is truncated at the Train end date (2024-07-21 23:00)
   BEFORE any indicator is computed, so no Validation or Test bar is ever read,
   not even as indicator warm-up.
 * Every arm is a SINGLE-PASS run of the real `run_backtest` through EXP-032's
   `ArmRun` (real `CircuitBreaker`, real close funnel, journal stubbed). The
   post-hoc-subtraction ban (EXP-032 §2) is honoured: where a naive subtraction
   number is printed it is printed NEXT TO its single-pass counterpart, for the
   express purpose of showing how wrong it is.

MODE / ARM CHOICE, declared here because it decides what the numbers mean
 * `--arm DL` = both entry-blocking circuit-breaker gates ON = **the deployed
   system** as EXP-032 modelled it. This is the primary anatomy arm: the owner
   wants to reduce the drawdown the live system would actually suffer, and the
   brake is part of the live system.
 * `--arm C0` = no brake = every historical number in the log, carried as the
   reference the whole log is written in.
 * `--news off` (default) = EXP-032/033/034's C0 news convention, so the numbers
   are directly comparable to this log's anchors (266/254/233) and to EXP-032's
   DL rows (220/219/193).
 * `--news EP` = both deployed news mechanisms modelled (EXP-027's EP cell).
   `--arm DL --news EP` is therefore the FULL DEPLOYED CONFIGURATION, a
   combination that has never appeared in this log. It is a parity MEASUREMENT
   of already-deployed mechanisms -- no threshold is varied and nothing is
   selected -- and both component sides are anchored before it is read
   (EXP-027 L6487 for EP-without-brake, EXP-032 for DL-without-news).

MODES
  --mode anatomy --window W --arm A   the deliverable: episode decomposition,
                                      monthly table, in-vs-out composition,
                                      market state, halt census, gold's own DD
  --mode veto --window W --arm A --cond C
                                      the SELECTION-TRAP check (entry diagnostic
                                      2026-08-04 §6.1): re-runs the SAME arm with
                                      condition C vetoed at the entry decision
                                      (executed-set truth) and prints, beside it,
                                      the naive "delete those trades from the
                                      book" number that must never be believed
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import math
import statistics
import sys
from datetime import timedelta
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import autotrade.backtest.engine as engine_mod  # noqa: E402
from autotrade.common.config import load_yaml_config  # noqa: E402
from autotrade.features.indicators import atr as atr_fn, ema as ema_fn  # noqa: E402

import exp022_minlot_harness as e22  # noqa: E402
import exp027_entry_blackout_harness as e27  # noqa: E402
import exp032_circuit_breaker_parity_harness as e32  # noqa: E402

SYMBOL = e32.SYMBOL
EQUITY = e32.EQUITY
TRAIN_WINDOWS = ("y1_2021-22", "y2_2022-23", "y3_2023-24")
TRAIN_END = pd.Timestamp("2024-07-21 23:00:00")
HIST = Path(__file__).resolve().parents[1] / "data" / "historical"

# Episode floor: a peak-to-trough decline smaller than this is bookkeeping
# noise on a $3,000 account (one average loss is ~1% of equity), not an episode.
EPISODE_MIN_DEPTH_PCT = 3.0


def load_train_window(window: str) -> pd.DataFrame:
    if window not in TRAIN_WINDOWS:
        raise SystemExit(
            f"REFUSED: {window!r}. This diagnostic is TRAIN ONLY. Validation (y4) is "
            "veto-only in this engagement and the Test year is never touched."
        )
    return e27.load_window(window)


# --------------------------------------------------------------- market state
def market_frame() -> pd.DataFrame:
    """Full H1 series TRUNCATED AT THE TRAIN END before any indicator is
    computed, so no Val/Test bar is read even as warm-up. Indicators are
    computed on the whole Train history (not per-window) so y2/y3 carry no
    window-edge warm-up artefact."""
    df = pd.read_csv(HIST / f"{SYMBOL}_H1.csv", parse_dates=["time"])
    df = df[df["time"] <= TRAIN_END].reset_index(drop=True)
    a = atr_fn(df["high"], df["low"], df["close"], 14)
    df["atr14"] = a
    # "20-day average ATR" on H1 = 480 bars, the same horizon
    # `risk/sizing.py`'s (dead) volatility halving names as `avg_atr_20d`.
    df["atr20d"] = a.rolling(480, min_periods=120).mean()
    df["atr_ratio"] = df["atr14"] / df["atr20d"]
    df["ema20"] = ema_fn(df["close"], 20)
    df["ema50"] = ema_fn(df["close"], 50)
    df["ema200"] = ema_fn(df["close"], 200)
    # realized trend: 20/50-bar close-to-close move expressed in ATRs
    df["slope20_atr"] = (df["close"] - df["close"].shift(20)) / df["atr14"]
    df["slope50_atr"] = (df["close"] - df["close"].shift(50)) / df["atr14"]
    # chop / efficiency ratio over 50 bars: |net move| / total path length.
    # ~1.0 = clean trend, ~0.0 = pure chop.
    net = (df["close"] - df["close"].shift(50)).abs()
    path = df["close"].diff().abs().rolling(50).sum()
    df["er50"] = net / path
    df["ema_stack"] = (df["ema20"] > df["ema50"]).astype(int) + (df["ema50"] > df["ema200"]).astype(int)
    return df.set_index("time")


def _med(vals):
    vals = [v for v in vals if v is not None and not (isinstance(v, float) and math.isnan(v))]
    return round(statistics.median(vals), 4) if vals else None


def _mean(vals):
    vals = [v for v in vals if v is not None and not (isinstance(v, float) and math.isnan(v))]
    return round(sum(vals) / len(vals), 4) if vals else None


def state_at(mkt: pd.DataFrame, ts) -> dict:
    ts = pd.Timestamp(ts)
    if ts not in mkt.index:
        return {}
    row = mkt.loc[ts]
    return {k: (None if pd.isna(row[k]) else float(row[k]))
            for k in ("close", "atr14", "atr20d", "atr_ratio", "slope20_atr",
                      "slope50_atr", "er50", "ema_stack")}


# ------------------------------------------------------------------ episodes
def equity_curve(trades):
    """The SAME curve `backtest/report.py::_max_drawdown_pct` uses: closed-trade
    equity ordered by exit_time. Reproducing its definition exactly is what lets
    the episode depths below be checked against the published maxDD%."""
    pts = []
    eq = EQUITY
    for t in sorted(trades, key=lambda t: t.exit_time):
        eq += float(t.net_pnl)
        pts.append({"exit_time": pd.Timestamp(t.exit_time), "equity": eq, "trade": t})
    return pts


def drawdown_episodes(pts, min_depth_pct: float = EPISODE_MIN_DEPTH_PCT):
    """Peak -> trough -> recovery decomposition of the closed-trade curve.
    An episode opens at a new equity peak, deepens to its trough, and closes
    when equity regains the peak (or at end of window: `recovered = False`)."""
    eps = []
    peak = EQUITY
    peak_time = pts[0]["exit_time"] if pts else None
    trough = EQUITY
    trough_time = peak_time
    open_ep = False
    for p in pts:
        eq = p["equity"]
        if eq >= peak:
            if open_ep:
                eps.append({"peak_equity": peak, "peak_time": peak_time,
                            "trough_equity": trough, "trough_time": trough_time,
                            "recovery_time": p["exit_time"], "recovered": True})
                open_ep = False
            peak, peak_time = eq, p["exit_time"]
            trough, trough_time = eq, p["exit_time"]
        else:
            if not open_ep:
                open_ep = True
                trough, trough_time = eq, p["exit_time"]
            if eq < trough:
                trough, trough_time = eq, p["exit_time"]
    if open_ep:
        eps.append({"peak_equity": peak, "peak_time": peak_time, "trough_equity": trough,
                    "trough_time": trough_time, "recovery_time": None, "recovered": False})
    out = []
    for e in eps:
        depth_pct = 100.0 * (e["peak_equity"] - e["trough_equity"]) / e["peak_equity"]
        if depth_pct < min_depth_pct:
            continue
        end = e["recovery_time"] if e["recovered"] else pts[-1]["exit_time"]
        out.append({
            "peak_time": str(e["peak_time"]), "trough_time": str(e["trough_time"]),
            "recovery_time": None if not e["recovered"] else str(e["recovery_time"]),
            "recovered": e["recovered"],
            "depth_pct": round(depth_pct, 2),
            "depth_$": round(e["peak_equity"] - e["trough_equity"], 2),
            "peak_equity": round(e["peak_equity"], 2),
            "trough_equity": round(e["trough_equity"], 2),
            "days_peak_to_trough": round((e["trough_time"] - e["peak_time"]).total_seconds() / 86400.0, 1),
            "days_underwater": round((end - e["peak_time"]).total_seconds() / 86400.0, 1),
        })
    return sorted(out, key=lambda x: -x["depth_pct"])


# --------------------------------------------------------------- composition
def streaks(trades):
    """Consecutive-losing-close run lengths, in exit_time order -- the same
    ordering `CircuitBreaker.record_trade_close` sees."""
    runs, cur = [], 0
    for t in sorted(trades, key=lambda t: t.exit_time):
        if float(t.net_pnl) < 0:
            cur += 1
        else:
            if cur:
                runs.append(cur)
            cur = 0
    if cur:
        runs.append(cur)
    return runs


def compose(trades, mkt: pd.DataFrame, label: str, span_days: float) -> dict:
    if not trades:
        return {"label": label, "n": 0}
    rs = [float(t.r_multiple) for t in trades]
    pnl = [float(t.net_pnl) for t in trades]
    losses = [r for r in rs if r < 0]
    wins = [r for r in rs if r > 0]
    gp = sum(p for p in pnl if p > 0)
    gl = -sum(p for p in pnl if p < 0)
    sl_exits = [t for t in trades if t.exit_reason == "stop_loss"]
    by_dir, by_reason = {}, {}
    for t in trades:
        by_dir.setdefault(t.direction, []).append(float(t.net_pnl))
        by_reason.setdefault(t.exit_reason, []).append(float(t.net_pnl))
    st = [state_at(mkt, t.entry_time) for t in trades]
    runs = streaks(trades)
    return {
        "label": label,
        "n": len(trades),
        "span_days": round(span_days, 1),
        "trades_per_week": round(len(trades) / (span_days / 7.0), 2) if span_days > 0 else None,
        "net$": round(sum(pnl), 2),
        "PF": round(gp / gl, 4) if gl else None,
        "win_rate": round(len(wins) / len(trades), 4),
        "avgR": round(sum(rs) / len(rs), 4),
        "avg_loss_R": round(sum(losses) / len(losses), 4) if losses else None,
        "avg_win_R": round(sum(wins) / len(wins), 4) if wins else None,
        "worst_R": round(min(rs), 4),
        "direction": {d: {"n": len(v), "net$": round(sum(v), 2),
                          "PF": round(sum(x for x in v if x > 0) / max(-sum(x for x in v if x < 0), 1e-9), 4)}
                      for d, v in sorted(by_dir.items())},
        "exit_reason": {r: {"n": len(v), "net$": round(sum(v), 2),
                            "avg$": round(sum(v) / len(v), 2)}
                        for r, v in sorted(by_reason.items(), key=lambda kv: -len(kv[1]))},
        "sl_overshoot": {
            "n": len(sl_exits),
            "mean_R": round(sum(float(t.r_multiple) for t in sl_exits) / len(sl_exits), 4) if sl_exits else None,
            "pct_worse_than_-1.0R": round(100.0 * sum(1 for t in sl_exits if float(t.r_multiple) < -1.0)
                                          / len(sl_exits), 1) if sl_exits else None,
            "worst_R": round(min((float(t.r_multiple) for t in sl_exits), default=0.0), 4) if sl_exits else None,
        },
        "loss_streaks": {"runs": runs, "max": max(runs, default=0),
                         "n_runs_ge_3": sum(1 for r in runs if r >= 3),
                         "mean_run": round(sum(runs) / len(runs), 2) if runs else None},
        "market_state_at_entry": {
            "median_atr14": _med([s.get("atr14") for s in st]),
            "median_atr_ratio_vs_20d": _med([s.get("atr_ratio") for s in st]),
            "median_slope20_atr": _med([s.get("slope20_atr") for s in st]),
            "median_slope50_atr": _med([s.get("slope50_atr") for s in st]),
            "mean_slope50_atr": _mean([s.get("slope50_atr") for s in st]),
            "median_er50": _med([s.get("er50") for s in st]),
            "mean_ema_stack": _mean([s.get("ema_stack") for s in st]),
            "median_close": _med([s.get("close") for s in st]),
        },
    }


def monthly(pts) -> list:
    out = {}
    for p in pts:
        k = p["exit_time"].strftime("%Y-%m")
        d = out.setdefault(k, {"month": k, "trades": 0, "net$": 0.0, "wins": 0})
        d["trades"] += 1
        d["net$"] += float(p["trade"].net_pnl)
        d["wins"] += 1 if float(p["trade"].net_pnl) > 0 else 0
    rows = []
    eq = EQUITY
    for k in sorted(out):
        d = out[k]
        d["net$"] = round(d["net$"], 2)
        eq += d["net$"]
        d["equity_end"] = round(eq, 2)
        rows.append(d)
    return rows


def gold_own(df: pd.DataFrame, start, end) -> dict:
    """Gold's OWN behaviour over the same calendar window -- buy-and-hold return
    and buy-and-hold drawdown -- so "the strategy drew down" can be separated
    from "the market drew down"."""
    seg = df[(df["time"] >= pd.Timestamp(start)) & (df["time"] <= pd.Timestamp(end))]
    if seg.empty:
        return {}
    c = seg["close"].to_numpy()
    peak, dd = c[0], 0.0
    for x in c:
        peak = max(peak, x)
        dd = max(dd, (peak - x) / peak)
    return {"first": round(float(c[0]), 2), "last": round(float(c[-1]), 2),
            "return_pct": round(100.0 * (c[-1] / c[0] - 1.0), 2),
            "buy_hold_maxDD_pct": round(100.0 * dd, 2),
            "high": round(float(seg["high"].max()), 2), "low": round(float(seg["low"].min()), 2)}


# ------------------------------------------------------------------ the arm
def bt_for(cfg, news: str):
    """`news="off"` = EXP-032's C0 news convention (the log's universal lineage).
    `news="EP"` = BOTH deployed news mechanisms modelled (Risk Voice's entry
    blackout + the Watchman's news protection), i.e. EXP-027's EP cell.

    EP x DL is the FIRST time this log has run the news mechanisms and the
    circuit breaker in the SAME book. It is a parity MEASUREMENT of the
    already-deployed configuration -- no threshold is varied and nothing is
    selected -- but it is a new combination, so both its component anchors are
    checked (EXP-027 L6487 for EP-without-brake, EXP-032 for DL-without-news)
    before any of its numbers are read."""
    if news == "off":
        return e32.build_cfg(cfg)
    if news == "EP":
        return e27.build_cfg(cfg, "EP")
    raise SystemExit(f"unknown --news {news!r}")


def run_arm(cfg, df, arm, news="off"):
    run = e32.ArmRun(cfg, df, arm)
    trades = run.run(df, bt_for(cfg, news))
    return run, trades


def halt_share_between(df, closes, cfg, start, end) -> dict:
    """Halted-bar share restricted to a calendar sub-interval, computed by
    replaying the arm's OWN fixed close list through the real breaker
    (EXP-032's `_replay_gate_states`). Descriptive bookkeeping over a book that
    already exists -- never a counterfactual."""
    states, _ = e32._replay_gate_states(df, closes, cfg)
    sel = [s for s in states if pd.Timestamp(start) <= pd.Timestamp(s["bar"]) <= pd.Timestamp(end)]
    if not sel:
        return {}
    return {
        "bars": len(sel),
        "halted_bars": sum(1 for s in sel if s["blocked"]),
        "halted_pct": round(100.0 * sum(1 for s in sel if s["blocked"]) / len(sel), 2),
        "daily_gate_bars": sum(1 for s in sel if s["daily"]),
        "streak_gate_bars": sum(1 for s in sel if s["streak"]),
    }


def mode_anatomy(args) -> int:
    cfg = load_yaml_config("base")
    df = load_train_window(args.window)
    mkt = market_frame()
    e22.install_fast_path(df, cfg["global"]["swing_pivot_bars"])
    try:
        run, trades = run_arm(cfg, df, args.arm, args.news)
    finally:
        e22.uninstall_fast_path()

    pts = equity_curve(trades)
    eps = drawdown_episodes(pts)
    worst = eps[0] if eps else None
    m = e32.portfolio_metrics(trades)

    out = {
        "window": args.window, "arm": args.arm, "news": args.news,
        "convention": ("news mechanisms OFF (EXP-032 C0 convention)" if args.news == "off"
                       else "news blackout + news protection ON (EXP-027 EP cell) = FULL DEPLOYED PARITY")
                      + "; $3,000 anchored; full cost model",
        "portfolio": m,
        "episodes_ge_3pct": eps,
        "n_episodes_ge_3pct": len(eps),
        "monthly": monthly(pts),
        "window_span": {"first_bar": str(df["time"].iloc[0]), "last_bar": str(df["time"].iloc[-1])},
        "halt_window": e32.halt_timeline(df, run.closes, cfg),
    }

    if worst:
        a, b = pd.Timestamp(worst["peak_time"]), pd.Timestamp(worst["trough_time"])
        inside = [p["trade"] for p in pts if a < p["exit_time"] <= b]
        outside = [p["trade"] for p in pts if not (a < p["exit_time"] <= b)]
        span_in = (b - a).total_seconds() / 86400.0
        span_all = (pts[-1]["exit_time"] - pts[0]["exit_time"]).total_seconds() / 86400.0
        out["worst_episode"] = worst
        out["worst_episode_composition"] = {
            "inside": compose(inside, mkt, "inside_worst_DD", span_in),
            "outside": compose(outside, mkt, "rest_of_window", max(span_all - span_in, 0.01)),
        }
        out["worst_episode_gold"] = gold_own(df, a, b)
        out["worst_episode_halt"] = halt_share_between(df, run.closes, cfg, a, b)
        out["worst_episode_trades"] = [
            {"entry": str(t.entry_time), "exit": str(t.exit_time), "dir": t.direction,
             "reason": t.exit_reason, "net$": round(float(t.net_pnl), 2),
             "R": round(float(t.r_multiple), 3), "lot": float(t.lot_size),
             **{k: (None if v is None else round(v, 4))
                for k, v in state_at(mkt, t.entry_time).items()}}
            for t in sorted(inside, key=lambda t: t.exit_time)
        ]
        # second and third episodes, so "one long episode or several?" is answerable
        for idx in (1, 2):
            if len(eps) > idx:
                e = eps[idx]
                aa, bb = pd.Timestamp(e["peak_time"]), pd.Timestamp(e["trough_time"])
                ins = [p["trade"] for p in pts if aa < p["exit_time"] <= bb]
                out[f"episode_{idx + 1}_composition"] = compose(
                    ins, mkt, f"episode_{idx + 1}", max((bb - aa).total_seconds() / 86400.0, 0.01))
                out[f"episode_{idx + 1}_gold"] = gold_own(df, aa, bb)
    print("ANATOMY " + json.dumps(out, default=str))
    return 0


# ------------------------------------------------ the selection-trap check
def _cond_fn(cond: str, mkt: pd.DataFrame):
    """Entry-side predicates. TRUE == 'this entry is inside condition X', i.e.
    the entry the veto arm REFUSES. Deliberately crude and few: this is a trap
    check, not a filter search, and nothing here may be selected on."""
    kind, _, arg = cond.partition(":")
    val = float(arg) if arg else None

    def f(frame, i, plan):
        ts = pd.Timestamp(frame["time"].iloc[i])
        s = state_at(mkt, ts)
        if kind == "sell":
            return plan.direction == "SELL"
        if kind == "buy":
            return plan.direction == "BUY"
        if not s:
            return False
        if kind == "atr_ratio_gt":
            return s.get("atr_ratio") is not None and s["atr_ratio"] > val
        if kind == "atr_ratio_lt":
            return s.get("atr_ratio") is not None and s["atr_ratio"] < val
        if kind == "er_lt":
            return s.get("er50") is not None and s["er50"] < val
        if kind == "er_gt":
            return s.get("er50") is not None and s["er50"] > val
        if kind == "extended":
            # |50-bar realized move| in ATRs above `val`: the market has already
            # travelled a long way before this entry, irrespective of direction
            sl = s.get("slope50_atr")
            return sl is not None and abs(sl) > val
        if kind == "counter_trend":
            # entry against the 50-bar realized move
            sl = s.get("slope50_atr")
            if sl is None:
                return False
            return (plan.direction == "BUY" and sl < -val) or (plan.direction == "SELL" and sl > val)
        raise SystemExit(f"unknown --cond {cond!r}")
    return f


def mode_veto(args) -> int:
    """SELECTION-TRAP CHECK (entry diagnostic 2026-08-04 §6.1). For any finding
    of the form 'the losses cluster in condition X', the honest number is what
    happens to the EXECUTED SET when X is refused at the decision instant -- a
    single-pass re-run, because refusing an entry frees the single slot and the
    book re-sequences. The naive 'delete the X trades from the baseline book'
    number is printed beside it ONLY to size the error."""
    cfg = load_yaml_config("base")
    df = load_train_window(args.window)
    mkt = market_frame()
    pred = _cond_fn(args.cond, mkt)
    e22.install_fast_path(df, cfg["global"]["swing_pivot_bars"])
    try:
        base_run, base_trades = run_arm(cfg, df, args.arm, args.news)

        hits = {"n": 0}

        class VetoArm(e32.ArmRun):
            def wrap_signal(self, real_signal_fn, spec, cost_model):
                inner = super().wrap_signal(real_signal_fn, spec, cost_model)

                def _w(frame, i, **kw):
                    plan = inner(frame, i, **kw)
                    if plan is not None and pred(frame, i, plan):
                        hits["n"] += 1
                        return None
                    return plan
                return _w

        veto_run = VetoArm(cfg, df, args.arm)
        veto_trades = veto_run.run(df, bt_for(cfg, args.news))
    finally:
        e22.uninstall_fast_path()

    # naive: delete matching trades from the baseline book, keep everything else
    kept, dropped = [], []
    for t in base_trades:
        idx = df.index[df["time"] == pd.Timestamp(t.entry_time)]
        is_hit = False
        if len(idx):
            is_hit = pred(df, int(idx[0]), t)
        (dropped if is_hit else kept).append(t)

    base_m = e32.portfolio_metrics(base_trades)
    veto_m = e32.portfolio_metrics(veto_trades)
    naive_m = e32.portfolio_metrics(kept) if kept else {"records": 0}
    base_eps = drawdown_episodes(equity_curve(base_trades))
    veto_eps = drawdown_episodes(equity_curve(veto_trades))
    shared = len({str(t.entry_time) for t in base_trades} & {str(t.entry_time) for t in veto_trades})
    print("VETO " + json.dumps({
        "window": args.window, "arm": args.arm, "news": args.news, "cond": args.cond,
        "entries_refused_at_decision_instant": hits["n"],
        "EXECUTED_SET_TRUTH_single_pass": veto_m,
        "baseline": base_m,
        "NAIVE_delete_from_book_DO_NOT_BELIEVE": {
            **naive_m, "dropped_trades": len(dropped),
            "dropped_net$": round(sum(float(t.net_pnl) for t in dropped), 2)},
        "baseline_worst_DD_pct": base_eps[0]["depth_pct"] if base_eps else None,
        "veto_worst_DD_pct": veto_eps[0]["depth_pct"] if veto_eps else None,
        "entries_shared_with_baseline_pct": round(100.0 * shared / max(len(veto_trades), 1), 1),
        "WARNING": "exploratory, not pre-registered; a single window; selects nothing",
    }, default=str))
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mode", required=True, choices=["anatomy", "veto"])
    p.add_argument("--window", default="y2_2022-23", choices=TRAIN_WINDOWS)
    p.add_argument("--arm", default="DL", choices=["C0", "DL", "D", "L"])
    p.add_argument("--cond", default="sell")
    p.add_argument("--news", default="off", choices=["off", "EP"],
                   help="off = EXP-032 C0 convention (log lineage); EP = full deployed news parity")
    args = p.parse_args()
    return {"anatomy": mode_anatomy, "veto": mode_veto}[args.mode](args)


if __name__ == "__main__":
    sys.exit(main())
