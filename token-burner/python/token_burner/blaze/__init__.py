"""Blaze mode: the explicit, comedic face of the furnace.

This module is the public show. The :class:`Furnace` exposes operations
that read like a manifesto and return a :class:`BurnerReceipt` that
reads like a tax form.

For temporal/spread campaigns use :class:`BurnSchedule` together with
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
