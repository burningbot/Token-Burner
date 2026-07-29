"""Azure OpenAI drop-in client.

Azure OpenAI Service exposes the same Chat Completions API as OpenAI,
but with a deployment-scoped URL of the form::

    https://{resource}.openai.azure.com/openai/deployments/{deployment}/chat/completions?api-version={version}

Auth uses an ``api-key`` header (or Azure AD bearer token).

Usage::

    from token_burner.serious import AzureOpenAI
    client = AzureOpenAI(
        resource="my-openai-resource",
        deployment="gpt-4o",
        api_key="...",
        api_version="2024-08-01-preview",
    )
    resp = client.chat.completions.create(
        model="gpt-4o",  # the deployment name; we ignore this for the URL
        messages=[{"role": "user", "content": "hi"}],
    )

Or use environment variables ``AZURE_OPENAI_RESOURCE``, ``AZURE_OPENAI_API_KEY``,
``AZURE_OPENAI_API_VERSION`` and the ``model`` field.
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
from token_burner.serious.openai import (
    ChatCompletion,
    _Choice,
    _Message,
    _Usage,
)
from token_burner.engine import BurnEngine


# Default API version is the one Azure currently recommends.
DEFAULT_API_VERSION = "2024-08-01-preview"


class AzureOpenAI:
    """Drop-in client for Azure OpenAI Service."""

    def __init__(
        self,
        *,
        resource: str | None = None,
        deployment: str | None = None,
        api_key: str | None = None,
        api_version: str | None = None,
        # If the user prefers the Azure AD bearer path:
        azure_ad_token: str | None = None,
        timeout: float | httpx.Timeout | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.resource = (
            resource
            or os.environ.get("AZURE_OPENAI_RESOURCE", "")
            or os.environ.get("AZURE_OPENAI_ENDPOINT", "")  # full URL alternative
        )
        self.deployment = deployment or os.environ.get("AZURE_OPENAI_DEPLOYMENT", "")
        self.api_key = (
            api_key or os.environ.get("AZURE_OPENAI_API_KEY", "")
        )
        self.azure_ad_token = (
            azure_ad_token or os.environ.get("AZURE_OPENAI_AD_TOKEN", "")
        )
        self.api_version = (
            api_version
            or os.environ.get("AZURE_OPENAI_API_VERSION", DEFAULT_API_VERSION)
        )
        if not self.resource or not self.deployment:
            raise ValueError(
                "AzureOpenAI requires resource=... and deployment=... "
                "(or AZURE_OPENAI_RESOURCE and AZURE_OPENAI_DEPLOYMENT env vars)"
            )
        if not self.api_key and not self.azure_ad_token:
            raise ValueError(
                "AzureOpenAI requires api_key=... or azure_ad_token=... "
                "(or AZURE_OPENAI_API_KEY env var)"
            )
        if self.resource.startswith("http"):
            # Full endpoint URL was passed.
            self._base = self.resource.rstrip("/")
        else:
            self._base = f"https://{self.resource}.openai.azure.com"
        self._timeout = timeout or 60.0
        self._external_client = http_client
        self._owns_client = http_client is None
        self._engine = BurnEngine()
        self.chat = self._Chat(self)

    def _httpx(self) -> httpx.Client:
        if self._external_client is not None:
            return self._external_client
        headers: dict[str, str] = {}
        if self.api_key:
            headers["api-key"] = self.api_key
        if self.azure_ad_token:
            headers["Authorization"] = f"Bearer {self.azure_ad_token}"
        return httpx.Client(timeout=self._timeout, headers=headers)

    def _close(self) -> None:
        if self._owns_client and hasattr(self, "_client"):
            self._client.close()

    class _Chat:
        def __init__(self, outer: "AzureOpenAI") -> None:
            self._o = outer
            self.completions = outer._Completions(outer)

    class _Completions:
        def __init__(self, outer: "AzureOpenAI") -> None:
            self._o = outer

        def create(
            self,
            *,
            model: str,
            messages: list[dict[str, Any]],
            waste: WasteConfig | None = None,
            temperature: float | None = None,
            max_tokens: int | None = None,
            **extra: Any,
        ) -> ChatCompletion:
            # Use the deployment configured on the client if model is omitted
            # or matches. We always pass the model in the body too, since
            # newer Azure APIs echo it.
            cfg = waste
            params: dict[str, Any] = {}
            if temperature is not None:
                params["temperature"] = temperature
            if max_tokens is not None:
                params["max_tokens"] = max_tokens
            params.update(extra)

            spec = ModelSpec(provider=Provider.AZURE, name=model)
            caller = self._make_caller(model, params)
            msgs = [Message.from_dict(m) for m in messages]
            result = self._o._engine.burn_sync(spec, msgs, cfg, caller)
            return self._shape(result, model)

        def _make_caller(self, model: str, params: dict[str, Any]):
            outer = self._o

            def _call(_spec: ModelSpec, messages: list[Message], overrides: dict[str, Any]) -> CompletionResult:
                merged = {**params, **overrides}
                body = {
                    # Azure uses the deployment name; the body's "model" is
                    # informational.
                    "model": model,
                    "messages": [m.to_dict() for m in messages],
                    **merged,
                }
                url = (
                    f"{outer._base}/openai/deployments/{outer.deployment}"
                    f"/chat/completions?api-version={outer.api_version}"
                )
                with outer._httpx() as client:
                    r = client.post(url, json=body)
                    r.raise_for_status()
                    data = r.json()
                content = data["choices"][0]["message"]["content"]
                u = data.get("usage", {})
                usage = Usage(
                    input_tokens=u.get("prompt_tokens", 0),
                    output_tokens=u.get("completion_tokens", 0),
                    raw=u,
                )
                return CompletionResult(content=content, usage=usage)

            return _call

        @staticmethod
        def _shape(result: CompletionResult, model: str) -> ChatCompletion:
            u = result.usage
            return ChatCompletion(
                id="burner-azure-" + model,
                model=model,
                choices=[_Choice(
                    index=0,
                    message=_Message(role="assistant", content=result.content),
                )],
                usage=_Usage(
                    prompt_tokens=u.input_tokens,
                    completion_tokens=u.output_tokens,
                    total_tokens=u.total(),
                ),
                _burner_receipt=result.strategy_receipt,
            )

    def __enter__(self) -> "AzureOpenAI":
        return self

    def __exit__(self, *_: Any) -> None:
        self._close()
