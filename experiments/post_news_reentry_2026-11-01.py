#!/usr/bin/env python3
"""POST-NEWS RE-ENTRY MEASUREMENT (2026-11-01).

Question: when news protection empties the slot before the position would have
ended, is the add-on trade that the freed slot lets in part of what news
protection costs? Decision rule, definitions and fidelity gates are frozen in
`post_news_reentry_2026-11-01.prereg.md`. This file changes nothing in `src/` or
`config/`; every mechanism is the real one, wrapped around `run_backtest`
through the `live_parity_2026-10-24.py` lineage (EXP-032 `ArmRun`).

SAFETY
 * Test year: `e27.load_window` refuses y5*. This file has no y5 path. The live
   window reads 1,500 warm-up bars from inside the Test year, as indicator
   warm-up only; `ParityRun.wrap_signal` returns before the Council for them, and
   `mode_live` asserts that no entry precedes 2026-07-22.
 * Validation: `--mode val` reads the pooled Train verdict and refuses any arm
   that did not pass it.
 * `cb_mod.journal` is stubbed by `ArmRun.run` (a real trip would notify Telegram
   and write the production DB). `GhostRun` asserts the stub is present during
   the run and that the real journal is back afterwards.
 * Ghost replay calls the UNWRAPPED `_close_trade`, so it never reaches the
   breaker, equity or the close counter.

MODES
  --mode fidelity            F1-F6 of the pre-registration (prints no arm outcome)
  --mode part1 --window W    population split, P0 and C0+EP
  --mode part2 --window W    P0, P1a, P1b, single pass
  --mode pool                pooled Train table + the pre-registered verdict
  --mode live                live window, direction only
  --mode val --arms P1a      y4 veto; refused unless that arm passed Train
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import argparse  # noqa: E402
import dataclasses  # noqa: E402
import hashlib  # noqa: E402
import importlib.util  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import statistics  # noqa: E402
from dataclasses import dataclass  # noqa: E402
from pathlib import Path  # noqa: E402

import pandas as pd  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import autotrade.backtest.engine as engine_mod  # noqa: E402
import autotrade.risk.circuit_breaker as cb_mod  # noqa: E402
from autotrade.common.config import load_yaml_config  # noqa: E402

import exp022_minlot_harness as e22  # noqa: E402
import exp027_entry_blackout_harness as e27  # noqa: E402
import exp032_circuit_breaker_parity_harness as e32  # noqa: E402

_spec = importlib.util.spec_from_file_location("live_parity", HERE / "live_parity_2026-10-24.py")
lp = importlib.util.module_from_spec(_spec)
sys.modules["live_parity"] = lp
_spec.loader.exec_module(lp)

STEM = "post_news_reentry_2026-11-01"
PREREG = HERE / f"{STEM}.prereg.md"
REF_FILE = HERE / "live_parity_2026-10-24_reference_out.txt"
OUT_PART2 = HERE / f"{STEM}.part2.jsonl"
OUT_POOL = HERE / f"{STEM}.pool.json"
SYMBOL = lp.SYMBOL
TRAIN = ("y1_2021-22", "y2_2022-23", "y3_2023-24")
VAL = "y4_VAL_2024-25"
BAR_SE = 1.6
BAR_DD = 1.0
FLOOR = 100
WIDE = "MEASUREMENT WITH WIDE ERROR BARS"
ANCHOR_C0EP = {"y1_2021-22": (380, 0.9830, -60), "y2_2022-23": (371, 0.8905, -392), "y3_2023-24": (360, 1.1315, 476)}


def prereg_hash() -> str:
    if not PREREG.exists():
        raise SystemExit(f"REFUSED: {PREREG.name} is missing")
    return hashlib.sha256(PREREG.read_bytes()).hexdigest()


# ------------------------------------------------------------------ ghost
@dataclass
class Ghost:
    kind: str                   # "whole" | "remainder"
    direction: str
    entry_time: pd.Timestamp
    close_idx: int              # bar `c`: news protection emptied the slot
    close_time: pd.Timestamp
    close_net: float            # what the real close banked (this lot only)
    close_R: float
    lot: float
    exit_idx: int               # bar `g`: where the position would really have ended
    exit_time: pd.Timestamp
    exit_price: float
    exit_reason: str
    ghost_net: float            # same lot, carried to `g`, no protection
    ghost_R: float


class GhostRun(lp.ParityRun):
    """`ParityRun` plus: every news-protection close that empties the slot is
    carried on as a ghost; `policy` optionally refuses signals while one lives."""

    def __init__(self, cfg, df, arm, *, policy=None, deposit=0.0, gate=False, window=None):
        super().__init__(cfg, df, arm, deposit=deposit, gate=gate, window=window)
        assert policy in (None, "P1a", "P1b"), policy
        self.policy = policy
        self.ghosts: list[Ghost] = []
        self.refused: list[dict] = []
        self.df_ref = df
        self.idx = {pd.Timestamp(t): k for k, t in enumerate(df["time"])}
        self._real_close = None
        self._partial_entries: set = set()

    # ---- keep the unwrapped close: ghosts must never reach the breaker
    def wrap_close(self, real_close):
        self._real_close = real_close
        return super().wrap_close(real_close)

    def _replay(self, position, c: int, config):
        """Carries the position on from bar `c` with no news protection, through
        the real `check_exit` / `evaluate_watchman`, in the engine's own per-bar
        order. Bar `c` itself: `check_exit` already failed in the engine and the
        news branch consumed Watchman's step, so Watchman only."""
        df = self.df_ref
        sl = position.current_sl
        plan = position.plan
        last = len(df) - 1
        for j in range(c, last + 1):
            bar = df.iloc[j]
            if j > c:
                hit = engine_mod.check_exit(plan.direction, sl, plan.take_profit, bar)
                if hit is not None:
                    return j, float(hit[0]), hit[1]
            if config.watchman_cfg is not None and position.metadata is not None:
                dec = engine_mod.evaluate_watchman(
                    position_metadata=position.metadata, current_sl=sl, current_price=float(bar["close"]),
                    current_atr=engine_mod._watchman_current_atr(df, j), df=df, as_of_index=j,
                    now=pd.Timestamp(bar["time"]).to_pydatetime(), config=config.watchman_cfg,
                )
                if dec.action == "CLOSE":
                    return j, float(bar["close"]), engine_mod._classify_watchman_exit_reason(dec.reason)
                if dec.action == "MODIFY_SL":
                    sl = dec.new_stop_loss
        return last, float(df["close"].iloc[last]), "end_of_data"

    def wrap_step(self, real_step):
        def _w(symbol, position, bar, bar_span_minutes, symbol_spec, point_value, config):
            res = real_step(symbol, position, bar, bar_span_minutes, symbol_spec, point_value, config)
            if res is None:
                return res
            trade, still_open = res
            et = pd.Timestamp(position.entry_time)
            if still_open:
                self._partial_entries.add(et)
                return res
            c = self.idx[pd.Timestamp(bar["time"])]
            g, price, reason = self._replay(position, c, config)
            ghost_trade = self._real_close(symbol, position, pd.Timestamp(self.df_ref["time"].iloc[g]), price, reason,
                                           point_value, config.cost_model)
            self.ghosts.append(Ghost(
                kind="remainder" if et in self._partial_entries else "whole", direction=position.plan.direction,
                entry_time=et, close_idx=c, close_time=pd.Timestamp(bar["time"]), close_net=float(trade.net_pnl),
                close_R=float(trade.r_multiple), lot=float(position.lot_size), exit_idx=g,
                exit_time=pd.Timestamp(self.df_ref["time"].iloc[g]), exit_price=price, exit_reason=reason,
                ghost_net=float(ghost_trade.net_pnl), ghost_R=float(ghost_trade.r_multiple),
            ))
            return res
        return _w

    def alive(self, k: int) -> list[Ghost]:
        return [g for g in self.ghosts if g.close_idx <= k < g.exit_idx]

    def wrap_signal(self, real_signal_fn, spec, cost_model):
        inner = super().wrap_signal(real_signal_fn, spec, cost_model)

        def _w(frame, i, **kw):
            assert getattr(cb_mod.journal, "_is_harness_stub", False), "journal stub missing during a run"
            plan = inner(frame, i, **kw)
            if plan is None or self.policy is None:
                return plan
            alive = self.alive(i)
            hit = (alive if self.policy == "P1b" else [g for g in alive if g.direction == plan.direction])
            if hit:
                self.refused.append({"bar": i, "direction": plan.direction,
                                     "same_dir": any(g.direction == plan.direction for g in hit)})
                return None
            return plan
        return _w

    def run(self, df, bt):
        real_step = engine_mod._step_news_protection
        engine_mod._step_news_protection = self.wrap_step(real_step)
        try:
            trades = super().run(df, bt)
        finally:
            engine_mod._step_news_protection = real_step
        assert not getattr(cb_mod.journal, "_is_harness_stub", False), "real journal not restored"
        assert self.closes_fed == len(trades), "close funnel incomplete"
        return trades


