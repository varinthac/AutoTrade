#!/usr/bin/env python3
"""EXP-030 harness -- `order.tp_r_multiple` DOWNWARD (the "shorter holds, more
cycles" hypothesis), plus the HOLDING-TIME diagnosis that motivates it.

Family: **"tp/pivot"** (EXP-002 / EXP-009 / the 2026-07-22 cost re-verification
P2). NOT a new family -- it continues one that has already rejected this exact
direction three times, and it inherits that family's cumulative multiple-testing
count and its (still UNSPENT) one-touch Test budget.

WHAT IS NEW, AND IT IS THE ONLY THING THAT IS NEW: every prior tp measurement
was taken in a context that no longer exists. EXP-002 and the re-verification's
P2 ran Watchman OFF entirely (`watchman_cfg=None`) at $10k/$50k equity;
EXP-009's "on" arm ran Watchman with be/trail ON, i.e. the config EXP-008 later
cut. NO tp sweep has ever been run in the CURRENTLY DEPLOYED context:
Struct+Time Watchman (be/trail OFF), $3,000 per-year anchored equity with the
min-lot floor + `min_lot_risk_cap_pct` 1.5, swap modelled (EXP-018), commission
$0, the floored spread column, and the Shield cooldown wired. The 2026-07-22
re-verification P2 named that gap itself: *"a full Struct+Time tp re-sweep is a
separate low-priority follow-up"*. This is that follow-up, and it is being run
now only because the user asked a mechanism question ("we hold too long, too few
cycles") that this grid answers directly whichever way it lands.

CONVENTION: **C0** (news mechanisms OFF on both sides), the log's universal
baseline lineage, so every cell is comparable to the anchors 266/254/233/254 and
to every prior tp row. Declared limitation in the pre-registration.

SCOPE: Train (y1/y2/y3) + Val (y4) ONLY. **The Test year 2025-07-22 ->
2026-07-21 is NOT touched under any outcome by this file** -- `load_window`
(inherited from the EXP-027 harness) refuses `y5*` unconditionally and there is
no `--allow-test` escape hatch, deliberately. A Test touch, if a candidate ever
earned one, would be a separate driver and a separate decision.

---------------------------------------------------------------- THE GRID
`tp_r_multiple` in {1.25, 1.5, 1.75, 2.0 (baseline)}. Nothing else is swept.

**1.25 is a MECHANICAL DEMONSTRATION CELL, NOT A CANDIDATE.** Read from
`shield/checkpoint.py` BEFORE any run: rule 1 blocks a plan iff
`reward/stop_distance < min_rr`, and `shield.min_rr` is **1.5**. Because
`order_construction` sets `take_profit = entry +/- tp_r_multiple *
stop_distance` exactly (no rounding), R:R == `tp_r_multiple` identically, so
**every plan at tp < 1.5 is blocked by an existing Shield risk control** and the
strategy is structurally infeasible below 1.5 without ALSO lowering `min_rr` --
which would be a second parameter (rule 3) and a risk-control relaxation. The
cell is run anyway, once, to put that structural fact on the record as a
measured zero rather than an assertion.

**1.5 sits exactly ON the min_rr boundary**, so it is exposed to float
cancellation in `(entry + 1.5*sd) - entry`: a plan can land at 1.4999...  and be
blocked sporadically. Gate G2 quantifies that in pure arithmetic before the
sweep, and every cell reports its own `min_rr_blocked` count, so a confounded
1.5 cell is visible rather than silent.

---------------------------------------------------------------- MODES
  --mode fidelity --window W   G1 C0 anchors at tp 2.0 (+ the min_rr probe
                               installed, so G1 doubles as proof the probe is
                               behaviour-neutral) and G2 the min_rr float check
  --mode sweep --window W      the {1.25,1.5,1.75,2.0} grid, full portfolio
                               metrics + hold-time distribution per exit reason
                               + occupancy shares + exit mix + entry sets
  --mode livetape              hold-time distribution of the live paper tape
                               (`trade_journal_paper_vps_latest.sqlite`), the
                               Part-1 backtest-vs-live comparison
  --mode pool --infile         pool the sweep rows into Train / Val with SEs
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import math
import sqlite3
import statistics
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

import autotrade.backtest.engine as engine_mod  # noqa: E402
from autotrade.backtest.cost_model import CostModelConfig, SwapModelConfig  # noqa: E402
from autotrade.backtest.engine import BacktestConfig, run_backtest  # noqa: E402
from autotrade.common.config import load_yaml_config  # noqa: E402
from autotrade.shield.checkpoint import Shield  # noqa: E402

import exp022_minlot_harness as e22  # noqa: E402
import exp027_entry_blackout_harness as e27  # noqa: E402

SYMBOL = e27.SYMBOL
EQUITY = e27.EQUITY
COMMISSION = e27.COMMISSION
TRAIN = e27.TRAIN
VAL = e27.VAL
TP_GRID = (1.25, 1.5, 1.75, 2.0)  # 1.25 = demonstration cell; 2.0 = baseline
BASELINE_TP = 2.0
PAPER_DB = Path(__file__).resolve().parent.parent / "trade_journal_paper_vps_latest.sqlite"

# Anchors CITED BEFORE ANY RUN. This log's universal C0 baseline, re-verified
# bit-for-bit after the 2026-08-04 engine defect fixes (EXP-029 G1 is the most
# recent reproduction).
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
def build_cfg(cfg, *, tp: float) -> BacktestConfig:
    """C0 context (news OFF both sides), EXP-022..029's account context.
    `tp_r_multiple` is the ONLY field that varies across cells."""
    rv_cfg, wm_cfg, sh_cfg, order = e22.build_cfgs(cfg)
    order = dict(order, tp_r_multiple=tp)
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


def make_counting_shield(counter: dict):
    """Pass-through Shield that counts which rule blocked. Behaviour-neutral by
    construction (it returns exactly what the real Shield returns); proven by
    gate G1, whose anchors are produced through it."""

    class _CountingShield(Shield):
        def check(self, **kw):
            d = super().check(**kw)
            counter["checks"] = counter.get("checks", 0) + 1
            if d.min_rr_blocked:
                counter["min_rr_blocked"] = counter.get("min_rr_blocked", 0) + 1
            if d.cooldown_blocked:
                counter["cooldown_blocked"] = counter.get("cooldown_blocked", 0) + 1
            if d.blocked:
                counter["blocked_any"] = counter.get("blocked_any", 0) + 1
            return d

    return _CountingShield


def _run(df, bt) -> tuple[list, dict]:
    counter: dict = {}
    real = engine_mod.Shield
    engine_mod.Shield = make_counting_shield(counter)
    try:
        trades = run_backtest(df, SYMBOL, e22._SPEC, bt)
    finally:
        engine_mod.Shield = real
    return trades, counter


def _q(vals: list, q: float):
    if not vals:
        return None
    v = sorted(vals)
    return v[min(len(v) - 1, int(q * len(v)))]


def hold_stats(trades, df) -> dict:
    """Holding time in BARS (H1 -> bars == hours of market time) and in wall-
    clock hours, overall and per `exit_reason`, plus each exit reason's share of
    total occupied book time. `bars` uses the df index (market time, weekend
    gaps excluded); `hours` is the raw timestamp difference (weekends included),
    so the two together separate "the market was open this long" from "the
    position was exposed this long"."""
    idx = {pd.Timestamp(t): i for i, t in enumerate(df["time"])}
    rows = []
    for t in trades:
        e = idx[pd.Timestamp(t.entry_time)]
        x = idx[pd.Timestamp(t.exit_time)]
        rows.append({
            "exit": t.exit_reason, "bars": x - e,
            "hours": (pd.Timestamp(t.exit_time) - pd.Timestamp(t.entry_time)).total_seconds() / 3600.0,
            "r": float(t.r_multiple),
        })
    total_bars = sum(r["bars"] for r in rows) or 1
    out = {
        "n": len(rows), "book_bars": len(df),
        "occupied_bars_sum": sum(r["bars"] for r in rows),
        "all": {
            "median_bars": _q([r["bars"] for r in rows], 0.5),
            "p90_bars": _q([r["bars"] for r in rows], 0.9),
            "mean_bars": round(sum(r["bars"] for r in rows) / len(rows), 2) if rows else None,
            "median_hours": round(_q([r["hours"] for r in rows], 0.5), 2) if rows else None,
            "p90_hours": round(_q([r["hours"] for r in rows], 0.9), 2) if rows else None,
        },
        "by_exit": {},
    }
    for reason in sorted({r["exit"] for r in rows}):
        sub = [r for r in rows if r["exit"] == reason]
        bars = [r["bars"] for r in sub]
        out["by_exit"][reason] = {
            "n": len(sub),
            "share_of_trades_pct": round(100.0 * len(sub) / len(rows), 1),
            "median_bars": _q(bars, 0.5), "p90_bars": _q(bars, 0.9),
            "mean_bars": round(sum(bars) / len(bars), 2),
            "median_hours": round(_q([r["hours"] for r in sub], 0.5), 2),
            "p90_hours": round(_q([r["hours"] for r in sub], 0.9), 2),
            "total_bars": sum(bars),
            "share_of_occupied_bars_pct": round(100.0 * sum(bars) / total_bars, 1),
            "avgR": round(sum(r["r"] for r in sub) / len(sub), 4),
            "sumR": round(sum(r["r"] for r in sub), 3),
        }
    return out


