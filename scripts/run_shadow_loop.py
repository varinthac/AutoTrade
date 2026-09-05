#!/usr/bin/env python3
"""Phase 3d: continuous demo shadow-running loop -- the full
feed -> council(trivial_signal) -> risk(CFO sizing) -> execution pipeline,
run continuously against the MT5 demo account (spec.md §6 Phase 3d). This is
the Phase-3 stand-in for what will eventually become run_sandbox.py/run_live.py.

Defaults to --adapter noop (dry run, no MT5 orders ever sent). Passing
--adapter demo is what actually places real orders on the demo account and
must be requested explicitly every run, per spec.md §7 fail-safe defaults.

    python scripts/run_shadow_loop.py [--adapter noop|demo] [--seed-bars N]
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import MetaTrader5 as mt5
import pandas as pd

from autotrade.common import pid_file
from autotrade.common.clock import Clock, RealClock
from autotrade.common.config import (
    REPO_ROOT,
    MT5Credentials,
    load_finnhub_api_key,
    load_mt5_credentials,
    load_yaml_config,
)
from autotrade.common.mt5_connection import mt5_session
from autotrade.common.mt5_time import ServerClock
from autotrade.common.symbols import to_broker_name
from autotrade.council.finnhub_news_calendar import FinnhubNewsCalendarProvider
from autotrade.council.mql5_calendar_provider import MQL5CalendarProvider, resolve_commondata_path
from autotrade.council.news_calendar import NewsCalendarProvider, StubNewsCalendarProvider
from autotrade.council.risk_voice import RiskVoiceConfig
from autotrade.execution.adapter import BrokerAdapter
from autotrade.execution.demo_adapter import DEFAULT_MAGIC, ThrottledDemoAdapter
from autotrade.execution.noop_adapter import NoOpBrokerAdapter
from autotrade.feed.poller import TIMEFRAME_MAP
from autotrade.notify.telegram import notify
from autotrade.orchestrator.shadow_loop import ShadowLoop, ShadowLoopConfig
from autotrade.risk.circuit_breaker import DEFAULT_STATE_PATH, CircuitBreaker
from autotrade.shield.checkpoint import Shield
from autotrade.store.models import DEFAULT_LIVE_DB_PATH, DEFAULT_PAPER_DB_PATH
from autotrade.watchman.autotrading_watchdog import AutoTradingWatchdog
from autotrade.watchman.connectivity_watchdog import ConnectivityWatchdog, ConnectivityWatchdogConfig
from autotrade.watchman.evaluate import WatchmanConfig
from autotrade.watchman.loop import WatchmanLoop
from autotrade.watchman.news_protection import NewsProtectionConfig
from autotrade.watchman.position_metadata import DEFAULT_STATE_PATH as DEFAULT_POSITION_METADATA_PATH
from autotrade.watchman.position_metadata import (
    CorruptPositionMetadataError,
    get_all_tracked_tickets,
    get_position_metadata,
)

logger = logging.getLogger(__name__)

# Where per-run log files are written (see _configure_logging() below) --
# module-level constant so tests can monkeypatch it to a tmp_path, same
# pattern as pid_file.DEFAULT_PID_PATH. Absolute (anchored to REPO_ROOT), not
# a bare relative "logs" -- a relative path silently resolves against
# whatever the *caller's* current working directory happens to be (SSH,
# Task Scheduler, and a human's RDP console can all differ), which was found
# 2026-07-24 to leave a run's log file written somewhere other than
# C:\AutoTrade\logs with zero indication anything was wrong.
LOG_DIR = REPO_ROOT / "logs"

DEFAULT_SEED_BARS = 200

# Phase 9 (formal paper-trading validation, spec.md §6 row 9) -- which trade
# journal DB this run's trades are recorded into, matching run_auditor.py's
# own `_MODE_DB_PATHS` mode/path convention so `run_auditor.py daily/
# promotion --mode paper` actually sees what this loop records. Defaults to
# "paper" (the safer default -- a --mode live run should be requested
# explicitly, same fail-safe-default philosophy as --adapter defaulting to
# noop) even though this loop, as of Phase 9, only ever runs against the IC
# Markets DEMO account regardless of --mode; --mode live is reserved for
# Phase 11's actual live-account ramp, wired now so that transition needs no
# further plumbing changes.
_MODE_DB_PATHS = {"paper": DEFAULT_PAPER_DB_PATH, "live": DEFAULT_LIVE_DB_PATH}


def seed_history(symbol: str, timeframe: str, bars: int, symbol_map: dict[str, str]) -> pd.DataFrame:
    """Fetch the last `bars` fully-closed bars to seed the rolling window
    build_trade_idea() needs for EMA20/50 and swing detection. Requires an
    active mt5_session(). Position 1 (not 0) skips the still-forming bar,
    same convention as feed/poller.fetch_last_closed_bar."""
    broker_symbol = to_broker_name(symbol, symbol_map)
    mt5_timeframe = TIMEFRAME_MAP[timeframe]
    rates = mt5.copy_rates_from_pos(broker_symbol, mt5_timeframe, 1, bars)
    if rates is None or len(rates) == 0:
        code, desc = mt5.last_error()
        raise RuntimeError(
            f"copy_rates_from_pos({broker_symbol!r}) returned nothing while seeding history: [{code}] {desc}"
        )

    df = pd.DataFrame(rates)
    df["time"] = pd.to_datetime(df["time"], unit="s")
    return df


def _min_seed_bars_for_open_positions(
    symbol: str, default_seed_bars: int, position_metadata_path: Path,
) -> int:
    """2026-07-29 incident: `watchman/exit_conditions.py`'s own documented
    contract requires `entry_swing_index <= as_of_index` -- `entry_swing_index`
    is a positional index into the SPECIFIC in-memory history DataFrame that
    was active when a position was opened. A restart reseeds history from
    scratch at `default_seed_bars` (200) bars regardless of how long the
    PREVIOUS process had been accumulating bars for (up to `max_history_bars`,
    500) -- a position opened late in a long-running process's life can carry
    an `entry_swing_index` well past the freshly-reseeded array's highest
    valid index, so `check_structure_invalidation` correctly raises (its own
    guard against silently reading the wrong bar) rather than mismanaging the
    position -- but the practical effect is Watchman skips structure-
    invalidation/time-stop management for that position until enough new bars
    close to catch back up (its broker-side stop-loss still protects it
    throughout).

    This closes that gap at its source: read the currently-tracked
    `PositionMetadata` for `symbol` and seed at least `entry_swing_index + 1`
    bars whenever that's more than the default, so `as_of_index` covers it
    from startup. Never returns LESS than `default_seed_bars`. Fails safe to
    `default_seed_bars` on a corrupt metadata file -- same behavior as before
    this existed, not a NEW way for startup to fail."""
    try:
        tickets = get_all_tracked_tickets(position_metadata_path)
    except CorruptPositionMetadataError:
        logger.warning(
            "_min_seed_bars_for_open_positions: %s is corrupt/unreadable -- seeding %s with the "
            "default %d bars only (any open position for it may hit the entry_swing_index guard "
            "in watchman/exit_conditions.py until this resolves).",
            position_metadata_path, symbol, default_seed_bars,
        )
        return default_seed_bars

    max_entry_swing_index = -1
    for ticket in tickets:
        meta = get_position_metadata(ticket, position_metadata_path)
        if meta is not None and meta.symbol == symbol:
            max_entry_swing_index = max(max_entry_swing_index, meta.entry_swing_index)

    required = max_entry_swing_index + 1
    if required > default_seed_bars:
        logger.info(
            "%s: an open tracked position needs entry_swing_index=%d covered -- seeding %d bars "
            "instead of the default %d so it's manageable from startup.",
            symbol, max_entry_swing_index, required, default_seed_bars,
        )
        return required
    return default_seed_bars


def _read_autotrading_state() -> bool | None:
    """Reads the MT5 terminal's AutoTrading toggle fresh each poll cycle --
    kept as a small standalone callable (rather than importing MetaTrader5
    into `orchestrator/shadow_loop.py` directly) so that module can stay
    MT5-import-free, matching its existing dependency-injection style. See
    `watchman/autotrading_watchdog.py`'s module docstring for why this
    exists. Must be called from inside an active `mt5_session()`."""
    info = mt5.terminal_info()
    if info is None:
        return None
    return info.trade_allowed


def build_adapter(
    name: str, creds: MT5Credentials, clock: RealClock, order_cfg: dict | None = None,
    journal_db_path=None, circuit_breaker: CircuitBreaker | None = None,
    journal_clock: Clock | None = None,
) -> BrokerAdapter:
    if name == "noop":
        return NoOpBrokerAdapter()
    if name == "demo":
        order_cfg = order_cfg or {}
        return ThrottledDemoAdapter(
            creds, clock,
            journal_clock=journal_clock,
            max_retries=order_cfg.get("max_retries", 2),
            retry_delay_sec=order_cfg.get("retry_delay_sec", 3),
            market_closed_retry_delay_sec=order_cfg.get("market_closed_retry_delay_sec", 45),
            market_closed_max_retries=order_cfg.get("market_closed_max_retries", 2),
            max_entry_slippage_atr=order_cfg.get("max_entry_slippage_atr", 0.3),
            min_rr_after_slippage=order_cfg.get("min_rr_after_slippage", 1.3),
            journal_db_path=journal_db_path,
            circuit_breaker=circuit_breaker,
        )
    raise ValueError(f"unknown --adapter {name!r}")


def build_news_provider(clock: RealClock) -> NewsCalendarProvider:
    """Provider priority order (highest first) -- must be called from
    inside an active `mt5_session()` for (1) to ever be selected (see
    `main()`'s wiring):

      1. `MQL5CalendarProvider` -- MT5's own free, built-in economic
         calendar, exported to a CSV by `mql5/NewsCalendarExporter.mq5` (an
         MQL5 Service running inside the terminal) and read here via
         `resolve_commondata_path()`. The only genuinely-working candidate
         found so far -- `council/news_calendar.py`'s module docstring has
         the full history of why every paid-API candidate below it was
         rejected. Selected whenever `mt5.terminal_info()` resolves a
         `commondata_path`, i.e. whenever an MT5 session is actually
         active, regardless of whether the exporting Service has been
         started in the terminal yet -- if it hasn't,
         `MQL5CalendarProvider` itself fails safe (returns `None` on every
         call) until it is, per its own module docstring.
      2. `FinnhubNewsCalendarProvider` -- fallback if `FINNHUB_API_KEY` is
         set, though currently gated behind a paid plan (HTTP 403) on
         every key tried so far -- see `finnhub_news_calendar.py`'s module
         docstring.
      3. `StubNewsCalendarProvider` -- always returns `None`; see
         `council/news_calendar.py`'s module docstring for why the stub
         means every trade gets vetoed on the news condition.

    `resolve_commondata_path()` is retried a few times (`_resolve_commondata_path_with_retry`)
    before falling through to (2)/(3) -- called exactly once, at loop
    startup, to pick the provider for the ENTIRE process lifetime, so a
    transient `mt5.terminal_info()` hiccup at that one instant (the
    terminal still finishing startup -- including right after
    `common/calendar_export_watchdog.py`'s own kill-and-relaunch recovery)
    used to permanently downgrade the whole run even though MT5 recovers
    seconds later (2026-07-28 audit finding).
    """
    commondata_path = _resolve_commondata_path_with_retry()
    if commondata_path:
        logger.info(
            "Using MQL5CalendarProvider -- MT5 terminal_info() resolved commondata_path=%s "
            "(still fails safe to None on every call until NewsCalendarExporter.mq5's Service "
            "is started in the terminal's Navigator panel).",
            commondata_path,
        )
        return MQL5CalendarProvider(commondata_path, clock=clock)

    api_key = load_finnhub_api_key()
    if api_key:
        logger.info("Using FinnhubNewsCalendarProvider -- FINNHUB_API_KEY is configured.")
        return FinnhubNewsCalendarProvider(api_key, clock=clock)
    logger.warning(
        "MQL5 calendar unavailable (no active MT5 session?) and FINNHUB_API_KEY not set in .env -- "
        "falling back to StubNewsCalendarProvider. Per Risk Voice's fail-safe rule (Appendix A "
        "§1.5), this means EVERY trade will be vetoed on the news condition until a real provider "
        "is available (see council/news_calendar.py)."
    )
    return StubNewsCalendarProvider()


def _resolve_commondata_path_with_retry(attempts: int = 3, delay_sec: float = 5.0) -> str | None:
    """A few retries with a short delay, costing nothing at one-time loop
    startup, so a transient `mt5.terminal_info()` failure doesn't lock the
    whole run into a lesser news provider -- see `build_news_provider`'s
    docstring for why this matters."""
    for attempt in range(1, attempts + 1):
        commondata_path = resolve_commondata_path()
        if commondata_path:
            return commondata_path
        if attempt < attempts:
            logger.warning(
                "resolve_commondata_path() returned None on attempt %d/%d -- MT5 session may still be "
                "starting up. Retrying in %.0fs before falling back to a lesser news provider.",
                attempt, attempts, delay_sec,
            )
            time.sleep(delay_sec)
    return None


def _configure_logging(log_dir: Path) -> None:
    """Console logging (StreamHandler) always works; a per-run timestamped
    FileHandler is added on top so a closed console window, machine restart,
    or crash still leaves a durable record on disk -- previously this loop
    only ever logged to the console, so any of those left zero trace of what
    it had done. The file mirrors the console exactly (same level, same
    format) -- this is a mirror, not a separate debug/info split.

    Filename uses run_backtest.py's own report-envelope timestamp convention
    (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")) for consistency
    across the project, rather than inventing a new format -- this is just a
    filesystem artifact for human debugging, not a trading-decision
    timestamp, so wall-clock time at process startup (not broker server
    time) is fine. Log files accumulate under log_dir and are NOT
    auto-pruned -- no existing retention/cleanup mechanism exists elsewhere
    in this codebase to match, and deleting trading logs should be a human
    decision, not a silent automatic one.

    If log_dir can't be created or written to (fresh machine, permissions),
    this falls back to console-only logging with a warning rather than
    raising -- a logging setup problem must never prevent the shadow loop
    from trading, but it also shouldn't be silently swallowed.
    """
    handlers: list[logging.Handler] = [logging.StreamHandler()]
    file_log_error: OSError | None = None
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        handlers.append(logging.FileHandler(log_dir / f"shadow_loop_{stamp}.log", encoding="utf-8"))
    except OSError as exc:
        file_log_error = exc

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", handlers=handlers, force=True,
    )
    if file_log_error is not None:
        logger.warning(
            "Could not set up file logging under %s (%s) -- continuing with console-only logging.",
            log_dir, file_log_error,
        )


def main() -> int:
    _configure_logging(LOG_DIR)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "--adapter", choices=["noop", "demo"], default="noop",
        help="noop (default, dry run, no orders sent) or demo (places real orders on the MT5 demo account)",
    )
    parser.add_argument(
        "--seed-bars", type=int, default=DEFAULT_SEED_BARS,
        help=f"Number of closed bars to seed the rolling history with (default {DEFAULT_SEED_BARS})",
    )
    parser.add_argument("--poll-interval-sec", type=float, default=5.0)
    parser.add_argument(
        "--max-iterations", type=int, default=None,
        help="Stop after this many poll iterations (mainly for smoke-testing); default runs forever",
    )
    parser.add_argument(
        "--mode", choices=["paper", "live"], default="paper",
        help="Which trade-journal DB to record into (default: paper), matching run_auditor.py's "
             "--mode -- does not change which broker account is traded (that's --adapter)",
    )
    args = parser.parse_args()

    journal_db_path = _MODE_DB_PATHS[args.mode]
    creds = load_mt5_credentials()

    # Double-launch guard (start/stop workflow, scripts/autotrade_control.py):
    # refuse to start a second instance while a previous one's PID file shows
    # it's genuinely still running -- checked here, before touching MT5 at
    # all, so a refused start never opens a second competing terminal
    # connection. A PID file left behind by a prior crash (process no longer
    # running) is stale and simply overwritten below once startup proceeds.
    existing_pid = pid_file.read()
    if existing_pid is not None and pid_file.is_pid_running(existing_pid):
        logger.error(
            "Start requested but AutoTrade is already running (PID %d) -- refusing to start a "
            "second instance.", existing_pid,
        )
        notify(f"[AutoTrade] ⚠️ Start requested but AutoTrade is already running (PID {existing_pid}).")
        return 1
    if existing_pid is not None:
        logger.warning(
            "Stale PID file found (pid=%d not running) -- proceeding, will overwrite it.", existing_pid,
        )

    cfg = load_yaml_config("base")
    symbols = list(cfg["symbols"].keys())
    symbol_map = cfg["symbols"]
    timeframe = cfg["global"]["timeframe"]

    # CircuitBreaker/ShadowLoop need MT5 broker server time, not wall-clock
    # UTC -- server_now()'s daily-loss reset boundary is server-day-based
    # (see risk/circuit_breaker.py's module docstring). Built before
    # build_adapter() below (moved up from its original position) so the
    # same instance can be threaded into ThrottledDemoAdapter's own rare
    # abnormal-slippage self-close path, not just WatchmanLoop -- both need
    # to feed the SAME circuit breaker so consecutive-loss/daily-P&L state
    # isn't split across two separate trackers.
    reference_symbol_broker_name = to_broker_name(symbols[0], symbol_map)
    loop_clock = ServerClock(reference_symbol_broker_name)

    circuit_breaker = CircuitBreaker(
        daily_loss_limit_pct=cfg["cfo"]["daily_loss_limit_pct"],
        max_consecutive_losses=cfg["cfo"]["max_consecutive_losses"],
        max_drawdown_halt_pct=cfg["cfo"]["max_drawdown_halt_pct"],
        state_path=DEFAULT_STATE_PATH,
        # 2026-08-24: this was omitted, so every gate-trip anomaly the
        # breaker recorded went to journal.get_engine()'s DEFAULT database
        # instead of the mode's own (`trade_journal_paper.sqlite` in paper
        # mode) -- three real `circuit_breaker_trigger` events between
        # 2026-08-06 and 2026-08-20 landed in an orphan `trade_journal.sqlite`
        # that holds no trades and that nothing reads. The Telegram alerts
        # still fired (record_anomaly_event notifies before it writes), so
        # the halts were never invisible in the moment -- but the daily
        # report's anomaly counts and any auditor check for HEAVY_CB_MARKER
        # (Appendix A §5.2's live-ramp gate) read the mode DB and therefore
        # could never see one.
        journal_db_path=journal_db_path,
    )

    # Adapter throttle timing only needs a monotonically-advancing clock, not
    # server time specifically -- RealClock is fine here and avoids an extra
    # MT5 round-trip per place_order() call.
    #
    # Its journal writes and its MT5-timestamp comparisons are a different
    # matter and need SERVER time, so the adapter takes the same second clock
    # ConnectivityWatchdog already does (2026-09-05 fix -- passing only
    # RealClock is what stamped 11 anomaly rows in UTC and silently disabled
    # `_resolve_ambiguous_place`; see that module's `journal_clock` comment).
    adapter_clock = RealClock()
    adapter = build_adapter(
        args.adapter, creds, adapter_clock, order_cfg=cfg["order"], journal_db_path=journal_db_path,
        circuit_breaker=circuit_breaker, journal_clock=loop_clock,
    )
    if args.adapter == "noop":
        logger.info("Using NoOpBrokerAdapter -- dry run, no orders will be sent to any broker.")
    else:
        logger.warning("Using ThrottledDemoAdapter -- REAL orders will be sent to the MT5 demo account.")

    shield = Shield(
        min_rr=cfg["shield"]["min_rr"],
        max_correlation=cfg["shield"]["max_correlation"],
        max_positions_per_symbol=cfg["shield"]["max_positions_per_symbol"],
        max_positions_total=cfg["shield"]["max_positions_total"],
        total_risk_ceiling_pct=cfg["shield"]["total_risk_ceiling_pct"],
        duplicate_signal_cooldown_hours=cfg["shield"]["duplicate_signal_cooldown_hours"],
    )
    loop_cfg = ShadowLoopConfig(
        risk_per_trade_pct=cfg["cfo"]["risk_per_trade_pct"],
        sl_buffer_atr=cfg["order"]["sl_buffer_atr"],
        sl_min_atr=cfg["order"]["sl_min_atr"],
        sl_max_atr=cfg["order"]["sl_max_atr"],
        tp_r_multiple=cfg["order"]["tp_r_multiple"],
        pivot_bars=cfg["global"]["swing_pivot_bars"],
        bull_threshold=cfg["council"]["bull_threshold"],
        bear_threshold=cfg["council"]["bear_threshold"],
        conflict_threshold=cfg["council"]["conflict_threshold"],
        min_lot_risk_cap_pct=cfg["cfo"]["min_lot_risk_cap_pct"],
        max_bar_age_multiple=cfg["global"]["max_bar_age_multiple"],
    )
    risk_voice_cfg = RiskVoiceConfig(
        max_spread_multiple=cfg["risk_voice"]["max_spread_multiple"],
        max_spread_points_xauusd=cfg["risk_voice"]["max_spread_points_xauusd"],
        news_blackout_before_min=cfg["risk_voice"]["news_blackout_before_min"],
        news_blackout_after_min=cfg["risk_voice"]["news_blackout_after_min"],
        max_stop_atr_multiple=cfg["risk_voice"]["max_stop_atr_multiple"],
        session_start_hour=cfg["risk_voice"]["session_start_hour"],
        session_end_hour=cfg["risk_voice"]["session_end_hour"],
        friday_close_hour=cfg["risk_voice"]["friday_close_hour"],
        max_atr_panic_multiple=cfg["risk_voice"]["max_atr_panic_multiple"],
    )
    # build_news_provider() must run inside an active mt5_session() --
    # MQL5CalendarProvider (its top-priority candidate) needs
    # mt5.terminal_info() to resolve where to read the calendar export from
    # (see build_news_provider's own docstring) -- so this whole tail of
    # main() (news provider, Watchman wiring, seeding, and the run loop
    # itself) now lives inside one `with mt5_session(creds):` block instead
    # of opening a second, separate session further down. mt5_session() is
    # reentrant (common/mt5_connection.py), so this is just a scope widening,
    # not a behavior change for anything that was already inside it.
    # Double-launch guard already passed above -- PID file is written now,
    # before entering the polling loop, and removed via `finally` on every
    # exit path (normal stop-flag-triggered return, KeyboardInterrupt, or any
    # unhandled exception) so a clean-enough shutdown never leaves it stale.
    # A hard process kill (taskkill /F, power loss, ...) is the one exit path
    # that CAN still leave it stale -- accepted, documented limitation; the
    # double-launch guard above self-heals from exactly that case on the next
    # start.
    try:
        pid_file.write(os.getpid())
    except FileExistsError as exc:
        logger.error(
            "Start requested but AutoTrade is already running -- refusing to start a second "
            "instance (lost the race to claim the PID file: %s).", exc,
        )
        notify("[AutoTrade] ⚠️ Start requested but AutoTrade is already running (lost a startup race).")
        return 1

    try:
        with mt5_session(creds):
            # Sent for both --adapter noop and --adapter demo (not just demo)
            # -- even a dry-run noop start is worth a Telegram confirmation
            # that it actually launched and reached a connected MT5 session,
            # rather than leaving the user checking a silent console window.
            notify(f"[AutoTrade] 🟢 AutoTrade started (adapter={args.adapter}, mode={args.mode}, symbols={symbols}).")

            # RealClock is fine here too -- the Finnhub provider's cache TTL
            # only needs monotonically-advancing wall-clock time, not server
            # time (same rationale as adapter_clock above).
            news_provider = build_news_provider(adapter_clock)

            watchman_config = WatchmanConfig(
                breakeven_at_r=cfg["watchman"]["breakeven_at_r"],
                trail_start_r=cfg["watchman"]["trail_start_r"],
                trail_distance_atr=cfg["watchman"]["trail_distance_atr"],
                time_stop_hours=cfg["watchman"]["time_stop_hours"],
                dead_trade_r_band=cfg["watchman"]["dead_trade_r_band"],
                breakeven_enabled=cfg["watchman"]["breakeven_enabled"],
                trail_enabled=cfg["watchman"]["trail_enabled"],
            )
            news_protection_cfg = NewsProtectionConfig(
                news_window_minutes=cfg["watchman"]["news_window_minutes"],
                profit_threshold_r=cfg["watchman"]["news_profit_threshold_r"],
                close_mode=cfg["watchman"]["news_close_mode"],
            )
            # Connectivity's own elapsed-duration/reconnect-detection math is a
            # wall-clock-elapsed-time question ("how long has it actually
            # been"), not a server-day-boundary one -- RealClock, same rationale
            # as adapter_clock/news_provider's clock above. The journal write
            # (AnomalyEventRecord.timestamp) is different: store/journal.py's
            # day-boundary queries bucket by MT5 SERVER day, so that timestamp
            # must come from loop_clock (the same ServerClock already wired for
            # CircuitBreaker/ShadowLoop/WatchmanLoop) instead, per
            # connectivity_watchdog.py's module docstring.
            connectivity_watchdog = ConnectivityWatchdog(
                adapter_clock, ConnectivityWatchdogConfig(timeout_minutes=cfg["watchman"]["connectivity_timeout_minutes"]),
                journal_clock=loop_clock,
            )
            watchman_loop = WatchmanLoop(
                adapter=adapter, watchman_config=watchman_config, news_provider=news_provider,
                news_protection_config=news_protection_cfg, connectivity_watchdog=connectivity_watchdog,
                circuit_breaker=circuit_breaker,
                # DEFAULT_MAGIC -- build_adapter() never overrides ThrottledDemoAdapter's own
                # `magic` (order_cfg has no such key), so this always matches; see
                # WatchmanLoop.__init__'s own_magic docstring for why this must stay in sync.
                own_magic=DEFAULT_MAGIC,
                symbol_map=symbol_map, state_path=DEFAULT_POSITION_METADATA_PATH,
                journal_db_path=journal_db_path,
            )
            # AutoTradingWatchdog has no elapsed-duration math of its own (unlike
            # ConnectivityWatchdog) -- journal_clock is the only clock it needs,
            # and it must be server time for the same reason as connectivity_watchdog
            # above (store/journal.py's day-boundary bucketing). read_autotrading_state
            # is the small MT5-touching callable ShadowLoop itself is deliberately
            # kept free of (see orchestrator/shadow_loop.py's module docstring).
            autotrading_watchdog = AutoTradingWatchdog(journal_clock=loop_clock, journal_db_path=journal_db_path)

            initial_history = {
                symbol: seed_history(
                    symbol, timeframe,
                    _min_seed_bars_for_open_positions(symbol, args.seed_bars, DEFAULT_POSITION_METADATA_PATH),
                    symbol_map,
                )
                for symbol in symbols
            }
            for symbol, df in initial_history.items():
                logger.info(
                    "Seeded %s with %d bars (%s -> %s)", symbol, len(df), df["time"].iloc[0], df["time"].iloc[-1],
                )

            shadow_loop = ShadowLoop(
                adapter=adapter, circuit_breaker=circuit_breaker, shield=shield, cfg=loop_cfg,
                initial_history=initial_history, symbol_map=symbol_map, clock=loop_clock,
                news_provider=news_provider, risk_voice_cfg=risk_voice_cfg,
                watchman_loop=watchman_loop, position_metadata_path=DEFAULT_POSITION_METADATA_PATH,
                journal_db_path=journal_db_path,
                autotrading_watchdog=autotrading_watchdog, read_autotrading_state=_read_autotrading_state,
            )
            logger.info(
                "Shadow loop starting: symbols=%s timeframe=%s adapter=%s mode=%s -- waiting for next bar close",
                symbols, timeframe, args.adapter, args.mode,
            )
            shadow_loop.run(
                symbols, timeframe, poll_interval_sec=args.poll_interval_sec, max_iterations=args.max_iterations,
            )
    finally:
        pid_file.remove()

    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        logger.info("Shadow loop stopped (Ctrl+C).")
        sys.exit(0)
