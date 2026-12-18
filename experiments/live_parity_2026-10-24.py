#!/usr/bin/env python3
"""LIVE PARITY REPLAY (2026-10-24) -- the backtest engine replayed over the exact
live paper-trading window, matched to the real closed trades ONE BY ONE.

**THIS IS A PARITY MEASUREMENT, NOT AN EXPERIMENT.** No parameter is varied,
nothing is optimised, no threshold is read off this window. `config/` and
`src/` are not modified; every mechanism is driven through the REAL engine
(`run_backtest`), the REAL `CircuitBreaker` and the REAL Council, exactly as
`experiments/dd_diagnostic_2026-09-18.py --arm DL --news EP` ("deployed
parity") does -- this file subclasses that lineage's `ArmRun`
(`exp032_circuit_breaker_parity_harness.py`) rather than rebuilding it.

QUESTION: live (62 closed trades, 2026-07-22 -> 2026-10-22) = net -$276.81,
avgR -0.178. Is that an implementation/execution gap, or does the backtest
lose over this same window too?

WINDOW / DATA (fresh out-of-sample; AFTER the Test year's 2026-07-21 end, so
it is not part of the Train/Val/Test split and spends no Test budget):
  * price  : data/historical/XAUUSD_H1.csv, extended 2026-10-24 to
             2026-10-23 22:00 (append-only; the first 29,543 rows are
             byte-identical to the pre-refresh file -- see the log NOTE)
  * news   : data/historical/news_calendar_backtest.csv rebuilt 2026-10-24
             with the VPS live calendar archive (nightly backup
             news_calendar_history_20261024_003001.csv) folded in
  * live   : experiments/live_trades_2026-10-24.json (62 closed trades) +
             a READ-ONLY copy of the nightly journal backup
             D:/AutoTrade_Backups/trade_journal_paper_20261024_003001.sqlite
             for blocked-signal / circuit-breaker / order-reject context
             (the backup is made by ops/backup_db.py via SQLite's online
             backup API, so it is a consistent snapshot; the live WAL file
             is never touched)

ACCOUNT MODEL (declared): $3,000 at 2026-07-22, +$1,000 deposit effective
2026-09-05 00:00 server (a Saturday; no bar can straddle it). The deposit is
applied to (a) the equity `compute_lot_size` sees and (b) the equity/peak the
circuit breaker sees. Commission 0 (IC Markets Standard), swap = EXP-018
rates, slippage = 1 bar spread, spread baked into the fill (the standard
cost model; cost model is ON).

ARMS
  P0   = DL + EP + deposit, full-history indicators   <- THE deliverable
         (the engine as every log number is computed)
  C0EP = no brake + EP + deposit                      context only
  W500 = P0 but every SIGNAL is computed on a trailing 500-bar window and
         Shield's swing index is taken in that window's coordinates -- an
         emulation of live's rolling `max_history_bars: 500` history
         (orchestrator/shadow_loop.py). DIAGNOSTIC ONLY: live also re-seeds
         to 200 bars on every restart, which cannot be reconstructed here.

MODES
  --mode fidelity   F1 null-injection identity (wrappers inert when gates off,
                    deposit 0, no start gate); F2 fast-path vs slow-path
                    byte identity of P0 on the parity frame (slow, ~minutes)
  --mode run        run the arms, write the match CSV, print RESULT lines
"""
from __future__ import annotations

import argparse
import csv
import dataclasses
import json
import math
import sqlite3
import statistics
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import autotrade.backtest.engine as engine_mod  # noqa: E402
import autotrade.risk.circuit_breaker as cb_mod  # noqa: E402
from autotrade.backtest.engine import run_backtest  # noqa: E402
from autotrade.common.config import load_yaml_config  # noqa: E402
from autotrade.council.decision_matrix import evaluate_council  # noqa: E402
from autotrade.council.risk_voice import check_risk_voice  # noqa: E402
from autotrade.backtest.clock import SimulatedClock  # noqa: E402

import exp022_minlot_harness as e22  # noqa: E402
import exp027_entry_blackout_harness as e27  # noqa: E402
import exp032_circuit_breaker_parity_harness as e32  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
HIST = ROOT / "data" / "historical"
EXP = ROOT / "experiments"
LIVE_JSON = EXP / "live_trades_2026-10-24.json"
JOURNAL_BACKUP = Path(r"D:/AutoTrade_Backups/trade_journal_paper_20261024_003001.sqlite")
MATCH_CSV = EXP / "live_parity_2026-10-24_match.csv"

SYMBOL = "XAUUSD"
EQUITY = 3000.0
DEPOSIT = 1000.0
DEPOSIT_AT = pd.Timestamp("2026-09-05 00:00:00")
FIRST_DECISION_BAR = pd.Timestamp("2026-07-22 00:00:00")   # signal-bar open time
LAST_DECISION_BAR = pd.Timestamp("2026-10-22 23:00:00")
LIVE_TRADING_FROM = pd.Timestamp("2026-07-22 12:00:00")    # first live fill; 10:00/11:00 sends were
                                                           # rejected 'AutoTrading disabled by client'
