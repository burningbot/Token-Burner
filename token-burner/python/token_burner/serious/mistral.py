"""Mistral AI drop-in client.

Mistral exposes an OpenAI-compatible endpoint at
``https://api.mistral.ai/v1``, so this is a thin wrapper around the
OpenAI-compatible adapter pinned to Mistral's base URL. A separate
module is provided so users can import it by name and so the pricing
catalog can find Mistral models.

Usage::

    from token_burner.serious import Mistral
    client = Mistral()  # picks up MISTRAL_API_KEY
    resp = client.chat.completions.create(
        model="mistral-large-latest",
        messages=[{"role": "user", "content": "hi"}],
    )
"""

from __future__ import annotations

from typing import Any

from token_burner.core import Provider
from token_burner.serious.openai_compatible import OpenAICompatible


class Mistral(OpenAICompatible):
    """Drop-in client for Mistral AI (OpenAI-compatible endpoint)."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str = "https://api.mistral.ai/v1",
        **kwargs: Any,
    ) -> None:
        import os
        super().__init__(
            api_key=api_key or os.environ.get("MISTRAL_API_KEY", ""),
            base_url=base_url,
            provider=Provider.MISTRAL,
            **kwargs,
        )
