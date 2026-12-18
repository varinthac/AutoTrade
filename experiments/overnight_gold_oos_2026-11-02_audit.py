#!/usr/bin/env python3
"""EXP-036 Stage 1 data audit. TIMESTAMPS, has_spread AND FILE METADATA ONLY.

No price column (open/high/low/close) and no spread_oz is ever loaded here: the
reader below names only `t` and `has_spread`. Rows at or after 2024-07-22
00:00 UTC are removed by the reader itself, then asserted absent.

Run: py -3.12 -W ignore experiments/overnight_gold_oos_2026-11-02_audit.py
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.dataset as ds
import pyarrow.parquet as pq

P = Path(r"D:\ForexTrade\data\processed\XAUUSD_15min_long.parquet")
BK_CLOCK = Path(r"D:\ForexTrade\data\processed_pre_clockfix_20261004\XAUUSD_15min_long.parquet")
BK_SPREAD = Path(r"D:\ForexTrade\data\processed_backup_long_spread005_20261005\XAUUSD_15min_long.parquet")
HARD_END = pd.Timestamp("2024-07-22")  # naive = UTC by file convention
OOS_START = pd.Timestamp("2019-08-15")
COLS = ["t", "has_spread"]


def load(path: Path) -> pd.DataFrame:
    flt = ds.field("t") < HARD_END.to_datetime64()
    d = ds.dataset(str(path), format="parquet").to_table(columns=COLS, filter=flt).to_pandas()
    assert list(d.columns) == COLS
    assert d["t"].max() < HARD_END, "forbidden rows present"
    d = d.sort_values("t").reset_index(drop=True)
    d["u"] = pd.to_datetime(d["t"], utc=True)
    return d


def offs(ts: pd.Series, tz: str, hours: int) -> np.ndarray:
    loc = pd.DatetimeIndex(ts).tz_convert(tz)
    return np.array([x.utcoffset() == pd.Timedelta(hours=hours) for x in loc])


def nyh(ts: pd.Series) -> pd.Series:
    loc = pd.DatetimeIndex(ts).tz_convert("America/New_York")
    return pd.Series(loc.hour + loc.minute / 60, index=ts.index)


def session_table(frame: pd.DataFrame, title: str) -> None:
    print(title)
    for y, g in frame.groupby("y"):
        m = g["ny"].round(2).mode().iloc[0]
        su = g[g["usdst"]]["hhmm"].mode()
        wi = g[~g["usdst"]]["hhmm"].mode()
        s = su.iloc[0] if len(su) else float("nan")
        w = wi.iloc[0] if len(wi) else float("nan")
        print(f"  {y} n {len(g):3d} NY mode {m:5.2f} ({(g['ny'].round(2) == m).mean():4.0%}) UTC US-summer {s:5.2f} US-winter {w:5.2f}")


def main() -> None:
    pf = pq.ParquetFile(P)
    print("clock_convention:", pf.schema_arrow.metadata.get(b"clock_convention"))
    print("sha256:", hashlib.sha256(P.read_bytes()).hexdigest())
    print("file rows total (footer):", pf.metadata.num_rows)
    d = load(P)
    print("rows < 2024-07-22:", len(d), "| max t:", d["t"].max(), "| duplicates:", int(d["t"].duplicated().sum()),
          "| off-grid:", int(((d["u"].dt.minute % 15) != 0).sum()))

    # ---- source seam
    hs = d["has_spread"]
    first_true = d.loc[hs, "t"].min()
    print("\nSEAM first has_spread=True:", first_true, "| last has_spread=False:", d.loc[~hs, "t"].max(),
          "| False rows after first True:", int((~hs & (d["t"] >= first_true)).sum()))
    print("gap across seam:", d.loc[hs, "u"].iloc[0] - d.loc[d["t"] < first_true, "u"].iloc[-1])

    # ---- per-year counts
    d["y"] = d["u"].dt.year
    tab = d.groupby("y").agg(bars=("t", "size"), spread_share=("has_spread", "mean"))
    print("\nBARS PER YEAR\n", tab.round(3).to_string())

    # ---- weekly session open/close
    dt = d["u"].diff()
    wk = dt > pd.Timedelta(hours=24)
    o = pd.DataFrame({"u": d.loc[wk, "u"].values})
    o["u"] = pd.to_datetime(o["u"], utc=True)
    c = pd.DataFrame({"u": d["u"].shift(1)[wk].values})
    c["u"] = pd.to_datetime(c["u"], utc=True)
    for fr in (o, c):
        fr["dow"] = fr["u"].dt.dayofweek
        fr["hhmm"] = fr["u"].dt.hour + fr["u"].dt.minute / 60
        fr["usdst"] = offs(fr["u"], "America/New_York", -4)
        fr["ny"] = nyh(fr["u"])
        fr["y"] = fr["u"].dt.year
    print("\nweekly closures >24h found:", len(o), "| opens by dow:", o["dow"].value_counts().sort_index().to_dict(),
          "| closes by dow:", c["dow"].value_counts().sort_index().to_dict())
    session_table(o[o["dow"] == 6], "WEEK OPEN, Sunday first bar: modal NY-local hour per year, modal UTC hour by US DST state")
    session_table(c[c["dow"] == 4], "WEEK CLOSE, Friday last bar: modal NY-local hour per year, modal UTC hour by US DST state")

    # ---- daily maintenance gap: a clock marker with ~200 obs/yr
    g = pd.DataFrame({"end": d["u"], "gap": dt})
    g = g[(g["gap"] >= pd.Timedelta(minutes=30)) & (g["gap"] <= pd.Timedelta(hours=12))].copy()
    g["start"] = g["end"] - g["gap"] + pd.Timedelta(minutes=15)
    g = g[g["start"].dt.dayofweek <= 3].copy()
    g["ny"] = nyh(g["start"])
    g["y"] = g["start"].dt.year
    g["us"] = offs(g["start"], "America/New_York", -4)
    g["uk"] = offs(g["start"], "Europe/London", 1)
    g["mm"] = g["us"] != g["uk"]
    print("\nDAILY GAP START (first missing bar, Mon-Thu) in NY local time, modal per year")
    for y, q in g.groupby("y"):
        parts = []
        for lab, sub in (("summer", q[q["us"] & ~q["mm"]]), ("winter", q[~q["us"] & ~q["mm"]]), ("mismatch", q[q["mm"]])):
            if len(sub):
                m = sub["ny"].mode().iloc[0]
                parts.append(f"{lab} n {len(sub):3d} mode {m:5.2f} ({(sub['ny'] == m).mean():4.0%})")
            else:
                parts.append(f"{lab} n 0")
        print(f"  {y} " + " | ".join(parts))

    # ---- night census for the locked rule
    ti = d["u"]
    utc_start = pd.Timestamp("2019-08-15", tz="UTC")
    utc_end = pd.Timestamp("2024-07-22", tz="UTC")
    lim = pd.Timedelta(minutes=30)
    for lab, lo, hi in (("TRAIN", ti.min(), utc_start), ("OOS", utc_start, utc_end)):
        idx = pd.DatetimeIndex(ti[(ti >= lo) & (ti < hi)])
        rows = []
        for day in pd.date_range(idx.min().normalize(), idx.max().normalize(), freq="D"):
            if day.dayofweek > 3:
                continue
            a = (day.tz_localize(None) + pd.Timedelta(hours=16)).tz_localize("America/New_York").tz_convert("UTC")
            b = (day.tz_localize(None) + pd.Timedelta(hours=32)).tz_localize("Europe/London").tz_convert("UTC")
            ia, ib = idx.searchsorted(a), idx.searchsorted(b)
            rows.append(dict(day=day, a=a, b=b,
                             ea=(idx[ia] - a) if ia < len(idx) else pd.NaT,
                             eb=(idx[ib] - b) if ib < len(idx) else pd.NaT))
        n = pd.DataFrame(rows)
        ok_a = n["ea"].notna() & (n["ea"] <= lim)
        ok_b = n["eb"].notna() & (n["eb"] <= lim)
        ok = ok_a & ok_b
        print(f"\nNIGHT CENSUS {lab}: Mon-Thu calendar nights {len(n)} | qualify {int(ok.sum())} | dropped {int((~ok).sum())} "
              f"(entry miss {int((~ok_a).sum())}, exit miss {int((~ok_b).sum())}, both {int((~ok_a & ~ok_b).sum())})")
        print("  entry offset min:", (n.loc[ok, "ea"].dt.total_seconds() / 60).value_counts().sort_index().to_dict(),
              "| exit offset min:", (n.loc[ok, "eb"].dt.total_seconds() / 60).value_counts().sort_index().to_dict())
        print("  per year qualifying:", n.loc[ok].groupby(n.loc[ok, "day"].dt.year).size().to_dict())
        if lab != "OOS":
            continue
        print("  dropped nights:")
        for i, r in n.loc[~ok].iterrows():
            why = "both" if (not ok_a[i] and not ok_b[i]) else ("entry" if not ok_a[i] else "exit")
            print(f"    {r['day'].date()} {r['day'].day_name()[:3]} {why}")
        sl = pd.to_datetime(["2019-08-15", "2020-08-15", "2021-08-15", "2022-08-15", "2023-08-15", "2024-07-22"], utc=True)
        print("  G4 slice qualifying nights:", [int(((n.loc[ok, "a"] >= sl[i]) & (n.loc[ok, "a"] < sl[i + 1])).sum()) for i in range(5)],
              "| slice days:", [(sl[i + 1] - sl[i]).days for i in range(5)])
        fts = pd.Timestamp(first_true, tz="UTC")
        st = n[ok & (n["a"] < fts) & (n["b"] >= fts - pd.Timedelta(minutes=15))]
        print("  nights straddling the source seam:", [(str(x.a), str(x.b)) for x in st.itertuples()])
        print("  first/last qualifying entry:", n.loc[ok, "a"].min(), n.loc[ok, "a"].max(),
              "| last exit bar:", (n.loc[ok, "b"] + n.loc[ok, "eb"]).max())
        print("  qualifying nights with MT5 entry:", int((n.loc[ok, "a"] >= fts).sum()), "of", int(ok.sum()))

    # ---- backups, timestamps + flag only
    print("\nBACKUPS (timestamps + has_spread only)")
    cur_all = set(d["t"].astype("int64"))
    cur_oos = set(d.loc[d["t"] >= OOS_START, "t"].astype("int64"))
    for lab, p in (("pre_clockfix_20261004", BK_CLOCK), ("spread005_20261005", BK_SPREAD)):
        b = load(p)
        bk_all = set(b["t"].astype("int64"))
        bk_oos = set(b.loc[b["t"] >= OOS_START, "t"].astype("int64"))
        print(f"  {lab}: rows<cut {len(b)} | all current-only {len(cur_all - bk_all)} backup-only {len(bk_all - cur_all)} | "
              f"oos current-only {len(cur_oos - bk_oos)} backup-only {len(bk_oos - cur_oos)} | "
              f"first has_spread True {b.loc[b['has_spread'], 't'].min()}")


if __name__ == "__main__":
    main()
