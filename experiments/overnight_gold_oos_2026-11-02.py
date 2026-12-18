#!/usr/bin/env python3
"""EXP-036 gold overnight long, one-shot out-of-sample test.

Pre-registration: experiments/overnight_gold_oos_2026-11-02.prereg.md (hash pinned below).

Modes
  --reproduce  Train only. Rows at or after 2019-08-15 never leave the reader. Confirms the
               2026-11-01 numbers, then runs the whole gate/report code on Train as a dry run.
               Exits non-zero if any number is off by more than rounding.
  --oos        THE ONE SHOT, window 2019-08-15 -> 2024-07-21. Refuses if the prereg is missing,
               if its hash or the data hash differs, or if an output file already exists.
               The results file is claimed before any data is loaded, so a crash cannot be
               quietly retried: a human must read it and decide.

Run:  py -3.12 -W ignore experiments/overnight_gold_oos_2026-11-02.py --reproduce

The equity method copies overnight_train.py (2026-11-01) line for line, and buy-and-hold copies
overnight_gold_train_2026-11-01.py. Do not "improve" either: Train is the reference.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.dataset as ds

HERE = Path(__file__).resolve().parent
PARQUET = Path(r"D:\ForexTrade\data\processed\XAUUSD_15min_long.parquet")
PARQUET_SHA256 = "f405cd5f734341216676f50188d4e5994167729ff5de22e273dae8d29250b426"
PREREG = HERE / "overnight_gold_oos_2026-11-02.prereg.md"
PREREG_SHA256 = "377e790733157e2160e043a8bbc38510881f7d7241647dc764e984f9146fa916"
OUT_MD = HERE / "overnight_gold_oos_2026-11-02.md"
OUT_CSV = HERE / "overnight_gold_oos_2026-11-02_nights.csv"

OOS_START = pd.Timestamp("2019-08-15")  # naive = UTC, file convention
HARD_END = pd.Timestamp("2024-07-22")  # the brief's hard line, 00:00 UTC. Never read past it.
# AutoTrade's y4 starts 2024-07-22 00:00 on its SERVER clock, UTC+3 in July, i.e. 2024-07-21 21:00 UTC.
# The only bars between this and HARD_END are the 8 Sunday-evening bars. --oos stops here.
OOS_READ_END = pd.Timestamp("2024-07-21 21:00")
SEAM = pd.Timestamp("2022-04-28 22:00", tz="UTC")  # first MT5 bar; HistData before it
TOL = pd.Timedelta(minutes=30)
NY, LDN = "America/New_York", "Europe/London"

RT_BP = 0.875  # Valetax spread, one round trip, today's bp
SWAP_NIGHT_BP = 0.593  # -0.237 $/oz/night at $3,998
ALLIN_BP = 1.765  # RT + 0.593 * 6/4, Mon-Thu entries
IC_BP = 2.25
RULE1_BP = RT_BP * 2 + SWAP_NIGHT_BP * 6 / 4  # spread + one spread of slippage + swap, spec 5.2
SPREAD_USD = 0.35  # era-price stress, $/oz per night, non-gating (Amendment 1)
ALLIN_USD = 0.35 + 0.237 * 6 / 4  # 0.7055
BH_SWAP_PA = 0.0195  # EXP-118, gating for G3
BH_SWAP_PA_ALT = SWAP_NIGHT_BP / 1e4 * 365.25  # same 0.593 bp on every calendar night, non-gating
LEV_GOAL = 1.5

OOS_SLICES = [pd.Timestamp(x, tz="UTC") for x in
              ("2019-08-15", "2020-08-15", "2021-08-15", "2022-08-15", "2023-08-15", "2024-07-22")]
DRY_SLICES = [pd.Timestamp(x, tz="UTC") for x in
              ("2014-08-15", "2015-08-15", "2016-08-15", "2017-08-15", "2018-08-15", "2019-08-15")]

# (label, value, expected, decimals) checked by --reproduce. Sources: the caller's brief and
# experiments_log.md NOTE 2026-11-01.
TRAIN_EXPECT = {
    "n": 2097, "mean_bp": 4.70, "t": 5.16, "worst_pct": -2.15,
    "cagr_15x_0875": 11.8, "dd_15x_0875": -14.7,
    "cagr_15x_1765": 8.8, "dd_15x_1765": -17.9,
    "cagr_1x_225": 4.9, "dd_1x_225": -13.4,
}


# ---------------------------------------------------------------- guards
def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def die(msg: str) -> None:
    print("REFUSED: " + msg, file=sys.stderr)
    raise SystemExit(2)


def check_prereg(strict: bool) -> str:
    if not PREREG.exists():
        die(f"pre-registration missing: {PREREG}")
    got = sha256(PREREG)
    if PREREG_SHA256 == "UNFROZEN":
        if strict:
            die("PREREG_SHA256 is not pinned")
        print("WARNING: prereg hash not pinned yet (build stage only)")
    elif got != PREREG_SHA256:
        die(f"pre-registration hash differs: file {got}, pinned {PREREG_SHA256}")
    return got


def check_data() -> str:
    got = sha256(PARQUET)
    if got != PARQUET_SHA256:
        die(f"data file hash differs: file {got}, pinned {PARQUET_SHA256}")
    return got


def check_outputs_free() -> None:
    for p in (OUT_MD, OUT_CSV):
        if p.exists():
            die(f"output already exists, the one shot is spent or was started: {p}")


def claim_output(prereg_hash: str) -> None:
    """Create the results file exclusively BEFORE any data is read."""
    with open(OUT_MD, "x", encoding="utf-8") as f:
        f.write(f"# EXP-036 RUN STARTED {dt.datetime.now(dt.timezone.utc).isoformat()} prereg {prereg_hash}\n"
                "No results below this line means the run crashed. Do not delete and retry without "
                "the owner's review.\n")


def load_window(lo: pd.Timestamp | None, hi: pd.Timestamp) -> pd.DataFrame:
    assert hi <= HARD_END, "upper bound past the forbidden line"
    flt = ds.field("t") < hi.to_datetime64()
    if lo is not None:
        flt = flt & (ds.field("t") >= lo.to_datetime64())
    d = ds.dataset(str(PARQUET), format="parquet").to_table(columns=["t", "open", "close", "low"], filter=flt).to_pandas()
    d = d[d["t"] < HARD_END]  # second, independent cut
    assert d["t"].max() < hi and d["t"].max() < HARD_END, "forbidden rows present"
    if lo is not None:
        assert d["t"].min() >= lo
    d["t"] = pd.to_datetime(d["t"], utc=True)
    d = d.set_index("t").sort_index()
    assert d.index.is_unique
    return d


# ---------------------------------------------------------------- the rule and its reported cells
def at(day: pd.Timestamp, hours: float, tz: str) -> pd.Timestamp:
    return (day.tz_localize(None) + pd.Timedelta(hours=hours)).tz_localize(tz).tz_convert("UTC")


def primary(day):
    return at(day, 16, NY), at(day, 32, LDN)


def s1(day):
    return day + pd.Timedelta(hours=20), day + pd.Timedelta(hours=30)


def s2(day):
    return at(day, 15, LDN), at(day, 34.5, LDN)


def s3(day):
    k = 3 if day.dayofweek == 4 else 1
    return at(day, 16, NY), at(day, 8 + 24 * k, LDN)


def day_leg(day):
    return at(day, 8, LDN), at(day, 16, NY)


def legs(o: pd.Series, fn, dow_max: int) -> pd.DataFrame:
    rows = []
    for day in pd.date_range(o.index.min().normalize(), o.index.max().normalize(), freq="D"):
        if day.dayofweek > dow_max:
            continue
        a, b = fn(day)
        ia = o.index.searchsorted(a)
        ib = o.index.searchsorted(b)
        if ia >= len(o) or ib >= len(o):
            continue
        if o.index[ia] - a > TOL or o.index[ib] - b > TOL:
            continue
        assert ib > ia
        rows.append((a, o.index[ia], o.index[ib], o.iloc[ia], o.iloc[ib], o.iloc[ib] / o.iloc[ia] - 1))
    return pd.DataFrame(rows, columns=["target", "entry_bar", "exit_bar", "entry_open", "exit_open", "gross"]).set_index("target")


# ---------------------------------------------------------------- statistics, copied methods
def tstat(x: pd.Series) -> float:
    return x.mean() / x.std() * len(x) ** .5


def equity(x: pd.Series, cost_bp, lev: float) -> dict:
    """overnight_train.py lines 26, 30, 31. cost_bp: a number, or a Series on x's index (era-price rows)."""
    yrs = (x.index[-1] - x.index[0]).days / 365.25
    r = (x - cost_bp / 1e4) * lev
    eq = (1 + r).cumprod()
    cagr = eq.iloc[-1] ** (1 / yrs) - 1
    dd = (eq / eq.cummax() - 1).min()
    return dict(cagr=cagr, dd=dd, vol=r.std() * (len(x) / yrs) ** .5, sharpe=r.mean() / r.std() * (len(x) / yrs) ** .5, yrs=yrs)