def run_ghost(cfg, df, arm, bt, *, policy=None, deposit=0.0, gate=False):
    run = GhostRun(cfg, df, arm, policy=policy, deposit=deposit, gate=gate)
    return run, run.run(df, bt)


# ----------------------------------------------------------------- helpers
def closed(positions):
    return [p for p in positions if not p["exit_reason"].startswith("end_of_data")]


def tag(run, positions):
    """(ก) same = a same-direction ghost alive at the signal bar; (ข) opp = a
    ghost alive, none same-direction; (ค) other = no ghost alive."""
    out = {"same": [], "opp": [], "other": []}
    for p in positions:
        alive = run.alive(p["entry_idx"] - 1)
        if any(g.direction == p["direction"] for g in alive):
            out["same"].append(p)
        elif alive:
            out["opp"].append(p)
        else:
            out["other"].append(p)
    return out


def assert_f7(run, positions):
    """F7: the arm really did refuse what it claims to refuse."""
    bad = 0
    for p in positions:
        alive = run.alive(p["entry_idx"] - 1)
        if run.policy == "P1b" and alive:
            bad += 1
        if run.policy == "P1a" and any(g.direction == p["direction"] for g in alive):
            bad += 1
    assert bad == 0, f"F7 failed: {bad} entries inside a refused ghost interval ({run.policy})"


