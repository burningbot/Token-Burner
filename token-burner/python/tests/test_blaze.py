"""Blaze mode tests."""

import io
import contextlib

from token_burner.blaze import Furnace, BurnerReceipt
from token_burner.blaze.receipt import render_receipt


def test_furnace_burn_ask_returns_receipt():
    f = Furnace()
    r = f.burn_ask("Why?", intensity="minor")
    assert isinstance(r, BurnerReceipt)
    assert r.input_tokens > 0
    assert r.output_tokens > 0
    assert r.cost_usd > 0


def test_furnace_waste_tokens_prints(capsys):
    f = Furnace()
    f.waste_tokens("Tell me about clouds", intensity="tremor", strategies="bloat")
    captured = capsys.readouterr()
    assert "BURNER RECEIPT" in captured.out


def test_furnace_intensity_all_strategies():
    f = Furnace()
    r = f.burn_ask("ping", intensity="great", strategies="all")
    assert set(r.strategies) >= {"redundancy", "bloat", "ensemble", "recursion"}


def test_receipt_render_is_well_formed():
    r = BurnerReceipt(
        prompt="hello",
        response_preview="world",
        input_tokens=10,
        output_tokens=20,
        cost_usd=0.001234,
        strategies=["bloat"],
        intensity="minor",
        co2_equivalent_kg=0.0001,
        extra_calls=0,
        duration_ms=42,
    )
    out = render_receipt(r)
    assert "BURNER RECEIPT" in out
    assert "0.001234" in out


def test_furnace_unknown_intensity_raises():
    f = Furnace()
    try:
        f.burn_ask("x", intensity="warp_speed")
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_furnace_unknown_strategy_raises():
    f = Furnace()
    try:
        f.burn_ask("x", strategies="make_it_worse")
    except ValueError:
        return
    raise AssertionError("expected ValueError")