def buy_hold(d: pd.DataFrame, swap_pa: float) -> dict:
    """overnight_gold_train_2026-11-01.py lines 37-41: last close per UTC date, swap spread evenly per row."""
    c = d["close"].resample("1D").last().dropna()
    r = c.pct_change().fillna(0)
    yrs = (c.index[-1] - c.index[0]).days / 365.25
    rr = r - swap_pa / len(c) * yrs
    e = (1 + rr).cumprod()
    return dict(cagr=e.iloc[-1] ** (1 / yrs) - 1, dd=(e / e.cummax() - 1).min(),
                sharpe=rr.mean() / rr.std() * (len(c) / yrs) ** .5, rows=len(c), yrs=yrs)


def pf(x: np.ndarray) -> float:
    return x[x > 0].sum() / -x[x < 0].sum()


def auditor(x: pd.Series, cost_bp: float) -> dict:
    net = (x - cost_bp / 1e4).sort_values().values
    return dict(pf=pf(net), pf_ex5=pf(net[:-5]), net_ex5_bp=net[:-5].mean() * 1e4, n=len(net),
                dd_1x=equity(x, cost_bp, 1.0)["dd"], dd_15x=equity(x, cost_bp, LEV_GOAL)["dd"])


# ---------------------------------------------------------------- Amendment 1, non-gating
def night_lows(d: pd.DataFrame, prim: pd.DataFrame) -> np.ndarray:
    """Lowest M15 low from entry_bar up to, not including, exit_bar."""
    low = d["low"].values
    ia = d.index.searchsorted(pd.DatetimeIndex(prim["entry_bar"]))
    ib = d.index.searchsorted(pd.DatetimeIndex(prim["exit_bar"]))
    return np.array([low[a:b].min() for a, b in zip(ia, ib)])


