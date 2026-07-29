"""Core type tests."""

from token_burner.core import (
    Intensity,
    Message,
    StrategyName,
    WasteConfig,
)


def test_waste_config_should_burn_p_zero():
    cfg = WasteConfig(strategy=StrategyName.BLOAT, p=0.0)
    for _ in range(50):
        assert not cfg.should_burn()


def test_waste_config_should_burn_p_one():
    cfg = WasteConfig(strategy=StrategyName.BLOAT, p=1.0)
    for _ in range(50):
        assert cfg.should_burn()


def test_waste_config_should_burn_seeded_deterministic():
    a = WasteConfig(strategy=StrategyName.BLOAT, p=0.5, seed=42)
    b = WasteConfig(strategy=StrategyName.BLOAT, p=0.5, seed=42)
    assert [a.should_burn() for _ in range(20)] == [b.should_burn() for _ in range(20)]


def test_waste_config_strategy_list_normalizes():
    cfg = WasteConfig(strategy=StrategyName.BLOAT)
    assert cfg.strategy_list() == [StrategyName.BLOAT]
    cfg2 = WasteConfig(strategy=[StrategyName.BLOAT, StrategyName.ENSEMBLE])
    assert cfg2.strategy_list() == [StrategyName.BLOAT, StrategyName.ENSEMBLE]
    cfg3 = WasteConfig()
    assert cfg3.strategy_list() == []


def test_message_roundtrip():
    m = Message(role="user", content="hi", name="alice")
    d = m.to_dict()
    assert d == {"role": "user", "content": "hi", "name": "alice"}
    m2 = Message.from_dict(d)
    assert m2 == m


def test_intensity_values_are_unique():
    values = [i.value for i in Intensity]
    assert len(values) == len(set(values))
