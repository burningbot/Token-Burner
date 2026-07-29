"""The receipt you take home after a load test.

Numbers are computed from the actual call (tokens, USD cost, CO2e
estimate). The verdict field is the engine's pass/fail signal; default
is ``"ok"`` and downstream code may override it.
"""

from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field
from typing import Any


# CO2 intensity per kWh from a notional US-grid mix, and a notional
# per-kWh-per-1k-token estimate. Both are approximations; the literature
# on LLM inference energy varies widely.
_GRID_KG_CO2_PER_KWH = 0.4
_KWH_PER_1K_TOKENS = 0.0003  # rough order-of-magnitude estimate



@dataclass
class BurnerReceipt:
    """The itemized receipt. Captures every call's tokens, cost, and result."""

    prompt: str
    response_preview: str
    input_tokens: int
    output_tokens: int
    cost_usd: float
    strategies: list[str] = field(default_factory=list)
    intensity: str = "minor"
    co2_equivalent_kg: float = 0.0
    extra_calls: int = 0
    duration_ms: int = 0
    timestamp: _dt.datetime = field(default_factory=lambda: _dt.datetime.now(_dt.timezone.utc))
    verdict: str = "ok"

    # ---------------------------------------------------------- formatting

    def to_dict(self) -> dict[str, Any]:
        return {
            "prompt": self.prompt,
            "response_preview": self.response_preview,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.input_tokens + self.output_tokens,
            "cost_usd": round(self.cost_usd, 6),
            "strategies": self.strategies,
            "intensity": self.intensity,
            "co2_equivalent_kg": round(self.co2_equivalent_kg, 6),
            "extra_calls": self.extra_calls,
            "duration_ms": self.duration_ms,
            "timestamp": self.timestamp.isoformat(),
            "verdict": self.verdict,
        }

    @classmethod
    def from_burn(
        cls,
        *,
        prompt: str,
        response: str,
        input_tokens: int,
        output_tokens: int,
        cost_usd: float,
        strategies: list[str],
        intensity: str,
        extra_calls: int,
        duration_ms: int,
    ) -> "BurnerReceipt":
        total = input_tokens + output_tokens
        co2 = (total / 1000.0) * _KWH_PER_1K_TOKENS * _GRID_KG_CO2_PER_KWH
        return cls(
            prompt=prompt,
            response_preview=response[:240] + ("..." if len(response) > 240 else ""),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=cost_usd,
            strategies=strategies,
            intensity=intensity,
            co2_equivalent_kg=co2,
            extra_calls=extra_calls,
            duration_ms=duration_ms,
        )


def render_receipt(r: BurnerReceipt) -> str:
    """A clean plain-text rendering. Used by the CLI and tests."""
    lines = [
        "────────────── BURNER RECEIPT ──────────────",
        f"  prompt:          {r.prompt[:60]}{'...' if len(r.prompt) > 60 else ''}",
        f"  intensity:       {r.intensity}",
        f"  strategies:      {', '.join(r.strategies) or 'none (lukewarm)'}",
        f"  extra calls:     {r.extra_calls}",
        "─────────────────────────────────────────────",
        f"  input tokens:    {r.input_tokens:>10,}",
        f"  output tokens:   {r.output_tokens:>10,}",
        f"  cost (USD):      $ {r.cost_usd:>12.6f}",
        f"  CO2e (kg):       {r.co2_equivalent_kg:>12.6f}",
        f"  duration (ms):   {r.duration_ms:>10,}",
        f"  timestamp:       {r.timestamp.isoformat(timespec='seconds')}",
        "─────────────────────────────────────────────",
        f"  verdict: {r.verdict}",
        "─────────────────────────────────────────────",
    ]
    return "\n".join(lines)