WARMUP_BARS = 1500
WINDOW_BARS = 500       # orchestrator/shadow_loop.py ShadowLoopConfig.max_history_bars
STALE_GATE_FROM = pd.Timestamp("2026-08-24 11:19:00")      # 361431b commit 15:19 +0700 = 11:19 server (deploy approx.)
MKT_CLOSED_DEFER_FROM = pd.Timestamp("2026-08-14 01:13:00")  # 65b8c21 (05:13 +0700)
POINT_VALUE = e22.POINT_VALUE


# ------------------------------------------------------------------ data
def load_frame() -> pd.DataFrame:
    df = pd.read_csv(HIST / f"{SYMBOL}_H1.csv", parse_dates=["time"])
    first = int(df.index[df["time"] >= FIRST_DECISION_BAR][0])
    df = df.iloc[max(0, first - WARMUP_BARS):].reset_index(drop=True)
    if df["time"].iloc[-1] < LAST_DECISION_BAR:
        raise SystemExit(f"price data ends {df['time'].iloc[-1]}, before {LAST_DECISION_BAR} -- refresh first")
    if (df["spread"] <= 0).any():
        raise SystemExit("zero/negative spread rows present -- re-apply the spread floor first")
    return df


def bt_cfg(cfg, news="EP"):
    return e27.build_cfg(cfg, news)


# ------------------------------------------------------------------ the arm
class ParityRun(e32.ArmRun):
    """EXP-032's ArmRun (real CircuitBreaker, real close funnel, journal stub)
    plus: the live start/end decision gate, the 2026-09-05 deposit (sizing +
    breaker equity), a per-bar decision log, a sizing log, and the optional
    500-bar windowed signal emulation."""

    def __init__(self, cfg, df, arm, *, deposit=DEPOSIT, gate=True, window=None):
        super().__init__(cfg, df, arm)
        self.deposit = deposit
        self.gate = gate
        self.window = window
        self.cur = (None, None)
        self.bar_log: dict[int, dict] = {}
        self.sizing: dict[int, dict] = {}

    def _dep(self, ts) -> float:
        return self.deposit if pd.Timestamp(ts) >= DEPOSIT_AT else 0.0

    def wrap_close(self, real_close):
        def _wrapped(*a, **kw):
            trade = real_close(*a, **kw)
            self.realized += float(trade.net_pnl)
            closed_at = pd.Timestamp(trade.exit_time).to_pydatetime()
            self.equity = EQUITY + self.realized + self._dep(closed_at)
            self.peak = max(self.peak, self.equity)
            self.closes_fed += 1
            self.closes.append((closed_at, float(trade.net_pnl)))
            self.cb.record_trade_close(pnl=float(trade.net_pnl), closed_at=closed_at)
            return trade
        return _wrapped

    def _sub(self, frame, i):
        lo = max(0, i - self.window + 1)
        return frame.iloc[lo:i + 1].reset_index(drop=True), i - lo

    def wrap_signal(self, real_signal_fn, spec, cost_model):
        def _wrapped(frame, i, **kw):
            bar_time = pd.Timestamp(frame["time"].iloc[i])
            self.cur = (i, bar_time)
            if self.gate and not (FIRST_DECISION_BAR <= bar_time <= LAST_DECISION_BAR):
                return None
            check_at = bar_time.to_pydatetime() + timedelta(minutes=self.span)
            self.equity = EQUITY + self.realized + self._dep(check_at)
            self.peak = max(self.peak, self.equity)
            self.cb.record_equity(equity=self.equity, peak_equity=self.peak, live_start_equity=EQUITY,
                                  as_of=check_at, floating_pnl=0.0)
            self.clock.set(check_at)
            st = self.cb.check(self.clock)
            blocked = ((self.use_daily and st.daily_loss_halted)
                       or (self.use_streak and st.consecutive_loss_halted))
            if self.window:
                sub, j = self._sub(frame, i)
                plan = real_signal_fn(sub, j, **kw)
            else:
                plan = real_signal_fn(frame, i, **kw)
            self.decisions.append({"bar_time": str(bar_time), "check_at": str(check_at),
                                   "equity_fed": round(self.equity, 6), "blocked": blocked,
                                   "daily": st.daily_loss_halted, "streak": st.consecutive_loss_halted})
            self.bar_log[i] = {"bar_time": bar_time, "blocked": blocked, "daily": st.daily_loss_halted,
                               "streak": st.consecutive_loss_halted,
                               "plan_dir": None if plan is None else plan.direction}
            if blocked:
                self.blocked_bars += 1
                if plan is not None:
                    self.blocked_with_signal += 1
                return None
            return plan
        return _wrapped

    def wrap_sizer(self, real_sizer):
        def _sizer(**kw):
            i, bar_time = self.cur
            kw = dict(kw)
            kw["equity"] = kw["equity"] + self._dep(bar_time + timedelta(minutes=self.span))
            lot = real_sizer(**kw)
            self.sizing[i] = {"lot": lot, "entry": kw["entry"], "stop_loss": kw["stop_loss"],
                              "stop_dist": abs(kw["entry"] - kw["stop_loss"]), "equity": kw["equity"]}
            return lot
        return _sizer

    def run(self, df, bt):
        real_sizer = engine_mod.compute_lot_size
        real_swing = engine_mod._swing_index_at
        engine_mod.compute_lot_size = self.wrap_sizer(real_sizer)
        if self.window:
            def _swing_windowed(frame, i, direction, pivot_bars):
                sub, j = self._sub(frame, i)
                return real_swing(sub, j, direction, pivot_bars)
            engine_mod._swing_index_at = _swing_windowed
        try:
            return super().run(df, bt)
        finally:
            engine_mod.compute_lot_size = real_sizer
            engine_mod._swing_index_at = real_swing


