#!/usr/bin/env python3
"""STOP-GEOMETRY DIAGNOSTIC (2026-11-01) -- does "narrow stop loses, wide stop
wins" exist in the EXECUTED deployed book on Train, or is it noise of 67 trades?

**THIS IS A DIAGNOSTIC, NOT AN EXPERIMENT.** No parameter is varied in any
simulation, nothing is selected, `config/` and `src/` are not modified and no
`experiments_log.md` entry is written by this file. Everything it prints is
exploratory under rule 4 and cannot carry a config change.

ORIGIN (the owner's post-hoc cut, one of several, t ~ 2): the 67 REAL closed
trades in the paper journal (2026-07-22 -> 2026-10-29), split by stop width in $
(almost all lot 0.01):
    narrow $19-31 n=23 avgR -0.42 PF 0.45
    middle $31-40 n=22 avgR -0.23 PF 0.58
    wide   $40-54 n=22 avgR +0.19 PF 1.54
Those trades GENERATED the hypothesis, so they are reproduced (`--mode real`)
but never pooled into the Train test. They are NOT the P0 replay, which also
has 67 trades by coincidence but ends 2026-10-22 and is a different book.

AMENDMENTS AFTER THE FIRST OUTPUT (same day; declared rule otherwise unchanged)
 (a) stop/ATR has an ATOM at the 2.5 cap holding >50% of executed trades, so the
     2/3 quantile IS 2.5 and "x > q2" was empty: the first run printed NaN for
     the PRIMARY cut and `decide` silently returned False. That False was a BUG,
     not a verdict. Fixed: when the top tertile is empty, T3 := the top atom
     (x == q2) and T2 := q1 < x < q2. The boundary is forced by the atom, not by
     any P&L. `decide` now aborts on NaN instead of reading it as False.
 (b) The ORIGIN paragraph above originally claimed the 67 trades were the replay.
     Wrong; corrected after the journal copy reproduced the owner's tertiles.
 (c) Added `--mode real`, Cochran's Q across years, and the raw-distance census.
 (d) The owner's numbers reproduce exactly when the cut is $ RISK (|net/R|), not
     stop price distance: the two lot 0.02/0.03 trades scale up into the higher
     buckets. Price-distance tertiles are printed beside it. The Train SECONDARY
     cut uses price distance / year median, as the owner requested, because Train
     lots vary and $ risk there is ~1% of equity by construction.

WHY ATR UNITS ARE PRIMARY: stop$ = ATR x (stop/ATR). `order.sl_min_atr` and
`order.sl_buffer_atr` act ONLY on the (stop/ATR) factor. A pattern that lives in
the ATR-level factor (volatile weeks vs quiet weeks) is real-or-not, but those
two parameters cannot reach it. Hence the decomposition below.

=========================== DECISION RULE, DECLARED BEFORE ANY NUMBER WAS READ
Book = deployed parity P0 (arm DL x news EP). Effect = avgR(T3) - avgR(T1),
position-level R (net / full initial risk, half-closes merged). Two cuts:
  PRIMARY    stop/ATR tertile within the year
  SECONDARY  stop$ / that year's median stop$ tertile (= the owner's cut,
             normalised for the ATR drift from ~4 in 2021 to ~20 in 2026)
TRAIN-INTERESTING for a cut := T3-T1 > 0 in y1 AND y2 AND y3 (a sign flip
  between years kills it, the project's standing criterion) AND pooled Welch
  t >= 2.24 (Bonferroni over the 2 cuts, alpha .05 two-sided) AND the pooled
  sign is the same in the brake-free C0xEP book.
VALIDATION (y4) is opened ONLY IF a cut is TRAIN-INTERESTING, and then only as a
  sign veto (T3-T1 <= 0 on y4 kills it). `--which val` enforces this in code.
EXP-035 RECOMMENDED ONLY IF the PRIMARY cut is TRAIN-INTERESTING and survives
  the y4 veto. If only the SECONDARY cut passes, the effect is an ATR-level
  effect that these two parameters cannot act on: no pre-registration.

================================================================ SCOPE / SAFETY
 * Train y1/y2/y3 via `e27.load_window`. The Test year is refused here and there.
 * LIVE WINDOW = `live_parity_2026-10-24.py::load_frame` (owner-authorised
   existing replay). Its 1,500 warm-up bars (from 2026-04-21) lie inside the Test
   year: they are read ONLY as indicator warm-up. `ParityRun.wrap_signal`
   returns None before calling the Council for every bar before 2026-07-22, so
   no Test-year signal, trade or P&L is produced or read.
 * `CircuitBreaker` = the real class through EXP-032's `ArmRun`, which swaps
   `cb_mod.journal` for a counting stub. `GeoRun` ASSERTS the stub is in place at
   the first decision of every run: a backtest must never fire Telegram or write
   a production journal row.
 * `--mode arith` is STATIC ARITHMETIC on a fixed signal population. It reads
   stop widths only: no trade is simulated, no P&L exists at any grid cell, so it
   is not a sweep and evaluates no candidate.

================================================ ANCHORS, CITED BEFORE ANY RUN
 DLxEP records/net  y1 348/-123.99  y2 328/-115.44  y3 312/+107.19
 DLxEP positions    y1 267/-123.99  y2 248/-121.38  y3 232/+107.19
                    (+ every position R, compared to the 6th decimal with
                    `live_parity_2026-10-24_reference_out.txt`)
 C0xEP records/net  y1 380/-60  y2 371/-392  y3 360/+476 (EXP-027 L6487)
 live P0 67 / -257.64 / PF 0.791 / avgR -0.136;  live C0EP 77 / -142.46

MODES
  --mode books --which train|live|val  run the books, gate the anchors, append
                                       to the trade CSV
  --mode stats                         the tables and the declared decision rule
  --mode arith                         static floor/buffer vs min-lot-cap count
  --mode real --journal PATH           the owner's real trades, read from a
                                       COPY of a nightly journal backup
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import math
import sqlite3
import statistics
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

_spec = importlib.util.spec_from_file_location("live_parity_2026_10_24", HERE / "live_parity_2026-10-24.py")
lp = importlib.util.module_from_spec(_spec)
sys.modules["live_parity_2026_10_24"] = lp
_spec.loader.exec_module(lp)

import autotrade.backtest.engine as engine_mod  # noqa: E402
import autotrade.risk.circuit_breaker as cb_mod  # noqa: E402
from autotrade.backtest.clock import SimulatedClock  # noqa: E402
from autotrade.common.config import load_yaml_config  # noqa: E402
from autotrade.council.decision_matrix import evaluate_council  # noqa: E402
from autotrade.council.risk_voice import check_risk_voice  # noqa: E402
from autotrade.features.indicators import atr as atr_fn  # noqa: E402
from autotrade.features.swing import latest_confirmed_swing_high, latest_confirmed_swing_low  # noqa: E402

e22, e27, e32 = lp.e22, lp.e27, lp.e32

TRAIN = ("y1_2021-22", "y2_2022-23", "y3_2023-24")
VAL = "y4_VAL_2024-25"
LIVE = "live_2026-07-22_10-22"
TRADES_CSV = HERE / "stop_geometry_2026-11-01_trades.csv"
REF_OUT = HERE / "live_parity_2026-10-24_reference_out.txt"
T_BAR = 2.24   # Bonferroni over 2 cuts, alpha .05 two-sided

ANCHORS = {  # (arm, window): (records, record-level net$, positions, position net$)
    ("DL", "y1_2021-22"): (348, -123.99, 267, -123.99),
    ("DL", "y2_2022-23"): (328, -115.44, 248, -121.38),
    ("DL", "y3_2023-24"): (312, 107.19, 232, 107.19),
    ("C0", "y1_2021-22"): (380, None, None, None),
    ("C0", "y2_2022-23"): (371, None, None, None),
    ("C0", "y3_2023-24"): (360, None, None, None),
    ("DL", LIVE): (None, None, 67, -257.64),
    ("C0", LIVE): (None, None, 77, -142.46),
}
FIELDS = ["window", "arm", "signal_time", "entry_time", "exit_time", "direction", "atr", "stop_dist",
          "stop_mult", "raw_mult", "state", "lot", "net", "gross", "cost", "R", "exit_reason"]


def load(window: str) -> pd.DataFrame:
    if window == LIVE:
        return lp.load_frame()
    if window.startswith("y5") or window not in TRAIN + (VAL,):
        raise SystemExit(f"REFUSED: {window!r}. The Test year is never read by this file.")
    return e27.load_window(window)


class GeoRun(lp.ParityRun):
    """ParityRun plus one hard guard: the journal stub must be live."""

    def wrap_signal(self, real_signal_fn, spec, cost_model):
        inner = super().wrap_signal(real_signal_fn, spec, cost_model)
        checked = {"done": False}

        def _w(frame, i, **kw):
            if not checked["done"]:
                if not getattr(cb_mod.journal, "_is_harness_stub", False):
                    raise SystemExit("ABORT: circuit-breaker journal is NOT stubbed")
                checked["done"] = True
            return inner(frame, i, **kw)
        return _w


def run_book(cfg, df, arm, window):
    live = window == LIVE
    run = GeoRun(cfg, df, arm, deposit=lp.DEPOSIT if live else 0.0, gate=live)
    return run, run.run(df, lp.bt_cfg(cfg, "EP"))


def geometry(df, i, direction, atr_s, order, pivot):
    """Rebuilds the stop from its inputs with `order_construction`'s own
    arithmetic. `d0` = entry-to-swing distance at buffer 0, in $."""
    a = float(atr_s.iloc[i])
    close = float(df["close"].iloc[i])
    if direction == "BUY":
        d0 = close - latest_confirmed_swing_low(df, i, pivot_bars=pivot)[1]
    else:
        d0 = latest_confirmed_swing_high(df, i, pivot_bars=pivot)[1] - close
    raw = d0 + order["sl_buffer_atr"] * a
    stop = min(max(raw, order["sl_min_atr"] * a), order["sl_max_atr"] * a)
    state = "floor" if raw < order["sl_min_atr"] * a else ("cap" if raw > order["sl_max_atr"] * a else "mid")
    return {"atr": a, "d0": d0, "raw": raw, "stop": stop, "state": state}


def rows_for(cfg, df, run, trades, window, arm):
    _, _, _, order = e22.build_cfgs(cfg)
    pivot = cfg["global"]["swing_pivot_bars"]
    atr_s = atr_fn(df["high"], df["low"], df["close"])
    rows = []
    for p in lp.bt_positions(df, run, trades):
        if p["exit_reason"].startswith("end_of_data"):
            continue
        s = p["entry_idx"] - 1
        g = geometry(df, s, p["direction"], atr_s, order, pivot)
        if abs(g["stop"] - p["stop_dist"]) > 1e-6:
            raise SystemExit(f"GATE G3 FAILED: rebuilt stop {g['stop']} != sized {p['stop_dist']} at {p['entry_time']}")
        rows.append({"window": window, "arm": arm, "signal_time": df["time"].iloc[s],
                     "entry_time": p["entry_time"], "exit_time": p["exit_time"], "direction": p["direction"],
                     "atr": round(g["atr"], 6), "stop_dist": round(p["stop_dist"], 6),
                     "stop_mult": round(p["stop_dist"] / g["atr"], 6), "raw_mult": round(g["raw"] / g["atr"], 6),
                     "state": g["state"], "lot": p["lot"], "net": round(p["net"], 6), "gross": round(p["gross"], 6),
                     "cost": round(p["cost"], 6), "R": round(p["R"], 6), "exit_reason": p["exit_reason"]})
    return rows


def gate(arm, window, trades, rows, run):
    a = ANCHORS.get((arm, window))
    recs, net = len(trades), round(sum(float(t.net_pnl) for t in trades), 2)
    pos_n, pos_net = len(rows), round(sum(r["net"] for r in rows), 2)
    ok = True
    if a:
        if a[0] is not None:
            ok &= a[0] == recs
        if a[1] is not None:
            ok &= abs(a[1] - net) < 0.011
        if a[2] is not None:
            ok &= a[2] == pos_n
        if a[3] is not None:
            ok &= abs(a[3] - pos_net) < 0.011
    if arm == "DL" and window in TRAIN:
        for line in REF_OUT.read_text(encoding="utf-8").splitlines():
            d = json.loads(line.split(" ", 1)[1])
            if d["window"] == window:
                same = d["rs"] == [r["R"] for r in rows]
                print(f"G2 position-R list == reference {window}: {same}")
                ok &= same
    print(f"G1 {arm} {window}: records {recs} net {net} positions {pos_n} posnet {pos_net} "
          f"anchor {a} -> {'PASS' if ok else 'FAIL'} | stubbed anomaly events {len(run.anomaly_events)}")
    if not ok:
        raise SystemExit("ANCHOR GATE FAILED: no number below may be read")


def existing_rows():
    if not TRADES_CSV.exists():
        return []
    with TRADES_CSV.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def mode_books(args) -> int:
    cfg = load_yaml_config("base")
    if args.which == "val":
        v = decide(load_rows())
        if not any(v[c]["interesting"] for c in ("mult", "dollar")):
            raise SystemExit("REFUSED: no cut is TRAIN-INTERESTING, so y4 stays closed (declared rule).")
    windows = {"train": TRAIN, "live": (LIVE,), "val": (VAL,)}[args.which]
    keep = [r for r in existing_rows() if r["window"] not in windows]
    out = []
    for w in windows:
        df = load(w)
        for arm in ("DL", "C0"):
            e22.install_fast_path(df, cfg["global"]["swing_pivot_bars"])
            try:
                run, trades = run_book(cfg, df, arm, w)
                rows = rows_for(cfg, df, run, trades, w, arm)
            finally:
                e22.uninstall_fast_path()
            gate(arm, w, trades, rows, run)
            out += rows
    with TRADES_CSV.open("w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=FIELDS)
        wr.writeheader()
        wr.writerows(keep + out)
    print(f"wrote {len(keep) + len(out)} rows -> {TRADES_CSV}")
    return 0


# ------------------------------------------------------------------ statistics
def load_rows():
    rows = existing_rows()
    for r in rows:
        for k in ("atr", "stop_dist", "stop_mult", "raw_mult", "lot", "net", "gross", "cost", "R"):
            r[k] = float(r[k])
    return rows


def pick(rows, arm, window=None):
    return [r for r in rows if r["arm"] == arm and (window is None or r["window"] == window)]


def bstats(rs):
    if not rs:
        return {"n": 0}
    R = [r["R"] for r in rs]
    net = [r["net"] for r in rs]
    gp, gl = sum(x for x in net if x > 0), -sum(x for x in net if x < 0)
    rp, rl = sum(x for x in R if x > 0), -sum(x for x in R if x < 0)
    cost_r = [r["cost"] / (r["stop_dist"] * lp.POINT_VALUE * r["lot"]) for r in rs]
    n = len(rs)
    return {"n": n, "net$": sum(net), "PF$": gp / gl if gl else float("inf"), "PFR": rp / rl if rl else float("inf"),
            "avgR": sum(R) / n, "se": statistics.stdev(R) / math.sqrt(n) if n > 1 else float("nan"),
            "win": sum(1 for x in net if x > 0) / n,
            "sl": sum(1 for r in rs if r["exit_reason"].startswith("stop_loss")) / n,
            "tp": sum(1 for r in rs if r["exit_reason"].startswith("take_profit")) / n,
            "med$": statistics.median(r["stop_dist"] for r in rs),
            "medX": statistics.median(r["stop_mult"] for r in rs),
            "medlot": statistics.median(r["lot"] for r in rs), "costR": sum(cost_r) / n}


def welch(a, b):
    """mean(a)-mean(b), its SE, t."""
    x, y = [r["R"] for r in a], [r["R"] for r in b]
    if len(x) < 2 or len(y) < 2:
        return (float("nan"),) * 3
    d = sum(x) / len(x) - sum(y) / len(y)
    se = math.sqrt(statistics.variance(x) / len(x) + statistics.variance(y) / len(y))
    return d, se, d / se


def tertiles(rs, key):
    v = np.array([key(r) for r in rs])
    q1, q2 = np.quantile(v, [1 / 3, 2 / 3])
    if not (v > q2 + 1e-9).any():   # amendment (a): atom at the top
        return ([r for r in rs if key(r) <= q1], [r for r in rs if q1 < key(r) < q2 - 1e-9],
                [r for r in rs if key(r) >= q2 - 1e-9], q1, q2)
    return [r for r in rs if key(r) <= q1], [r for r in rs if q1 < key(r) <= q2], [r for r in rs if key(r) > q2], q1, q2


def fmt(label, s):
    if not s["n"]:
        return f"  {label:<20} n=0"
    return (f"  {label:<20} n={s['n']:>4} net${s['net$']:>9.2f} PF$ {s['PF$']:>5.2f} PFR {s['PFR']:>5.2f} "
            f"avgR {s['avgR']:>+6.3f} SE {s['se']:>5.3f} win {s['win'] * 100:>4.1f}% SL {s['sl'] * 100:>4.1f}% "
            f"TP {s['tp'] * 100:>4.1f}% med${s['med$']:>6.2f} medX {s['medX']:>4.2f} lot {s['medlot']:.2f} "
            f"costR {s['costR']:.3f}")


def keyfn(rs, cut):
    if cut == "mult":
        return lambda r: r["stop_mult"]
    med = statistics.median(r["stop_dist"] for r in rs)
    return lambda r: r["stop_dist"] / med


def cut_table(rows, arm, cut, windows):
    """Per-window tertiles; returns T1/T3 pools and per-window T3-T1."""
    t1s, t3s, per = [], [], {}
    for w in windows:
        rs = pick(rows, arm, w)
        if not rs:
            continue
        a, b, c, q1, q2 = tertiles(rs, keyfn(rs, cut))
        d, se, t = welch(c, a)
        per[w] = {"d": d, "se": se, "t": t, "T1": bstats(a), "T2": bstats(b), "T3": bstats(c), "q": (q1, q2)}
        t1s += a
        t3s += c
    return t1s, t3s, per


def decide(rows):
    out = {}
    for cut in ("mult", "dollar"):
        t1, t3, per = cut_table(rows, "DL", cut, TRAIN)
        d, se, t = welch(t3, t1)
        t1c, t3c, _ = cut_table(rows, "C0", cut, TRAIN)
        dc, sec, tc = welch(t3c, t1c)
        if len(per) != 3 or any(math.isnan(x) for x in (d, se, t, dc, tc)) \
                or any(math.isnan(per[w]["d"]) for w in TRAIN):
            raise SystemExit(f"ABORT: NaN in cut {cut}; a NaN must never read as a verdict")
        same = all(per[w]["d"] > 0 for w in TRAIN)
        ws = [1 / per[w]["se"] ** 2 for w in TRAIN]
        ds = [per[w]["d"] for w in TRAIN]
        fe = sum(a * b for a, b in zip(ws, ds)) / sum(ws)
        q = sum(a * (b - fe) ** 2 for a, b in zip(ws, ds))
        out[cut] = {"d": d, "se": se, "t": t, "dC0": dc, "tC0": tc, "all_pos": same, "Q": q,
                    "Q_p": math.exp(-q / 2),   # chi2 survival, df=2
                    "signs": [round(per[w]["d"], 3) for w in TRAIN],
                    "interesting": same and t >= T_BAR and dc > 0}
    return out


def ols_hc1(y, X):
    XtXi = np.linalg.inv(X.T @ X)
    b = XtXi @ X.T @ y
    e = y - X @ b
    n, k = X.shape
    meat = (X * (e[:, None] ** 2)).T @ X
    V = XtXi @ meat @ XtXi * n / (n - k)
    return b, np.sqrt(np.diag(V))


def decomposition(rs, windows):
    """R ~ z(ln ATR/window median ATR) + z(ln stop/ATR), window fixed effects.
    Slopes are in R per 1 SD of the factor."""
    d = pd.DataFrame(rs)
    d = d[d["window"].isin(windows)].copy()
    if len(d) < 10:
        return None
    d["lnatr"] = np.log(d["atr"] / d.groupby("window")["atr"].transform("median"))
    d["lnx"] = np.log(d["stop_mult"])
    z = lambda s: (s - s.mean()) / s.std()
    cols = [np.ones(len(d)) * 0 + 1] if len(windows) == 1 else [(d["window"] == w).astype(float).values for w in windows]
    X = np.column_stack(cols + [z(d["lnatr"]).values, z(d["lnx"]).values])
    b, se = ols_hc1(d["R"].values, X)
    return {"n": len(d), "atr_level": (b[-2], se[-2], b[-2] / se[-2]), "stop_mult": (b[-1], se[-1], b[-1] / se[-1]),
            "corr_lnatr_lnx": float(np.corrcoef(d["lnatr"], d["lnx"])[0, 1])}


def show_dec(tag, dc):
    if dc:
        a, x = dc["atr_level"], dc["stop_mult"]
        print(f"  {tag:<24} n={dc['n']:>4}  ATR-level slope {a[0]:>+6.3f} (t {a[2]:>+5.2f})   "
              f"stop/ATR slope {x[0]:>+6.3f} (t {x[2]:>+5.2f})   corr {dc['corr_lnatr_lnx']:+.2f}")


def mode_stats(args) -> int:
    rows = load_rows()
    have = {r["window"] for r in rows}
    windows = [w for w in TRAIN + (VAL, LIVE) if w in have]
    for arm in ("DL", "C0"):
        name = "P0 = DLxEP (deployed parity)" if arm == "DL" else "C0xEP (no brake, context)"
        print(f"\n################ BOOK {name}")
        for w in windows:
            rs = pick(rows, arm, w)
            print(f"\n=== {w} all: " + fmt("", bstats(rs)).strip())
            atrs = [r["atr"] for r in rs]
            print(f"    ATR at signal p10/med/p90 {np.quantile(atrs, .1):.2f}/{np.median(atrs):.2f}/"
                  f"{np.quantile(atrs, .9):.2f}; year-median stop$ {statistics.median(r['stop_dist'] for r in rs):.2f}")
            for cut, title in (("mult", "stop/ATR tertile"), ("dollar", "stop$/median tertile")):
                a, b, c, q1, q2 = tertiles(rs, keyfn(rs, cut))
                print(f"  -- {title} (thresholds {q1:.3f} / {q2:.3f})")
                print(fmt("T1 narrow", bstats(a)))
                print(fmt("T2", bstats(b)))
                print(fmt("T3 wide", bstats(c)))
                d, se, t = welch(c, a)
                print(f"     T3-T1 {d:+.3f}R  SE {se:.3f}  t {t:+.2f}")
            print("  -- binding state")
            st = {s: [r for r in rs if r["state"] == s] for s in ("floor", "mid", "cap")}
            for s, v in st.items():
                print(fmt(f"{s} ({100 * len(v) / len(rs):.0f}%)", bstats(v)))
            d, se, t = welch(st["floor"], st["mid"])
            print(f"     floor-mid {d:+.3f}R SE {se:.3f} t {t:+.2f}")
            d, se, t = welch(st["cap"], st["mid"])
            print(f"     cap-mid   {d:+.3f}R SE {se:.3f} t {t:+.2f}")

    print("\n################ POOLED TRAIN (y1+y2+y3) -- the live window is NEVER pooled in")
    for arm in ("DL", "C0"):
        rs = pick(rows, arm)
        rs = [r for r in rs if r["window"] in TRAIN]
        print(f"\n--- arm {arm} all: " + fmt("", bstats(rs)).strip())
        for cut in ("mult", "dollar"):
            t1, t3, per = cut_table(rows, arm, cut, TRAIN)
            mid = [r for w in TRAIN for r in tertiles(pick(rows, arm, w), keyfn(pick(rows, arm, w), cut))[1]]
            print(f"  cut {cut}")
            print(fmt("T1", bstats(t1)))
            print(fmt("T2", bstats(mid)))
            print(fmt("T3", bstats(t3)))
            d, se, t = welch(t3, t1)
            print(f"     pooled T3-T1 {d:+.3f}R SE {se:.3f} t {t:+.2f} | per year "
                  + "  ".join(f"{w[:2]} {per[w]['d']:+.3f} (t {per[w]['t']:+.2f})" for w in TRAIN))
        st = {s: [r for r in rs if r["state"] == s] for s in ("floor", "mid", "cap")}
        for s, v in st.items():
            print(fmt(f"{s} ({100 * len(v) / len(rs):.0f}%)", bstats(v)))
        d, se, t = welch(st["floor"], st["mid"])
        print(f"     floor-mid pooled {d:+.3f}R SE {se:.3f} t {t:+.2f} | per year " + "  ".join(
            "{} {:+.3f}".format(w[:2], welch([r for r in pick(rows, arm, w) if r["state"] == "floor"],
                                             [r for r in pick(rows, arm, w) if r["state"] == "mid"])[0]) for w in TRAIN))

    print("\n################ DECOMPOSITION: R ~ ATR-level + stop/ATR (HC1, window FE)")
    for arm in ("DL", "C0"):
        print(f" arm {arm}")
        rs = pick(rows, arm)
        show_dec("Train pooled", decomposition(rs, TRAIN))
        for w in windows:
            show_dec(w, decomposition(rs, (w,)))

    print("\n################ DECLARED DECISION RULE")
    v = decide(rows)
    for cut, r in v.items():
        print(f" {cut:<7} pooled T3-T1 {r['d']:+.3f} SE {r['se']:.3f} t {r['t']:+.2f} | per-year {r['signs']} "
              f"all>0 {r['all_pos']} | C0xEP {r['dC0']:+.3f} (t {r['tC0']:+.2f}) | heterogeneity Q {r['Q']:.2f} "
              f"p {r['Q_p']:.4f} | 95% CI [{r['d'] - 1.96 * r['se']:+.3f}, {r['d'] + 1.96 * r['se']:+.3f}] "
              f"| TRAIN-INTERESTING {r['interesting']}")
    print("\n################ RAW-DISTANCE CENSUS, P0: who could a higher floor or buffer even touch?")
    print(" A floor f moves a trade only if raw_mult < f. A buffer moves only non-capped trades.")
    for w in windows:
        rs = pick(rows, "DL", w)
        print(f" {w:<24} n={len(rs):>3} " + "  ".join(
            f"raw<{f:.1f}: {100 * sum(1 for r in rs if r['raw_mult'] < f) / len(rs):>4.1f}%" for f in (0.8, 1.0, 1.2, 1.4, 1.6))
            + f"  capped {100 * sum(1 for r in rs if r['state'] == 'cap') / len(rs):.1f}%")
    print(" Touched-by-floor-1.2 population (raw_mult < 1.2) vs the rest, avgR at TODAY's stop. EXPLORATORY: it")
    print(" says nothing about what these trades would earn at a wider stop.")
    for w in windows:
        rs = pick(rows, "DL", w)
        lo, hi = [r for r in rs if r["raw_mult"] < 1.2], [r for r in rs if r["raw_mult"] >= 1.2]
        d, se, t = welch(lo, hi)
        print(fmt(w[:10], bstats(lo)) + f" | vs rest {d:+.3f} (t {t:+.2f})")

    n1 = len([r for r in pick(rows, "DL") if r["window"] in TRAIN]) / 3
    sd = statistics.stdev(r["R"] for r in pick(rows, "DL") if r["window"] in TRAIN)
    print(f" power: pooled tertile n~{n1:.0f}, SD(R) {sd:.2f}, SE(T3-T1) ~ {sd * math.sqrt(2 / n1):.3f}R; "
          f"owner's live gap 0.61R would be t ~ {0.61 / (sd * math.sqrt(2 / n1)):.1f}")
    return 0


# ------------------------------------------------------------ static arithmetic
def census(sig, floors_buffers, equities, base_f, base_b, sl_max):
    a = np.array([s["atr"] for s in sig])
    d0 = np.array([s["d0"] for s in sig])
    base = np.minimum(np.maximum(d0 + base_b * a, base_f * a), sl_max * a)
    for eq in equities:
        cap, risk = 0.015 * eq, 0.01 * eq
        print(f"  equity ${eq:.0f}: 1% stop ${risk:.2f}, 1.5% cap ${cap:.2f}, daily-limit 2% ${0.02 * eq:.0f}")
        for f, b in floors_buffers:
            st = np.minimum(np.maximum(d0 + b * a, f * a), sl_max * a)
            rej, rej0 = st > cap, base > cap
            over = (st > risk) & ~rej
            print(f"    floor {f:.1f} buf {b:.1f}: rejected {100 * rej.mean():>5.1f}% (new {100 * (rej & ~rej0).mean():>4.1f}pp)"
                  f"  fallback>1% {100 * over.mean():>5.1f}%  risk-lot {100 * (st <= risk).mean():>5.1f}%"
                  f"  stop moved {100 * (st != base).mean():>5.1f}%  med ${np.median(st):>5.2f}"
                  f"  mean ${st.mean():>5.2f}  SLs to daily limit {0.02 * eq / st.mean():.1f}")


def mode_arith(args) -> int:
    cfg = load_yaml_config("base")
    df = lp.load_frame()
    bt = lp.bt_cfg(cfg, "EP")
    rv_cfg, _, _, order = e22.build_cfgs(cfg)
    pivot = cfg["global"]["swing_pivot_bars"]
    atr_s = atr_fn(df["high"], df["low"], df["close"])
    e22.install_fast_path(df, pivot)
    try:
        run, _ = run_book(cfg, df, "DL", LIVE)
        sized = []
        for i, sz in sorted(run.sizing.items()):
            plan_dir = run.bar_log[i]["plan_dir"]
            g = geometry(df, i, plan_dir, atr_s, order, pivot)
            g.update(lot=sz["lot"], equity=sz["equity"])
            sized.append(g)
        allsig = []
        for i in df.index[(df["time"] >= lp.FIRST_DECISION_BAR) & (df["time"] <= lp.LAST_DECISION_BAR)]:
            i = int(i)
            dec, _ = evaluate_council(df, i, lp.SYMBOL, e22._SPEC, bull_threshold=cfg["council"]["bull_threshold"],
                                      bear_threshold=cfg["council"]["bear_threshold"],
                                      conflict_threshold=cfg["council"]["conflict_threshold"],
                                      pivot_bars=pivot, **order)
            if dec.direction is None or dec.order_plan is None:
                continue
            clk = SimulatedClock((pd.Timestamp(df["time"].iloc[i]) + pd.Timedelta(hours=1)).to_pydatetime())
            rv = check_risk_voice(symbol=lp.SYMBOL, order_plan=dec.order_plan, news_provider=bt.news_calendar,
                                  clock=clk, config=rv_cfg, **engine_mod._risk_voice_inputs(df, i))
            if not rv.vetoed:
                allsig.append(geometry(df, i, dec.direction, atr_s, order, pivot))
    finally:
        e22.uninstall_fast_path()

    print("STATIC ARITHMETIC on the LIVE window only. No trade simulated, no P&L at any cell.")
    print("Lots are 0.01, so stop$ = $ risk. Rejected := stop$ > 1.5% equity. Fallback := 1% < stop$ <= 1.5% equity.\n")
    a = np.array([s["atr"] for s in allsig])
    print(f"ATR at Council+RV signals p10/50/90 {np.quantile(a, .1):.2f}/{np.median(a):.2f}/{np.quantile(a, .9):.2f} "
          f"max {a.max():.2f}")
    grid = [(0.8, 0.2), (1.0, 0.2), (1.2, 0.2), (1.4, 0.2), (1.6, 0.2), (0.8, 0.1), (0.8, 0.3), (0.8, 0.4)]
    bm, bb, sm = order["sl_min_atr"], order["sl_buffer_atr"], order["sl_max_atr"]
    none = sum(1 for s in sized if s["lot"] is None)
    print(f"\nPOP A, signals that reached the sizer in the P0 book: n={len(sized)}, of which P0 itself rejected "
          f"{none} at its own running equity")
    census(sized, grid, (3750.0, 3000.0), bm, bb, sm)
    print(f"\nPOP B, every Council+RV signal bar in the window (ignores slot/Shield/breaker): n={len(allsig)}")
    census(allsig, grid, (3750.0, 3000.0), bm, bb, sm)
    return 0


def mode_real(args) -> int:
    """The owner's real trades. Reads a COPY of a nightly backup, never the
    original and never the VPS. stop$ is recovered as net/R/(100*lot), which is
    how the live-parity harness recovers it (the journal has no stop column)."""
    con = sqlite3.connect(f"file:{Path(args.journal).as_posix()}?mode=ro", uri=True)
    t = pd.read_sql("select * from trade_records where exit_time is not null order by id", con)
    con.close()
    df = lp.load_frame()
    a = atr_fn(df["high"], df["low"], df["close"])
    times = df["time"]
    rows = []
    for _, x in t.iterrows():
        et = pd.Timestamp(x["entry_time"])
        k = int(times.searchsorted(et.floor("h")))
        has = 1 <= k < len(df)
        stop = float(x["net_pnl"]) / float(x["r_multiple"]) / (lp.POINT_VALUE * float(x["lot_size"]))
        rows.append({"id": int(x["id"]), "R": float(x["r_multiple"]), "net": float(x["net_pnl"]), "stop_dist": stop,
                     "lot": float(x["lot_size"]), "cost": float(x["cost"]), "exit_reason": x["exit_reason"],
                     "entry": et, "atr": float(a.iloc[k - 1]) if has else float("nan"),
                     "stop_mult": stop / float(a.iloc[k - 1]) if has else float("nan")})

    def show(title, rs, cut="dollar"):
        key = (lambda r: r["stop_dist"]) if cut == "dollar" else (lambda r: r["stop_mult"])
        x, y, z, q1, q2 = tertiles(rs, key)
        print(f"\n{title} (n={len(rs)}, thresholds {q1:.2f} / {q2:.2f})")
        print(fmt("T1 narrow", bstats(x)))
        print(fmt("T2", bstats(y)))
        print(fmt("T3 wide", bstats(z)))
        d, se, tt = welch(z, x)
        print(f"     T3-T1 {d:+.3f}R SE {se:.3f} t {tt:+.2f}")
        return x, y, z

    print(f"Journal copy: {args.journal}; {len(rows)} closed trades, ids {rows[0]['id']}-{rows[-1]['id']}, "
          f"entries {rows[0]['entry']} -> {rows[-1]['entry']}; net ${sum(r['net'] for r in rows):.2f}")
    x, y, z = show("REAL TRADES, stop PRICE distance in $, tertile", rows)
    risk = [dict(r, stop_dist=abs(r["net"] / r["R"])) for r in rows]
    show("OWNER'S CUT as he most likely computed it: $ RISK (= |net/R|, so lot 0.02/0.03 trades scale up), tertile", risk)
    print(" Stability of T3-T1 on the real trades (the hypothesis-generating sample):")
    for label, k in (("drop T3's best 1", 1), ("drop T3's best 2", 2), ("drop T3's best 3", 3)):
        ids = {r["id"] for r in sorted(z, key=lambda r: -r["R"])[:k]}
        zz = [r for r in z if r["id"] not in ids]
        d, se, tt = welch(zz, x)
        print(f"   {label}: avgR T3 {statistics.mean(r['R'] for r in zz):+.3f}, T3-T1 {d:+.3f} (t {tt:+.2f})")
    show("SAME CUT, real trades inside the P0 window only (ids <= 62)", [r for r in rows if r["id"] <= 62])
    print(f"\nStop/ATR on real trades with an H1 bar available (data ends {times.iloc[-1]}):")
    w = [r for r in rows if not math.isnan(r["stop_mult"])]
    m = np.array([r["stop_mult"] for r in w])
    print(f" n={len(w)}, excluded {len(rows) - len(w)}; stop/ATR min {m.min():.3f} med {np.median(m):.3f} max {m.max():.3f}; "
          f"at cap(+-0.02) {(np.abs(m - 2.5) < 0.02).sum()}, at floor(+-0.02) {(np.abs(m - 0.8) < 0.02).sum()}")
    q = [dict(r, stop_mult=2.5 if abs(r["stop_mult"] - 2.5) < 0.02 else r["stop_mult"]) for r in w]
    show("stop/ATR cut, real trades (values within 0.02 of 2.5 snapped to the cap)", q, "mult")
    t1 = [r for r in q if r["stop_mult"] <= np.quantile(m, 1 / 3)]
    rest = [r for r in q if r["stop_mult"] > np.quantile(m, 1 / 3)]
    dd, se, tt = welch(rest, t1)
    print(fmt("T1 narrow", bstats(t1)))
    print(fmt("rest", bstats(rest)))
    print(f"     rest-T1 {dd:+.3f}R SE {se:.3f} t {tt:+.2f}  (T3 above is n=1: recovered stops are not exact, so "
          "the atom rule does not apply on real trades)")
    d = pd.DataFrame(q).assign(window="real")
    show_dec("real trades decomposition", decomposition(d.to_dict("records"), ("real",)))
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mode", required=True, choices=["books", "stats", "arith", "real"])
    p.add_argument("--which", default="train", choices=["train", "live", "val"])
    p.add_argument("--journal", help="--mode real: path to a COPY of a nightly journal backup")
    args = p.parse_args()
    return {"books": mode_books, "stats": mode_stats, "arith": mode_arith, "real": mode_real}[args.mode](args)


if __name__ == "__main__":
    sys.exit(main())
