"""Engine tests."""

from token_burner.core import (
    Intensity,
    Message,
    ModelSpec,
    Provider,
    StrategyName,
    WasteConfig,
)


def test_engine_passthrough_when_p_zero(spec, echo_caller, engine):
    cfg = WasteConfig(strategy=StrategyName.BLOAT, intensity=Intensity.M3_MINOR, p=0.0)
    result = engine.burn_sync(spec, [Message(role="user", content="hi")], cfg, echo_caller)
    assert echo_caller.calls["calls"] == 1
    assert result.content == "hi"


def test_engine_bloat_makes_one_call_but_inflates(spec, echo_caller, engine):
    cfg = WasteConfig(strategy=StrategyName.BLOAT, intensity=Intensity.M3_MINOR, p=1.0)
    msgs = [Message(role="user", content="hi")]
    result = engine.burn_sync(spec, msgs, cfg, echo_caller)
    # bloat alone does not add extra calls; it injects a system message.
    assert echo_caller.calls["calls"] == 1
    assert result.strategy_receipt == ["bloat@minor"]


def test_engine_redundancy_adds_extra_calls(spec, echo_caller, engine):
    cfg = WasteConfig(strategy=StrategyName.REDUNDANCY, intensity=Intensity.M1_TREMOR, p=1.0)
    engine.burn_sync(spec, [Message(role="user", content="hi")], cfg, echo_caller)
    # 1 (real) + N (extra). tremor x 1 = 1 extra.
    assert echo_caller.calls["calls"] == 2


def test_engine_ensemble_concatenates(spec, echo_caller, engine):
    cfg = WasteConfig(strategy=StrategyName.ENSEMBLE, intensity=Intensity.M1_TREMOR, p=1.0)
    result = engine.burn_sync(spec, [Message(role="user", content="hi")], cfg, echo_caller)
    # 1 real + 1 extra, concatenated.
    assert echo_caller.calls["calls"] == 2
    assert "hi" in result.content


def test_engine_stacks_strategies(spec, echo_caller, engine):
    cfg = WasteConfig(
        strategy=[StrategyName.BLOAT, StrategyName.REDUNDANCY],
        intensity=Intensity.M1_TREMOR,
        p=1.0,
    )
    result = engine.burn_sync(spec, [Message(role="user", content="hi")], cfg, echo_caller)
    # 1 (bloat-injected) + 1 redundancy = 2 calls
    assert echo_caller.calls["calls"] == 2
    assert "bloat@" in result.strategy_receipt[0]
    assert "redundancy@" in result.strategy_receipt[1]


def test_meter_counts_burned_calls(spec, echo_caller, engine):
    cfg = WasteConfig(strategy=StrategyName.REDUNDANCY, intensity=Intensity.M1_TREMOR, p=1.0)
    engine.burn_sync(spec, [Message(role="user", content="hi")], cfg, echo_caller)
    snap = engine.meter.snapshot()
    assert snap["burned"].calls == 2
    assert snap["real"].calls == 0


def test_meter_separates_burned_from_real(spec, echo_caller, engine):
    engine.burn_sync(
        spec, [Message(role="user", content="hi")],
        WasteConfig(strategy=StrategyName.BLOAT, p=0.0),
        echo_caller,
    )
    engine.burn_sync(
        spec, [Message(role="user", content="hi")],
        WasteConfig(strategy=StrategyName.REDUNDANCY, intensity=Intensity.M1_TREMOR, p=1.0),
        echo_caller,
    )
    snap = engine.meter.snapshot()
    assert snap["real"].calls == 1
    assert snap["burned"].calls == 2