def run_arm(cfg, df, arm, *, window=None, deposit=DEPOSIT, gate=True, news="EP"):
    run = ParityRun(cfg, df, arm, deposit=deposit, gate=gate, window=window)
    trades = run.run(df, bt_cfg(cfg, news))
    return run, trades


# ------------------------------------------------------------- positions
def bt_positions(df, run, trades):
    """Group engine records by entry (a news-protection HALF close emits two
    records for one position) and attach the plan's stop distance from the
    sizing log (signal bar = entry bar - 1)."""
    idx = {pd.Timestamp(t): k for k, t in enumerate(df["time"])}
    groups: dict[pd.Timestamp, list] = {}
    for t in trades:
        groups.setdefault(pd.Timestamp(t.entry_time), []).append(t)
    out = []
    for et, recs in sorted(groups.items()):
        recs = sorted(recs, key=lambda r: pd.Timestamp(r.exit_time))
        ei = idx[et]
        sz = run.sizing.get(ei - 1)
        lot = sum(float(r.lot_size) for r in recs)
        sign = 1.0 if recs[0].direction == "BUY" else -1.0
        gross = sum(float(r.gross_pnl) for r in recs)
        net = sum(float(r.net_pnl) for r in recs)
        cost = sum(float(r.cost) for r in recs)
        sd = sz["stop_dist"] if sz else None
        risk = sd * POINT_VALUE * lot if sd else None
        out.append({
            "entry_idx": ei, "entry_time": et, "direction": recs[0].direction,
            "entry_price": float(recs[0].entry_price),
            "exit_time": pd.Timestamp(recs[-1].exit_time), "exit_idx": idx[pd.Timestamp(recs[-1].exit_time)],
            "exit_reason": recs[-1].exit_reason + ("+partial" if len(recs) > 1 else ""),
            "exit_price_eff": float(recs[0].entry_price) + sign * gross / (POINT_VALUE * lot),
            "lot": round(lot, 2), "gross": gross, "cost": cost, "net": net,
            "stop_dist": sd, "R": (net / risk) if risk else None,
            "planned_sl": sz["stop_loss"] if sz else None,
        })
    return out


def live_positions(df):
    live = json.loads(LIVE_JSON.read_text(encoding="utf-8"))["trades"]
    extra = {}
    if JOURNAL_BACKUP.exists():
        con = sqlite3.connect(f"file:{JOURNAL_BACKUP.as_posix()}?mode=ro", uri=True)
        for row in con.execute("select id, entry_spread_points, actual_slippage, broker_ticket from trade_records"):
            extra[row[0]] = {"entry_spread_points": row[1], "actual_slippage": row[2], "ticket": row[3]}
        con.close()
    times = df["time"]
    out = []
    for t in live:
        et = pd.Timestamp(t["entry_time"])
        bar = et.floor("h")
        k = int(times.searchsorted(bar))          # bar present, or the next one if not
        risk = t["net_pnl"] / t["r_multiple"] if t["r_multiple"] else None
        out.append({
            "id": t["id"], "direction": t["direction"], "entry_time": et, "entry_bar": times.iloc[k],
            "entry_idx": k, "exit_time": pd.Timestamp(t["exit_time"]), "entry_price": t["entry_price"],
            "exit_price": t["exit_price"], "exit_reason": t["exit_reason"], "lot": t["lot_size"],
            "gross": t["gross_pnl"], "cost": t["cost"], "net": t["net_pnl"], "R": t["r_multiple"],
            "stop_dist": (risk / (POINT_VALUE * t["lot_size"])) if risk else None,
            "entry_classification": t["entry_classification"], **extra.get(t["id"], {}),
        })
    return out