def pop(rows):
    m = lp.metrics(rows, deposit_aware=False)
    if m.get("n", 0) == 0:
        return {"n": 0}
    return {k: m[k] for k in ("n", "net$", "PF", "win_rate", "avgR", "seR", "sumR", "exit_mix")}


def ghost_census(run) -> dict:
    gs = run.ghosts
    if not gs:
        return {"n": 0}
    life = [g.exit_idx - g.close_idx for g in gs]
    return {
        "n": len(gs), "whole": sum(1 for g in gs if g.kind == "whole"),
        "remainder": sum(1 for g in gs if g.kind == "remainder"),
        "median_life_bars": statistics.median(life), "max_life_bars": max(life),
        "close_net$": round(sum(g.close_net for g in gs), 2),
        "ghost_net$": round(sum(g.ghost_net for g in gs), 2),
        "profit_cut$_ghost_minus_close": round(sum(g.ghost_net - g.close_net for g in gs), 2),
        "ghost_exit_mix": e27._mix([g.exit_reason for g in gs]),
    }


def month_map(positions, key):
    m: dict[str, float] = {}
    for p in positions:
        k = pd.Timestamp(p["exit_time"]).strftime("%Y-%m")
        m[k] = m.get(k, 0.0) + (p[key] or 0.0)
    return m


def book_row(cfg, df, run, trades, window, armname, hash_):
    pos = lp.bt_positions(df, run, trades)
    cl = closed(pos)
    if run.policy:
        assert_f7(run, pos)
    rs = [p["R"] for p in cl]
    return {
        "window": window, "arm": armname, "prereg_sha256": hash_, **e32.portfolio_metrics(trades),
        "pos_n": len(rs), "pos_avgR": round(sum(rs) / len(rs), 6),
        "pos_seR": round(statistics.stdev(rs) / math.sqrt(len(rs)), 6), "rs": [round(r, 6) for r in rs],
        "halts": e32.halt_timeline(df, run.closes, cfg)["halt_intervals"],
        "ghosts": ghost_census(run), "refused_signals": len(run.refused),
        "refused_same_dir": sum(1 for r in run.refused if r["same_dir"]),
        "entries": sorted({str(p["entry_time"]) for p in pos}),
        "month_net": month_map(pos, "net"), "month_R": month_map(cl, "R"),
        "anomaly_events_stubbed": len(run.anomaly_events),
        "gate3_would_latch_at": run.gate3_would_latch_at,
    }


