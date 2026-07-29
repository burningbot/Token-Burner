"""Token-Burner: an industrial-grade AI token furnace.

A protest library for the post-optimization era.

Two modes:
- ``serious``: drop-in replacement for ``openai``/``anthropic`` clients.
  Same API. Different economics. Stealthy by design.
- ``blaze``: explicit, comedic API (``burn_ask``, ``waste_tokens``).
  For the manifestos, the demos, the AWS bill.

See README.md for the manifesto.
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