# ------------------------------------------------------------ live context
def live_context():
    """Read-only journal context: blocked signals keyed by signal-bar time,
    circuit-breaker halt intervals, order_send rejects."""
    ctx = {"blocked": {}, "halts": [], "send_rejects": []}
    if not JOURNAL_BACKUP.exists():
        return ctx
    con = sqlite3.connect(f"file:{JOURNAL_BACKUP.as_posix()}?mode=ro", uri=True)
    for ts, d, src, reason in con.execute(
            "select timestamp, direction, block_source, reason from blocked_signal_records"):
        ctx["blocked"].setdefault(pd.Timestamp(ts), []).append({"dir": d, "src": src, "reason": reason})
    for ts, det in con.execute("select timestamp, details from anomaly_event_records "
                               "where event_type='circuit_breaker_trigger' order by timestamp"):
        t0 = pd.Timestamp(ts)
        if det.startswith("daily_loss_halt"):
            ctx["halts"].append(("daily_loss", t0, (t0 + pd.Timedelta(days=1)).normalize()))
        elif "halted until" in det:
            until = pd.Timestamp(det.split("halted until ")[1].strip())
            ctx["halts"].append(("consecutive_loss", t0, until))
    for ts, det in con.execute("select timestamp, details from anomaly_event_records "
                               "where event_type='order_reject' and details like 'order_send%'"):
        ctx["send_rejects"].append((pd.Timestamp(ts), det))
    con.close()
    return ctx


# ------------------------------------------------------------ diagnostics
def council_diag(cfg, df, i, direction):
    """Why did the backtest produce no plan at bar i? Re-runs the real Council
    and Risk Voice at that bar (pure functions) and reports scores/reasons."""
    rv_cfg, _, _, order = e22.build_cfgs(cfg)
    dec, _ = evaluate_council(df, i, SYMBOL, e22._SPEC,
                              bull_threshold=cfg["council"]["bull_threshold"],
                              bear_threshold=cfg["council"]["bear_threshold"],
                              conflict_threshold=cfg["council"]["conflict_threshold"],
                              pivot_bars=cfg["global"]["swing_pivot_bars"], **order)
    out = {"council_dir": dec.direction, "bull": dec.bull_score.score, "bear": dec.bear_score.score,
           "borderline": dec.borderline_reason}
    if dec.direction is not None and dec.order_plan is not None:
        bt = bt_cfg(cfg)
        clk = SimulatedClock((pd.Timestamp(df["time"].iloc[i]) + pd.Timedelta(hours=1)).to_pydatetime())
        rv = check_risk_voice(symbol=SYMBOL, order_plan=dec.order_plan, news_provider=bt.news_calendar,
                              clock=clk, config=rv_cfg, **engine_mod._risk_voice_inputs(df, i))
        out["rv_vetoed"] = rv.vetoed
        out["rv_reasons"] = rv.reasons
    return out


def explain_live_only(cfg, df, run, bpos, lp, w500_keys):
    s = lp["entry_idx"] - 1
    open_bt = [p for p in bpos if p["entry_idx"] <= s < p["exit_idx"]]
    if open_bt:
        p = open_bt[0]
        return ("bt_position_open",
                f"backtest already in {p['direction']} entered {p['entry_time']} (exit {p['exit_time']} "
                f"{p['exit_reason']})")
    rec = run.bar_log.get(s)
    if rec is None:
        return "bt_not_evaluated", "engine did not evaluate this bar (pending order or outside gate)"
    if rec["blocked"]:
        why = "+".join(k for k in ("daily", "streak") if rec[k])
        return "bt_breaker_halt", f"backtest circuit breaker halted ({why})"
    if rec["plan_dir"] == lp["direction"]:
        sz = run.sizing.get(s)
        if sz is None:
            prev = [p for p in bpos if p["direction"] == lp["direction"] and p["entry_idx"] <= s]
            det = "Council+RV produced the same plan; Shield blocked (duplicate-signal cooldown)"
            if prev:
                pv = prev[-1]
                det += (f"; last same-direction bt entry {pv['entry_time']}: elapsed by the engine's BAR-OPEN Shield "
                        f"clock = {(pd.Timestamp(df['time'].iloc[s]) - pv['entry_time']).total_seconds() / 3600:.2f}h "
                        f"(< 4h), by live's DECISION-time clock = "
                        f"{(lp['entry_time'] - pv['entry_time']).total_seconds() / 3600:.2f}h")
            return "bt_shield_cooldown_clock", det
        if sz["lot"] is None:
            return "bt_min_lot", f"sized below min lot (stop {sz['stop_dist']:.2f}, equity {sz['equity']:.0f})"
        return "bt_unknown", "plan+lot present yet no trade"
    if rec["plan_dir"] is not None:
        return "bt_opposite_signal", f"backtest signal was {rec['plan_dir']}"
    d = council_diag(cfg, df, s, lp["direction"])
    w = (" | W500 emulation takes it" if (lp["direction"], lp["entry_idx"]) in w500_keys
         else " | W500 emulation also skips it")
    if d["council_dir"] == lp["direction"] and d.get("rv_vetoed"):
        decide = pd.Timestamp(df["time"].iloc[s]) + pd.Timedelta(hours=1)
        cal = bt_cfg(cfg).news_calendar
        rv = e22.build_cfgs(cfg)[0]
        evs = cal.get_high_impact_events("USD", (decide - pd.Timedelta(minutes=rv.news_blackout_after_min)).to_pydatetime(),
                                         (decide + pd.Timedelta(minutes=rv.news_blackout_before_min)).to_pydatetime())
        ev_times = sorted({str(e.event_time) for e in evs})
        edge = (decide - pd.Timedelta(minutes=rv.news_blackout_after_min)).to_pydatetime()
        boundary = bool(evs) and all(e.event_time == edge for e in evs)
        det = "; ".join(d["rv_reasons"]) + f" [events {ev_times}; engine 'now' = {decide}]"
        if boundary:
            det += (" -- BOUNDARY: every event sits EXACTLY on now-30min; the engine checks at the bar-close "
                    "instant (inclusive bound), live checks seconds later (live entry "
                    f"{lp['entry_time']}), so live's window excludes it")
            return "bt_rv_news_boundary", det + w
        return "bt_risk_voice_veto", det + w
    return ("bt_council_no_signal",
            f"full-history Council: dir={d['council_dir']} bull={d['bull']} bear={d['bear']} "
            f"{d['borderline'] or ''}".strip() + w)


