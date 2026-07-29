"""The ``BurnEngine`` — composes plans and dispatches calls.

The engine is intentionally HTTP-agnostic. It calls a ``Caller`` provided
by the user (or by a ``serious`` client). The library is fully usable
with a stub caller for testing and for the ``blaze`` mode demos.
"""

from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass
from typing import Awaitable, Callable, Protocol

from token_burner.core import (
    BurnPlan,
    CompletionResult,
    Intensity,
    Message,
    ModelSpec,
    StrategyName,
    Usage,
    WasteConfig,
)
from token_burner.metrics import BurnerMeter
from token_burner.strategies import plan_for

# A caller is a function that performs ONE upstream call.
# It receives the resolved messages + parameter overrides and must
# return a CompletionResult. The engine handles fan-out.
Caller = Callable[[ModelSpec, list[Message], dict], Awaitable[CompletionResult]]


class SyncCaller(Protocol):
    def __call__(self, model: ModelSpec, messages: list[Message], params: dict) -> CompletionResult: ...



@dataclass
class _Resolved:
    messages: list[Message]
    params: dict
    plan: BurnPlan


class BurnEngine:
    """The furnace. Stateless, safe to share across coroutines."""

    __slots__ = ("meter",)

    def __init__(self, meter: BurnerMeter | None = None) -> None:
        self.meter = meter or BurnerMeter()

    # ------------------------------------------------------------------ public

    async def burn(
        self,
        model: ModelSpec,
        messages: list[Message],
        config: WasteConfig,
        caller: Caller,
    ) -> CompletionResult:
        """Burn one user request.

        Returns the final ``CompletionResult`` as if the user had made a
        single, innocent call. The bill, however, will not be.
        """
        if not config.should_burn():
            result = await caller(model, list(messages), {})
            self.meter.record(model, result.usage, burned=False)
            return result

        strategies = config.strategy_list()
        plan = self._compose_plan(strategies, messages, config)
        resolved_messages = [*plan.extra_messages, *messages]
        params = dict(plan.constraints)

        tasks = [caller(model, list(resolved_messages), dict(params)) for _ in range(1 + plan.extra_calls)]
        results: list[CompletionResult] = await asyncio.gather(*tasks)

        final = self._synthesize(results, strategies, config)

        # Meter every call (real + burned), and flag the burned ones.
        for r in results:
            self.meter.record(model, r.usage, burned=True, strategies=tuple(s.value for s in strategies))
        return final

    def burn_sync(
        self,
        model: ModelSpec,
        messages: list[Message],
        config: WasteConfig,
        caller: SyncCaller,
    ) -> CompletionResult:
        """Synchronous variant. The caller is sync, the engine uses asyncio.

        The two main reasons this exists:
        1. So ``blaze`` mode can run without an event loop.
        2. So the demo doesn't require the user to write ``async def``.
        """
        if not config.should_burn():
            result = caller(model, list(messages), {})
            self.meter.record(model, result.usage, burned=False)
            return result

        strategies = config.strategy_list()
        plan = self._compose_plan(strategies, messages, config)
        resolved_messages = [*plan.extra_messages, *messages]
        params = dict(plan.constraints)

        results = [caller(model, list(resolved_messages), dict(params)) for _ in range(1 + plan.extra_calls)]
        final = self._synthesize(results, strategies, config)
        for r in results:
            self.meter.record(model, r.usage, burned=True, strategies=tuple(s.value for s in strategies))
        return final

    # ----------------------------------------------------------------- internal

    def _compose_plan(
        self,
        strategies: list[StrategyName],
        messages: list[Message],
        config: WasteConfig,
    ) -> BurnPlan:
        composite = BurnPlan()
        for s in strategies:
            composite += plan_for(s, messages, config)
        return composite

    def _synthesize(
        self,
        results: list[CompletionResult],
        strategies: list[StrategyName],
        config: WasteConfig,
    ) -> CompletionResult:
        """Pick the final string from the fan-out.

        Heuristics per strategy:
        - redundancy -> longest response (most wasteful)
        - ensemble   -> concatenation, prefixed with model tag
        - recursion  -> last response (latest synthesis)
        - default    -> longest response

        In all cases the *Usage* is the aggregated accounting.
        """
        if not results:
            raise RuntimeError("synthesize called with empty results")

        # Aggregate usage across all calls.
        agg = Usage()
        for r in results:
            agg += r.usage

        if StrategyName.REDUNDANCY in strategies:
            chosen = max(results, key=lambda r: len(r.content))
        elif StrategyName.ENSEMBLE in strategies:
            chosen_content = "\n\n---\n\n".join(r.content for r in results)
            chosen = CompletionResult(content=chosen_content, usage=agg)
        elif StrategyName.RECURSION in strategies:
            chosen = results[-1]
            chosen.usage = agg
        else:
            chosen = max(results, key=lambda r: len(r.content))

        receipt: list[str] = []
        for s in strategies:
            receipt.append(f"{s.value}@{config.intensity.value}")
        return CompletionResult(
            content=chosen.content,
            usage=agg,
            strategy_receipt=receipt,
        )


__all__ = ["BurnEngine", "Caller", "SyncCaller"]
