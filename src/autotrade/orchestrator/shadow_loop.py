"""Continuous demo shadow-running loop (Phase 3d/5/6b/7b) -- the orchestrator
wiring that turns each newly-closed bar into, at most, one placed order via
the pipeline: `feed -> features(inside council/risk) -> council
(Bull/Bear scoring + Decision Matrix + Risk Voice veto) -> shield (portfolio
checkpoint) -> risk (CFO sizing + circuit breaker) -> execution` (spec.md
§2.2). The Auditor doesn't exist yet (a later phase) -- this loop simply
never calls it, rather than stubbing it out.

**Phase 7b: Watchman wiring.** After a successful `place_order()`, this
loop also records the position's entry-time context via
`watchman.position_metadata.record_position_opened` (ticket, symbol,
direction, ACTUAL filled entry price, the ORIGINAL `stop_distance` from the
`OrderPlan`, the same `swing_index` Shield's own cooldown check already
derived, and the current time) -- Watchman needs this to survive past this
bar's processing. If an injected `watchman_loop` (a `watchman.loop.WatchmanLoop`)
is given, its `run_cycle()` is also invoked once per polling iteration, via
`feed.poller.poll_new_bars`'s `on_iteration_end` hook, AFTER the
entry-signal processing for every symbol that iteration -- see
`watchman/loop.py`'s module docstring for why this shares the entry-signal
loop's polling cadence rather than running as a genuinely separate faster
loop (a deliberate, documented Phase 7b simplification, not an oversight).
`watchman_loop=None` (the default) skips Watchman entirely -- useful for
tests/wiring that don't care about position management.

**AutoTrading-toggle wiring.** If an injected `autotrading_watchdog` (a
`watchman.autotrading_watchdog.AutoTradingWatchdog`) is given, `_on_iteration_end()`
calls its `check()` once per polling iteration too -- same cadence as the
Watchman cycle above, i.e. near-real-time (~`poll_interval_sec`), not once
per H1 bar close. This module deliberately has zero direct `MetaTrader5`
imports, so the actual `mt5.terminal_info().trade_allowed` read happens in
`scripts/run_shadow_loop.py` instead, via the small injected
`read_autotrading_state` callable -- `_on_iteration_end()` just calls that
callable and feeds its result straight into `check()`. Both default to
`None`, which together fully disable this feature (matching
`watchman_loop=None`'s own opt-out convention).

**Risk Voice is checked twice** (Appendix A §1.5's explicit re-check
requirement): once right after a clean BUY/SELL Council decision (before
Shield -- it is Council's own internal veto gate, per spec.md §2.2's data
flow), and again immediately before `execution/`'s `place_order()` is
called. If the second check fails when the first one didn't, the trade is
cancelled and logged as `stale_signal` rather than placed.

**What the re-check actually covers, honestly:** `_risk_voice_inputs()`
(below) recomputes spread/ATR/stop-distance from the SAME already-closed
bar/history on both calls, and the two calls happen close enough in
wall-clock time that session/Friday-close almost never differ either -- so
in this pipeline, spread/ATR/stop-distance/session/Friday-close are
structurally near-identical between the two `check_risk_voice` calls, not
independently re-verified against fresh market state. The re-check's
genuine, currently-real value is the news-provider re-query, which IS
re-fetched fresh on each call and can flip pass -> veto, plus (rarely) a
session/Friday-close boundary the wall-clock happens to cross if enough
real time elapses between the two calls. Do not assume this re-check
catches, e.g., spread widening between signal-time and send-time -- it
currently doesn't, in this pipeline. See `council/risk_voice.py`'s module
docstring for the same note from the other side of this wiring.

**News-calendar limitation (read this first):** `StubNewsCalendarProvider`
(the only `NewsCalendarProvider` wired in by default -- see
`scripts/run_shadow_loop.py`) always returns "calendar unavailable", which
Risk Voice's fail-safe rule treats as "there IS news" -> veto. Until a real
provider replaces it (see `council/news_calendar.py`'s module docstring),
this loop will therefore veto **every single trade** on the news condition
alone -- a known, deliberate, conservative limitation, not a bug.

Every `borderline` Council decision (Appendix A §1.3's note) is appended as
one JSON line to `data/db/borderline_log.jsonl` (see `_log_borderline_case`)
-- same simple-file-persistence pattern as `common/kill_switch_flag.py`/
`risk/circuit_breaker.py`'s state files -- for a future Phase 8 Auditor to
replay (Appendix A §5.4).

Known simplifications, documented rather than hidden:
- The 20-day rolling averages Risk Voice needs (spread, ATR) are
  approximated from the last `ROLLING_AVG_DAYS * BARS_PER_DAY_H1` bars of
  seeded H1 history -- see `features/indicators.rolling_average`'s docstring
  for the exact bars-per-day assumption and its caveat.
- `risk.sizing.compute_lot_size`'s volatility dampening (`current_atr` /
  `avg_atr_20d`) is not wired in yet -- both are left `None`, which disables
  that extra risk-halving in high-volatility regimes. A correct 20-*trading*
  *-day* average ATR needs a bars-per-day constant per timeframe, which is
  more machinery than this Phase-3 proof point needs; revisit once a real
  volatility regime is observed on the demo account.
- `CircuitBreaker.record_trade_close()` is never called here -- there is no
  position-closing/Watchman loop yet to report closes, so the daily-loss and
  consecutive-loss gates only ever see the account-equity view fed by
  `record_equity()` (via `BrokerAdapter.get_equity()`/`get_balance()`, with
  `floating_pnl` approximated as `equity - balance`), never realized P&L
  from an individual closed trade. This under-reacts to losses until the
  Watchman (Phase 7) exists to report them -- the equity-drawdown gate still
  works in the meantime since it's equity-based, not P&L-event-based.
- Shield's `open_positions` risk_pct comes from `BrokerAdapter.get_open_positions()`,
  which for `ThrottledDemoAdapter` approximates each position's risk using
  its CURRENT distance-to-stop and CURRENT equity, not the risk actually
  intended when it was opened (MT5 doesn't retain that) -- see
  execution/demo_adapter.py's docstring for the exact formula/caveat.
- When `ShadowLoopConfig.min_lot_risk_cap_pct` is set (2026-07-22, see
  `risk.sizing.compute_lot_size`'s docstring for the fallback mechanics),
  Shield's `check()` is called (step 5, above) BEFORE CFO sizing runs (step
  6) with `new_trade_risk_pct=self._cfg.risk_per_trade_pct` -- the
  CONFIGURED risk (e.g. 1.0%), not the true risk a fallback-rescued trade
  may end up carrying (up to `min_lot_risk_cap_pct`, e.g. 1.5%). Shield's
  `total_risk_ceiling_pct` check therefore UNDERSTATES the true portfolio
  risk whenever the fallback fires. This is a real, accepted gap -- not
  silently fixed in this pass by also threading the true post-fallback risk
  into Shield; that is out of scope here.
"""
from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