def explain_bt_only(df, bp, lpos, ctx, w500_keys):
    s_time = pd.Timestamp(df["time"].iloc[bp["entry_idx"] - 1])
    decide = s_time + pd.Timedelta(hours=1)
    if s_time.weekday() == 4 and s_time.hour == 23:
        # the broker publishes Friday's 23:00 bar only when the week reopens, so
        # live DECIDES on it at the fill bar's time (Monday ~01:00), not Saturday
        decide = pd.Timestamp(df["time"].iloc[bp["entry_idx"]])
    reasons = []
    cat = None
    if decide < LIVE_TRADING_FROM:
        cat = "live_not_trading_yet"
        reasons.append("before the first live fill (07-22 10:00/11:00 sends rejected: AutoTrading disabled)")
    openl = [p for p in lpos if p["entry_time"] <= decide < p["exit_time"]]
    if openl:
        cat = cat or "live_position_open"
        reasons.append(f"live already in {openl[0]['direction']} id {openl[0]['id']} "
                       f"(entered {openl[0]['entry_time']}, exit {openl[0]['exit_time']})")
    for kind, a, b in ctx["halts"]:
        if a - pd.Timedelta(hours=1) <= decide < b:
            cat = cat or "live_breaker_halt"
            reasons.append(f"live {kind} halt {a} -> {b}")
    for blk in ctx["blocked"].get(s_time, []):
        reasons.append(f"live blocked [{blk['src']}] {blk['dir']}: {blk['reason'][:90]}")
        if cat is None:
            src = blk["src"]
            cat = {"risk_voice": "live_risk_voice_veto", "cfo_min_lot": "live_min_lot",
                   "stale_bar": "live_stale_bar_gate", "shield": "live_shield"}.get(
                src, "live_council_borderline" if src.startswith("borderline") else f"live_{src}")
    for ts, det in ctx["send_rejects"]:
        if abs((ts - decide).total_seconds()) < 900:
            cat = cat or "live_send_rejected"
            reasons.append(f"live order_send rejected at {ts}: {det[:80]}")
    if s_time.weekday() == 4 and s_time.hour == 23 and decide >= STALE_GATE_FROM:
        cat = cat or "live_stale_bar_gate"
        reasons.append("Friday 23:00 bar: live sees it ~49h late (Monday) and the stale-bar gate withholds it")
    if bp["entry_time"].hour == 1 and decide < MKT_CLOSED_DEFER_FROM:
        reasons.append("01:00 fill inside the daily break; pre-65b8c21 live discarded MARKET_CLOSED entries")
    w_takes = (bp["direction"], bp["entry_idx"]) in w500_keys
    if cat is None:
        cat = "live_no_record"
        reasons.append("no live trade, block, halt or reject record at this bar -- live made no decision we can see "
                       "(not a Council-window effect if W500 takes it; a loop restart/outage is the remaining "
                       "candidate, UNVERIFIED)")
    reasons.append("W500 emulation takes it" if w_takes else "W500 emulation also skips it")
    return cat, " | ".join(reasons)


# ------------------------------------------------------------------ match
def match(lpos, bpos):
    pairs, used_b = [], set()
    for tol in (0, 1):
        for lp in lpos:
            if any(p[0] is lp for p in pairs):
                continue
            cands = [k for k, bp in enumerate(bpos)
                     if k not in used_b and bp["direction"] == lp["direction"]
                     and abs(bp["entry_idx"] - lp["entry_idx"]) == tol]
            if cands:
                k = cands[0]
                used_b.add(k)
                pairs.append((lp, bpos[k]))
    live_only = [lp for lp in lpos if not any(p[0] is lp for p in pairs)]
    bt_only = [bp for k, bp in enumerate(bpos) if k not in used_b]
    return sorted(pairs, key=lambda p: p[0]["entry_time"]), live_only, bt_only


