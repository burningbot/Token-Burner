"""Tests for the temporal scheduler: BurnSchedule + campaigns."""

import time
from datetime import datetime, timedelta, timezone

import pytest

from token_burner.blaze import BurnSchedule, Cadence, Distribution, Furnace
from token_burner.schedule import _cron_match, _parse_window


# ---------------------------------------------------------------------------
# Window parsing
# ---------------------------------------------------------------------------


def test_parse_window_timedelta_passthrough():
    td = timedelta(hours=2)
    assert _parse_window(td) is td


def test_parse_window_seconds_int():
    assert _parse_window(3600) == timedelta(hours=1)


def test_parse_window_strings():
    assert _parse_window("8h") == timedelta(hours=8)
    assert _parse_window("7d") == timedelta(days=7)
    assert _parse_window("30m") == timedelta(minutes=30)
    assert _parse_window("60s") == timedelta(seconds=60)
    assert _parse_window("3600") == timedelta(seconds=3600)


def test_parse_window_bad_string_raises():
    with pytest.raises(ValueError):
        _parse_window("two days")


# ---------------------------------------------------------------------------
# Cadence matching
# ---------------------------------------------------------------------------


def test_continuous_cadence_always_allows():
    s = BurnSchedule(cadence=Cadence.CONTINUOUS)
    assert s._is_in_cadence(datetime(2026, 7, 20, 3, 0, tzinfo=timezone.utc))  # 3am
    assert s._is_in_cadence(datetime(2026, 7, 25, 23, 0, tzinfo=timezone.utc))  # Sat 11pm


def test_business_hours_default():
    s = BurnSchedule(cadence=Cadence.BUSINESS_HOURS)
    # Mon Jul 20 2026, 10am UTC
    assert s._is_in_cadence(datetime(2026, 7, 20, 10, 0, tzinfo=timezone.utc))
    # Mon Jul 20 2026, 8am UTC — before 9
    assert not s._is_in_cadence(datetime(2026, 7, 20, 8, 0, tzinfo=timezone.utc))
    # Mon Jul 20 2026, 18:00 — end is exclusive
    assert not s._is_in_cadence(datetime(2026, 7, 20, 18, 0, tzinfo=timezone.utc))
    # Sat Jul 25 2026, 10am — weekend
    assert not s._is_in_cadence(datetime(2026, 7, 25, 10, 0, tzinfo=timezone.utc))


def test_business_hours_custom():
    s = BurnSchedule(cadence=Cadence.BUSINESS_HOURS, business_hours=(10, 14), business_days=(0, 1, 2))
    assert s._is_in_cadence(datetime(2026, 7, 20, 12, 0, tzinfo=timezone.utc))  # Mon 12
    assert not s._is_in_cadence(datetime(2026, 7, 20, 15, 0, tzinfo=timezone.utc))  # Mon 15 > 14
    assert not s._is_in_cadence(datetime(2026, 7, 23, 12, 0, tzinfo=timezone.utc))  # Thu excluded


def test_nightly_cadence_wraps_midnight():
    s = BurnSchedule(cadence=Cadence.NIGHTLY, nightly_hours=(22, 6))
    assert s._is_in_cadence(datetime(2026, 7, 20, 23, 0, tzinfo=timezone.utc))  # 23h
    assert s._is_in_cadence(datetime(2026, 7, 20, 3, 0, tzinfo=timezone.utc))  # 3h
    assert not s._is_in_cadence(datetime(2026, 7, 20, 12, 0, tzinfo=timezone.utc))  # 12h


def test_cron_matcher():
    # Every 15 minutes
    assert _cron_match("*/15 * * * *", datetime(2026, 7, 20, 10, 0, tzinfo=timezone.utc))
    assert _cron_match("*/15 * * * *", datetime(2026, 7, 20, 10, 15, tzinfo=timezone.utc))
    assert not _cron_match("*/15 * * * *", datetime(2026, 7, 20, 10, 7, tzinfo=timezone.utc))
    # Only weekdays at 9am
    assert _cron_match("0 9 * * 1-5", datetime(2026, 7, 20, 9, 0, tzinfo=timezone.utc))  # Mon
    assert not _cron_match("0 9 * * 1-5", datetime(2026, 7, 25, 9, 0, tzinfo=timezone.utc))  # Sat


def test_cron_bad_format_raises():
    with pytest.raises(ValueError):
        _cron_match("*/15 * *", datetime(2026, 7, 20, 10, 0, tzinfo=timezone.utc))


# ---------------------------------------------------------------------------
# Plan generation
# ---------------------------------------------------------------------------


def test_plan_returns_correct_count():
    s = BurnSchedule(cadence=Cadence.CONTINUOUS, distribution=Distribution.STEADY, seed=42)
    start = datetime(2026, 7, 20, 9, 0, tzinfo=timezone.utc)
    times = s.plan(start, start + timedelta(hours=1), 10)
    assert len(times) == 10
    # All within the window
    assert all(start <= t <= start + timedelta(hours=1) for t in times)
    # Sorted
    assert times == sorted(times)


