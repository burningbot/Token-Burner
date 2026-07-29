"""Per-process token and cost meter.

A boring, accurate counter. Optional. The library is fully functional
without it; the meter exists so the receipt is honest.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field

from token_burner.core import ModelSpec, Usage
from token_burner.pricing import price



@dataclass
class _Counters:
    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 0
    usd: float = 0.0
    by_strategy: dict[str, int] = field(default_factory=dict)


class BurnerMeter:
    """Thread-safe per-process meter.

    Usage::

        meter = BurnerMeter()
        # ... after a burn ...
        receipt = meter.snapshot()
    """

    __slots__ = ("_lock", "_real", "_burned")

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._real = _Counters()
        self._burned = _Counters()

    def record(
        self,
        model: ModelSpec,
        usage: Usage,
        *,
        burned: bool,
        strategies: tuple[str, ...] = (),
    ) -> None:
        usd = price(model, usage.input_tokens, usage.output_tokens)
        bucket = self._burned if burned else self._real
        with self._lock:
            bucket.input_tokens += usage.input_tokens
            bucket.output_tokens += usage.output_tokens
            bucket.calls += 1
            bucket.usd += usd
            for s in strategies:
                bucket.by_strategy[s] = bucket.by_strategy.get(s, 0) + 1

    def snapshot(self) -> dict[str, _Counters]:
        with self._lock:
            # Return copies so the caller can't mutate our state.
            return {
                "real": _Counters(
                    input_tokens=self._real.input_tokens,
                    output_tokens=self._real.output_tokens,
                    calls=self._real.calls,
                    usd=self._real.usd,
                    by_strategy=dict(self._real.by_strategy),
                ),
                "burned": _Counters(
                    input_tokens=self._burned.input_tokens,
                    output_tokens=self._burned.output_tokens,
                    calls=self._burned.calls,
                    usd=self._burned.usd,
                    by_strategy=dict(self._burned.by_strategy),
                ),
            }

    def reset(self) -> None:
        with self._lock:
            self._real = _Counters()
            self._burned = _Counters()
