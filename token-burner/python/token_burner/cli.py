"""``token-burner`` CLI.

Usage::

    token-burner burn "What is the SLA?" --intensity great
    token-burner waste "Tell me a story" --strategies bloat,recursion
    token-burner incinerate prompts.txt
    token-burner campaign "What is the SLA?" --window 7d --cadence business_hours
    token-burner price gpt-4o-mini 1000 500

The CLI is the entry point for ad-hoc load tests. Real traffic
requires ``--real`` (which reads OPENAI_API_KEY / ANTHROPIC_API_KEY
and wires a real caller).
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone

from token_burner.blaze import Furnace
from token_burner.blaze.receipt import render_receipt
from token_burner.core import Intensity, StrategyName
from token_burner.pricing import lookup
from token_burner.schedule import (
    BurnSchedule,
    Cadence,
    Distribution,
)


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="token-burner",
        description="Load testing and stress validation framework for LLM APIs.",
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    burn = sub.add_parser("burn", help="burn a single prompt and print the receipt")
    burn.add_argument("prompt", help="the prompt to burn")
    burn.add_argument("--intensity", "-i", default="minor", choices=[i.value for i in Intensity])
    burn.add_argument(
        "--strategies", "-s",
        default="bloat,redundancy",
        help="comma-separated list, or 'all' or 'none'",
    )
    burn.add_argument("--real", action="store_true", help="use a real provider (requires API key)")

    waste = sub.add_parser("waste", help="waste tokens with prejudice")
    waste.add_argument("prompt")
    waste.add_argument("--intensity", "-i", default="strong", choices=[i.value for i in Intensity])
    waste.add_argument("--strategies", "-s", default="all")
    waste.add_argument("--real", action="store_true")

    inc = sub.add_parser("incinerate", help="incinerate a batch of prompts (one per line)")
    inc.add_argument("file", type=argparse.FileType("r"), default=sys.stdin)
    inc.add_argument("--intensity", "-i", default="great", choices=[i.value for i in Intensity])
    inc.add_argument("--real", action="store_true")

    price = sub.add_parser("price", help="estimate the cost of a call")
    price.add_argument("model")
    price.add_argument("input_tokens", type=int)
    price.add_argument("output_tokens", type=int)
    price.add_argument("--provider", "-p", default="openai", choices=["openai", "anthropic"])

    # ----- campaign: spread the burn across a time window -----------------
    camp = sub.add_parser(
        "campaign",
        help="spread a load test across a time window (realistic cadences)",
    )
    camp.add_argument("prompt", help="the prompt to burn repeatedly")
    camp.add_argument("--window", default="8h", help="total time window, e.g. 8h, 7d, 30m, 3600")
    camp.add_argument(
        "--cadence", default="continuous",
        choices=[c.value for c in Cadence],
        help="when firing is allowed",
    )
    camp.add_argument(
        "--distribution", "-d", default="steady",
        choices=[d.value for d in Distribution],
        help="how the calls are spread inside the window",
    )
    camp.add_argument("--cron", default=None, help="cron expression (when --cadence cron)")
    camp.add_argument(
        "--intensity", "-i", default="minor",
        choices=[i.value for i in Intensity],
    )
    camp.add_argument(
        "--strategies", "-s", default="bloat,redundancy",
        help="comma-separated list, or 'all' or 'none'",
    )
    camp.add_argument(
        "--calls", type=int, default=100,
        help="total calls to fire across the window",
    )
    camp.add_argument(
        "--background", action="store_true",
        help="run in a background thread (returns immediately)",
    )
    camp.add_argument(
        "--start-from", default=None,
        help="ISO 8601 start time (default: now). Use to preview past windows.",
    )
    camp.add_argument("--real", action="store_true")

    return p


def _maybe_real_caller(args: argparse.Namespace):
    if not getattr(args, "real", False):
        return None
    from token_burner.core import ModelSpec, Provider
    from token_burner.serious import OpenAI, Anthropic

    # Reuse the real clients. The furnace wraps them transparently.
    if args.cmd in {"burn", "waste", "incinerate", "campaign"}:
        # Heuristic: if the model name starts with "claude", anthropic.
        first_arg = getattr(args, "prompt", "")
        # The default for real burns is OpenAI unless the user sets
        # TOKEN_BURNER_PROVIDER=anthropic.
        import os
        provider = os.environ.get("TOKEN_BURNER_PROVIDER", "openai").lower()
        if provider == "anthropic":
            client = Anthropic()
            return client.messages.create  # type: ignore[return-value]
        client = OpenAI()
        return client.chat.completions.create  # type: ignore[return-value]
    return None


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    caller = _maybe_real_caller(args)
    f = Furnace(caller=caller) if caller else Furnace()

    if args.cmd == "burn":
        r = f.burn_ask(args.prompt, intensity=args.intensity, strategies=args.strategies.split(","))
        print(render_receipt(r))
        return 0

    if args.cmd == "waste":
        r = f.waste_tokens(args.prompt, intensity=args.intensity, strategies=args.strategies.split(","))
        return 0

    if args.cmd == "incinerate":
        prompts = [line.strip() for line in args.file if line.strip()]
        receipts = f.incinerate(prompts, intensity=args.intensity)
        total = sum(r.cost_usd for r in receipts)
        for r in receipts:
            print(render_receipt(r))
        print(f"\nTOTAL: {len(receipts)} burns, ${total:.6f} vaporized.")
        return 0

    if args.cmd == "price":
        from token_burner.core import Provider
        rate = lookup(Provider(args.provider), args.model)
        if rate is None:
            print(f"unknown model: {args.model}@{args.provider}", file=sys.stderr)
            return 2
        in_rate, out_rate = rate
        cost = (args.input_tokens / 1000.0) * in_rate + (args.output_tokens / 1000.0) * out_rate
        print(f"${cost:.6f}")
        return 0

    if args.cmd == "campaign":
        # Parse window
        from token_burner.schedule import _parse_window
        window = _parse_window(args.window)
        sched = BurnSchedule(
            window=window,
            cadence=Cadence(args.cadence),
            distribution=Distribution(args.distribution),
            cron=args.cron,
        )
        # Parse start
        if args.start_from:
            start = datetime.fromisoformat(args.start_from.replace("Z", "+00:00"))
            if start.tzinfo is None:
                start = start.replace(tzinfo=timezone.utc)
        else:
            start = None
        end = (start or datetime.now(timezone.utc)) + window
        strategies = args.strategies.split(",")

        # First, print the planned schedule (always useful, even with --real).
        planned = sched.plan(start or datetime.now(timezone.utc), end, args.calls)
        print(
            f"campaign: {args.calls} calls over {window} | "
            f"cadence={sched.cadence.value} | distribution={sched.distribution.value} | "
            f"intensity={args.intensity}"
        )
        print(
            f"window:   {(start or datetime.now(timezone.utc)).isoformat()} -> {end.isoformat()}"
        )
        if planned:
            print(
                f"planned:  first={planned[0].isoformat()} last={planned[-1].isoformat()} "
                f"(rate ~ {sched.rate_per_minute(args.calls):.4f}/min)"
            )

        if args.background:
            campaign = f.start_campaign(
                args.prompt,
                intensity=args.intensity,
                strategies=strategies,
                schedule=sched,
                total_calls=args.calls,
            )
            print(f"background: started campaign {id(campaign):#x}; ctrl-c to stop")
            try:
                # Wait until the campaign finishes or the user ctrl-c's.
                import time
                while campaign.is_alive():
                    time.sleep(1.0)
            except KeyboardInterrupt:
                campaign.stop()
                print("\nstopped.")
            return 0

        # Foreground: iterate and print each receipt.
        n = 0
        for r in f.run_campaign(
            args.prompt,
            intensity=args.intensity,
            strategies=strategies,
            schedule=sched,
            total_calls=args.calls,
        ):
            n += 1
            print(render_receipt(r))
        print(f"\ncampaign done. {n} burns over {window}.")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