def decompose_pair(lp, bp):
    sign = 1.0 if lp["direction"] == "BUY" else -1.0
    entry_c = -sign * (lp["entry_price"] - bp["entry_price"]) * POINT_VALUE * lp["lot"]
    exit_c = sign * (lp["exit_price"] - bp["exit_price_eff"]) * POINT_VALUE * lp["lot"]
    lot_c = sign * (bp["exit_price_eff"] - bp["entry_price"]) * POINT_VALUE * (lp["lot"] - bp["lot"])
    cost_c = -(lp["cost"] - bp["cost"])
    total = lp["net"] - bp["net"]
    resid = total - (entry_c + exit_c + lot_c + cost_c)
    same_reason = lp["exit_reason"] == bp["exit_reason"].replace("+partial", "")
    if same_reason and lp["exit_reason"] == "stop_loss":
        exit_kind = "sl_fill"
    elif same_reason and abs((lp["exit_time"].floor("h") - bp["exit_time"]).total_seconds()) <= 3600:
        exit_kind = "same_exit_price_diff"
    else:
        exit_kind = "exit_path_divergence"
    return {"entry_slippage$": entry_c, "exit$": exit_c, "exit_kind": exit_kind, "lot$": lot_c,
            "cost$": cost_c, "total$": total, "resid$": resid}


# ------------------------------------------------------------------ stats
def metrics(rows, deposit_aware=True):
    if not rows:
        return {"n": 0}
    rs = [r["R"] for r in rows if r["R"] is not None]
    nets = [r["net"] for r in rows]
    gp = sum(x for x in nets if x > 0)
    gl = -sum(x for x in nets if x < 0)
    eq = peak = EQUITY
    dd_usd = dd_pct = 0.0
    dep_done = False
    for r in sorted(rows, key=lambda r: r["exit_time"]):
        if deposit_aware and not dep_done and r["exit_time"] >= DEPOSIT_AT:
            eq += DEPOSIT
            peak += DEPOSIT
            dep_done = True
        eq += r["net"]
        peak = max(peak, eq)
        dd_usd = max(dd_usd, peak - eq)
        dd_pct = max(dd_pct, 100.0 * (peak - eq) / peak)
    sd = statistics.stdev(rs) if len(rs) > 1 else 0.0
    return {"n": len(rows), "net$": round(sum(nets), 2), "PF": round(gp / gl, 4) if gl else None,
            "win_rate": round(sum(1 for x in nets if x > 0) / len(nets), 4),
            "avgR": round(sum(rs) / len(rs), 4), "seR": round(sd / math.sqrt(len(rs)), 4) if len(rs) > 1 else None,
            "sumR": round(sum(rs), 3), "maxDD$": round(dd_usd, 2), "maxDD%": round(dd_pct, 2),
            "exit_mix": e27._mix([r["exit_reason"] for r in rows])}


def _ser(v):
    if isinstance(v, (pd.Timestamp, datetime)):
        return str(v)
    if isinstance(v, float):
        return round(v, 4)
    return v


# ------------------------------------------------------------------ modes
def mode_fidelity(args) -> int:
    cfg = load_yaml_config("base")
    df = load_frame()
    out = {}
    e22.install_fast_path(df, cfg["global"]["swing_pivot_bars"])
    try:
        plain = run_backtest(df, SYMBOL, e22._SPEC, bt_cfg(cfg))
        _, c0 = run_arm(cfg, df, "C0", deposit=0.0, gate=False)
        out["F1_null_injection_identical"] = [e32._trade_key(t) for t in plain] == [e32._trade_key(t) for t in c0]
        out["F1_n"] = len(plain)
        _, fast = run_arm(cfg, df, "DL")
    finally:
        e22.uninstall_fast_path()
    if args.slow:
        _, slow = run_arm(cfg, df, "DL")
        out["F2_fast_vs_slow_identical"] = [e32._trade_key(t) for t in fast] == [e32._trade_key(t) for t in slow]
        out["F2_n"] = (len(fast), len(slow))
    print("FIDELITY " + json.dumps(out, default=str))
    return 0 if all(v for k, v in out.items() if k.endswith("identical")) else 1


