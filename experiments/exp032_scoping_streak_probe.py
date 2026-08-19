"""EXPLORATORY SCOPING ONLY (Train + Val-as-reference read is NOT taken).

Question: how many 3-consecutive-loss halt EVENTS does the current adopted
config generate on Train, and how large is the naively-blocked population?
This decides whether an EXP is even feasible under rule 6 (n >= 100).

NOT a verdict, NOT pre-registered, selects nothing. Test year never loaded.
"""
import sys
from datetime import timedelta
from pathlib import Path

sys.path.insert(0, str(Path(r"D:\AutoTrade\experiments")))
sys.path.insert(0, str(Path(r"D:\AutoTrade\src")))

from autotrade.backtest.engine import run_backtest  # noqa: E402
from autotrade.common.config import load_yaml_config  # noqa: E402

import exp022_minlot_harness as e22  # noqa: E402
import exp027_entry_blackout_harness as e27  # noqa: E402
import exp031_structure_buffer_harness as e31  # noqa: E402

cfg = load_yaml_config("base")
bt_cfg = e31.build_cfg(cfg)
SPEC = e22._SPEC

HALT_HOURS = 24.0
MAXCL = 3


def streak_scan(trades, max_cl=MAXCL, halt_hours=HALT_HOURS):
    """Replay CircuitBreaker.record_trade_close semantics over a closed-trade
    list, in CLOSE-time order (live feeds closes, not entries)."""
    consec = 0
    halt_until = None
    events = []      # (trigger_close_time, halt_until)
    halted_windows = []
    for t in sorted(trades, key=lambda x: x.exit_time):
        if t.net_pnl < 0:
            consec += 1
            if consec >= max_cl:
                new_until = t.exit_time.to_pydatetime() + timedelta(hours=halt_hours)
                extending = halt_until is not None and halt_until > t.exit_time.to_pydatetime()
                halt_until = new_until
                events.append((t.exit_time, new_until, "extend" if extending else "new"))
                halted_windows.append((t.exit_time.to_pydatetime(), new_until))
        else:
            consec = 0
    # merge overlapping windows
    merged = []
    for a, b in sorted(halted_windows):
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return events, merged


all_train = []
for win in e27.TRAIN + e27.VAL:
    df = e27.load_window(win)
    e22.install_fast_path(df, bt_cfg.pivot_bars)
    try:
        trades = run_backtest(df, e27.SYMBOL, SPEC, bt_cfg)
    finally:
        e22.uninstall_fast_path()
    ev, merged = streak_scan(trades)
    blocked = [t for t in trades if any(a <= t.entry_time.to_pydatetime() < b for a, b in merged)]
    kept = [t for t in trades if t not in blocked]
    n_new = sum(1 for e in ev if e[2] == "new")
    tot_hours = sum((b - a).total_seconds() / 3600 for a, b in merged)
    span_hours = (df["time"].iloc[-1] - df["time"].iloc[0]).total_seconds() / 3600
    print(f"\n=== {win} ===")
    print(f"trades={len(trades)}  net={sum(t.net_pnl for t in trades):.2f}")
    print(f"halt TRIGGERS={len(ev)} (fresh={n_new}, extensions={len(ev)-n_new})  merged windows={len(merged)}")
    print(f"halted hours={tot_hours:.0f} of {span_hours:.0f} calendar h  ({tot_hours/span_hours*100:.1f}%)")
    print(f"naively BLOCKED trades={len(blocked)}  their net=${sum(t.net_pnl for t in blocked):.2f}  "
          f"avgR={sum(t.r_multiple for t in blocked)/max(len(blocked),1):+.3f}")
    print(f"kept trades={len(kept)}  their net=${sum(t.net_pnl for t in kept):.2f}")
    all_train.append((win, len(trades), len(ev), n_new, len(merged), len(blocked),
                      sum(t.net_pnl for t in blocked)))

print("\n=== POOLED (4 windows: 3 Train + 1 Val, Val shown as reference only) ===")
print(f"total triggers={sum(a[2] for a in all_train)}  fresh={sum(a[3] for a in all_train)}  "
      f"merged windows={sum(a[4] for a in all_train)}")
print(f"total blocked trades={sum(a[5] for a in all_train)}  net=${sum(a[6] for a in all_train):.2f}")
print("TRAIN ONLY: triggers=%d fresh=%d blocked=%d net=$%.2f" % (
    sum(a[2] for a in all_train[:3]), sum(a[3] for a in all_train[:3]),
    sum(a[5] for a in all_train[:3]), sum(a[6] for a in all_train[:3])))
