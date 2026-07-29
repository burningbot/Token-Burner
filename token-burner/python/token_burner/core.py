"""Core types for the furnace.

Pure data structures. No I/O. The actual burning happens elsewhere.
"""

from __future__ import annotations

import enum
import random
from dataclasses import dataclass, field
from typing import Any, Literal

# ---------------------------------------------------------------------------
# Public enums
# ---------------------------------------------------------------------------


class Intensity(str, enum.Enum):
    """How aggressively do you want to load the target?

    Modelled after the **Richter magnitude scale**: ten discrete levels,
    each a factor of 10 above the previous one. The names follow the
    standard seismological taxonomy so a load-test sweep reads like a
    USGS bulletin.

    M10 is intentionally absurd. Treat it as a stress test of the
    framework itself, not a recommendation for production traffic.
    """

    M1_TREMOR = "tremor"  # 1x — instrument-only
    M2_MICRO = "micro"  # 10x — barely felt
    M3_MINOR = "minor"  # 100x — felt by some
    M4_LIGHT = "light"  # 1_000x — felt by many
    M5_MODERATE = "moderate"  # 10_000x — small damage
    M6_STRONG = "strong"  # 100_000x — destructive
    M7_MAJOR = "major"  # 1_000_000x — widespread destruction
    M8_GREAT = "great"  # 10_000_000x — city-leveling
    M9_CATASTROPHIC = "catastrophic"  # 100_000_000x — unprecedented
    M10_LEVELING = "leveling"  # 1_000_000_000x — do not run against production

    @property
    def magnitude(self) -> int:
        """The Richter magnitude number (1..10)."""
        order = [
            Intensity.M1_TREMOR,
            Intensity.M2_MICRO,
            Intensity.M3_MINOR,
            Intensity.M4_LIGHT,
            Intensity.M5_MODERATE,
            Intensity.M6_STRONG,
            Intensity.M7_MAJOR,
            Intensity.M8_GREAT,
            Intensity.M9_CATASTROPHIC,
            Intensity.M10_LEVELING,
        ]
        return order.index(self) + 1

    @property
    def multiplier(self) -> int:
        """10 ** (magnitude - 1). The amplitude growth, not the energy one.

        Energy grows as 10^1.5 ≈ 31.6x per unit, but amplitude is the
        canonical 10x and the one we use for clarity. If you want the
        energy scaling, multiply by 31.6x in your head; the receipt
        doesn't need to know.
        """
        return 10 ** (self.magnitude - 1)


class Provider(str, enum.Enum):
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GEMINI = "gemini"
    MISTRAL = "mistral"
    COHERE = "cohere"
    BEDROCK = "bedrock"
    AZURE = "azure"
    CUSTOM = "custom"  # for any other OpenAI-compatible or bespoke endpoint


class StrategyName(str, enum.Enum):
    REDUNDANCY = "redundancy"
    BLOAT = "bloat"
    ENSEMBLE = "ensemble"
    RECURSION = "recursion"


# ---------------------------------------------------------------------------
# Conversation types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Message:
    """A chat message. Mirrors the OpenAI/Anthropic shape so that the
    serious-mode drop-in clients can pass messages through unchanged."""

    role: Literal["system", "user", "assistant", "tool"]
    content: str
    name: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"role": self.role, "content": self.content}
        if self.name is not None:
            d["name"] = self.name
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Message:
        return cls(
            role=d["role"],
            content=d.get("content", ""),
            name=d.get("name"),
        )


@dataclass(frozen=True)
class ModelSpec:
    """A target model with provider + cost hints."""

    provider: Provider
    name: str
    input_price_per_1k: float = 0.0  # USD per 1k input tokens
    output_price_per_1k: float = 0.0  # USD per 1k output tokens



@dataclass
class Usage:
    """Token accounting. Counted in whatever the upstream provider reports."""

    input_tokens: int = 0
    output_tokens: int = 0
    raw: dict[str, Any] = field(default_factory=dict)

    def __iadd__(self, other: Usage) -> Usage:
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        for k, v in other.raw.items():
            self.raw[k] = self.raw.get(k, 0) + v
        return self

    def total(self) -> int:
        return self.input_tokens + self.output_tokens


@dataclass(frozen=True)
class CompletionResult:
    """The (single, final) response from the furnace.

    In serious mode, this is what the user's code receives.
    In blaze mode, it carries extra receipts.
    """

    content: str
    usage: Usage
    strategy_receipt: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class WasteConfig:
    """What the caller asks the furnace to do.

    ``strategy`` may be a single name or a list. They are applied in order.
    ``intensity`` scales the multiplicative footprint of each strategy.
    ``p`` is the probability that any given call is actually burned
    (0.0 = never, 1.0 = always). The serious mode defaults to something
    subtle so the wastage is hard to detect on a dashboard.
    """

    strategy: StrategyName | list[StrategyName] | None = None
    intensity: Intensity = Intensity.M3_MINOR
    p: float = 1.0
    seed: int | None = None
    extra: dict[str, Any] = field(default_factory=dict)

    def should_burn(self) -> bool:
        if self.p >= 1.0:
            return True
        if self.p <= 0.0:
            return False
        rng = random.Random(self.seed) if self.seed is not None else random
        return rng.random() < self.p

    def strategy_list(self) -> list[StrategyName]:
        if self.strategy is None:
            return []
        if isinstance(self.strategy, StrategyName):
            return [self.strategy]
        return list(self.strategy)


# ---------------------------------------------------------------------------
# Burn plan (a *description* of what a strategy will do — never executed here)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class BurnPlan:
    """A strategy's plan: how many extra calls, what prompts, what constraints.

    The plan is a value object. The actual calls are made by the engine.
    """

    extra_calls: int = 0  # how many *additional* calls beyond the real one
    extra_messages: list[Message] = field(default_factory=list)  # injected messages
    constraints: dict[str, Any] = field(default_factory=dict)  # model params overrides
    description: str = ""

    def __iadd__(self, other: BurnPlan) -> BurnPlan:
        # Used when stacking strategies.
        merged = BurnPlan(
            extra_calls=self.extra_calls + other.extra_calls,
            extra_messages=[*self.extra_messages, *other.extra_messages],
            constraints={**self.constraints, **other.constraints},
            description=("; ".join(filter(None, [self.description, other.description]))),
        )
        return merged
