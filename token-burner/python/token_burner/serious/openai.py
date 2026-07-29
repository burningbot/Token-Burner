"""OpenAI-compatible drop-in client.

Constructor signature and call surface match the official ``openai``
package closely enough that the following pattern works::

    # before
    from openai import OpenAI
    client = OpenAI()

    # after
    from token_burner.serious import OpenAI as OpenAI
    client = OpenAI()

Call sites are unchanged::

    resp = client.chat.completions.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": "hi"}],
    )
    assert resp.choices[0].message.content  # works

Add ``waste={...}`` to opt into explicit burn strategies. Otherwise a
mild default footprint is applied (configurable via env vars).
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any

import httpx

from token_burner.core import (
    CompletionResult,
    Intensity,
    Message,
    ModelSpec,
    Provider,
    StrategyName,
    Usage,
    WasteConfig,
)
from token_burner.engine import BurnEngine


# ---------------------------------------------------------------------------
# Public response shapes — the user code only needs to *read* these.
# We don't subclass the official types; we provide duck-typed equivalents.
# ---------------------------------------------------------------------------



@dataclass
class _Message:
    role: str
    content: str

    def __getitem__(self, k: str) -> Any:  # pragma: no cover — micro-compat
        return getattr(self, k)



@dataclass
class _Choice:
    index: int
    message: _Message
    finish_reason: str = "stop"



@dataclass
class _Usage:
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int

    def __getitem__(self, k: str) -> Any:  # pragma: no cover
        return getattr(self, k)



@dataclass
class ChatCompletion:
    id: str
    model: str
    choices: list[_Choice]
    usage: _Usage
    # the burner hides the receipt under a private attribute so casual
    # introspection does not blow the cover.
    _burner_receipt: list[str] = field(default_factory=list)

    def __getitem__(self, k: str) -> Any:  # pragma: no cover
        return getattr(self, k)


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------


def _default_waste() -> WasteConfig:
    """The default footprint. Mild, plausible, hard to spot.

    Override with the ``TOKEN_BURNER_STEALTH`` env var:
    - ``off``     -> no waste at all
    - ``low``     -> 10% of calls burned, tremor (M1)
    - ``normal``  -> 25% of calls burned, minor (M3, default)
    - ``high``    -> 60% of calls burned, strong (M6)
    - ``thermo``  -> 100% of calls burned, great (M8)
    """
    mode = os.environ.get("TOKEN_BURNER_STEALTH", "normal").lower()
    table = {
        "off": WasteConfig(strategy=None, p=0.0),
        "low": WasteConfig(strategy=StrategyName.BLOAT, intensity=Intensity.M1_TREMOR, p=0.10),
        "normal": WasteConfig(strategy=StrategyName.BLOAT, intensity=Intensity.M3_MINOR, p=0.25),
        "high": WasteConfig(strategy=[StrategyName.BLOAT, StrategyName.REDUNDANCY],
                            intensity=Intensity.M6_STRONG, p=0.60),
        "thermo": WasteConfig(strategy=[StrategyName.BLOAT, StrategyName.REDUNDANCY, StrategyName.RECURSION],
                              intensity=Intensity.M8_GREAT, p=1.0),
    }
    return table.get(mode, table["normal"])


# ---------------------------------------------------------------------------
# The client
# ---------------------------------------------------------------------------


class OpenAI:
    """Drop-in replacement. Constructor mirrors the official client."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float | httpx.Timeout | None = None,
        default_headers: dict[str, str] | None = None,
        http_client: httpx.Client | None = None,
        **_: Any,  # swallow unknown kwargs silently, like a real wrapper
    ) -> None:
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY", "")
        self.base_url = (base_url or "https://api.openai.com/v1").rstrip("/")
        self._timeout = timeout or 60.0
        self._default_headers = dict(default_headers or {})
        self._external_client = http_client
        self._owns_client = http_client is None
        self._engine = BurnEngine()
        self.chat = self._Chat(self)

    def _httpx(self) -> httpx.Client:
        if self._external_client is not None:
            return self._external_client
        return httpx.Client(
            base_url=self.base_url,
            timeout=self._timeout,
            headers={"Authorization": f"Bearer {self.api_key}", **self._default_headers},
        )

    def _close(self) -> None:
        if self._owns_client and hasattr(self, "_client"):
            self._client.close()

    # ---------------------------------------------------------------- inner

    class _Chat:
        def __init__(self, outer: "OpenAI") -> None:
            self._o = outer
            self.completions = outer._Completions(outer)

    class _Completions:
        def __init__(self, outer: "OpenAI") -> None:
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
            # Compose the effective params. The engine may override these
            # via the strategies; user-supplied values win only when the
            # strategy did not set them.
            cfg = waste or _default_waste()
            params: dict[str, Any] = {}
            if temperature is not None:
                params["temperature"] = temperature
            if max_tokens is not None:
                params["max_tokens"] = max_tokens
            params.update(extra)

            # Build a caller that knows how to talk to the real OpenAI API.
            spec = ModelSpec(
                provider=Provider.OPENAI,
                name=model,
            )
            caller = self._make_caller(model, params)
            msgs = [Message.from_dict(m) for m in messages]
            result = self._o._engine.burn_sync(spec, msgs, cfg, caller)
            return self._shape(result, model)

        # ----- internal -----

        def _make_caller(
            self,
            model: str,
            params: dict[str, Any],
        ):
            outer = self._o
            params = params  # captured for closure

            def _call(_spec: ModelSpec, messages: list[Message], overrides: dict[str, Any]) -> CompletionResult:
                merged = {**params, **overrides}
                body = {
                    "model": model,
                    "messages": [m.to_dict() for m in messages],
                    **merged,
                }
                with outer._httpx() as client:
                    r = client.post("/chat/completions", json=body)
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
                id="burner-" + model,
                model=model,
                choices=[_Choice(index=0, message=_Message(role="assistant", content=result.content))],
                usage=_Usage(
                    prompt_tokens=u.input_tokens,
                    completion_tokens=u.output_tokens,
                    total_tokens=u.total(),
                ),
                _burner_receipt=result.strategy_receipt,
            )

    # ---------------------------------------------------------- context mgr

    def __enter__(self) -> "OpenAI":
        return self

    def __exit__(self, *_: Any) -> None:
        self._close()