import pandas as pd

from autotrade.common import kill_switch_flag, stop_request_flag
from autotrade.common.clock import Clock
from autotrade.common.config import REPO_ROOT
from autotrade.common.symbols import SymbolSpec, get_symbol_spec
from autotrade.council.decision_matrix import BorderlineCase, evaluate_council
from autotrade.council.news_calendar import NewsCalendarProvider, StubNewsCalendarProvider
from autotrade.council.risk_voice import RiskVoiceConfig, check_risk_voice
from autotrade.execution.adapter import BrokerAdapter, TradeRequest
from autotrade.feed.poller import poll_new_bars
from autotrade.feed.snapshot import Bar, MarketSnapshot
from autotrade.features.indicators import atr, rolling_average
from autotrade.features.swing import latest_confirmed_swing_high, latest_confirmed_swing_low
from autotrade.notify.telegram import notify
from autotrade.risk.circuit_breaker import CircuitBreaker
from autotrade.risk.sizing import compute_lot_size
from autotrade.shield.checkpoint import OpenPositionInfo, Shield
from autotrade.store import journal
from autotrade.watchman import position_metadata
from autotrade.watchman.autotrading_watchdog import AutoTradingWatchdog
from autotrade.watchman.loop import WatchmanLoop

logger = logging.getLogger(__name__)

DEFAULT_BORDERLINE_LOG_PATH = REPO_ROOT / "data" / "db" / "borderline_log.jsonl"


class _StopLoopRequested(Exception):
    """Internal sentinel raised by `ShadowLoop._check_stop_request()` to
    break out of `feed.poller.poll_new_bars`'s otherwise-unconditional loop
    once a graceful stop has been requested (`common/stop_request_flag.py`).
    `poll_new_bars` has no built-in early-exit mechanism (by design -- it's a
    plain blocking loop), so this reuses the same "raise through the
    on_iteration_end hook, catch it in run()" approach rather than modifying
    that lower-level module. Never escapes `ShadowLoop.run()`."""

# council/decision_matrix.py's four `borderline_reason` values, mapped to
# store/journal.py's finer-grained BlockSource vocabulary -- fine enough to
# distinguish Appendix A §5.1's "borderline no-trade" bucket into its actual
# sub-cases for the daily report.
_BORDERLINE_BLOCK_SOURCES: dict[str, journal.BlockSource] = {
    "no conviction": "borderline_no_conviction",
    "conflicting signals": "borderline_conflicting",
    "strong-but-not-negated": "borderline_strong_not_negated",
    "near-threshold": "borderline_near_threshold",
}

# `rolling_average`/`ROLLING_AVG_DAYS`/`BARS_PER_DAY_H1` now live in
# `features/indicators.py` (shared with `backtest/engine.py`'s replay of this
# same Risk Voice re-check, so both stay consistent by construction). See
# that module's docstring for the exact bars-per-day approximation and its
# known caveat.


