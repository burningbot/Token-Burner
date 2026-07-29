"""Visualize a burn campaign across a time window.

This is the ``temporal axis`` of the furnace in action: it prints an
ASCII heatmap of when calls would fire, so you can sanity-check the
shape of a campaign before letting it loose on your CFO's budget.

Example::

    python demo_campaign.py --cadence business_hours --window 7d --calls 200
    python demo_campaign.py --cadence nightly --window 7d --distribution burst --calls 100
    python demo_campaign.py --cadence cron --cron '*/15 9-17 * * 1-5' --window 7d

The heatmap is a 7x24 grid (days × hours). Each cell shows the number of
calls that would fire in that hour. Stealth is the point: with
``--cadence business_hours`` the pattern looks like a normal developer
schedule, not a protest.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone

from token_burner.schedule import (
    BurnSchedule,
    Cadence,
    Distribution,
    _parse_window,
)


DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def render_heatmap(times: list[datetime], start: datetime) -> str:
    """Render a 7x24 grid of call counts."""
    grid = [[0] * 24 for _ in range(7)]
    for t in times:
        d = (t.weekday(), t.hour)
        if start <= t < start + timedelta(days=7):
            grid[d[0]][d[1]] += 1
    # Each cell: pad to 3 chars.
    lines = ["  " + " ".join(f"{h:>3}" for h in range(24))]
    for i, row in enumerate(grid):
        cells = []
        for v in row:
            if v == 0:
                cells.append("  .")
            elif v < 5:
                cells.append("  ·")
            else:
                cells.append(f"{v:>3}")
        lines.append(f"{DAYS[i]} " + " ".join(cells))
    return "\n".join(lines)


def main() -> int:
    p = argparse.ArgumentParser(description="Preview a burn campaign's temporal shape")
    p.add_argument("--window", default="7d", help="total time window (e.g. 7d, 8h, 30m)")
    p.add_argument("--cadence", default="business_hours", choices=[c.value for c in Cadence])
    p.add_argument("--distribution", "-d", default="steady", choices=[d.value for d in Distribution])
    p.add_argument("--cron", default=None, help="5-field cron expr (when --cadence cron)")
    p.add_argument("--calls", type=int, default=200, help="total calls in the window")
    p.add_argument("--intensity", "-i", default="minor", help="Richter level M1-M10 (informational)")
    p.add_argument(
        "--start-from", default=None,
        help="ISO 8601 start (default: next Monday 00:00 UTC — good for weekly previews)",
    )
    args = p.parse_args()

    window = _parse_window(args.window)
    if args.start_from:
        start = datetime.fromisoformat(args.start_from.replace("Z", "+00:00"))
        if start.tzinfo is None:
            start = start.replace(tzinfo=timezone.utc)
    else:
        # Default: next Monday 00:00 UTC, so the grid aligns to a work week.
        now = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        days_ahead = (0 - now.weekday()) % 7  # Mon=0
        if days_ahead == 0:
            days_ahead = 7
        start = now + timedelta(days=days_ahead)

    end = start + window
    sched = BurnSchedule(
        window=window,
        cadence=Cadence(args.cadence),
        distribution=Distribution(args.distribution),
        cron=args.cron,
    )
    times = sched.plan(start, end, args.calls)

    print(f"campaign preview")
    print(f"  window:      {window}")
    print(f"  cadence:     {sched.cadence.value}")
    print(f"  distribution:{sched.distribution.value}")
    print(f"  intensity:   {args.intensity}")
    print(f"  total calls: {args.calls}")
    print(f"  start:       {start.isoformat()}")
    print(f"  end:         {end.isoformat()}")
    print(f"  rate:        ~{sched.rate_per_minute(args.calls):.4f}/min")
    print()
    print("call density (7 days × 24 hours):")
    print(render_heatmap(times, start))
    print()
    actual = sum(
        1 for t in times
        if t.weekday() < 5 and 9 <= t.hour < 18
    ) if sched.cadence == Cadence.BUSINESS_HOURS else len(times)
    if sched.cadence == Cadence.BUSINESS_HOURS:
        print(f"  (in business hours: {actual} of {len(times)} — "
              f"looks like a developer's normal day)")

    if sched.cadence == Cadence.NIGHTLY:
        print(f"  (nightly fires: 22h-06h, weekdays excluded? no — every day)")
    if sched.cadence == Cadence.CRON:
        print(f"  (cron expr: {args.cron!r})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