def mtm_dd(prim: pd.DataFrame, cost_bp: float, lev: float) -> dict:
    """Night i trough = E(i-1) * (1 + lev * (low/entry_open - 1)), E(0) = 1. Compared with the peak of closed equity
    before that night. No cost inside the trough. Closed-equity DD is the equity() figure, and the worse of the two is kept."""
    x = prim["gross"]
    eq = (1 + (x - cost_bp / 1e4) * lev).cumprod().values
    before = np.r_[1.0, eq[:-1]]
    trough = before * (1 + lev * (prim["night_low"].values / prim["entry_open"].values - 1))
    rel = trough / np.maximum.accumulate(before) - 1
    i = int(np.argmin(rel))
    closed = equity(x, cost_bp, lev)["dd"]
    return dict(closed=closed, mtm=rel[i], worse=min(rel[i], closed), night=x.index[i])


def era_rows(prim: pd.DataFrame) -> list[dict]:
    out = []
    for lab, usd in (("spread only", SPREAD_USD), ("all-in", ALLIN_USD)):
        c = usd / prim["entry_open"] * 1e4
        for lev in (1.0, LEV_GOAL):
            out.append(dict(lab=lab, usd=usd, lev=lev, mean_bp=c.mean(), **equity(prim["gross"], c, lev)))
    return out


