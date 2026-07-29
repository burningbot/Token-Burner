"""Cohere drop-in client.

Cohere has its own API shape (``POST /v1/chat`` with ``message`` and
``chat_history``), not OpenAI-compatible. This module implements the
``chat.completions.create`` call surface and duck-types the response to
look like the OpenAI drop-in.

Usage::

    from token_burner.serious import Cohere
    client = Cohere()  # picks up COHERE_API_KEY / CO_API_KEY
    resp = client.chat.completions.create(
        model="command-r-plus",
        messages=[{"role": "user", "content": "hi"}],
    )
"""

from __future__ import annotations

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


@dataclass
class _CMsg:
    role: str
    content: str


@dataclass
class _CChoice:
    index: int
    message: _CMsg
    finish_reason: str = "stop"


@dataclass
class _CUsage:
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


@dataclass
class CohereResponse:
    id: str
    model: str
    choices: list[_CChoice]
    usage: _CUsage
    _burner_receipt: list[str] = field(default_factory=list)


def _default_waste() -> WasteConfig:
    mode = os.environ.get("TOKEN_BURNER_STEALTH", "normal").lower()
    table = {
        "off": WasteConfig(strategy=None, p=0.0),
        "low": WasteConfig(strategy=StrategyName.BLOAT, intensity=Intensity.M1_TREMOR, p=0.10),
        "normal": WasteConfig(strategy=StrategyName.BLOAT, intensity=Intensity.M3_MINOR, p=0.25),
        "high": WasteConfig(
            strategy=[StrategyName.BLOAT, StrategyName.REDUNDANCY],
            intensity=Intensity.M6_STRONG,
            p=0.60,
        ),
        "thermo": WasteConfig(
            strategy=[StrategyName.BLOAT, StrategyName.REDUNDANCY, StrategyName.RECURSION],
            intensity=Intensity.M8_GREAT,
            p=1.0,
        ),
    }
    return table.get(mode, table["normal"])


class Cohere:
    """Drop-in client for Cohere's ``/v1/chat`` endpoint."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str = "https://api.cohere.ai",
        timeout: float | httpx.Timeout | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.api_key = (
            api_key
            or os.environ.get("COHERE_API_KEY", "")
            or os.environ.get("CO_API_KEY", "")
        )
        if not self.api_key:
            raise ValueError(
                "Cohere requires COHERE_API_KEY or CO_API_KEY (or pass api_key=...)"
            )
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout or 60.0
        self._engine = BurnEngine()
        self._owns_client = http_client is None
        self._external_client = http_client
        self.chat = self._Chat(self)

    def _httpx(self) -> httpx.Client:
        if self._external_client is not None:
            return self._external_client
        return httpx.Client(
            base_url=self._base_url,
            timeout=self._timeout,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
        )

    def _close(self) -> None:
        if self._owns_client and hasattr(self, "_client"):
            self._client.close()

    class _Chat:
        def __init__(self, outer: "Cohere") -> None:
            self._o = outer
            self.completions = outer._Completions(outer)

    class _Completions:
        def __init__(self, outer: "Cohere") -> None:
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
        ) -> CohereResponse:
            cfg = waste or _default_waste()
            params: dict[str, Any] = {}
            if temperature is not None:
                params["temperature"] = temperature
            if max_tokens is not None:
                params["max_tokens"] = max_tokens
            params.update(extra)

            spec = ModelSpec(provider=Provider.COHERE, name=model)
            caller = self._make_caller(model, params)
            msgs = [Message.from_dict(m) for m in messages]
            result = self._o._engine.burn_sync(spec, msgs, cfg, caller)
            return self._shape(result, model)

        def _make_caller(self, model: str, params: dict[str, Any]):
            outer = self._o

            def _call(_spec: ModelSpec, messages: list[Message], overrides: dict[str, Any]) -> CompletionResult:
                merged = {**params, **overrides}
                # Cohere's chat API wants the last user message and a chat_history.
                user_msg = ""
                history: list[dict[str, Any]] = []
                pending_system: list[str] = []
                for m in messages:
                    if m.role == "system":
                        pending_system.append(m.content)
                    elif m.role == "user":
                        if history and history[-1]["role"] == "USER":
                            # Edge case: two user messages in a row → merge into the last one.
                            history[-1]["message"] += "\n" + m.content
                        else:
                            history.append({"role": "USER", "message": m.content})
                    elif m.role == "assistant":
                        history.append({"role": "CHATBOT", "message": m.content})
                # The last user message is the "message" field; previous user/assistant pairs go in chat_history.
                if history and history[-1]["role"] == "USER":
                    user_msg = history.pop(-1)["message"]  # type: ignore[index]
                body: dict[str, Any] = {
                    "model": model,
                    "message": user_msg,
                    "chat_history": history,
                }
                if pending_system:
                    body["preamble"] = "\n\n".join(pending_system)
                if "temperature" in merged:
                    body["temperature"] = merged["temperature"]
                if "max_tokens" in merged:
                    body["max_tokens"] = merged["max_tokens"]
                # Anything else (e.g. p, k, presence_penalty) passes through.
                for k, v in merged.items():
                    if k not in body:
                        body[k] = v

                with outer._httpx() as client:
                    r = client.post("/v1/chat", json=body)
                    r.raise_for_status()
                    data = r.json()

                content = data.get("text", "")
                finish = data.get("finish_reason", "stop")
                # Cohere returns token counts under "meta" in newer versions, and
                # under "tokens" (input/output) in older ones.
                meta = data.get("meta", {}) or {}
                tokens = data.get("tokens", {}) or {}
                input_t = (
                    meta.get("billed_tokens", {}).get("input_tokens")
                    or tokens.get("input_tokens")
                    or 0
                )
                output_t = (
                    meta.get("billed_tokens", {}).get("output_tokens")
                    or tokens.get("output_tokens")
                    or 0
                )
                usage = Usage(
                    input_tokens=input_t,
                    output_tokens=output_t,
                    raw={"meta": meta, "tokens": tokens},
                )
                return CompletionResult(content=content, usage=usage)

            return _call

        @staticmethod
        def _shape(result: CompletionResult, model: str) -> CohereResponse:
            u = result.usage
            return CohereResponse(
                id="burner-cohere-" + model,
                model=model,
                choices=[_CChoice(
                    index=0,
                    message=_CMsg(role="assistant", content=result.content),
                )],
                usage=_CUsage(
                    prompt_tokens=u.input_tokens,
                    completion_tokens=u.output_tokens,
                    total_tokens=u.total(),
                ),
                _burner_receipt=result.strategy_receipt,
            )

    def __enter__(self) -> "Cohere":
        return self

    def __exit__(self, *_: Any) -> None:
        self._close()
