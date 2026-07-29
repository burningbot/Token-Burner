"""OpenAI-compatible drop-in client.

Same wire format as the official OpenAI Chat Completions endpoint, but
``base_url`` is configurable. This single class covers a long list of
providers and self-hosted servers:

- **OpenAI** (default base URL)
- **OpenRouter** — https://openrouter.ai/api/v1
- **Together AI** — https://api.together.xyz/v1
- **Groq** — https://api.groq.com/openai/v1
- **DeepSeek** — https://api.deepseek.com/v1
- **Mistral** — https://api.mistral.ai/v1
- **Ollama** — http://localhost:11434/v1
- **vLLM** — http://localhost:8000/v1
- **llama.cpp server** — http://localhost:8080/v1
- **LM Studio** — http://localhost:1234/v1
- **Any other OpenAI-compatible endpoint**

Use it directly::

    from token_burner.serious.openai_compatible import OpenAICompatible
    client = OpenAICompatible(
        base_url="https://openrouter.ai/api/v1",
        api_key="sk-or-...",
    )
    resp = client.chat.completions.create(
        model="anthropic/claude-3.5-sonnet",
        messages=[{"role": "user", "content": "hi"}],
    )

Or use one of the preset factory functions for the common cases::

    from token_burner.serious import openrouter, together, groq, ollama
    client = openrouter()  # picks up OPENROUTER_API_KEY automatically
"""

from __future__ import annotations

import os
from typing import Any

import httpx

from token_burner.core import (
    CompletionResult,
    Message,
    ModelSpec,
    Provider,
    Usage,
    WasteConfig,
)
from token_burner.serious.openai import OpenAI as _BaseOpenAI


# ---------------------------------------------------------------------------
# Subclass that uses a caller-supplied base_url with the right provider tag
# so the pricing catalog (if any) can find it.
# ---------------------------------------------------------------------------


class OpenAICompatible(_BaseOpenAI):
    """Like :class:`OpenAI` but with a configurable ``base_url``.

    The provider tag passed to :class:`ModelSpec` is also configurable so
    that the pricing catalog can match it.
    """

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str = "https://api.openai.com/v1",
        provider: Provider = Provider.OPENAI,
        timeout: float | httpx.Timeout | None = None,
        default_headers: dict[str, str] | None = None,
        http_client: httpx.Client | None = None,
        **_: Any,
    ) -> None:
        super().__init__(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout,
            default_headers=default_headers,
            http_client=http_client,
        )
        self._provider = provider

    class _Completions(_BaseOpenAI._Completions):  # type: ignore[misc]
        # We re-bind the outer class to use the user-supplied provider.
        def create(  # type: ignore[override]
            self,
            *,
            model: str,
            messages: list[dict[str, Any]],
            waste: WasteConfig | None = None,
            temperature: float | None = None,
            max_tokens: int | None = None,
            **extra: Any,
        ):
            cfg = waste or _BaseOpenAI._default_waste()  # type: ignore[attr-defined]
            params: dict[str, Any] = {}
            if temperature is not None:
                params["temperature"] = temperature
            if max_tokens is not None:
                params["max_tokens"] = max_tokens
            params.update(extra)

            spec = ModelSpec(
                provider=self._o._provider,  # type: ignore[attr-defined]
                name=model,
            )
            caller = self._make_caller(model, params)
            msgs = [Message.from_dict(m) for m in messages]
            result = self._o._engine.burn_sync(spec, msgs, cfg, caller)  # type: ignore[attr-defined]
            return self._shape(result, model)


# ---------------------------------------------------------------------------
# Presets for the common OpenAI-compatible providers. Each one is a tiny
# factory that wires the right base_url, env var, and provider tag.
# ---------------------------------------------------------------------------


def _make(
    *,
    base_url: str,
    env_var: str,
    provider: Provider,
) -> Any:
    """Return a callable that constructs an :class:`OpenAICompatible`."""

    def _factory(
        api_key: str | None = None,
        endpoint: str | None = None,
        **kwargs: Any,
    ) -> OpenAICompatible:
        # ``endpoint`` is the caller-supplied override; ``base_url`` is the
        # preset's captured default. Use the override when present.
        return OpenAICompatible(
            api_key=api_key or os.environ.get(env_var, ""),
            base_url=endpoint if endpoint is not None else base_url,
            provider=provider,
            **kwargs,
        )

    _factory.__doc__ = (
        f"OpenAI-compatible client for the endpoint at {base_url}. "
        f"API key is read from ``${env_var}`` if not passed."
    )
    return _factory


# Vendor presets
openrouter = _make(
    base_url="https://openrouter.ai/api/v1",
    env_var="OPENROUTER_API_KEY",
    provider=Provider.OPENAI,  # OpenAI-compatible passthrough
)
together = _make(
    base_url="https://api.together.xyz/v1",
    env_var="TOGETHER_API_KEY",
    provider=Provider.OPENAI,
)
groq = _make(
    base_url="https://api.groq.com/openai/v1",
    env_var="GROQ_API_KEY",
    provider=Provider.OPENAI,
)
deepseek = _make(
    base_url="https://api.deepseek.com/v1",
    env_var="DEEPSEEK_API_KEY",
    provider=Provider.OPENAI,
)
mistral_openai = _make(
    base_url="https://api.mistral.ai/v1",
    env_var="MISTRAL_API_KEY",
    provider=Provider.OPENAI,
)
ollama = _make(
    base_url="http://localhost:11434/v1",
    env_var="OLLAMA_API_KEY",  # usually empty
    provider=Provider.OPENAI,
)
vllm = _make(
    base_url="http://localhost:8000/v1",
    env_var="VLLM_API_KEY",  # usually empty
    provider=Provider.OPENAI,
)
llamacpp = _make(
    base_url="http://localhost:8080/v1",
    env_var="LLAMACPP_API_KEY",  # usually empty
    provider=Provider.OPENAI,
)
lmstudio = _make(
    base_url="http://localhost:1234/v1",
    env_var="LMSTUDIO_API_KEY",  # usually empty
    provider=Provider.OPENAI,
)
