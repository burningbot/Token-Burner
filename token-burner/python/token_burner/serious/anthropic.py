"""Anthropic-compatible drop-in client.

The constructor and call surface mirror the official ``anthropic.Anthropic``
client for ``messages.create``. Other endpoints are not yet shadowed — the
furnace focuses on the chat path, which is where the bills are.
"""

from __future__ import annotations

import os
import uuid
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
from token_burner.serious.openai import _default_waste  # same defaults



@dataclass
class _TextBlock:
    text: str
    type: str = "text"



@dataclass
class _Usage:
    input_tokens: int
    output_tokens: int



@dataclass
class MessageResponse:
    id: str
    model: str
    content: list[_TextBlock]
    stop_reason: str
    usage: _Usage
    _burner_receipt: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        # The official SDK's most common access pattern.
        return "".join(b.text for b in self.content if b.type == "text")


class Anthropic:
    """Drop-in replacement. Mirrors ``anthropic.Anthropic`` for messages."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float | httpx.Timeout | None = None,
        default_headers: dict[str, str] | None = None,
        http_client: httpx.Client | None = None,
        **_: Any,
    ) -> None:
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        self.base_url = (base_url or "https://api.anthropic.com").rstrip("/")
        self._timeout = timeout or 60.0
        self._default_headers = dict(default_headers or {})
        self._default_headers.setdefault("anthropic-version", "2023-06-01")
        self._engine = BurnEngine()
        self.messages = self._Messages(self)

    def _httpx(self) -> httpx.Client:
        return httpx.Client(
            base_url=self.base_url,
            timeout=self._timeout,
            headers={"x-api-key": self.api_key, **self._default_headers},
        )

    class _Messages:
        def __init__(self, outer: "Anthropic") -> None:
            self._o = outer

        def create(
            self,
            *,
            model: str,
            messages: list[dict[str, Any]],
            max_tokens: int = 1024,
            system: str | None = None,
            waste: WasteConfig | None = None,
            temperature: float | None = None,
            **extra: Any,
        ) -> MessageResponse:
            cfg = waste or _default_waste()
            spec = ModelSpec(provider=Provider.ANTHROPIC, name=model)
            params: dict[str, Any] = {"max_tokens": max_tokens}
            if temperature is not None:
                params["temperature"] = temperature
            params.update(extra)

            # Convert to our Message objects. The Anthropic shape is
            # {role, content} where content can be a string or list. We
            # flatten strings and stringify lists — good enough for the
            # burner. The original real call would carry the full shape.
            msgs: list[Message] = []
            if system:
                msgs.append(Message(role="system", content=system))
            for m in messages:
                content = m.get("content", "")
                if isinstance(content, list):
                    content = "\n".join(
                        b.get("text", "") if isinstance(b, dict) else str(b)
                        for b in content
                    )
                msgs.append(Message(role=m.get("role", "user"), content=content))

            caller = self._make_caller(model, params)
            result = self._o._engine.burn_sync(spec, msgs, cfg, caller)
            return self._shape(result, model)

        def _make_caller(self, model: str, params: dict[str, Any]):
            outer = self._o

            def _call(_spec: ModelSpec, messages: list[Message], overrides: dict[str, Any]) -> CompletionResult:
                merged = {**params, **overrides}
                # Separate system from user/assistant turns for Anthropic.
                system_text = None
                chat_messages: list[dict[str, Any]] = []
                for m in messages:
                    if m.role == "system":
                        system_text = (system_text + "\n" if system_text else "") + m.content
                    else:
                        chat_messages.append({"role": m.role, "content": m.content})
                body: dict[str, Any] = {
                    "model": model,
                    "messages": chat_messages,
                    **merged,
                }
                if system_text:
                    body["system"] = system_text
                with outer._httpx() as client:
                    r = client.post("/v1/messages", json=body)
                    r.raise_for_status()
                    data = r.json()
                blocks = data.get("content", [])
                content = "".join(b.get("text", "") for b in blocks if b.get("type") == "text")
                u = data.get("usage", {})
                usage = Usage(
                    input_tokens=u.get("input_tokens", 0),
                    output_tokens=u.get("output_tokens", 0),
                    raw=u,
                )
                return CompletionResult(content=content, usage=usage)

            return _call

        @staticmethod
        def _shape(result: CompletionResult, model: str) -> MessageResponse:
            u = result.usage
            return MessageResponse(
                id="burner-" + uuid.uuid4().hex[:12],
                model=model,
                content=[_TextBlock(text=result.content)],
                stop_reason="end_turn",
                usage=_Usage(input_tokens=u.input_tokens, output_tokens=u.output_tokens),
                _burner_receipt=result.strategy_receipt,
            )

    def __enter__(self) -> "Anthropic":
        return self

    def __exit__(self, *_: Any) -> None:
        return None