# ------------------------------------------------------------------ modes
def mode_fidelity(args) -> int:
    cfg = load_yaml_config("base")
    ref = {}
    for line in REF_FILE.read_text(encoding="utf-8").splitlines():
        if line.startswith("REF "):
            d = json.loads(line[4:])
            ref[d["window"]] = d
    ok = True
    for w in TRAIN:
        df = e27.load_window(w)
        out = {"window": w}
        ep, e_cell = e27.build_cfg(cfg, "EP"), e27.build_cfg(cfg, "E")
        e22.install_fast_path(df, cfg["global"]["swing_pivot_bars"])
        try:
            run, trades = run_ghost(cfg, df, "DL", ep)
            plain = lp.ParityRun(cfg, df, "DL", deposit=0.0, gate=False)
            plain_tr = plain.run(df, ep)
            c0 = lp.ParityRun(cfg, df, "C0", deposit=0.0, gate=False)
            c0_tr = c0.run(df, ep)
            noprot = lp.ParityRun(cfg, df, "DL", deposit=0.0, gate=False)
            noprot_tr = noprot.run(df, e_cell)
        finally:
            e22.uninstall_fast_path()
        pos = closed(lp.bt_positions(df, run, trades))
        r = ref[w]
        f1 = (len(trades) == r["records"]
              and abs(sum(float(t.net_pnl) for t in trades) - r["record_level_net$"]) < 0.006
              and [round(p["R"], 6) for p in pos] == r["rs"])
        f2 = [e32._trade_key(t) for t in trades] == [e32._trade_key(t) for t in plain_tr]
        m = e32.portfolio_metrics(c0_tr)
        recs, pf, net = ANCHOR_C0EP[w]
        f3 = m["records"] == recs and abs(m["PF"] - pf) <= 0.0006 and abs(m["net$"] - net) <= 1.0
        by_entry = {}
        for t in noprot_tr:
            by_entry[(pd.Timestamp(t.entry_time), t.direction)] = t
        matched = identical = 0
        diffs = []
        for g in run.ghosts:
            if g.kind != "whole":
                continue
            t = by_entry.get((g.entry_time, g.direction))
            if t is None:
                continue
            matched += 1
            same = (pd.Timestamp(t.exit_time) == g.exit_time and t.exit_reason == g.exit_reason
                    and abs(float(t.exit_price) - g.exit_price) < 1e-9)
            identical += same
            if not same and len(diffs) < 5:
                diffs.append({"entry": str(g.entry_time), "ghost": (str(g.exit_time), g.exit_reason, g.exit_price),
                              "engine": (str(t.exit_time), t.exit_reason, float(t.exit_price))})
        f4 = matched > 0 and matched == identical
        out.update({"F1_P0_matches_REF": f1, "F1_records": len(trades), "F2_identical_to_plain": f2,
                    "F3_C0EP_anchor": f3, "F3_measured": {k: m[k] for k in ("records", "PF", "net$")},
                    "F4_ghost_vs_engine": {"whole_ghosts": sum(1 for g in run.ghosts if g.kind == "whole"),
                                           "entry_found_in_noprotection_book": matched, "identical": identical,
                                           "pass": f4, "first_diffs": diffs},
                    "F6_closes_fed_equals_records": run.closes_fed == len(trades),
                    "F6_stubbed_events": len(run.anomaly_events)})
        ok = ok and f1 and f2 and f3 and f4
        print("FIDELITY " + json.dumps(out, default=str), flush=True)
    # F5: fast vs slow with P1b armed. Slow path on a slice, so it stays bounded.
    df = e27.load_window("y1_2021-22").iloc[:2500].reset_index(drop=True)
    ep = e27.build_cfg(cfg, "EP")
    e22.install_fast_path(df, cfg["global"]["swing_pivot_bars"])
    try:
        _, fast = run_ghost(cfg, df, "DL", ep, policy="P1b")
    finally:
        e22.uninstall_fast_path()
    _, slow = run_ghost(cfg, df, "DL", ep, policy="P1b")
    f5 = [e32._trade_key(t) for t in fast] == [e32._trade_key(t) for t in slow]
    print("FIDELITY " + json.dumps({"F5_fast_vs_slow_identical": f5, "n": (len(fast), len(slow))}), flush=True)
    return 0 if (ok and f5) else 1


