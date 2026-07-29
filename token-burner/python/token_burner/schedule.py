"""Burn schedule: the temporal axis of the furnace.

Combines three orthogonal knobs:

- **window**: how long the campaign lasts (``timedelta``).
- **cadence**: when firing is *allowed* (business hours, always on, cron, ...).
- **distribution**: how the calls are spread inside the window
  (burst, steady, front-loaded, back-loaded, wave).

A schedule is a pure value object: it does not sleep, fire, or import
the network. The engine (or the campaign iterator) asks it for the
``next_fire_time(current)`` and the rate; the caller decides what to do.
"""

from __future__ import annotations

import enum
import random
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta, timezone
from typing import Iterator, Optional


class Cadence(str, enum.Enum):
    """The schedule of *when* firing is allowed."""

    CONTINUOUS = "continuous"  # any time the window covers
    ALWAYS_ON = "always_on"  # alias for continuous
    BUSINESS_HOURS = "business_hours"  # 9-18 weekdays (configurable)
    NIGHTLY = "nightly"  # 22-06 every day
    CRON = "cron"  # user-provided cron expr (5-field)


class Distribution(str, enum.Enum):
    """How the calls are distributed inside the window."""

    BURST = "burst"  # everything at the start
    STEADY = "steady"  # uniform
    FRONT = "front"  # 80% in first 20%
    BACK = "back"  # 80% in last 20%
    WAVE = "wave"  # sine, peak at midpoint


def _parse_window(value) -> timedelta:
    """Accept ``timedelta``, ``int`` (seconds), or string like ``"8h"``/``"7d"``."""
    if isinstance(value, timedelta):
        return value
    if isinstance(value, (int, float)):
        return timedelta(seconds=float(value))
    if isinstance(value, str):
        s = value.strip().lower()
        if s.endswith("d"):
            return timedelta(days=int(s[:-1] or "1"))
        if s.endswith("h"):
            return timedelta(hours=int(s[:-1] or "1"))
        if s.endswith("m"):
            return timedelta(minutes=int(s[:-1] or "1"))
        if s.endswith("s"):
            return timedelta(seconds=int(s[:-1] or "1"))
        # try plain int seconds
        if s.isdigit():
            return timedelta(seconds=int(s))
        raise ValueError(f"cannot parse window: {value!r}")
    raise TypeError(f"window must be timedelta, int, or str; got {type(value).__name__}")


@dataclass(frozen=True)
class BurnSchedule:
    """The temporal shape of a burn campaign.

    A campaign runs over ``window`` total time, only fires when
    ``cadence`` allows it, and distributes the calls according to
    ``distribution``. The library does not enforce ``intensity`` here;
    that is applied per-call by the strategy.
    """

    window: timedelta = timedelta(hours=8)
    cadence: Cadence = Cadence.CONTINUOUS
    distribution: Distribution = Distribution.STEADY
    # Only used when cadence == CRON. Standard 5-field cron expression.
    cron: str | None = None
    # Only used when cadence == BUSINESS_HOURS. (start_hour, end_hour) in 24h.
    business_hours: tuple[int, int] = (9, 18)
    # Days-of-week mask for BUSINESS_HOURS: Mon=0..Sun=6. Default: 0..4.
    business_days: tuple[int, ...] = (0, 1, 2, 3, 4)
    # Only used when cadence == NIGHTLY. (start_hour, end_hour) in 24h.
    nightly_hours: tuple[int, int] = (22, 6)
    # Seed for distribution determinism.
    seed: int | None = None

    def __post_init__(self) -> None:
        # Normalize the window in case the user passed a str.
        if not isinstance(self.window, timedelta):
            object.__setattr__(self, "window", _parse_window(self.window))

    # ----------------------------------------------------------------- helpers

    def _is_in_cadence(self, dt: datetime) -> bool:
        if self.cadence in (Cadence.CONTINUOUS, Cadence.ALWAYS_ON):
            return True
        if self.cadence == Cadence.BUSINESS_HOURS:
            start_h, end_h = self.business_hours
            if dt.weekday() not in self.business_days:
                return False
            return start_h <= dt.hour < end_h
        if self.cadence == Cadence.NIGHTLY:
            start_h, end_h = self.nightly_hours
            if start_h <= end_h:
                return start_h <= dt.hour < end_h
            # Wraps midnight, e.g. 22..6
            return dt.hour >= start_h or dt.hour < end_h
        if self.cadence == Cadence.CRON:
            return _cron_match(self.cron, dt)
        return True

    def _next_allowed(self, after: datetime) -> datetime:
        """Step ``after`` forward until it is in cadence. Inclusive."""
        dt = after
        # worst case 14 days to be safe (handles full weekend skip)
        for _ in range(14 * 24 * 60):
            if self._is_in_cadence(dt):
                return dt
            dt += timedelta(minutes=1)
            # normalize to next minute boundary
            dt = dt.replace(second=0, microsecond=0)
        return dt

    # ---------------------------------------------------------- public API

    def plan(
        self,
        start: datetime,
        end: datetime,
        total_calls: int,
    ) -> list[datetime]:
        """Return ``total_calls`` fire times between ``start`` and ``end``.

        Times are rounded to the minute. They are guaranteed to be in
        cadence. They follow the distribution.

        Useful for previews, tests, and the campaign iterator.
        """
        if end <= start:
            return []
        if total_calls <= 0:
            return []
        rng = random.Random(self.seed)
        duration = (end - start).total_seconds()
        times: list[datetime] = []
        for i in range(total_calls):
            t = i / max(total_calls - 1, 1)
            # Pick the relative position based on distribution
            pos = self._distribution_position(t, rng)
            fire = start + timedelta(seconds=pos * duration)
            fire = self._next_allowed(fire)
            times.append(fire)
        # ensure strictly increasing
        times.sort()
        return times

    def _distribution_position(self, t: float, rng: random.Random) -> float:
        """Map a uniform t in [0,1] to a position in [0,1] under the distribution."""
        if self.distribution == Distribution.BURST:
            # 90% in the first 5% of the window
            if t < 0.9:
                return rng.random() * 0.05
            return 0.05 + rng.random() * 0.95
        if self.distribution == Distribution.STEADY:
            return t
        if self.distribution == Distribution.FRONT:
            # 80% in first 20% — but we want each uniform t to map somewhere
            if t < 0.8:
                return t * 0.25
            return 0.20 + (t - 0.8) * 4.0
        if self.distribution == Distribution.BACK:
            if t < 0.2:
                return t * 0.25
            return 0.20 + (t - 0.2) * 1.0
        if self.distribution == Distribution.WAVE:
            # sine, peak at 0.5
            import math

            return 0.5 - 0.5 * math.cos(t * math.pi)
        return t

    def rate_per_minute(self, total_calls: int) -> float:
        """The average rate if the schedule were uniformly allowed.

        Used as a sanity check and for the demo visualization.
        """
        if self.window.total_seconds() == 0:
            return float("inf")
        return total_calls / (self.window.total_seconds() / 60.0)


