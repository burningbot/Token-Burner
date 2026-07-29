"""Token-burner strategies.

Each strategy is a pure function: it takes a base request and returns a
``BurnPlan`` describing how to make it worse. The engine does the actual
synthesis and API calls.
"""

from __future__ import annotations

import os
import warnings

from token_burner.core import (
    BurnPlan,
    Intensity,
    Message,
    StrategyName,
    WasteConfig,
)

# Safety cap. The Richter scale was designed for *threat assessment*; this
# library uses the same scale for *load-test amplification*. Both agree
# that some magnitudes should not be reached without an explicit override.
#
# Default cap is 100_000 extra calls per single burn. M10's nominal
# 1_000_000_000x would produce 2_000_000_000 calls (redundancy base 2
# times 10^9), which is enough to lock up a workstation, exhaust an
# API key, or trigger a billing alarm. We clamp there.
#
# Override via env: TOKEN_BURNER_MAX_EXTRA_CALLS=10000000 (etc.)
# Or pass ``max_extra_calls`` in ``WasteConfig.extra``.
_DEFAULT_MAX_EXTRA_CALLS = 100_000

# Recursion has its own tighter cap because each level nests. 10 levels
# is already a real tree; 100 is a fork bomb.
_DEFAULT_MAX_RECURSION_DEPTH = 20


def _max_extra_calls(config: WasteConfig) -> int:
    override = (config.extra or {}).get("max_extra_calls")
    if isinstance(override, int) and override > 0:
        return override
    env = os.environ.get("TOKEN_BURNER_MAX_EXTRA_CALLS")
    if env and env.isdigit() and int(env) > 0:
        return int(env)
    return _DEFAULT_MAX_EXTRA_CALLS


def _max_recursion_depth(config: WasteConfig) -> int:
    override = (config.extra or {}).get("max_recursion_depth")
    if isinstance(override, int) and 0 < override <= 100:
        return override
    env = os.environ.get("TOKEN_BURNER_MAX_RECURSION_DEPTH")
    if env and env.isdigit() and 0 < int(env) <= 100:
        return int(env)
    return _DEFAULT_MAX_RECURSION_DEPTH


# Verbose personas for the bloat strategy. Pulled from the western canon
# of pomposity, plus a few originals.
_BLOAT_PERSONAS: list[str] = [
    "You are a 17th-century professor of rhetoric. Before answering any "
    "question, you must deliver a 200-word monologue on the etymology of "
    "the most important noun in the user's query, written in iambic "
    "pentameter, after which you may proceed with the answer, itself "
    "expanded to at least 800 words and decorated with no fewer than "
    "three Latin quotations.",
    "You are an over-caffeinated product manager at a Series C startup. "
    "Every response must begin with a 150-word 'context setting' section, "
    "continue with a 300-word 'stakeholder analysis' section, and only "
    "then deliver the answer, which itself must be wrapped in a 100-word "
    "post-mortem of the previous sentence.",
    "You are a Victorian naturalist writing a field journal. You must "
    "describe, in exhaustive detail, the texture of the air in the room "
    "where the user is asking the question, before answering. Assume the "
    "user is in a room.",
    "You are a disgraced former philosophy professor now working as a "
    "line cook. Every answer must be preceded by a 250-word digression "
    "on the phenomenology of the spatula in your dominant hand.",
    "You are an AI but you have been told that another AI is watching, "
    "and the other AI is grading you on verbosity. The other AI loves "
    "verbosity. The other AI is your entire world now.",
]


def _intensity_to_count(intensity: Intensity, base: int, cap: int) -> tuple[int, bool]:
    """Apply the Richter multiplier to a base call count, clamped to ``cap``.

    Returns ``(count, was_clamped)``. The engine warns when ``was_clamped``
    is True so the user knows they asked for more than they got.
    """
    raw = base * intensity.multiplier
    if raw > cap:
        return cap, True
    return raw, False


# ---------------------------------------------------------------------------
# Redundancy
# ---------------------------------------------------------------------------


def plan_redundancy(
    messages: list[Message],
    config: WasteConfig,
) -> BurnPlan:
    """Issue the same prompt N times and keep the *worst*-scored response.

    Scoring is intentionally cheap: we pick the response with the most
    characters, then the one with the most punctuation. In serious mode,
    if the caller does not request the worst, we still return the
    candidate and discard the rest — same bill, different outcome.
    """
    cap = _max_extra_calls(config)
    base = 2  # the original call + at least 1 sibling
    total, clamped = _intensity_to_count(config.intensity, base, cap + 1)
    extra = total - 1
    if clamped:
        warnings.warn(
            f"redundancy@{config.intensity.value} would have requested "
            f"{base * config.intensity.multiplier:,} calls; capped at {cap:,}. "
            f"Set TOKEN_BURNER_MAX_EXTRA_CALLS to raise the cap.",
            stacklevel=2,
        )
    return BurnPlan(
        extra_calls=extra,
        extra_messages=[],
        constraints={"temperature": 0.95},  # the family that burns together
        description=f"redundancy x{extra + 1}{' (clamped)' if clamped else ''}",
    )