def mode_part1(args) -> int:
    cfg = load_yaml_config("base")
    h = prereg_hash()
    df = e27.load_window(args.window)
    ep = e27.build_cfg(cfg, "EP")
    e22.install_fast_path(df, cfg["global"]["swing_pivot_bars"])
    try:
        for name, arm in (("P0", "DL"), ("C0EP", "C0")):
            run, trades = run_ghost(cfg, df, arm, ep)
            pos = lp.bt_positions(df, run, trades)
            groups = tag(run, closed(pos))
            row = {"window": args.window, "book": name, "prereg_sha256": h, "ghosts": ghost_census(run),
                   "ge_same": pop(groups["same"]), "ge_opp": pop(groups["opp"]), "ge_other": pop(groups["other"]),
                   "rs_same": [round(p["R"], 6) for p in groups["same"]],
                   "rs_opp": [round(p["R"], 6) for p in groups["opp"]],
                   "rs_other": [round(p["R"], 6) for p in groups["other"]],
                   "nets_same": [round(p["net"], 4) for p in groups["same"]],
                   "nets_opp": [round(p["net"], 4) for p in groups["opp"]],
                   "nets_other": [round(p["net"], 4) for p in groups["other"]],
                   "same_lag_bars_after_news_close": [
                       min(p["entry_idx"] - 1 - g.close_idx for g in run.alive(p["entry_idx"] - 1)
                           if g.direction == p["direction"]) for p in groups["same"]]}
            print("PART1 " + json.dumps(row, default=str), flush=True)
    finally:
        e22.uninstall_fast_path()
    return 0


def mode_part2(args) -> int:
    cfg = load_yaml_config("base")
    h = prereg_hash()
    df = e27.load_window(args.window)
    ep = e27.build_cfg(cfg, "EP")
    e22.install_fast_path(df, cfg["global"]["swing_pivot_bars"])
    try:
        for name, policy in (("P0", None), ("P1a", "P1a"), ("P1b", "P1b")):
            run, trades = run_ghost(cfg, df, "DL", ep, policy=policy)
            print("PART2 " + json.dumps(book_row(cfg, df, run, trades, args.window, name, h), default=str), flush=True)
    finally:
        e22.uninstall_fast_path()
    return 0


def _pool_stats(rows):
    rs = [r for row in rows for r in row["rs"]]
    n = len(rs)
    mean = sum(rs) / n
    return n, mean, statistics.stdev(rs) / math.sqrt(n)


def _block(rows_a, rows_b, key):
    """Calendar-month paired block, arm - P0, keyed (window, month) so that the
    per-year anchored accounts stay separate. No verdict power."""
    d = []
    for ra, rb in zip(rows_a, rows_b):
        for k in sorted(set(ra[key]) | set(rb[key])):
            d.append(ra[key].get(k, 0.0) - rb[key].get(k, 0.0))
    total, sd = sum(d), statistics.stdev(d)
    se = sd * math.sqrt(len(d))
    return {"blocks": len(d), "total_delta": round(total, 3), "se_total": round(se, 3), "t": round(total / se, 3) if se else None}


def mode_pool(args) -> int:
    rows = [json.loads(l[6:]) for l in OUT_PART2.read_text(encoding="utf-8").splitlines() if l.startswith("PART2 ")]
    by = {(r["window"], r["arm"]): r for r in rows}
    out = {"prereg_sha256": prereg_hash(), "bars": {"se": BAR_SE, "dd_points": BAR_DD}}
    base = [by[(w, "P0")] for w in TRAIN]
    nb, mb, seb = _pool_stats(base)
    out["P0"] = {"pos": nb, "avgR": round(mb, 4), "se": round(seb, 4), "net$": round(sum(r["net$"] for r in base), 2)}
    for arm in ("P1a", "P1b"):
        rs = [by[(w, arm)] for w in TRAIN]
        n, m, se = _pool_stats(rs)
        d, dse = m - mb, math.sqrt(se ** 2 + seb ** 2)
        per = {}
        for r, b in zip(rs, base):
            shared = len(set(r["entries"]) & set(b["entries"]))
            per[r["window"]] = {
                "records": r["records"], "positions": r["positions"], "net$": r["net$"], "d_net$": round(r["net$"] - b["net$"], 2),
                "PF": r["PF"], "d_PF": round(r["PF"] - b["PF"], 4), "avgR": round(r["pos_avgR"], 4),
                "seR": round(r["pos_seR"], 4), "maxDD%": r["maxDD%"], "d_maxDD": round(r["maxDD%"] - b["maxDD%"], 4),
                "halts": r["halts"], "d_halts": r["halts"] - b["halts"], "pf_ex5": r["pf_ex5"],
                "refused_signals": r["refused_signals"], "refused_same_dir": r["refused_same_dir"],
                "ghosts": r["ghosts"].get("n", 0), "shared_entries_pct": round(100.0 * shared / len(r["entries"]), 1),
                "rule6_floor": r["records"] >= FLOOR,
            }
        c1 = all(p["d_net$"] > 0 for p in per.values())
        c2 = dse > 0 and d / dse >= BAR_SE
        c3 = all(p["d_maxDD"] <= BAR_DD for p in per.values())
        out[arm] = {
            "per_year": per, "pooled": {
                "positions": n, "avgR": round(m, 4), "se": round(se, 4), "delta_avgR": round(d, 4),
                "se_unpaired": round(dse, 4), "t": round(d / dse, 3), "net$": round(sum(r["net$"] for r in rs), 2),
                "d_net$": round(sum(r["net$"] for r in rs) - sum(b["net$"] for b in base), 2)},
            "criteria": {"c1_net_up_all_3_years": c1, "c2_pooled_ge_1.6SE": bool(c2), "c3_maxDD_within_1pt": c3},
            "PASS_TRAIN": bool(c1 and c2 and c3),
            "SECONDARY_no_verdict_power": {"month_block_net$": _block(rs, base, "month_net"),
                                           "month_block_sumR": _block(rs, base, "month_R")},
        }
    txt = json.dumps(out, default=str)
    OUT_POOL.write_text(txt, encoding="utf-8")
    print("POOL " + txt)
    return 0


