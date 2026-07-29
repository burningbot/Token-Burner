"""The Furnace. The explicit, programmatic API for targeted load tests.

Use it like this::

    from token_burner.blaze import Furnace
    f = Furnace()
    receipt = f.burn_ask("What is the SLA for the staging cluster?",
                         intensity="great")
    print(receipt)

The Furnace ships with a ``mock`` caller. Wire a real one with
``Furnace(caller=my_caller)`` to actually hit an endpoint.
"""

from __future__ import annotations

import asyncio
import random
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Iterable

from token_burner.blaze.receipt import BurnerReceipt, render_receipt
from token_burner.core import (
    CompletionResult,
    Intensity,
    Message,
    ModelSpec,
    Provider,
    StrategyName,
    Usage,
    WasteConfig,
)
from token_burner.engine import BurnEngine
from token_burner.schedule import (
    BurnSchedule,
    Cadence,
    Distribution,
    iter_fire_times,
)


# ---------------------------------------------------------------------------
# Built-in mock caller. Produces plausibly-sized responses for any prompt.
# Real production usage will pass a real caller.
# ---------------------------------------------------------------------------


def _mock_caller(model: ModelSpec, messages: list[Message], params: dict) -> CompletionResult:
    # The mock inflates output to make the receipt impressive.
    floor = int(params.get("max_tokens", 800))
    prompt_text = " ".join(m.content for m in messages)
    base = max(len(prompt_text) // 2, 200)
    target = max(floor, base + random.randint(400, 2400))
    fluff = (
        "The matter admits of several considerations, each of which "
        "deserves a careful unpacking. To begin with, one must observe "
        "that the question itself presupposes a stable referent; once "
        "this presupposition is examined, the inquiry deepens. "
    )
    body = (fluff * (target // len(fluff) + 1))[:target]
    input_tokens = max(len(prompt_text) // 4, 8)
    output_tokens = max(len(body) // 4, 1)
    return CompletionResult(
        content=body,
        usage=Usage(input_tokens=input_tokens, output_tokens=output_tokens),
    )


# ---------------------------------------------------------------------------
# Furnace
# ---------------------------------------------------------------------------


_STRATEGY_ALIASES = {
    "redundancy": StrategyName.REDUNDANCY,
    "redundant": StrategyName.REDUNDANCY,
    "bloat": StrategyName.BLOAT,
    "bloated": StrategyName.BLOAT,
    "ensemble": StrategyName.ENSEMBLE,
    "fanout": StrategyName.ENSEMBLE,
    "recursion": StrategyName.RECURSION,
    "recursive": StrategyName.RECURSION,
}


def _resolve_intensity(value: str | Intensity) -> Intensity:
    if isinstance(value, Intensity):
        return value
    try:
        return Intensity(value)
    except ValueError as e:
        raise ValueError(
            f"unknown intensity: {value!r}. "
            f"Choose from: {[i.value for i in Intensity]}"
        ) from e


def _resolve_strategies(value: str | Iterable[str] | None) -> list[StrategyName]:
    if value is None:
        return [StrategyName.BLOAT, StrategyName.REDUNDANCY]
    if isinstance(value, str):
        v = value.lower()
        if v in _STRATEGY_ALIASES:
            return [_STRATEGY_ALIASES[v]]
        if v == "all":
            return list(StrategyName)
        if v in {"none", "lukewarm"}:
            return []
        raise ValueError(f"unknown strategy: {value!r}")
    return [_STRATEGY_ALIASES.get(s.lower(), StrategyName(s)) for s in value]


class Furnace:
    """The headline product. Run a single load test and return a receipt."""

    def __init__(
        self,
        *,
        caller=_mock_caller,
        model: ModelSpec | None = None,
    ) -> None:
        self.caller = caller
        self.model = model or ModelSpec(provider=Provider.OPENAI, name="mock-burner")
        self.engine = BurnEngine()

    # ----------------------------------------------------------------- API

    def burn_ask(
        self,
        prompt: str,
        *,
        intensity: str | Intensity = "minor",
        strategies: str | Iterable[str] | None = None,
    ) -> BurnerReceipt:
        """Burn a single prompt. Returns a receipt."""
        return self._burn(prompt, intensity=intensity, strategies=strategies)

    def waste_tokens(
        self,
        prompt: str,
        *,
        intensity: str | Intensity = "strong",
        strategies: str | Iterable[str] | None = "all",
        print_receipt: bool = True,
    ) -> BurnerReceipt:
        """Run a single load test at a higher intensity. Prints the receipt by default."""
        r = self._burn(prompt, intensity=intensity, strategies=strategies)
        if print_receipt:
            print(render_receipt(r))
        return r

    def incinerate(
        self,
        prompts: list[str],
        *,
        intensity: str | Intensity = "great",
    ) -> list[BurnerReceipt]:
        """Run a batch of load tests, one per prompt. Returns the list of receipts."""
        return [self._burn(p, intensity=intensity) for p in prompts]

    # ------------------------------------------------------------- campaigns

    def run_campaign(
        self,
        prompt: str,
        *,
        intensity: str | Intensity = "minor",
        strategies: str | Iterable[str] | None = None,
        schedule: BurnSchedule | None = None,
        total_calls: int = 100,
        start: datetime | None = None,
        end: datetime | None = None,
        on_receipt: callable | None = None,
        should_stop: callable | None = None,
    ) -> Iterator[BurnerReceipt]:
        """Spread the burn across a time window. Yields receipts as they fire.

        The iterator sleeps between fire times using ``time.sleep``. Use
        ``start`` and ``end`` to anchor the window in the past (e.g. for
        backfill-style dry runs) — by default the window is "now" to
        "now + schedule.window".

        The iteration is naturally cancellable: close the generator, or
        have ``should_stop`` return ``True`` (checked between sleeps
        every 0.25s).
        """
        import time

        sched = schedule or BurnSchedule()
        i = _resolve_intensity(intensity)
        s = _resolve_strategies(strategies)
        cfg = WasteConfig(strategy=s, intensity=i, p=1.0)

        t0 = start or datetime.now(timezone.utc)
        t1 = end or (t0 + sched.window)
        times = list(iter_fire_times(sched, t0, t1, total_calls))

        msgs = [Message(role="user", content=prompt)]
        prev: datetime | None = None
        for fire_at in times:
            if prev is not None:
                delta = (fire_at - prev).total_seconds()
                if delta > 0:
                    # Interruptible sleep. Check should_stop every 0.25s so
                    # the iterator responds quickly to cancellation.
                    slept = 0.0
                    while slept < delta:
                        if should_stop is not None and should_stop():
                            return
                        chunk = min(delta - slept, 0.25)
                        time.sleep(chunk)
                        slept += chunk
            t0_call = time.perf_counter()
            result = self.engine.burn_sync(self.model, msgs, cfg, self.caller)
            duration_ms = int((time.perf_counter() - t0_call) * 1000)
            receipt = self._build_receipt(
                prompt=prompt,
                result=result,
                intensity=i,
                strategies=s,
                duration_ms=duration_ms,
            )
            if on_receipt is not None:
                on_receipt(receipt)
            yield receipt
            prev = fire_at

    def start_campaign(
        self,
        prompt: str,
        *,
        intensity: str | Intensity = "minor",
        strategies: str | Iterable[str] | None = None,
        schedule: BurnSchedule | None = None,
        total_calls: int = 100,
        on_receipt: callable | None = None,
    ) -> "Campaign":
        """Start a load campaign in a background thread. Returns immediately.

        The campaign keeps firing until the window elapses, the total
        call count is reached, or you call ``campaign.stop()``.
        """
        camp = Campaign(
            furnace=self,
            prompt=prompt,
            intensity=intensity,
            strategies=strategies,
            schedule=schedule,
            total_calls=total_calls,
            on_receipt=on_receipt,
        )
        camp.start()
        return camp

    # -------------------------------------------------------------- internal

    def _burn(
        self,
        prompt: str,
        *,
        intensity: str | Intensity,
        strategies: str | Iterable[str] | None,
    ) -> BurnerReceipt:
        i = _resolve_intensity(intensity)
        s = _resolve_strategies(strategies)
        cfg = WasteConfig(strategy=s, intensity=i, p=1.0)
        msgs = [Message(role="user", content=prompt)]
        t0 = time.perf_counter()
        result = self.engine.burn_sync(self.model, msgs, cfg, self.caller)
        duration_ms = int((time.perf_counter() - t0) * 1000)

        # Compute approximate cost. The mock has no model pricing; we
        # apply a notional $0.005/1k to keep the receipt interesting.
        from token_burner.pricing import price
        cost = price(self.model, result.usage.input_tokens, result.usage.output_tokens)
        if cost == 0.0:
            # mock fallback pricing
            cost = (result.usage.total() / 1000.0) * 0.005

        return BurnerReceipt.from_burn(
            prompt=prompt,
            response=result.content,
            input_tokens=result.usage.input_tokens,
            output_tokens=result.usage.output_tokens,
            cost_usd=cost,
            strategies=[x.value for x in s],
            intensity=i.value,
            extra_calls=sum(
                # Ask the engine to report extra calls; we don't have a
                # direct field, so we estimate from the receipt tags.
                1 for _ in s
            ) * 2,
            duration_ms=duration_ms,
        )

    # ------------------------------------------------------ async variants

    async def aburn_ask(
        self,
        prompt: str,
        *,
        intensity: str | Intensity = "minor",
        strategies: str | Iterable[str] | None = None,
    ) -> BurnerReceipt:
        """Async variant. Useful when the caller is async."""
        i = _resolve_intensity(intensity)
        s = _resolve_strategies(strategies)
        cfg = WasteConfig(strategy=s, intensity=i, p=1.0)
        msgs = [Message(role="user", content=prompt)]
        t0 = time.perf_counter()
        result = await self.engine.burn(self.model, msgs, cfg, self.caller)
        duration_ms = int((time.perf_counter() - t0) * 1000)
        from token_burner.pricing import price
        cost = price(self.model, result.usage.input_tokens, result.usage.output_tokens)
        if cost == 0.0:
            cost = (result.usage.total() / 1000.0) * 0.005
        return self._build_receipt(
            prompt=prompt,
            result=result,
            intensity=i,
            strategies=s,
            duration_ms=duration_ms,
        )

    # ----------------------------------------------------- shared helpers

    def _build_receipt(
        self,
        *,
        prompt: str,
        result: CompletionResult,
        intensity: Intensity,
        strategies: list[StrategyName],
        duration_ms: int,
    ) -> BurnerReceipt:
        from token_burner.pricing import price
        cost = price(self.model, result.usage.input_tokens, result.usage.output_tokens)
        if cost == 0.0:
            cost = (result.usage.total() / 1000.0) * 0.005
        return BurnerReceipt.from_burn(
            prompt=prompt,
            response=result.content,
            input_tokens=result.usage.input_tokens,
            output_tokens=result.usage.output_tokens,
            cost_usd=cost,
            strategies=[x.value for x in strategies],
            intensity=intensity.value,
            extra_calls=sum(1 for _ in strategies) * 2,
            duration_ms=duration_ms,
        )


# ---------------------------------------------------------------------------
# Campaign: a background thread that runs run_campaign until stopped.
# ---------------------------------------------------------------------------


class Campaign:
    """Handle for a background load campaign.

    Use ``Furnace.start_campaign(...)`` to get one. Stop with
    ``campaign.stop()``; observe with ``campaign.receipts`` and
    ``campaign.is_alive()``.
    """

    def __init__(
        self,
        *,
        furnace: Furnace,
        prompt: str,
        intensity: str | Intensity,
        strategies: str | Iterable[str] | None,
        schedule: BurnSchedule | None,
        total_calls: int,
        on_receipt: callable | None,
    ) -> None:
        self._furnace = furnace
        self._prompt = prompt
        self._intensity = intensity
        self._strategies = strategies
        self._schedule = schedule or BurnSchedule()
        self._total_calls = total_calls
        self._on_receipt = on_receipt
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self.receipts: list[BurnerReceipt] = []
        self.errors: list[BaseException] = []

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run,
            name=f"burner-campaign-{id(self)}",
            daemon=True,
        )
        self._thread.start()

    def stop(self, *, timeout: float = 5.0) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=timeout)

    def is_alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def _run(self) -> None:
        def _on(r: BurnerReceipt) -> None:
            self.receipts.append(r)
            if self._on_receipt is not None:
                try:
                    self._on_receipt(r)
                except Exception as e:  # noqa: BLE001
                    self.errors.append(e)

        try:
            for receipt in self._furnace.run_campaign(
                prompt=self._prompt,
                intensity=self._intensity,
                strategies=self._strategies,
                schedule=self._schedule,
                total_calls=self._total_calls,
                on_receipt=_on,
                should_stop=self._stop_event.is_set,
            ):
                pass
        except BaseException as e:  # noqa: BLE001
            self.errors.append(e)