# ---------------------------------------------------------------- gates and verdict
def verdict(g: dict) -> str:
    """g holds booleans G1..G5, GA, GB. Fixed by the pre-registration."""
    if not g["G1"]:
        return "CLOSED"
    if not all(g[k] for k in ("G2", "G3", "G4", "G5")):
        return "effect not confirmed"
    if not g["GB"]:
        return "effect confirmed, goal not met"
    if not g["GA"]:
        return "effect confirmed, goal met only with zero swap"
    return "effect confirmed, goal met even with swap"


def evaluate(d: pd.DataFrame, slices: list[pd.Timestamp]) -> dict:
    o = d["open"]
    prim = legs(o, primary, 3)
    prim["night_low"] = night_lows(d, prim)
    x = prim["gross"]
    cells = {
        "primary 16:00 NY -> 08:00 London, Mon-Thu": (x, ALLIN_BP),
        "S1 20:00 -> 06:00 UTC fixed, Mon-Thu": (legs(o, s1, 3)["gross"], ALLIN_BP),
        "S2 15:00 London -> 10:30 London next day, Mon-Thu": (legs(o, s2, 3)["gross"], ALLIN_BP),
        "S3 primary including Fri -> Mon": (legs(o, s3, 4)["gross"], RT_BP + SWAP_NIGHT_BP * 7 / 5),
        "C day leg 08:00 London -> 16:00 NY same date, Mon-Fri": (legs(o, day_leg, 4)["gross"], RT_BP),
    }
    gross_bp = x.mean() * 1e4
    t = tstat(x)
    sl = []
    for i in range(len(slices) - 1):
        q = x[(x.index >= slices[i]) & (x.index < slices[i + 1])]
        sl.append(dict(lo=slices[i], hi=slices[i + 1], n=len(q), bp=q.mean() * 1e4, t=tstat(q), sum_bp=q.sum() * 1e4))
    ex5 = x.sort_values().iloc[:-5].mean() * 1e4
    on = equity(x, ALLIN_BP, 1.0)
    bh = buy_hold(d, BH_SWAP_PA)
    goal_a = equity(x, ALLIN_BP, LEV_GOAL)
    goal_b = equity(x, RT_BP, LEV_GOAL)
    meets = lambda e: e["cagr"] >= .08 and abs(e["dd"]) <= .15
    g = dict(
        G1=bool(gross_bp >= 1.75 and t >= 2.0),
        G2=bool(gross_bp - ALLIN_BP > 0),
        G3=bool(on["sharpe"] > bh["sharpe"]),
        G4=bool(sum(s["bp"] > ALLIN_BP for s in sl) >= 3),
        G5=bool(ex5 >= RT_BP),
        GA=bool(meets(goal_a)),
        GB=bool(meets(goal_b)),
    )
    slip = equity(x, RULE1_BP, LEV_GOAL)
    return dict(prim=prim, x=x, cells=cells, gross_bp=gross_bp, t=t, sl=sl, ex5=ex5, on=on, bh=bh,
                slip=slip, slip_ok=bool(meets(slip)), era=era_rows(prim), mtm=[mtm_dd(prim, c, LEV_GOAL) for c in (RT_BP, ALLIN_BP)],
                bh_alt=buy_hold(d, BH_SWAP_PA_ALT), bh_noswap=buy_hold(d, 0.0), goal_a=goal_a, goal_b=goal_b, g=g,
                verdict=verdict(g), rows=len(d), first=d.index[0], last=d.index[-1])


def yn(v: bool) -> str:
    return "PASS" if v else "FAIL"


