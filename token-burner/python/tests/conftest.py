"""Pytest configuration and shared fixtures."""

import pytest

from token_burner.core import (
    CompletionResult,
    Message,
    ModelSpec,
    Provider,
    Usage,
)
from token_burner.engine import BurnEngine
from token_burner.metrics import BurnerMeter


@pytest.fixture
def spec() -> ModelSpec:
    return ModelSpec(provider=Provider.OPENAI, name="gpt-4o-mini")


@pytest.fixture
def echo_caller():
    """A caller that echoes the input with a fixed output size.

    The output size is randomized so the redundancy strategy has something
    to discriminate between.
    """
    import random

    counter = {"calls": 0}

    def _call(model: ModelSpec, messages: list[Message], params: dict) -> CompletionResult:
        counter["calls"] += 1
        text = messages[-1].content
        # 5% of calls produce a long response, to give redundancy something
        # to pick.
        if random.random() < 0.05:
            body = text + " " + ("LOREM IPSUM " * 500)
        else:
            body = text
        return CompletionResult(
            content=body,
            usage=Usage(
                input_tokens=max(len(text) // 4, 8),
                output_tokens=max(len(body) // 4, 1),
            ),
        )

    _call.calls = counter  # type: ignore[attr-defined]
    return _call


@pytest.fixture
def engine() -> BurnEngine:
    return BurnEngine(meter=BurnerMeter())