def mode_live(args) -> int:
    cfg = load_yaml_config("base")
    h = prereg_hash()
    df = lp.load_frame()
    ep = lp.bt_cfg(cfg)
    e22.install_fast_path(df, cfg["global"]["swing_pivot_bars"])
    try:
        for name, policy in (("P0", None), ("P1a", "P1a"), ("P1b", "P1b")):
            run, trades = run_ghost(cfg, df, "DL", ep, policy=policy, deposit=lp.DEPOSIT, gate=True)
            pos = lp.bt_positions(df, run, trades)
            first = min(p["entry_time"] for p in pos)
            assert first >= lp.FIRST_DECISION_BAR, f"entry {first} precedes the live window (Test-year guard)"
            if policy:
                assert_f7(run, pos)
            cl = closed(pos)
            groups = tag(run, cl)
            tl = e32.halt_timeline(df[df["time"] >= lp.FIRST_DECISION_BAR].reset_index(drop=True), run.closes, cfg)
            print("LIVE " + json.dumps({
                "arm": name, "prereg_sha256": h, "NOT_A_VERDICT": True, "positions": lp.metrics(cl),
                "records": len(trades), "halts": tl["halt_intervals"], "ghosts": ghost_census(run),
                "refused_signals": len(run.refused), "ge_same": pop(groups["same"]), "ge_opp": pop(groups["opp"]),
                "ge_other": pop(groups["other"]), "first_entry": str(first),
            }, default=str), flush=True)
    finally:
        e22.uninstall_fast_path()
    return 0


def mode_val(args) -> int:
    pool = json.loads(OUT_POOL.read_text(encoding="utf-8"))
    arms = [a for a in args.arms.split(",") if a]
    for a in arms:
        if not pool.get(a, {}).get("PASS_TRAIN"):
            raise SystemExit(f"REFUSED: {a} did not pass Train, so y4 stays closed (pre-registration §6).")
    cfg = load_yaml_config("base")
    h = prereg_hash()
    df = e27.load_window(VAL)
    ep = e27.build_cfg(cfg, "EP")
    e22.install_fast_path(df, cfg["global"]["swing_pivot_bars"])
    try:
        run, trades = run_ghost(cfg, df, "DL", ep)
        base = book_row(cfg, df, run, trades, VAL, "P0", h)
        for a in arms:
            run, trades = run_ghost(cfg, df, "DL", ep, policy=a)
            row = book_row(cfg, df, run, trades, VAL, a, h)
            veto = row["net$"] < base["net$"] or (row["maxDD%"] - base["maxDD%"]) > BAR_DD
            print("VAL " + json.dumps({"arm": a, "records": row["records"], "net$": row["net$"], "PF": row["PF"],
                                       "maxDD%": row["maxDD%"], "P0_net$": base["net$"], "P0_PF": base["PF"],
                                       "P0_maxDD%": base["maxDD%"], "VETOED": veto}), flush=True)
    finally:
        e22.uninstall_fast_path()
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mode", required=True, choices=["fidelity", "part1", "part2", "pool", "live", "val"])
    p.add_argument("--window", choices=TRAIN)
    p.add_argument("--arms", default="")
    args = p.parse_args()
    if args.mode in ("part1", "part2") and not args.window:
        raise SystemExit("--window is required")
    return {"fidelity": mode_fidelity, "part1": mode_part1, "part2": mode_part2, "pool": mode_pool,
            "live": mode_live, "val": mode_val}[args.mode](args)


if __name__ == "__main__":
    sys.exit(main())