def render(r: dict, title: str, hashes: dict) -> str:
    x, g = r["x"], r["g"]
    L = [f"# {title}", "",
         f"prereg sha256 {hashes['prereg']}", f"data sha256 {hashes['data']}", f"harness sha256 {hashes['harness']}",
         f"run at {dt.datetime.now(dt.timezone.utc).isoformat()}",
         f"bars {r['rows']:,}, first {r['first']}, last {r['last']}",
         f"nights {len(x)}, first entry {x.index[0]}, last entry {x.index[-1]}", "",
         f"## Verdict: {r['verdict']}",
         f"Non-gating: 1.5x at {RULE1_BP:.4f} bp (spread + 1 spread slippage + swap) {'WOULD' if r['slip_ok'] else 'WOULD NOT'} reach CAGR >= 8% and maxDD <= 15%: "
         f"{r['slip']['cagr']*100:+.2f}%/yr, DD {r['slip']['dd']*100:.2f}%. The verdict above is not net of slippage.",
         "G6 NOT RUN: no on-disk bid/ask inside the window. Execution unverified; this caps the verdict and cannot lift it.", "",
         "## Gating cells, primary only", "| gate | definition | value | result |", "|---|---|---|---|",
         f"| G1 | gross mean >= 1.75 bp AND t >= 2.0 | {r['gross_bp']:+.3f} bp, t {r['t']:.3f} | {yn(g['G1'])} |",
         f"| G2 | net mean > 0 at {ALLIN_BP} bp | {r['gross_bp'] - ALLIN_BP:+.3f} bp | {yn(g['G2'])} |",
         f"| G3 | overnight net Sharpe > B&H net Sharpe | {r['on']['sharpe']:.3f} vs {r['bh']['sharpe']:.3f} | {yn(g['G3'])} |",
         f"| G4 | gross > {ALLIN_BP} bp in >= 3 of 5 slices | {sum(s['bp'] > ALLIN_BP for s in r['sl'])} of 5 | {yn(g['G4'])} |",
         f"| G5 | gross without the 5 best nights >= {RT_BP} bp | {r['ex5']:+.3f} bp | {yn(g['G5'])} |",
         "| G6 | bid/ask execution check | NOT RUN | capped |",
         f"| GA | 1.5x at {ALLIN_BP} bp: CAGR >= 8%, maxDD <= 15% | {r['goal_a']['cagr']*100:+.2f}%/yr, DD {r['goal_a']['dd']*100:.2f}% | {yn(g['GA'])} |",
         f"| GB | 1.5x at {RT_BP} bp: CAGR >= 8%, maxDD <= 15% | {r['goal_b']['cagr']*100:+.2f}%/yr, DD {r['goal_b']['dd']*100:.2f}% | {yn(g['GB'])} |",
         "", "## Per-slice table, primary, gross", "| slice | n | mean bp | t | above 1.765 |", "|---|---|---|---|---|"]
    for s in r["sl"]:
        L.append(f"| {s['lo'].date()} -> {s['hi'].date()} | {s['n']} | {s['bp']:+.2f} | {s['t']:+.2f} | {s['bp'] > ALLIN_BP} |")
    L += ["", "## Reported, non-gating: notional and cost", "| notional | cost bp | CAGR | maxDD | vol | Sharpe |", "|---|---|---|---|---|---|"]
    for lev, c in ((1.0, RT_BP), (1.0, ALLIN_BP), (1.0, IC_BP), (1.0, RULE1_BP), (1.5, RT_BP), (1.5, ALLIN_BP), (1.5, IC_BP), (1.5, RULE1_BP)):
        e = equity(x, c, lev)
        L.append(f"| {lev}x | {c:g} | {e['cagr']*100:+.2f}% | {e['dd']*100:.2f}% | {e['vol']*100:.2f}% | {e['sharpe']:.3f} |")
    L += ["", "## Reported, non-gating: era-price cost, stress case",
          "Stress case, not the forward cost. The cost is dollar-fixed per oz, so it is larger in bp when gold was cheaper. The $0.237 swap is today's",
          "figure and would have differed by era. Forward cost at today's price is the bp column in the table above. This table cannot change any verdict.", "",
          "| cost | $/oz per night | notional | mean cost bp | CAGR | maxDD | Sharpe |", "|---|---|---|---|---|---|---|"]
    for e in r["era"]:
        L.append(f"| {e['lab']} | {e['usd']:g} | {e['lev']}x | {e['mean_bp']:.3f} | {e['cagr']*100:+.2f}% | {e['dd']*100:.2f}% | {e['sharpe']:.3f} |")
    L += ["", "## Reported, non-gating: mark-to-market drawdown at 1.5x",
          "Uses the lowest M15 low of each night. Gating DD stays the closed-equity figure. Bar lows are not cleaned and come from two feeds.", "",
          "| cost bp | closed-equity maxDD | MTM trough vs prior peak | worse of the two | night of MTM trough |", "|---|---|---|---|---|"]
    for c, m in zip((RT_BP, ALLIN_BP), r["mtm"]):
        L.append(f"| {c:g} | {m['closed']*100:.2f}% | {m['mtm']*100:.2f}% | {m['worse']*100:.2f}% | {m['night']} |")
    L += ["", "## Reported, non-gating: other cells", "| cell | n | gross bp | sd bp | t | cost bp | net bp |", "|---|---|---|---|---|---|---|"]
    for k, (q, c) in r["cells"].items():
        L.append(f"| {k} | {len(q)} | {q.mean()*1e4:+.3f} | {q.std()*1e4:.2f} | {tstat(q):+.3f} | {c:.3f} | {q.mean()*1e4 - c:+.3f} |")
    bh, ba, bn = r["bh"], r["bh_alt"], r["bh_noswap"]
    L += ["", "## Buy-and-hold, same window", "| swap treatment | CAGR | maxDD | Sharpe |", "|---|---|---|---|",
          f"| 1.95%/yr (gating, G3) | {bh['cagr']*100:+.2f}% | {bh['dd']*100:.2f}% | {bh['sharpe']:.3f} |",
          f"| {BH_SWAP_PA_ALT*100:.3f}%/yr (0.593 bp every calendar night, non-gating) | {ba['cagr']*100:+.2f}% | {ba['dd']*100:.2f}% | {ba['sharpe']:.3f} |",
          f"| none (non-gating) | {bn['cagr']*100:+.2f}% | {bn['dd']*100:.2f}% | {bn['sharpe']:.3f} |",
          "", "## Tail",
          f"worst night {x.min()*100:+.2f}%, at 1.5x {x.min()*LEV_GOAL*100:+.2f}%, date {x.idxmin()}",
          f"best night {x.max()*100:+.2f}%, nights worse than -1%: {int((x < -.01).sum())}, worse than -2%: {int((x < -.02).sum())}",
          f"nights by entry feed: HistData {int((r['prim']['entry_bar'] < SEAM).sum())}, MT5 {int((r['prim']['entry_bar'] >= SEAM).sum())}",
          "", "## Auditor gates, reported exactly, never modified",
          "AutoTrade config/base.yaml auditor.promotion and ForexTrade config/rules_gold.yaml auditor. R is undefined without a stop,",
          "so avgR >= 0.15 is not evaluable and counts as not passed. PF was expected to fail 1.30 before this run.", "",
          "| cost bp | n | PF | PF ex-top-5 | net ex-top-5 bp | maxDD 1x | maxDD 1.5x |", "|---|---|---|---|---|---|---|"]
    for c in (RULE1_BP, ALLIN_BP):
        a = auditor(x, c)
        L.append(f"| {c:.4f} | {a['n']} | {a['pf']:.3f} | {a['pf_ex5']:.3f} | {a['net_ex5_bp']:+.3f} | {a['dd_1x']*100:.2f}% | {a['dd_15x']*100:.2f}% |")
    a = auditor(x, RULE1_BP)
    L += ["",
          f"At the spec 5.2 cost ({RULE1_BP:.4f} bp, spread + 1 spread slippage + swap):",
          f"- AutoTrade: PF >= 1.30 {yn(a['pf'] >= 1.30)}; maxDD <= 15% at 1.5x {yn(abs(a['dd_15x']) <= .15)}; trades >= 200 {yn(a['n'] >= 200)}; PF ex-top-5 >= 1.0 {yn(a['pf_ex5'] >= 1.0)}",
          f"- ForexTrade: n >= 100 {yn(a['n'] >= 100)}; PF >= 1.30 {yn(a['pf'] >= 1.30)}; maxDD <= 15% at 1.5x {yn(abs(a['dd_15x']) <= .15)}; top-5-removed PF >= 1.10 {yn(a['pf_ex5'] >= 1.10)}; avgR >= 0.15 NOT EVALUABLE",
          "A pass above with an Auditor fail reads: not promotable under current gates."]
    return "\n".join(L) + "\n"


