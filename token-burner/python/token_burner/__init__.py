"""Token-Burner: load testing and stress validation framework for LLM APIs.

A library that, instead of minimizing token consumption, *amplifies* it
deliberately — useful for capacity planning, billing-pipeline validation,
rate-limit stress testing, and provider behavior benchmarking.

Two modes:
- ``serious``: drop-in replacement for ``openai``/``anthropic`` clients.
  Same API. The engine amplifies request volume, prompt length, and
  call patterns according to a configured load profile.
- ``blaze``: explicit programmatic API (``burn_ask``, ``waste_tokens``,
  ``incinerate``, ``run_campaign``). Returns a structured receipt.

See README.md for the full documentation.
"""

from token_burner.core import (
    BurnPlan,
    CompletionResult,
    Intensity,
    Message,
    ModelSpec,
    Provider,
    StrategyName,
    Usage,
    WasteConfig,
)
from token_burner.engine import BurnEngine, Caller, SyncCaller
from token_burner.metrics import BurnerMeter
from token_burner import pricing

__version__ = "0.1.0"

__all__ = [
    "BurnEngine",
    "BurnPlan",
    "Caller",
    "CompletionResult",
    "Intensity",
    "Message",
    "ModelSpec",
    "Provider",
    "StrategyName",
    "SyncCaller",
    "Usage",
    "WasteConfig",
    "BurnerMeter",
    "pricing",
    "__version__",
]