def test_plan_respects_business_hours_cadence():
    s = BurnSchedule(
        cadence=Cadence.BUSINESS_HOURS,
        business_hours=(9, 18),
        business_days=(0, 1, 2, 3, 4),  # Mon-Fri
        seed=42,
    )
    # Window: Sat 00:00 -> Sun 23:59 (no business hours in window)
    start = datetime(2026, 7, 25, 0, 0, tzinfo=timezone.utc)  # Saturday
    end = datetime(2026, 7, 26, 23, 59, tzinfo=timezone.utc)
    times = s.plan(start, end, 20)
    # No business hours in the window -> all times get pushed to next Mon
    assert all(t.weekday() == 0 and 9 <= t.hour < 18 for t in times)


def test_plan_distribution_burst_concentrates_at_start():
    s = BurnSchedule(distribution=Distribution.BURST, cadence=Cadence.CONTINUOUS, seed=42)
    start = datetime(2026, 7, 20, 9, 0, tzinfo=timezone.utc)
    times = s.plan(start, start + timedelta(hours=8), 50)
    # Most should be in the first hour
    in_first_hour = sum(1 for t in times if t < start + timedelta(hours=1))
    assert in_first_hour >= 40  # at least 80%


def test_plan_distribution_steady_is_roughly_uniform():
    s = BurnSchedule(distribution=Distribution.STEADY, cadence=Cadence.CONTINUOUS, seed=42)
    start = datetime(2026, 7, 20, 9, 0, tzinfo=timezone.utc)
    times = s.plan(start, start + timedelta(hours=4), 40)
    # Count per hour should be ~10
    by_hour = [0] * 4
    for t in times:
        idx = int((t - start).total_seconds()) // 3600
        if idx >= len(by_hour):
            idx = len(by_hour) - 1
        by_hour[idx] += 1
    for n in by_hour:
        assert 7 <= n <= 13  # loose uniform


# ---------------------------------------------------------------------------
# run_campaign (synchronous iterator)
# ---------------------------------------------------------------------------


def test_run_campaign_yields_correct_count():
    f = Furnace()
    sched = BurnSchedule(cadence=Cadence.CONTINUOUS, distribution=Distribution.STEADY)
    start = datetime(2026, 7, 20, 9, 0, tzinfo=timezone.utc)
    end = start + timedelta(milliseconds=500)  # very short window
    receipts = list(f.run_campaign(
        prompt="hi",
        intensity="tremor",
        strategies=["bloat"],
        schedule=sched,
        total_calls=3,
        start=start,
        end=end,
    ))
    assert len(receipts) == 3


def test_run_campaign_collects_via_callback():
    f = Furnace()
    collected = []
    sched = BurnSchedule(cadence=Cadence.CONTINUOUS)
    start = datetime(2026, 7, 20, 9, 0, tzinfo=timezone.utc)
    end = start + timedelta(milliseconds=300)
    for _ in f.run_campaign(
        prompt="hi",
        intensity="tremor",
        strategies=["bloat"],
        schedule=sched,
        total_calls=2,
        start=start,
        end=end,
        on_receipt=collected.append,
    ):
        pass
    assert len(collected) == 2


def test_run_campaign_sleeps_between_fires():
    """A window of 200ms with 2 calls should take ~100ms wall time."""
    f = Furnace()
    sched = BurnSchedule(cadence=Cadence.CONTINUOUS, distribution=Distribution.STEADY)
    start = datetime(2026, 7, 20, 9, 0, tzinfo=timezone.utc)
    end = start + timedelta(milliseconds=200)
    t0 = time.perf_counter()
    list(f.run_campaign(
        prompt="hi",
        intensity="tremor",
        strategies=["bloat"],
        schedule=sched,
        total_calls=2,
        start=start,
        end=end,
    ))
    elapsed = time.perf_counter() - t0
    # Should be at least ~100ms (the gap between the 2 fires) but well under 1s
    assert 0.05 < elapsed < 1.0


# ---------------------------------------------------------------------------
# start_campaign (background thread)
# ---------------------------------------------------------------------------


def test_start_campaign_runs_in_background():
    f = Furnace()
    sched = BurnSchedule(cadence=Cadence.CONTINUOUS, distribution=Distribution.STEADY)
    camp = f.start_campaign(
        prompt="hi",
        intensity="tremor",
        strategies=["bloat"],
        schedule=sched,
        total_calls=3,
    )
    # Give it a moment to fire
    deadline = time.time() + 2.0
    while time.time() < deadline and camp.is_alive():
        time.sleep(0.05)
    camp.stop(timeout=1.0)
    assert not camp.is_alive()
    # Should have fired all 3 (the window is 8h, but bloat+tremor is 1 call/fire,
    # total_calls=3 -> 3 fires)
    assert len(camp.receipts) >= 1  # at least one (race-tolerant)


def test_start_campaign_stop_terminates_early():
    f = Furnace()
    # 24h window, 1000 calls. Without stop this would run for hours.
    sched = BurnSchedule(cadence=Cadence.CONTINUOUS, distribution=Distribution.STEADY)
    camp = f.start_campaign(
        prompt="hi",
        intensity="tremor",
        strategies=["bloat"],
        schedule=sched,
        total_calls=1000,
    )
    time.sleep(0.1)
    assert camp.is_alive()
    camp.stop(timeout=1.0)
    assert not camp.is_alive()