def nights_csv(r: dict) -> pd.DataFrame:
    p = r["prim"].copy()
    p["gross_bp"] = p["gross"] * 1e4
    p["feed_entry"] = np.where(p["entry_bar"] < SEAM, "histdata", "mt5")
    p["feed_exit"] = np.where(p["exit_bar"] < SEAM, "histdata", "mt5")
    edges = OOS_SLICES
    p["slice"] = np.searchsorted(pd.DatetimeIndex(edges).asi8, p.index.asi8, side="right")
    return p.drop(columns=["gross"])


# ---------------------------------------------------------------- modes
def reproduce() -> int:
    prereg = check_prereg(strict=False)
    data = check_data()
    d = load_window(None, OOS_START)
    assert d.index.max() < pd.Timestamp("2019-08-15", tz="UTC")
    x = legs(d["open"], primary, 3)["gross"]
    a, b, c = equity(x, .875, 1.5), equity(x, 1.765, 1.5), equity(x, 2.25, 1.0)
    got = {
        "n": len(x), "mean_bp": x.mean() * 1e4, "t": tstat(x), "worst_pct": x.min() * 100,
        "cagr_15x_0875": a["cagr"] * 100, "dd_15x_0875": a["dd"] * 100,
        "cagr_15x_1765": b["cagr"] * 100, "dd_15x_1765": b["dd"] * 100,
        "cagr_1x_225": c["cagr"] * 100, "dd_1x_225": c["dd"] * 100,
    }
    bad = 0
    print(f"TRAIN bars {len(d):,}, {d.index.min()} -> {d.index.max()}")
    print(f"{'item':16s} {'expected':>10s} {'got':>12s}  match")
    for k, want in TRAIN_EXPECT.items():
        dec = 0 if k == "n" else (2 if k in ("mean_bp", "t", "worst_pct") else 1)
        ok = round(got[k], dec) == round(want, dec)
        bad += not ok
        print(f"{k:16s} {want:10.2f} {got[k]:12.4f}  {'yes' if ok else 'NO'}")
    print(f"sd bp {x.std()*1e4:.3f} | nights/yr {len(x)/equity(x,0,1)['yrs']:.1f}")
    if bad:
        print(f"REPRODUCTION FAILED on {bad} item(s). STOP.", file=sys.stderr)
        return 1
    print("REPRODUCTION OK. Dry run of the gate/report code follows, on Train slices 2014-08 -> 2019-08. NOT A RESULT.\n")
    r = evaluate(d, DRY_SLICES)
    harness = sha256(Path(__file__))
    print(render(r, "EXP-036 DRY RUN ON TRAIN, code check only, not a result", dict(prereg=prereg, data=data, harness=harness)))
    buf = io.StringIO()
    nights_csv(r).to_csv(buf)  # the same call --oos makes, to memory
    print("nights_csv columns:", list(nights_csv(r).columns), "| rows written to memory:", len(buf.getvalue().splitlines()) - 1)
    return 0