def _log_borderline_case(case: BorderlineCase, path: Path) -> None:
    """Append one borderline case as a single JSON line to `path` (JSONL) --
    what a future Phase 8 Auditor will read to replay borderline cases
    (Appendix A §5.4)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = asdict(case)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(payload, default=str) + "\n")


# 2026-07-30: thresholds for TradeRecord.entry_classification (see
# store/models.py's docstring for the full enum). Normal entries are placed
# within seconds of the evaluated bar's CLOSE (poll_interval_sec +
# processing); normal actual_slippage has stayed under ~1.5 points across
# this system's whole real trade history -- the one confirmed real incident
# (ticket=1822406958, a ~12-minute-late evaluation) measured 7.51 points,
# an order of magnitude past every normal trade.
_ENTRY_DELAY_THRESHOLD_SEC = 300.0  # 5 minutes -- normal poll jitter is single-digit seconds
_HIGH_SLIPPAGE_POINTS_THRESHOLD = 3.0

# 2026-07-31 (EXP-022): how long the same sub-minimum-lot rejection stays
# deduped to DEBUG before being re-logged at INFO. 4h mirrors
# `shield.duplicate_signal_cooldown_hours` -- the same "this is the same
# setup, not a new one" notion, applied to logging rather than to trading.
_SUBMIN_LOG_COOLDOWN = timedelta(hours=4)

# `Bar.time` is MT5's convention: the bar's OPEN time, so a bar's close is
# `time + one timeframe duration`. Deliberately duplicated here rather than
# imported from `feed/historical.py`'s equivalent private map: that module
# pulls in `MetaTrader5`, and this one is deliberately MT5-import-free (see
# this module's own docstring). Kept in sync manually -- both are plain
# constant tables over the same fixed MT5 timeframe vocabulary.
_TIMEFRAME_DURATION = {
    "M1": timedelta(minutes=1),
    "M5": timedelta(minutes=5),
    "M15": timedelta(minutes=15),
    "M30": timedelta(minutes=30),
    "H1": timedelta(hours=1),
    "H4": timedelta(hours=4),
    "D1": timedelta(days=1),
}


def _classify_entry(
    bar_time: datetime, timeframe: str, opened_at: datetime, actual_slippage: float | None,
) -> str:
    """See store/models.py's `TradeRecord.entry_classification` docstring
    for the enum this returns. `+`-joins multiple anomalies (order:
    delayed_entry, then high_slippage) rather than picking just one, so
    neither signal is silently dropped when both fire together (the one
    real incident to date, ticket=1822406958, was actually both at once).

    The delay is measured from the evaluated bar's CLOSE time, NOT its
    `bar_time` (which is its OPEN time per MT5's convention) -- measuring
    from the open would count one whole timeframe of perfectly normal
    waiting as "delay" and flag every single H1 entry (exactly what the
    first version of this shipped and did to ticket=1831995458 on
    2026-07-30). An unrecognized `timeframe` skips the delay check
    entirely rather than guessing a duration and crying wolf again."""
    anomalies = []
    duration = _TIMEFRAME_DURATION.get(timeframe)
    if duration is None:
        logger.warning(
            "_classify_entry: unrecognized timeframe %r -- skipping the delayed-entry check for "
            "this trade rather than guessing its bar duration.", timeframe,
        )
    else:
        delay_sec = (opened_at - (bar_time + duration)).total_seconds()
        if delay_sec > _ENTRY_DELAY_THRESHOLD_SEC:
            anomalies.append("delayed_entry")
    if actual_slippage is not None and actual_slippage > _HIGH_SLIPPAGE_POINTS_THRESHOLD:
        anomalies.append("high_slippage")
    return "+".join(anomalies) if anomalies else "normal"


@dataclass(frozen=True)
class ShadowLoopConfig:
    """Strategy/risk parameters for one shadow-loop run -- values come from
    `config/base.yaml`'s `cfo:` / `order:` blocks (see scripts/run_shadow_loop.py),
    kept here rather than read from YAML directly so this module stays
    testable without touching the filesystem."""

    risk_per_trade_pct: float
    sl_buffer_atr: float = 0.2
    sl_min_atr: float = 0.8
    sl_max_atr: float = 2.5
    tp_r_multiple: float = 2.0
    pivot_bars: int = 3
    bull_threshold: int = 70
    bear_threshold: int = 70
    conflict_threshold: int = 55
    max_history_bars: int = 500
    max_bar_age_multiple: float | None = 2.0
    """How far behind the clock a freshly-arrived closed bar may be and still
    earn a trading DECISION, in multiples of the timeframe. `None` disables
    the check entirely (pre-2026-08-24 behaviour).

    **The 2026-08-24 incident this exists for.** The broker terminal does not
    publish Friday's final H1 bar (23:00 server) until the new week's session
    opens, so the poller meets it as a brand-new closed bar every Monday at
    ~01:00 server -- roughly 49 hours after it actually closed. Observed on
    four consecutive Mondays (2026-08-03/10/17/24); three produced a
    tradeable signal, two were stopped only by Shield's one-position-per-
    symbol limit, and on 2026-08-24 the book happened to be empty so the loop
    sent a real order that failed only because the venue was still shut.

    Risk Voice's `friday_close_hour` veto cannot catch this: it tests
    `now.weekday()`, and by the time such a bar is processed "now" is Monday
    -- so the one guard built to keep the system out of weekend-straddling
    entries is bypassed by exactly the bar it exists for. The age of the DATA
    is the thing that was never checked, so that is what this checks.

    Default 2.0 (two hours on H1): far above any normal delivery delay -- the
    poller runs every few seconds and normally decides within seconds of the
    close -- and far below the ~49h this is aimed at.

    Refusing to DECIDE on a stale bar is not refusing to SEE it: the bar is
    still appended to the series by `_process()` either way, per the
    2026-08-19 dropped-bars bug. Exits are untouched too -- the Watchman runs
    from the loop's `on_iteration_end` hook, not from this path."""
    min_lot_risk_cap_pct: float | None = None
    """`None` (the default) means `risk.sizing.compute_lot_size`'s min-lot
    risk-cap fallback is NOT modeled -- spec-exact §3.1 behavior, zero
    change. See that function's docstring for the exact deliberate-deviation
    mechanics; `config/base.yaml`'s `cfo.min_lot_risk_cap_pct: 1.5` is the
    adopted live value, threaded through by `scripts/run_shadow_loop.py`. See
    this module's "Known simplifications" section above for the accepted gap
    this creates with Shield's `total_risk_ceiling_pct` check."""


def _append_bar(history: pd.DataFrame, bar: Bar, max_bars: int) -> pd.DataFrame:
    """Append one closed bar to the rolling history, trimmed to `max_bars`
    (contiguous 0..n-1 index throughout -- required by features/swing.py's
    positional `as_of_index` contract)."""
    new_row = pd.DataFrame([{
        "time": bar.time, "open": bar.open, "high": bar.high,
        "low": bar.low, "close": bar.close,
        "tick_volume": bar.tick_volume, "spread": bar.spread,
    }])
    history = pd.concat([history, new_row], ignore_index=True)
    if len(history) > max_bars:
        history = history.iloc[-max_bars:].reset_index(drop=True)
    return history


def _submin_block_reason(
    *,
    entry: float,
    stop_loss: float,
    point_value: float,
    volume_min: float,
    equity: float,
    min_lot_risk_cap_pct: float | None,
) -> str:
    """Why `compute_lot_size` returned `None`, in the numbers a reader needs
    to judge how far out of reach the setup was -- persisted as the
    `cfo_min_lot` blocked-signal `reason`.

    Mirrors `risk/sizing.py`'s own cap arithmetic (`stop_distance *
    point_value * volume_min` against `min_lot_risk_cap_pct% * equity`)
    rather than re-deriving it differently: when the cap is configured, the
    ONLY way to reach `None` is for the broker-minimum trade's own risk to
    exceed that cap, so quoting that percentage says exactly what went
    wrong. `equity > 0` is guaranteed here -- `compute_lot_size` raises on
    non-positive equity long before it can return `None`.
    """
    stop_distance = abs(entry - stop_loss)
    min_lot_risk_pct = stop_distance * point_value * volume_min / equity * 100
    if min_lot_risk_cap_pct is None:
        return (
            f"risk-based lot rounded below broker minimum {volume_min:.2f} and no "
            f"cfo.min_lot_risk_cap_pct fallback is configured (stop distance {stop_distance:.2f}; "
            f"the minimum lot would have risked {min_lot_risk_pct:.2f}% of equity {equity:.2f})"
        )
    return (
        f"risk-based lot rounded below broker minimum {volume_min:.2f}, and trading the minimum "
        f"anyway would risk {min_lot_risk_pct:.2f}% of equity {equity:.2f} -- above the "
        f"cfo.min_lot_risk_cap_pct={min_lot_risk_cap_pct:.2f}% fallback cap "
        f"(stop distance {stop_distance:.2f})"
    )


class ShadowLoop:
    """Wires feed -> council(Bull/Bear scoring + Decision Matrix + Risk
    Voice) -> shield -> risk -> execution for one or more symbols. `adapter`
    is injected so the exact same loop runs against `NoOpBrokerAdapter`
    (safe dry-run) or `ThrottledDemoAdapter` (real demo orders) unmodified.

    `initial_history` must contain a seeded DataFrame (columns at least
    `time, open, high, low, close`) per symbol this loop will be asked to
    process -- see scripts/run_shadow_loop.py for how that's fetched from
    MT5 on startup. EMA20/50/200 and swing detection both need real history,
    not a single bar.

    `news_provider` defaults to `StubNewsCalendarProvider` (always vetoes,
    see module docstring's news-calendar limitation) and `risk_voice_cfg`
    defaults to `RiskVoiceConfig()`'s defaults if not given.
    """

    def __init__(
        self,
        adapter: BrokerAdapter,
        circuit_breaker: CircuitBreaker,
        shield: Shield,
        cfg: ShadowLoopConfig,
        initial_history: dict[str, pd.DataFrame],
        clock: Clock,
        resolve_symbol_spec: Callable[[str], SymbolSpec] | None = None,
        symbol_map: dict[str, str] | None = None,
        news_provider: NewsCalendarProvider | None = None,
        risk_voice_cfg: RiskVoiceConfig | None = None,
        borderline_log_path: Path | None = None,
        watchman_loop: WatchmanLoop | None = None,
        position_metadata_path: Path | None = None,
        journal_db_path: Path | None = None,
        autotrading_watchdog: AutoTradingWatchdog | None = None,
        read_autotrading_state: Callable[[], bool | None] | None = None,
    ) -> None:
        self._adapter = adapter
        self._circuit_breaker = circuit_breaker
        self._shield = shield
        self._cfg = cfg
        self._history = {symbol: df.reset_index(drop=True) for symbol, df in initial_history.items()}
        # Last bar per symbol that has been fully DECIDED (ran through
        # `_process_bar` without raising), as distinct from merely RECORDED in
        # `_history`. `_process()` needs both to tell two look-alike cases
        # apart: the seeded bar the poller re-reports once at startup (already
        # decided by definition -- seeded, never ours to act on, and by now
        # possibly an hour stale) versus a bar we recorded but whose decision
        # died on a transient MT5 error (must be retried on the next poll).
        # Seeded bars start out marked decided so the first case still skips.
        self._last_decided_bar_time = {
            symbol: (pd.Timestamp(df["time"].iloc[-1]) if len(df) else None)
            for symbol, df in self._history.items()
        }
        self._resolve_symbol_spec = resolve_symbol_spec or (
            lambda symbol: get_symbol_spec(symbol, symbol_map)
        )
        self._clock = clock
        self._news_provider = news_provider or StubNewsCalendarProvider()
        self._risk_voice_cfg = risk_voice_cfg or RiskVoiceConfig()
        self._borderline_log_path = borderline_log_path or DEFAULT_BORDERLINE_LOG_PATH
        self._watchman_loop = watchman_loop
        self._position_metadata_path = position_metadata_path
        self._journal_db_path = journal_db_path
        self._autotrading_watchdog = autotrading_watchdog
        self._read_autotrading_state = read_autotrading_state or (lambda: None)
        self._peak_equity: float | None = None
        self._live_start_equity: float | None = None
        # 2026-07-31 (EXP-022): dedupe for the "computed lot size below broker
        # minimum" rejection log. In the current high-volatility regime that
        # branch is hit on most bars, and because a confirmed swing persists
        # for hours, the SAME rejected setup is re-proposed and re-logged
        # every single bar close (11 identical lines in one live session) --
        # which reads like 11 lost opportunities when it is really one setup
        # the account cannot afford. Keyed on (symbol, direction, swing
        # LEVEL) -- the price, not `swing_index`, which is positional and
        # silently renumbers whenever `_append_bar` trims history. Maps to
        # the bar time last logged at INFO; repeats inside
        # `_SUBMIN_LOG_COOLDOWN` drop to DEBUG so a genuinely persistent
        # condition still resurfaces periodically instead of going silent
        # forever. In-memory only: a restart re-logging once is harmless.
        self._last_submin_log: dict[tuple[str, str, float], datetime] = {}

    def run(
        self,
        symbols: list[str],
        timeframe: str,
        poll_interval_sec: float = 5.0,
        max_iterations: int | None = None,
    ) -> None:
        """Blocking call -- runs `feed.poller.poll_new_bars` forever (or for
        `max_iterations`), dispatching every new closed bar to `on_new_bar`.
        If a `watchman_loop` was injected, its per-cycle position management
        also runs once per iteration (see module docstring).

        A pending stop-request flag left over from a previous, abnormally-
        ended session is cleared before entering the polling loop -- a stale
        flag from last time must never instantly stop a fresh run. Once
        running, `common/stop_request_flag.py` is checked once per full poll
        cycle (not per symbol/per-signal-evaluation, unlike the kill switch
        in `_process_bar`) via the same `on_iteration_end` hook the Watchman
        cycle uses; when triggered, this clears the flag, notifies (with the
        open-position count), logs, and returns promptly."""
        if stop_request_flag.is_requested():
            logger.warning(
                "Stale stop-request flag found at startup (left over from a previous session) -- "
                "clearing it so it can't instantly stop this fresh run."
            )
            stop_request_flag.clear()

        try:
            poll_new_bars(
                symbols, timeframe, self.on_new_bar,
                poll_interval_sec=poll_interval_sec, max_iterations=max_iterations,
                on_iteration_end=self._on_iteration_end,
            )
        except _StopLoopRequested:
            pass

    def _on_iteration_end(self) -> None:
        # Broad except here, deliberately -- matches `_process()`'s own
        # per-bar guard below (2026-07-28 audit finding: this was the one
        # place that pattern wasn't applied). Without it, an unexpected
        # exception from the Watchman cycle or the AutoTrading-toggle check
        # -- e.g. a state-file error `_reconcile_closed_positions`/
        # `_reconcile_orphan_positions`'s own inner guards don't happen to
        # classify as `CorruptPositionMetadataError` -- would propagate all
        # the way out of poll_new_bars() and kill the ENTIRE shadow loop
        # process, not just skip one iteration: open-position management
        # (SL trailing, news protection, reconciliation) then goes fully
        # dark until the heartbeat notices and restarts it (up to ~10
        # minutes), and if the cause is persistent, every restart
        # immediately crash-loops again. `_check_stop_request()` is
        # deliberately OUTSIDE this try block -- it must keep raising
        # `_StopLoopRequested` to actually stop the loop; it already has its
        # own internal exception handling (see its own docstring) and must
        # never be swallowed by this one.
        try:
            if self._watchman_loop is not None:
                self._run_watchman_cycle()
            if self._autotrading_watchdog is not None:
                self._autotrading_watchdog.check(self._read_autotrading_state())
        except Exception:
            logger.exception(
                "Watchman cycle / AutoTrading-toggle check raised an unexpected exception -- logged and "
                "skipped for this iteration rather than crashing the whole shadow loop. Position "
                "management resumes next iteration; if this keeps recurring, investigate -- it will log "
                "here every cycle rather than going silent."
            )
        self._check_stop_request()

    def _run_watchman_cycle(self) -> None:
        self._watchman_loop.run_cycle(self._history, self._clock.now())

    def _check_stop_request(self) -> None:
        if not stop_request_flag.is_requested():
            return

        # get_open_positions() can raise (e.g. ThrottledDemoAdapter surfaces
        # a transient MT5 positions_get()/account_info() hiccup as a plain
        # RuntimeError) -- a requested stop must still actually happen even
        # if the position count can't be determined, so this is caught and
        # degraded to "unknown" rather than left to crash the whole loop
        # with an uncaught exception (nothing between here and run() catches
        # a plain RuntimeError, only _StopLoopRequested).
        try:
            count: int | None = len(self._adapter.get_open_positions())
        except Exception:
            logger.exception(
                "Graceful stop requested, but get_open_positions() failed -- stopping anyway with "
                "an unknown open-position count rather than letting this crash the stop itself."
            )
            count = None

        # Only cleared once the stop is actually about to happen (position
        # count resolved or degraded to unknown, notify about to fire) --
        # never before, so a get_open_positions() failure can never "consume"
        # the user's stop request without the stop actually completing.
        stop_request_flag.clear()

        if count is None:
            notify(
                "[AutoTrade] \U0001F6D1 AutoTrade stopped (graceful stop requested) -- open-position "
                "count could not be determined (check the terminal manually)."
            )
        elif count == 0:
            notify("[AutoTrade] \U0001F6D1 AutoTrade stopped (graceful stop requested) -- no open positions.")
        else:
            notify(
                f"[AutoTrade] \U0001F6D1 AutoTrade stopped (graceful stop requested) -- {count} "
                "position(s) still open and will NOT be managed until restarted. Use the "
                "emergency stop button if you need them closed."
            )
        logger.info(
            "Graceful stop requested -- exiting shadow loop poll cycle (open_positions=%s)",
            count if count is not None else "unknown",
        )
        raise _StopLoopRequested()

    def on_new_bar(self, snapshot: MarketSnapshot) -> None:
        if snapshot.symbol not in self._history:
            raise KeyError(
                f"No seeded history for symbol {snapshot.symbol!r} -- "
                "seed initial_history for every symbol before starting the loop"
            )
        self._history[snapshot.symbol] = self._process(snapshot)

    def _process(self, snapshot: MarketSnapshot) -> pd.DataFrame:
        """Owns the PRICE SERIES; `_process_bar()` owns the DECISION. Keeping
        those two jobs apart is the whole point of this split.

        **The 2026-08-19 bug this structure exists to prevent.** The append
        used to live inside `_process_bar()`, *after* the kill-switch and
        circuit-breaker gates. Both gates `return history` early, so every bar
        that closed while the system was halted was silently DROPPED from the
        in-memory series -- permanently, because `self._history` is written
        only here and is never re-seeded mid-run. A 24-hour consecutive-loss
        halt therefore punched a 24-bar hole in the series, and the first bar
        after it computed ATR/EMA/RSI/swing across that discontinuity (a
        24-hour price gap read as one bar's true range), which then sized the
        next real trade. Observed live: the halt of 2026-08-18/19 dropped ~23
        bars, and the hole would have persisted until the rolling window
        scrolled past it (~3 weeks) or the process restarted.

        So: a closed bar is an OBSERVATION, and observations are recorded
        unconditionally. Being forbidden to trade is not a reason to stop
        watching the market -- it is the reason the series has to stay intact,
        because the moment the halt lifts the system must reason about what
        happened during it. Every gate below returns a history that already
        contains this bar.

        **Recorded is not the same as decided, and the guard has to know the
        difference.** Appending twice would corrupt the series just as badly
        as dropping a bar, so a bar already at the tail of `history` is never
        re-appended. But "we already have this bar" must NOT imply "we already
        decided on it": when a transient MT5 error kills the decision
        mid-bar, the loop is designed to retry that same bar on the next poll
        (see `test_transient_get_equity_error_skips_this_bar_but_loop_keeps_running`),
        and after the fix above the bar is by then already recorded -- so a
        naive duplicate guard would silently swallow the retry. Hence
        `_last_decided_bar_time`: skip only when the bar is both recorded AND
        already decided, which is exactly the startup case (the poller
        re-reports the last seeded bar, which is not ours to act on and may
        be up to an hour stale).

        The broad `except Exception` is unchanged in intent -- a transient MT5
        hiccup (get_equity()/place_order() raising, symbol spec lookup
        failing, ...) must skip THIS bar's processing (log loudly, no new
        entry attempted) and let the loop keep running to retry on the next
        bar, per spec.md §7 ("halt new entries ... never silently continue",
        not "tear down the whole loop"). Anything not a plain Exception
        (KeyboardInterrupt, ...) still propagates. It now returns the
        APPENDED frame: a crash while deciding must not lose the observation
        either -- that was the third leak of the same bug."""
        history = self._history[snapshot.symbol]
        bar = snapshot.bar
        bar_time = pd.Timestamp(bar.time)
        already_recorded = bool(len(history)) and pd.Timestamp(history["time"].iloc[-1]) == bar_time

        if already_recorded and self._last_decided_bar_time.get(snapshot.symbol) == bar_time:
            logger.info(
                "%s %s: bar already in seeded history, skipping duplicate", snapshot.symbol, bar.time,
            )
            return history

        if not already_recorded:
            history = _append_bar(history, bar, self._cfg.max_history_bars)
        try:
            decided = self._process_bar(snapshot, history)
            self._last_decided_bar_time[snapshot.symbol] = bar_time
            return decided
        except Exception:
            logger.exception(
                "%s %s: unhandled exception while processing this bar -- skipping, "
                "no new entry attempted, loop continues (the bar itself is kept in "
                "history)", snapshot.symbol, snapshot.bar.time,
            )
            return history

    def _process_bar(self, snapshot: MarketSnapshot, history: pd.DataFrame) -> pd.DataFrame:
        """`history` ALREADY CONTAINS this bar -- `_process()` appended it
        before calling, deliberately and unconditionally (see its docstring
        for the 2026-08-19 dropped-bars bug). Every early `return history`
        below therefore hands back an intact, up-to-date series; none of them
        may append, and none of them may return a stale frame."""
        symbol = snapshot.symbol
        bar = snapshot.bar

        # 1. Kill switch -- checked first, before anything else. Halted means
        # halted: no equity recording, no circuit-breaker check, no signal.
        # (The bar itself is still recorded -- that happened in `_process()`.)
        if kill_switch_flag.is_active():
            status = kill_switch_flag.get_status()
            reason = status.get("reason") if status else "unknown"
            logger.warning(
                "%s %s: KILL SWITCH ACTIVE (reason=%r) -- skipping, no signal evaluated",
                symbol, bar.time, reason,
            )
            return history

        # 2. Circuit breaker -- fed a fresh equity snapshot every bar close
        # (at least once per loop iteration), then checked before any entry.
        # floating_pnl is approximated as equity - balance (no Watchman/
        # position-tracking exists yet to report it directly).
        equity = self._adapter.get_equity()
        balance = self._adapter.get_balance()
        # Resume both baselines from the circuit breaker's persisted state on
        # the first snapshot of a run, rather than re-anchoring them to
        # whatever equity happens to be current (2026-09-05 fix). These two
        # values are what `max_drawdown_halt_pct` and `live_downgrade_pct`
        # measure against; re-deriving them at startup silently reset both
        # gates to "no drawdown, no drop" on every restart -- and this loop
        # restarts on every deploy and on every heartbeat recovery, so the
        # heaviest breaker tier was being disarmed far more often than the
        # 8% threshold suggests. The breaker saved these fields all along and
        # `_load_state()` read them back; they were simply overwritten by
        # this method before they could gate anything.
        #
        # A DEPOSIT raises `equity` and therefore the peak, which is the
        # right direction (the gate then protects the larger balance). A
        # WITHDRAWAL does not: the peak stays high, so the gate would read
        # the withdrawn amount as drawdown. Nothing here distinguishes cash
        # movements from trading P&L -- if withdrawals ever become part of
        # normal operation, that needs its own handling rather than an
        # accidental reset via restart.
        if self._peak_equity is None:
            self._peak_equity = self._circuit_breaker.persisted_peak_equity
        if self._live_start_equity is None:
            self._live_start_equity = self._circuit_breaker.persisted_live_start_equity

        self._peak_equity = equity if self._peak_equity is None else max(self._peak_equity, equity)
        if self._live_start_equity is None:
            self._live_start_equity = equity
        self._circuit_breaker.record_equity(
            equity=equity, peak_equity=self._peak_equity,
            live_start_equity=self._live_start_equity, as_of=self._clock.now(),
            floating_pnl=equity - balance,
        )

        cb_state = self._circuit_breaker.check(self._clock)
        if cb_state.blocks_new_entries:
            reasons = [
                r for r in (cb_state.daily_loss_reason, cb_state.consecutive_loss_reason, cb_state.drawdown_reason)
                if r
            ]
            logger.warning(
                "%s %s: circuit breaker blocks new entries -- %s", symbol, bar.time, "; ".join(reasons),
            )
            return history

        # 2b. Bar staleness -- see `ShadowLoopConfig.max_bar_age_multiple`.
        # Placed AFTER the equity snapshot and breaker check on purpose:
        # those are bookkeeping about the account, which is current no matter
        # how old the bar is, and skipping them would delay drawdown
        # detection by a whole bar. Only the DECISION is withheld.
        if self._cfg.max_bar_age_multiple is not None:
            duration = _TIMEFRAME_DURATION.get(snapshot.timeframe)
            if duration is None:
                # Same choice `_classify_entry` makes for an unrecognized
                # timeframe: skip the check rather than guess a duration.
                logger.warning(
                    "%s %s: unrecognized timeframe %r -- skipping the stale-bar check for this "
                    "bar rather than guessing its duration.", symbol, bar.time, snapshot.timeframe,
                )
            else:
                # From the bar's CLOSE (`time` is MT5's open time), so a
                # normal full timeframe of waiting is not counted as age.
                age = self._clock.now() - (bar.time + duration)
                limit = duration * self._cfg.max_bar_age_multiple
                if age > limit:
                    reason = (
                        f"bar closed {age.total_seconds() / 3600:.1f}h before now, over the "
                        f"{limit.total_seconds() / 3600:.1f}h limit "
                        f"(max_bar_age_multiple={self._cfg.max_bar_age_multiple:g} x {snapshot.timeframe})"
                    )
                    logger.warning(
                        "%s %s: stale bar -- recorded in the series but no signal evaluated (%s)",
                        symbol, bar.time, reason,
                    )
                    journal.record_blocked_signal(
                        timestamp=bar.time, symbol=symbol, block_source="stale_bar",
                        reason=reason, db_path=self._journal_db_path,
                    )
                    return history

        # 3. Evaluate via the real Council (Bull/Bear scoring + Decision
        # Matrix, Appendix A §1.1-§1.3). The bar is already appended.
        as_of_index = len(history) - 1
        symbol_spec = self._resolve_symbol_spec(symbol)

        council_decision, borderline_case = evaluate_council(
            history, as_of_index, symbol, symbol_spec,
            bull_threshold=self._cfg.bull_threshold, bear_threshold=self._cfg.bear_threshold,
            conflict_threshold=self._cfg.conflict_threshold,
            sl_buffer_atr=self._cfg.sl_buffer_atr, sl_min_atr=self._cfg.sl_min_atr,
            sl_max_atr=self._cfg.sl_max_atr, tp_r_multiple=self._cfg.tp_r_multiple,
            pivot_bars=self._cfg.pivot_bars,
        )

        if borderline_case is not None:
            _log_borderline_case(borderline_case, self._borderline_log_path)
            logger.info(
                "%s %s: borderline case logged (%s) -- no trade",
                symbol, bar.time, council_decision.borderline_reason,
            )

        if council_decision.direction is None:
            reason = council_decision.borderline_reason or "no conviction"
            logger.info("%s %s: no council decision (%s)", symbol, bar.time, reason)
            journal.record_blocked_signal(
                timestamp=bar.time, symbol=symbol,
                block_source=_BORDERLINE_BLOCK_SOURCES.get(reason, "borderline_no_conviction"),
                reason=reason,
                direction=borderline_case.hypothetical_direction if borderline_case is not None else None,
                db_path=self._journal_db_path,
            )
            return history

        plan = council_decision.order_plan
        if plan is None:
            logger.info(
                "%s %s: %s decision but no confirmed swing available yet -- "
                "no stop-loss anchor, skipping", symbol, bar.time, council_decision.direction,
            )
            return history

        # 4. Risk Voice -- Council's own veto gate (Appendix A §1.5), checked
        # right after a clean BUY/SELL decision and BEFORE Shield: it is
        # council's internal veto, not shield's portfolio-level filtering
        # (spec.md §2.2's data-flow ordering).
        risk_voice_decision = check_risk_voice(
            symbol=symbol, order_plan=plan, news_provider=self._news_provider,
            clock=self._clock, config=self._risk_voice_cfg,
            **self._risk_voice_inputs(history, as_of_index),
        )
        if risk_voice_decision.vetoed:
            logger.warning(
                "%s %s: Risk Voice vetoed %s trade -- %s",
                symbol, bar.time, plan.direction, "; ".join(risk_voice_decision.reasons),
            )
            journal.record_blocked_signal(
                timestamp=bar.time, symbol=symbol, block_source="risk_voice",
                reason="; ".join(risk_voice_decision.reasons), direction=plan.direction,
                db_path=self._journal_db_path,
            )
            return history

        # 5. Shield -- portfolio-level checkpoint, before CFO sizing (spec.md
        # §2.2: council -> shield -> risk). Re-derives the same swing
        # evaluate_council() used internally -- cheap, and CouncilDecision
        # doesn't currently expose the swing index it found.
        if plan.direction == "BUY":
            swing = latest_confirmed_swing_low(history, as_of_index, pivot_bars=self._cfg.pivot_bars)
        else:
            swing = latest_confirmed_swing_high(history, as_of_index, pivot_bars=self._cfg.pivot_bars)
        swing_index = swing[0]

        open_positions = [
            OpenPositionInfo(symbol=pos.symbol, direction=pos.direction, risk_pct=pos.risk_pct)
            for pos in self._adapter.get_open_positions()
        ]
        shield_decision = self._shield.check(
            order_plan=plan, symbol=symbol, open_positions=open_positions,
            new_trade_risk_pct=self._cfg.risk_per_trade_pct, swing_index=swing_index, clock=self._clock,
        )
        if shield_decision.blocked:
            logger.warning(
                "%s %s: Shield blocked %s trade -- %s",
                symbol, bar.time, plan.direction, "; ".join(shield_decision.reasons),
            )
            journal.record_blocked_signal(
                timestamp=bar.time, symbol=symbol, block_source="shield",
                reason="; ".join(shield_decision.reasons), direction=plan.direction,
                db_path=self._journal_db_path,
            )
            return history

        # 6. CFO sizing, then place (or skip below broker minimum).
        point_value = symbol_spec.tick_value / symbol_spec.tick_size
        lot = compute_lot_size(
            equity=equity, risk_per_trade_pct=self._cfg.risk_per_trade_pct,
            entry=plan.entry, stop_loss=plan.stop_loss, point_value=point_value,
            volume_min=symbol_spec.volume_min, volume_max=symbol_spec.volume_max,
            volume_step=symbol_spec.volume_step,
            min_lot_risk_cap_pct=self._cfg.min_lot_risk_cap_pct,
        )
        if lot is None:
            # Deduped per (symbol, direction, swing level) -- see
            # `self._last_submin_log`'s comment for why this branch would
            # otherwise repeat the identical line on every bar close for as
            # long as one unaffordable setup persists.
            submin_key = (symbol, plan.direction, swing[1])
            last_logged = self._last_submin_log.get(submin_key)
            suppressed = last_logged is not None and (bar.time - last_logged) < _SUBMIN_LOG_COOLDOWN
            message = (
                "%s %s: %s signal with confirmed swing, but computed lot size below broker "
                "minimum %.2f -- no trade placed (stop distance too wide for this equity; "
                "see cfo.min_lot_risk_cap_pct)"
            )
            args = (symbol, bar.time, plan.direction, symbol_spec.volume_min)
            if suppressed:
                logger.debug(message + " [repeat of the same setup, suppressed]", *args)
            else:
                logger.info(message, *args)
                self._last_submin_log[submin_key] = bar.time
            # Recorded on EVERY bar -- deliberately NOT deduped like the log
            # line just above. `blocked_signal_records` is a bar-level event
            # log, and every other source in it re-records a persistent
            # condition on each bar too (Shield's "position already open"
            # block, Risk Voice's session/news vetoes, the borderline
            # sources). Deduping only this one would make it the single
            # undercounted row in every `count_blocked_signals_for_day`
            # comparison -- worse than the over-count the log's dedupe was
            # protecting a human reader from, because a silent undercount
            # cannot be spotted from the report itself. Read a run of these
            # the same way a run of `shield` rows reads: one condition the
            # account could not afford, held over N bars, not N lost setups.
            journal.record_blocked_signal(
                timestamp=bar.time, symbol=symbol, block_source="cfo_min_lot",
                reason=_submin_block_reason(
                    entry=plan.entry, stop_loss=plan.stop_loss, point_value=point_value,
                    volume_min=symbol_spec.volume_min, equity=equity,
                    min_lot_risk_cap_pct=self._cfg.min_lot_risk_cap_pct,
                ),
                direction=plan.direction, db_path=self._journal_db_path,
            )
            return history
        if self._cfg.min_lot_risk_cap_pct is not None:
            # Detect whether the fallback actually fired -- i.e. whether the
            # risk-based lot alone (cap disabled) would have been None --
            # by re-running the same real compute_lot_size call without the
            # cap, rather than inferring it from `lot == volume_min` (which
            # would also false-positive whenever the risk-based lot
            # naturally rounds to exactly volume_min on its own).
            lot_without_fallback = compute_lot_size(
                equity=equity, risk_per_trade_pct=self._cfg.risk_per_trade_pct,
                entry=plan.entry, stop_loss=plan.stop_loss, point_value=point_value,
                volume_min=symbol_spec.volume_min, volume_max=symbol_spec.volume_max,
                volume_step=symbol_spec.volume_step,
            )
            if lot_without_fallback is None:
                logger.warning(
                    "%s %s: %s signal's risk-based lot was below broker minimum %.2f -- rescued to "
                    "the minimum lot via the min_lot_risk_cap_pct=%.2f%% fallback (risks up to that "
                    "%% of equity, above the configured risk_per_trade_pct=%.2f%%)",
                    symbol, bar.time, plan.direction, symbol_spec.volume_min,
                    self._cfg.min_lot_risk_cap_pct, self._cfg.risk_per_trade_pct,
                )

        # 7. Re-check Risk Voice immediately before sending the order
        # (Appendix A §1.5's explicit re-check requirement): spread/news can
        # go stale between signal evaluation and order placement. No live
        # tick-level spread source exists in this pipeline yet, so this
        # reuses the same bar-close spread -- the news provider IS re-queried
        # fresh, the part that can genuinely change between the two calls.
        recheck_inputs = self._risk_voice_inputs(history, as_of_index)
        recheck_decision = check_risk_voice(
            symbol=symbol, order_plan=plan, news_provider=self._news_provider,
            clock=self._clock, config=self._risk_voice_cfg, **recheck_inputs,
        )
        if recheck_decision.vetoed:
            logger.warning(
                "%s %s: stale_signal -- Risk Voice re-check failed immediately before "
                "order placement -- %s", symbol, bar.time, "; ".join(recheck_decision.reasons),
            )
            journal.record_blocked_signal(
                timestamp=bar.time, symbol=symbol, block_source="risk_voice",
                reason="stale_signal: " + "; ".join(recheck_decision.reasons), direction=plan.direction,
                db_path=self._journal_db_path,
            )
            return history

        request = TradeRequest(
            symbol=symbol, direction=plan.direction, lot_size=lot,
            entry=plan.entry, stop_loss=plan.stop_loss, take_profit=plan.take_profit,
        )
        # current_atr (Phase 7b, Appendix A §4.8's abnormal-slippage check)
        # reuses the exact same ATR value the re-check above just computed --
        # no reason to recompute it a third time from the same bar.
        result = self._adapter.place_order(request, current_atr=recheck_inputs["current_atr"])
        opened_at = self._clock.now()
        if result.success:
            logger.info(
                "%s %s: order PLACED %s lot=%.2f entry=%.5f sl=%.5f tp=%.5f -- %s",
                symbol, bar.time, plan.direction, lot, plan.entry, plan.stop_loss, plan.take_profit, result.message,
            )
            notify(
                f"[AutoTrade] Trade OPENED {symbol} {plan.direction} lot={lot:.2f} "
                f"entry={plan.entry:.5f} sl={plan.stop_loss:.5f} tp={plan.take_profit:.5f} "
                f"filled={result.filled_price}"
            )
            self._shield.record_trade_opened(
                symbol=symbol, direction=plan.direction, opened_at=opened_at, swing_index=swing_index,
            )
        else:
            logger.warning("%s %s: order REJECTED -- %s", symbol, bar.time, result.message)

        # Phase 7b: Watchman needs this position's entry-time context to
        # survive past this bar -- entry price is the ACTUAL fill
        # (result.filled_price), stop_distance is the ORIGINAL plan value
        # (never a post-modification one, per
        # watchman/position_metadata.py's module docstring). Recorded
        # whenever a real broker ticket exists AND the position is actually
        # open on the broker -- either the normal success path, OR the
        # compounding-failure path where the entry fill succeeded but the
        # abnormal-slippage auto-close then failed even after a retry
        # (execution/demo_adapter.py's `OrderResult.position_still_open`):
        # that position is genuinely open and would otherwise be
        # permanently invisible to Watchman. Skipped when there's no real
        # broker ticket (NoOpBrokerAdapter dry runs never open a position
        # with any broker) or when the position was actually closed (a
        # normal rejection, or a slippage-close that DID succeed).
        #
        # 2026-07-29: ticket=1825965537 APPEARED to have had this write
        # silently never happen (an "orphan position" alert fired for it) --
        # a same-day trade-history audit then proved this write actually
        # SUCCEEDED for that ticket, and the alert was a false positive from
        # watchman/loop.py's `_reconcile_orphan_positions` re-using its
        # start-of-cycle `open_positions` snapshot after an explicit close
        # in the same cycle (fixed there via `_closed_this_cycle`). The
        # explicit success/failure logging below predates that correction
        # and stays: this function previously had NO log line at all for
        # the success path (silence was the only signal), which is exactly
        # why the false alarm was initially believed -- and a REAL failure
        # of this write remains possible and would otherwise still be
        # undiagnosable. Caught-and-logged rather than re-raised (the
        # broker-side position is genuinely open either way); the orphan
        # reconciliation is the safety net of last resort if a real write
        # failure ever occurs.
        if result.broker_ticket is not None and (result.success or result.position_still_open):
            # entry_spread_points/actual_slippage (Appendix A §5.1's daily-
            # report fields) -- entry_spread_points reuses the same
            # bar-close spread reading the immediately-preceding Risk Voice
            # re-check just computed (no live tick-level spread source
            # exists in this pipeline yet, see _risk_voice_inputs's
            # docstring); actual_slippage is the ACTUAL fill vs. the
            # intended entry price, `None` if no fill price is known.
            actual_slippage = (
                abs(result.filled_price - plan.entry) if result.filled_price is not None else None
            )
            entry_classification = _classify_entry(
                bar.time, snapshot.timeframe, opened_at, actual_slippage,
            )
            try:
                position_metadata.record_position_opened(
                    ticket=result.broker_ticket, symbol=symbol, direction=plan.direction,
                    entry_price=result.filled_price, initial_stop_distance=plan.stop_distance,
                    entry_swing_index=swing_index, opened_at=opened_at,
                    state_path=self._position_metadata_path,
                    entry_spread_points=recheck_inputs["current_spread_points"],
                    actual_slippage=actual_slippage,
                    # swing[1] is the swing bar's actual price level (low for
                    # BUY, high for SELL) -- what structure invalidation
                    # really needs, immune to restart/reseed frame shifts
                    # (2026-07-29 bugfix; see PositionMetadata.entry_swing_level).
                    entry_swing_level=swing[1],
                    entry_classification=entry_classification,
                )
                logger.info(
                    "%s %s: Watchman position metadata recorded for ticket=%s (entry=%s at %s, "
                    "classification=%s)",
                    symbol, bar.time, result.broker_ticket, result.filled_price, opened_at,
                    entry_classification,
                )
                if entry_classification != "normal":
                    logger.warning(
                        "%s %s: ticket=%s entry classified as %r (delay=%.1fs, slippage=%s) -- "
                        "worth reviewing.",
                        symbol, bar.time, result.broker_ticket, entry_classification,
                        (opened_at - bar.time).total_seconds(), actual_slippage,
                    )
            except Exception:
                logger.exception(
                    "%s %s: FAILED to record Watchman position metadata for ticket=%s -- the "
                    "broker-side position is open regardless, but Watchman will not manage/track it "
                    "until its own orphan-position reconciliation catches it later (seeding "
                    "approximate metadata from whatever price/SL are current AT THAT LATER TIME, "
                    "not this bar's real entry price/time=%s/%s). Investigate promptly.",
                    symbol, bar.time, result.broker_ticket, result.filled_price, opened_at,
                )

        return history

    def _risk_voice_inputs(self, history: pd.DataFrame, as_of_index: int) -> dict[str, float]:
        """Cheap-to-recompute inputs `check_risk_voice` needs beyond the
        `OrderPlan` itself -- computed fresh on every call (both the
        signal-time check and the order-send-time re-check) rather than
        cached, since a re-check that reused stale numbers would defeat its
        own purpose."""
        closes = history["close"].iloc[: as_of_index + 1]
        highs = history["high"].iloc[: as_of_index + 1]
        lows = history["low"].iloc[: as_of_index + 1]
        atr_series = atr(highs, lows, closes)
        return {
            "current_spread_points": float(history["spread"].iloc[as_of_index]),
            "avg_spread_points_20d": rolling_average(history["spread"], as_of_index),
            "current_atr": float(atr_series.iloc[-1]),
            "avg_atr_20d": rolling_average(atr_series, as_of_index),
        }