# ------------------------------------------------------------------ modes
def mode_fidelity(args) -> int:
    cfg = load_yaml_config("base")
    out = {"window": args.window}

    # G2 -- the min_rr float-boundary check, pure arithmetic, no backtest.
    # Reproduces `order_construction`'s exact expression and `shield`'s exact
    # comparison over a wide sweep of realistic gold prices and stop distances.
    min_rr = cfg["shield"]["min_rr"]
    g2 = {}
    for tp in TP_GRID:
        blocked = 0
        total = 0
        for entry in (1700.0, 1863.37, 1999.99, 2345.61, 2678.05, 3011.44, 3456.78, 4099.13):
            sd = 1.0
            while sd < 60.0:
                take_profit = entry + tp * sd
                rr = abs(take_profit - entry) / sd
                total += 1
                if rr < min_rr:
                    blocked += 1
                take_profit = entry - tp * sd
                rr = abs(take_profit - entry) / sd
                total += 1
                if rr < min_rr:
                    blocked += 1
                sd += 0.37
        g2[str(tp)] = {"probes": total, "min_rr_blocked": blocked,
                       "blocked_pct": round(100.0 * blocked / total, 3)}
    out["G2_min_rr_float_boundary"] = {"shield_min_rr": min_rr, "by_tp": g2}

    # G1 -- the C0 anchors at the baseline tp, with the counting probe installed.
    df = load_window(args.window)
    e22.install_fast_path(df, cfg["global"]["swing_pivot_bars"])
    try:
        trades, counter = _run(df, build_cfg(cfg, tp=BASELINE_TP))
    finally:
        e22.uninstall_fast_path()
    m = portfolio_metrics(trades)
    exp_t, exp_pf, exp_dd = ANCHORS_C0[args.window]
    ok = (m["records"] == exp_t and abs(m["PF"] - exp_pf) <= 0.0006
          and abs(m["maxDD%"] - exp_dd) <= 0.006)
    if args.window == "y4_VAL_2024-25":
        ok = ok and abs(m["net$"] - ANCHOR_C0_Y4_NET) <= 0.01
    out["G1_anchor"] = {"measured": m, "recorded": {"trades": exp_t, "PF": exp_pf, "maxDD%": exp_dd},
                        "match": ok, "shield_counter": counter}
    print("FIDELITY " + json.dumps(out, default=str))
    return 0 if ok else 1