def oos() -> int:
    prereg = check_prereg(strict=True)
    check_outputs_free()
    data = check_data()
    claim_output(prereg)
    d = load_window(OOS_START, OOS_READ_END)
    assert d.index.max() < pd.Timestamp("2024-07-21 21:00", tz="UTC") and d.index.min() >= pd.Timestamp("2019-08-15", tz="UTC")
    r = evaluate(d, OOS_SLICES)
    prim = r["prim"]
    assert prim.index.min() >= pd.Timestamp("2019-08-15", tz="UTC")
    assert prim.index.max() < pd.Timestamp("2024-07-22", tz="UTC") and prim["exit_bar"].max() < pd.Timestamp("2024-07-22", tz="UTC")
    text = render(r, "EXP-036 RESULTS, gold overnight long, one shot, 2019-08-15 -> 2024-07-21",
                  dict(prereg=prereg, data=data, harness=sha256(Path(__file__))))
    with open(OUT_CSV, "x", encoding="utf-8", newline="") as f:
        nights_csv(r).to_csv(f)
    OUT_MD.write_text(text, encoding="utf-8")
    print(text)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    m = ap.add_mutually_exclusive_group(required=True)
    m.add_argument("--reproduce", action="store_true")
    m.add_argument("--oos", action="store_true")
    a = ap.parse_args()
    return reproduce() if a.reproduce else oos()


if __name__ == "__main__":
    raise SystemExit(main())