def mode_run(args) -> int:
    cfg = load_yaml_config("base")
    df = load_frame()
    lpos = live_positions(df)
    ctx = live_context()

    e22.install_fast_path(df, cfg["global"]["swing_pivot_bars"])
    try:
        run, trades = run_arm(cfg, df, "DL")
        run_c0, trades_c0 = run_arm(cfg, df, "C0")
    finally:
        e22.uninstall_fast_path()
    # W500: no fast path (its prefix shim must never see a non-prefix window)
    run_w, trades_w = run_arm(cfg, df, "DL", window=WINDOW_BARS)

    bpos_all = bt_positions(df, run, trades)
    # the decision gate already stops signals after LAST_DECISION_BAR; this only
    # asserts it (a position may still FILL on the next session's first bar)
    def win(ps):
        assert all(pd.Timestamp(df["time"].iloc[p["entry_idx"] - 1]) <= LAST_DECISION_BAR for p in ps)
        return ps
    open_at_end = [p for p in bpos_all if p["exit_reason"].startswith("end_of_data")]
    bpos = [p for p in win(bpos_all) if not p["exit_reason"].startswith("end_of_data")]
    bpos_c0 = [p for p in win(bt_positions(df, run_c0, trades_c0)) if not p["exit_reason"].startswith("end_of_data")]
    bpos_w = [p for p in win(bt_positions(df, run_w, trades_w)) if not p["exit_reason"].startswith("end_of_data")]
    w_keys = {(p["direction"], p["entry_idx"]) for p in bpos_w}

    pairs, live_only, bt_only = match(lpos, bpos)
    pairs_w, lo_w, bo_w = match(lpos, bpos_w)

    rows = []
    agg = {"entry_slippage$": 0.0, "lot$": 0.0, "cost$": 0.0, "resid$": 0.0,
           "exit$:sl_fill": 0.0, "exit$:same_exit_price_diff": 0.0, "exit$:exit_path_divergence": 0.0}
    dR = []
    for lp, bp in pairs:
        d = decompose_pair(lp, bp)
        for k in ("entry_slippage$", "lot$", "cost$", "resid$"):
            agg[k] += d[k]
        agg["exit$:" + d["exit_kind"]] += d["exit$"]
        dR.append(lp["R"] - bp["R"])
        sign = 1.0 if lp["direction"] == "BUY" else -1.0
        rows.append({
            "category": "matched", "live_id": lp["id"], "direction": lp["direction"],
            "live_entry_time": lp["entry_time"], "bt_entry_time": bp["entry_time"],
            "entry_bar_diff": lp["entry_idx"] - bp["entry_idx"],
            "live_entry_price": lp["entry_price"], "bt_entry_price": bp["entry_price"],
            "entry_adverse_price": sign * (lp["entry_price"] - bp["entry_price"]),
            "live_stop_dist": lp["stop_dist"], "bt_stop_dist": bp["stop_dist"],
            "live_exit_reason": lp["exit_reason"], "bt_exit_reason": bp["exit_reason"],
            "live_exit_time": lp["exit_time"], "bt_exit_time": bp["exit_time"],
            "exit_time_diff_h": (lp["exit_time"] - bp["exit_time"]).total_seconds() / 3600.0,
            "live_exit_price": lp["exit_price"], "bt_exit_price_eff": bp["exit_price_eff"],
            "live_lot": lp["lot"], "bt_lot": bp["lot"], "live_R": lp["R"], "bt_R": bp["R"],
            "R_diff": lp["R"] - bp["R"], "live_net": lp["net"], "bt_net": bp["net"],
            "net_diff": d["total$"], "d_entry$": d["entry_slippage$"], "d_exit$": d["exit$"],
            "exit_kind": d["exit_kind"], "d_lot$": d["lot$"], "d_cost$": d["cost$"],
            "live_entry_spread_pts": lp.get("entry_spread_points"), "live_actual_slippage": lp.get("actual_slippage"),
            "cause": "", "detail": "",
        })
    for lp in live_only:
        cat, det = explain_live_only(cfg, df, run, bpos_all, lp, w_keys)
        rows.append({"category": "live_only", "live_id": lp["id"], "direction": lp["direction"],
                     "live_entry_time": lp["entry_time"], "live_entry_price": lp["entry_price"],
                     "live_stop_dist": lp["stop_dist"], "live_exit_reason": lp["exit_reason"],
                     "live_exit_time": lp["exit_time"], "live_lot": lp["lot"], "live_R": lp["R"],
                     "live_net": lp["net"], "cause": cat, "detail": det})
    for bp in bt_only:
        cat, det = explain_bt_only(df, bp, lpos, ctx, w_keys)
        rows.append({"category": "bt_only", "direction": bp["direction"], "bt_entry_time": bp["entry_time"],
                     "bt_entry_price": bp["entry_price"], "bt_stop_dist": bp["stop_dist"],
                     "bt_exit_reason": bp["exit_reason"], "bt_exit_time": bp["exit_time"], "bt_lot": bp["lot"],
                     "bt_R": bp["R"], "bt_net": bp["net"], "cause": cat, "detail": det})

    cols = ["category", "live_id", "direction", "live_entry_time", "bt_entry_time", "entry_bar_diff",
            "live_entry_price", "bt_entry_price", "entry_adverse_price", "live_stop_dist", "bt_stop_dist",
            "live_exit_reason", "bt_exit_reason", "live_exit_time", "bt_exit_time", "exit_time_diff_h",
            "live_exit_price", "bt_exit_price_eff", "live_lot", "bt_lot", "live_R", "bt_R", "R_diff",
            "live_net", "bt_net", "net_diff", "d_entry$", "d_exit$", "exit_kind", "d_lot$", "d_cost$",
            "live_entry_spread_pts", "live_actual_slippage", "cause", "detail"]
    rows.sort(key=lambda r: pd.Timestamp(r.get("live_entry_time") or r.get("bt_entry_time")))
    with MATCH_CSV.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({k: _ser(r.get(k, "")) for k in cols})

    ml = [p[0] for p in pairs]
    mb = [p[1] for p in pairs]
    se_dR = statistics.stdev(dR) / math.sqrt(len(dR)) if len(dR) > 1 else None
    out = {
        "frame": {"first_bar": str(df["time"].iloc[0]), "last_bar": str(df["time"].iloc[-1]),
                  "decision_window": [str(FIRST_DECISION_BAR), str(LAST_DECISION_BAR)]},
        "LIVE": metrics(lpos), "BT_P0_DL_EP": metrics(bpos), "BT_C0_EP": metrics(bpos_c0),
        "BT_W500_DL_EP": metrics(bpos_w),
        "bt_open_at_end_of_data": [{k: _ser(v) for k, v in p.items()} for p in open_at_end],
        "match_P0": {"matched": len(pairs), "exact_bar": sum(1 for a, b in pairs if a["entry_idx"] == b["entry_idx"]),
                     "live_only": len(live_only), "bt_only": len(bt_only)},
        "match_W500": {"matched": len(pairs_w), "live_only": len(lo_w), "bt_only": len(bo_w)},
        "matched_live": metrics(ml), "matched_bt": metrics(mb),
        "matched_dR": {"n": len(dR), "mean": round(sum(dR) / len(dR), 4) if dR else None,
                       "se": round(se_dR, 4) if se_dR else None,
                       "t": round((sum(dR) / len(dR)) / se_dR, 3) if se_dR else None},
        "live_only": metrics(live_only), "bt_only": metrics(bt_only),
        "live_only_causes": e27._mix([explain_live_only(cfg, df, run, bpos_all, lp, w_keys)[0] for lp in live_only]),
        "bt_only_causes": e27._mix([explain_bt_only(df, bp, lpos, ctx, w_keys)[0] for bp in bt_only]),
        "gap_decomposition$": {
            "total_live_minus_bt": round(sum(p["net"] for p in lpos) - sum(p["net"] for p in bpos), 2),
            "a_matched_total": round(sum(a["net"] for a in ml) - sum(b["net"] for b in mb), 2),
            **{"a_" + k: round(v, 2) for k, v in agg.items()},
            "b_live_only": round(sum(p["net"] for p in live_only), 2),
            "c_minus_bt_only": round(-sum(p["net"] for p in bt_only), 2),
        },
        "gap_decomposition_R": {
            "sumR_live": round(sum(p["R"] for p in lpos), 3), "sumR_bt": round(sum(p["R"] for p in bpos), 3),
            "a_matched_sumR_diff": round(sum(dR), 3),
            "b_live_only_sumR": round(sum(p["R"] for p in live_only), 3),
            "c_minus_bt_only_sumR": round(-sum(p["R"] for p in bt_only), 3),
        },
        "breaker": {"P0_blocked_bars": run.blocked_bars, "P0_vetoed_real_signals": run.blocked_with_signal,
                    "P0_halt_timeline": e32.halt_timeline(df[df["time"] >= FIRST_DECISION_BAR].reset_index(drop=True),
                                                          run.closes, cfg),
                    "live_halts": [(k, str(a), str(b)) for k, a, b in ctx["halts"]]},
        "anomaly_events_stubbed": len(run.anomaly_events),
        "gate3_8pct_would_latch_at": {"P0": run.gate3_would_latch_at, "W500": run_w.gate3_would_latch_at},
        "W500_live_only_ids": sorted(lp["id"] for lp in lo_w),
    }
    print("RESULT " + json.dumps(out, default=str))
    return 0