def mode_sweep(args) -> int:
    cfg = load_yaml_config("base")
    df = load_window(args.window)
    e22.install_fast_path(df, cfg["global"]["swing_pivot_bars"])
    try:
        for tp in TP_GRID:
            trades, counter = _run(df, build_cfg(cfg, tp=tp))
            rs = [round(t.r_multiple, 6) for t in trades]
            row = {
                "window": args.window, "tp": tp,
                **portfolio_metrics(trades),
                "R": group_stats(rs),
                "exit_mix": _mix([t.exit_reason for t in trades]),
                "holds": hold_stats(trades, df) if trades else {"n": 0},
                "shield_counter": counter,
                "entries": sorted({str(t.entry_time) for t in trades}),
            }
            print("SWEEP " + json.dumps(row, default=str))
    finally:
        e22.uninstall_fast_path()
    return 0


def mode_livetape(args) -> int:
    """Part-1 comparison only. The paper tape is a small, STALE local copy of a
    VPS-owned journal; it is reported with its own n and never used to decide
    anything (rule 6 -- far below the 100-observation floor)."""
    con = sqlite3.connect(PAPER_DB)
    rows = [
        {"exit": r[2], "hours": (pd.Timestamp(r[1]) - pd.Timestamp(r[0])).total_seconds() / 3600.0,
         "r": r[3]}
        for r in con.execute("select entry_time, exit_time, exit_reason, r_multiple "
                             "from trade_records where exit_time is not null order by entry_time")
    ]
    con.close()
    hrs = [r["hours"] for r in rows]
    out = {
        "source": str(PAPER_DB), "n": len(rows),
        "CAVEAT": "stale local copy of a VPS-owned journal; n far below rule 6's 100 floor; "
                  "DESCRIPTIVE ONLY, decides nothing",
        "first_entry": None, "last_exit": None,
        "median_hours": round(statistics.median(hrs), 2) if hrs else None,
        "p90_hours": round(_q(hrs, 0.9), 2) if hrs else None,
        "mean_hours": round(sum(hrs) / len(hrs), 2) if hrs else None,
        "min_hours": round(min(hrs), 2) if hrs else None,
        "max_hours": round(max(hrs), 2) if hrs else None,
        "by_exit": {
            reason: {
                "n": len([r for r in rows if r["exit"] == reason]),
                "median_hours": round(statistics.median(
                    [r["hours"] for r in rows if r["exit"] == reason]), 2),
                "avgR": round(sum(r["r"] for r in rows if r["exit"] == reason)
                              / len([r for r in rows if r["exit"] == reason]), 4),
            }
            for reason in sorted({r["exit"] for r in rows})
        },
    }
    con = sqlite3.connect(PAPER_DB)
    out["first_entry"], out["last_exit"] = con.execute(
        "select min(entry_time), max(exit_time) from trade_records").fetchone()
    con.close()
    print("LIVETAPE " + json.dumps(out, default=str))
    return 0


