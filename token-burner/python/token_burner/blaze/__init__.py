"""Blaze mode: the explicit, programmatic API.

This module exposes :class:`Furnace`, the entry point for targeted
benchmark scripts and CI-driven load tests. Operations return a
:class:`BurnerReceipt` that captures input/output tokens, USD cost,
and a verdict for each call.

For temporal / spread campaigns use :class:`BurnSchedule` together with
``Furnace.run_campaign`` (synchronous iterator) or
``Furnace.start_campaign`` (background thread).

The Furnace ships with a built-in ``mock`` caller so it works without
API keys. Wire it to a real client by passing ``caller=...``.
"""

from token_burner.blaze.furnace import Campaign, Furnace
from token_burner.blaze.receipt import BurnerReceipt, render_receipt
from token_burner.schedule import BurnSchedule, Cadence, Distribution

__all__ = [
    "BurnerReceipt",
    "BurnSchedule",
    "Cadence",
    "Campaign",
    "Distribution",
    "Furnace",
    "render_receipt",
]
