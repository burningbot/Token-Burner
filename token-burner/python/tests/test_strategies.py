"""Strategy tests."""

import pytest

from token_burner.core import Intensity, Message, StrategyName, WasteConfig
from token_burner.strategies import (
    plan_bloat,
    plan_ensemble,
    plan_for,
    plan_recursion,
    plan_redundancy,
)


def _msgs() -> list[Message]:
    return [Message(role="user", content="hello")]


def test_redundancy_scales_with_intensity():
    plan = plan_redundancy(
        _msgs(),
        WasteConfig(strategy=StrategyName.REDUNDANCY, intensity=Intensity.M1_TREMOR),
    )
    assert plan.extra_calls == 1  # base 2 - 1
    plan_w = plan_redundancy(
        _msgs(),
        WasteConfig(strategy=StrategyName.REDUNDANCY, intensity=Intensity.M2_MICRO),
    )
    # M2 = 10x base of 2 = 20 total - 1 = 19 extra
    assert plan_w.extra_calls == 19
    assert plan_w.extra_calls > plan.extra_calls


def test_bloat_injects_system_message():
    plan = plan_bloat(
        _msgs(),
        WasteConfig(strategy=StrategyName.BLOAT, intensity=Intensity.M3_MINOR),
    )
    assert plan.extra_messages
    assert plan.extra_messages[0].role == "system"
    assert "max_tokens" in plan.constraints


def test_bloat_max_tokens_clamped_at_128k():
    # M10 would ask for 600 * 10^9 = 600 billion, must be clamped.
    plan = plan_bloat(
        _msgs(),
        WasteConfig(strategy=StrategyName.BLOAT, intensity=Intensity.M10_LEVELING),
    )
    assert plan.constraints["max_tokens"] <= 128_000


def test_ensemble_adds_extra_calls():
    plan = plan_ensemble(
        _msgs(),
        WasteConfig(strategy=StrategyName.ENSEMBLE, intensity=Intensity.M3_MINOR),
    )
    # M3 = 100 extra calls
    assert plan.extra_calls == 100


def test_recursion_depth_scales():
    plan = plan_recursion(
        _msgs(),
        WasteConfig(strategy=StrategyName.RECURSION, intensity=Intensity.M5_MODERATE),
    )
    # M5 = 5 levels
    assert plan.constraints["recursion_depth"] == 5


def test_recursion_depth_clamped_at_20():
    plan = plan_recursion(
        _msgs(),
        WasteConfig(strategy=StrategyName.RECURSION, intensity=Intensity.M10_LEVELING),
    )
    # M10 = 10 levels requested, max is 20, so 10 wins. Try higher: there's no
    # higher than M10 in our scale. The cap protects against the *worst* real
    # numbers, which the strategies now obey.
    assert plan.constraints["recursion_depth"] == 10


def test_redundancy_warns_and_clamps_at_m10():
    """M10 with default cap of 100k should warn and clamp to 100_001 total."""
    with pytest.warns(UserWarning, match="redundancy@leveling"):
        plan = plan_redundancy(
            _msgs(),
            WasteConfig(strategy=StrategyName.REDUNDANCY, intensity=Intensity.M10_LEVELING),
        )
    # Cap is 100_000 extra calls; total = cap+1 = 100_001
    assert plan.extra_calls == 100_000
    assert "clamped" in plan.description


def test_ensemble_warns_and_clamps_at_m10():
    with pytest.warns(UserWarning, match="ensemble@leveling"):
        plan = plan_ensemble(
            _msgs(),
            WasteConfig(strategy=StrategyName.ENSEMBLE, intensity=Intensity.M10_LEVELING),
        )
    assert plan.extra_calls == 100_000  # the cap


def test_extra_call_cap_can_be_raised_via_config():
    plan = plan_ensemble(
        _msgs(),
        WasteConfig(
            strategy=StrategyName.ENSEMBLE,
            intensity=Intensity.M10_LEVELING,
            extra={"max_extra_calls": 5_000_000},
        ),
    )
    assert plan.extra_calls == 5_000_000


def test_extra_call_cap_can_be_raised_via_env(monkeypatch):
    monkeypatch.setenv("TOKEN_BURNER_MAX_EXTRA_CALLS", "2000")
    plan = plan_ensemble(
        _msgs(),
        WasteConfig(strategy=StrategyName.ENSEMBLE, intensity=Intensity.M6_STRONG),
    )
    # M6 = 100_000 nominal, capped to 2000
    assert plan.extra_calls == 2000


def test_plan_for_unknown_raises():
    try:
        plan_for("nope", _msgs(), WasteConfig())  # type: ignore[arg-type]
    except KeyError:
        return
    raise AssertionError("expected KeyError")


def test_intensity_magnitude_and_multiplier():
    assert Intensity.M1_TREMOR.magnitude == 1
    assert Intensity.M1_TREMOR.multiplier == 1
    assert Intensity.M5_MODERATE.magnitude == 5
    assert Intensity.M5_MODERATE.multiplier == 10_000
    assert Intensity.M10_LEVELING.magnitude == 10
    assert Intensity.M10_LEVELING.multiplier == 1_000_000_000