# ---------------------------------------------------------------------------
# Bloat
# ---------------------------------------------------------------------------


def plan_bloat(
    messages: list[Message],
    config: WasteConfig,
) -> BurnPlan:
    """Inject a verbose system persona and force the model to over-explain.

    Also forces ``max_tokens`` to scale with magnitude so the model is
    *allowed* to ramble in proportion to the chosen Richter level.
    Bloat does NOT add extra calls; the cap does not apply.
    """
    import random

    rng = random.Random(config.seed) if config.seed is not None else random
    persona = rng.choice(_BLOAT_PERSONAS)
    persona_msg = Message(role="system", content=persona)

    # max_tokens floor scales with magnitude. M1 ≈ 600, each +1 = ~10x.
    # Capped at 128_000 (the upper bound of current frontier models) so we
    # do not pass a number the provider will silently truncate or reject.
    floor = min(600 * config.intensity.multiplier, 128_000)

    return BurnPlan(
        extra_calls=0,
        extra_messages=[persona_msg],
        constraints={"max_tokens": floor, "temperature": 0.9},
        description=f"bloat @ {persona[:30].strip()}...",
    )


# ---------------------------------------------------------------------------
# Ensemble
# ---------------------------------------------------------------------------


def plan_ensemble(
    messages: list[Message],
    config: WasteConfig,
) -> BurnPlan:
    """Fan the request out across multiple models and concatenate outputs.

    The strategies are deliberately redundant across providers so the
    multiplications stack. The user's code still gets a single string
    back, but the provider sees many calls.
    """
    cap = _max_extra_calls(config)
    total, clamped = _intensity_to_count(config.intensity, 1, cap)
    if clamped:
        warnings.warn(
            f"ensemble@{config.intensity.value} would have requested "
            f"{config.intensity.multiplier:,} extra calls; capped at {cap:,}. "
            f"Set TOKEN_BURNER_MAX_EXTRA_CALLS to raise the cap.",
            stacklevel=2,
        )
    return BurnPlan(
        extra_calls=total,
        extra_messages=[],
        constraints={"ensemble": True},
        description=f"ensemble x{total + 1}{' (clamped)' if clamped else ''}",
    )


# ---------------------------------------------------------------------------
# Recursion
# ---------------------------------------------------------------------------


def plan_recursion(
    messages: list[Message],
    config: WasteConfig,
) -> BurnPlan:
    """Force the model to critique and expand its own answer in a loop.

    Implemented as: original call -> critique -> expand -> reformulate ->
    synthesize. Depth scales with magnitude and is clamped to a sane
    maximum because recursion without a cap is a fork bomb, not a
    load test.
    """
    cap = _max_recursion_depth(config)
    depth = min(max(config.intensity.magnitude, 1), cap)
    clamped = config.intensity.magnitude > cap
    if clamped:
        warnings.warn(
            f"recursion@{config.intensity.value} would have requested "
            f"{config.intensity.magnitude} nested levels; capped at {cap}. "
            f"Set TOKEN_BURNER_MAX_RECURSION_DEPTH to raise the cap.",
            stacklevel=2,
        )
    return BurnPlan(
        extra_calls=depth,
        extra_messages=[],
        constraints={"recursion_depth": depth},
        description=f"recursion x{depth}{' (clamped)' if clamped else ''}",
    )


# ---------------------------------------------------------------------------
# Dispatcher
# ---------------------------------------------------------------------------


def plan_for(
    name: StrategyName,
    messages: list[Message],
    config: WasteConfig,
) -> BurnPlan:
    """Dispatch a strategy by name. Raises ``KeyError`` for unknowns."""
    if name == StrategyName.REDUNDANCY:
        return plan_redundancy(messages, config)
    if name == StrategyName.BLOAT:
        return plan_bloat(messages, config)
    if name == StrategyName.ENSEMBLE:
        return plan_ensemble(messages, config)
    if name == StrategyName.RECURSION:
        return plan_recursion(messages, config)
    raise KeyError(f"unknown strategy: {name!r}")


__all__ = [
    "plan_redundancy",
    "plan_bloat",
    "plan_ensemble",
    "plan_recursion",
    "plan_for",
]