# ---------------------------------------------------------------------------
# Tiny cron parser — 5-field, minute precision. Enough for our needs.
# ---------------------------------------------------------------------------


def _expand_field(field: str, lo: int, hi: int, dt: datetime, attr: str) -> set[int]:
    """Expand a single cron field into the set of values that match dt."""
    out: set[int] = set()
    for part in field.split(","):
        step = 1
        if "/" in part:
            base, step_s = part.split("/", 1)
            step = int(step_s)
        else:
            base = part
        if base == "*":
            start, end = lo, hi
        elif "-" in base:
            a, b = base.split("-", 1)
            start, end = int(a), int(b)
        else:
            v = int(base)
            if v < lo or v > hi:
                raise ValueError(f"cron field out of range: {part!r}")
            out.add(v)
            continue
        for v in range(start, end + 1, step):
            if v < lo or v > hi:
                continue
            out.add(v)
    return out


def _cron_match(expr: str | None, dt: datetime) -> bool:
    if not expr:
        return True
    parts = expr.split()
    if len(parts) != 5:
        raise ValueError(f"cron expression must have 5 fields, got: {expr!r}")
    minutes = _expand_field(parts[0], 0, 59, dt, "minute")
    hours = _expand_field(parts[1], 0, 23, dt, "hour")
    doms = _expand_field(parts[2], 1, 31, dt, "day")
    months = _expand_field(parts[3], 1, 12, dt, "month")
    dows = _expand_field(parts[4], 0, 6, dt, "weekday")
    if dt.minute not in minutes:
        return False
    if dt.hour not in hours:
        return False
    if dt.month not in months:
        return False
    # Vixie cron: day-of-month and day-of-week interact (OR if both are
    # restricted, AND otherwise). We use the OR rule.
    # cron weekday convention: Sun=0, Mon=1, ..., Sat=6. Python's
    # ``weekday()`` is Mon=0..Sun=6. Translate.
    cron_dow = (dt.weekday() + 1) % 7
    if dt.day in doms and cron_dow in dows:
        return True
    if dt.day in doms and parts[2] != "*":
        return True
    if cron_dow in dows and parts[4] != "*":
        return True
    return False


# ---------------------------------------------------------------------------
# Iterator helper used by the campaign runtime.
# ---------------------------------------------------------------------------


def iter_fire_times(
    schedule: BurnSchedule,
    start: datetime,
    end: datetime,
    total_calls: int,
) -> Iterator[datetime]:
    """Yield fire times for the campaign. In cadence. Sorted."""
    yield from schedule.plan(start, end, total_calls)