def mode_pool(args) -> int:
    rows = [json.loads(l[6:]) for l in Path(args.infile).read_text(encoding="utf-8").splitlines()
            if l.startswith("SWEEP ")]
    base = {r["window"]: r for r in rows if r["tp"] == BASELINE_TP}
    out = {}
    for split, wins in (("TRAIN", TRAIN), ("VAL", VAL)):
        cells = {}
        for tp in TP_GRID:
            rs = [r for r in rows if r["tp"] == tp and r["window"] in wins]
            if not rs:
                continue
            n = sum(r["R"]["n"] for r in rs)
            if n == 0:
                cells[str(tp)] = {"trades": 0, "NOTE": "no trades -- see the min_rr structural bound"}
                continue
            s = sum(r["R"]["sum"] for r in rs)
            s2 = sum(r["R"]["sum2"] for r in rs)
            mean = s / n
            se = math.sqrt(max((s2 - n * mean * mean) / (n - 1), 0.0) / n)
            b = [base[r["window"]] for r in rs]
            nb = sum(x["R"]["n"] for x in b)
            sb = sum(x["R"]["sum"] for x in b)
            s2b = sum(x["R"]["sum2"] for x in b)
            mb = sb / nb
            seb = math.sqrt(max((s2b - nb * mb * mb) / (nb - 1), 0.0) / nb)
            d = mean - mb
            dse = math.sqrt(se ** 2 + seb ** 2)
            shared = sum(len(set(r["entries"]) & set(bb["entries"])) for r, bb in zip(rs, b))
            occ = sum(r["holds"]["occupied_bars_sum"] for r in rs)
            book = sum(r["holds"]["book_bars"] for r in rs)
            cells[str(tp)] = {
                "trades": sum(r["records"] for r in rs),
                "net$": round(sum(r["net$"] for r in rs), 2),
                "avgR": round(mean, 4), "se": round(se, 4),
                "median_hold_bars": round(sum(r["holds"]["all"]["median_bars"] for r in rs) / len(rs), 1),
                "mean_hold_bars": round(sum(r["holds"]["all"]["mean_bars"] * r["records"] for r in rs) / sum(r["records"] for r in rs), 2),
                "occupancy_pct": round(100.0 * occ / book, 2),
                "per_window_PF": {r["window"]: r["PF"] for r in rs},
                "per_window_net$": {r["window"]: r["net$"] for r in rs},
                "per_window_trades": {r["window"]: r["records"] for r in rs},
                "per_window_maxDD%": {r["window"]: r["maxDD%"] for r in rs},
                "per_window_pf_ex5": {r["window"]: r["pf_ex5"] for r in rs},
                "per_window_win_rate": {r["window"]: r["win_rate"] for r in rs},
                "per_window_median_hold_bars": {r["window"]: r["holds"]["all"]["median_bars"] for r in rs},
                "per_window_exit_mix": {r["window"]: r["exit_mix"] for r in rs},
                "min_rr_blocked": sum(r["shield_counter"].get("min_rr_blocked", 0) for r in rs),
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
    p.add_argument("--mode", required=True, choices=["fidelity", "sweep", "livetape", "pool"])
    p.add_argument("--window", default="y1_2021-22", choices=sorted(e27.YEARS))
    p.add_argument("--infile", default="experiments/exp030_sweep_out.txt")
    args = p.parse_args()
    return {"fidelity": mode_fidelity, "sweep": mode_sweep,
            "livetape": mode_livetape, "pool": mode_pool}[args.mode](args)


if __name__ == "__main__":
    sys.exit(main())