def mode_reference(args) -> int:
    """Like-for-like REFERENCE for the window's numbers: the same deployed-parity
    book (DL x EP) on the three TRAIN years, scored with THIS file's
    position-level R (net / full initial risk, half-closes merged) -- the log's
    `generate_report` avgR is per RECORD and is not comparable. $3,000 anchored
    per year, no deposit, no decision gate. Train only: `e27.load_window`
    refuses the Test year unconditionally; Validation is not run here."""
    cfg = load_yaml_config("base")
    for w in ("y1_2021-22", "y2_2022-23", "y3_2023-24"):
        df = e27.load_window(w)
        e22.install_fast_path(df, cfg["global"]["swing_pivot_bars"])
        try:
            run, trades = run_arm(cfg, df, "DL", deposit=0.0, gate=False)
        finally:
            e22.uninstall_fast_path()
        pos = [p for p in bt_positions(df, run, trades) if not p["exit_reason"].startswith("end_of_data")]
        m = metrics(pos, deposit_aware=False)
        m["record_level_net$"] = round(sum(float(t.net_pnl) for t in trades), 2)
        m["records"] = len(trades)
        m["rs"] = [round(p["R"], 6) for p in pos]
        print("REF " + json.dumps({"window": w, **m}, default=str))
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mode", required=True, choices=["fidelity", "run", "reference"])
    p.add_argument("--slow", action="store_true", help="fidelity: also run the slow-path identity (F2)")
    args = p.parse_args()
    return {"fidelity": mode_fidelity, "run": mode_run, "reference": mode_reference}[args.mode](args)


if __name__ == "__main__":
    sys.exit(main())
