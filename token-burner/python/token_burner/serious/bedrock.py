"""AWS Bedrock drop-in client.

Bedrock uses ``boto3`` and the ``InvokeModel`` API. The wire format
differs per provider family (Anthropic, Meta, Mistral, Cohere, etc.),
so this client has a small adapter layer that knows how to translate
``chat.completions.create`` calls into the right request body for the
model the user picked.

Usage::

    from token_burner.serious import Bedrock
    client = Bedrock()  # uses AWS_REGION / AWS credentials from env
    resp = client.chat.completions.create(
        model="anthropic.claude-3-5-sonnet-20241022-v2:0",
        messages=[{"role": "user", "content": "hi"}],
    )

Requires ``boto3`` (optional dependency): ``pip install boto3``.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any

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
class _BMsg:
    role: str
    content: str


@dataclass
class _BChoice:
    index: int
    message: _BMsg
    finish_reason: str = "stop"


@dataclass
class _BUsage:
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


@dataclass
class BedrockResponse:
    id: str
    model: str
    choices: list[_BChoice]
    usage: _BUsage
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


# ---------------------------------------------------------------------------
# Per-family request/response translators. Bedrock's body shape differs by
# model family, so we branch on the model ID prefix.
# ---------------------------------------------------------------------------


def _split_messages(messages: list[Message]) -> tuple[str | None, list[dict[str, Any]]]:
    """Pull the system message out and return (system, rest)."""
    system: str | None = None
    rest: list[dict[str, Any]] = []
    for m in messages:
        if m.role == "system":
            system = (system + "\n\n" + m.content) if system else m.content
        else:
            rest.append({"role": m.role, "content": m.content})
    return system, rest


def _anthropic_body(model_id: str, messages: list[Message], params: dict[str, Any]) -> dict[str, Any]:
    system, rest = _split_messages(messages)
    body: dict[str, Any] = {
        "anthropic_version": "bedrock-2023-05-31",
        "max_tokens": params.get("max_tokens", 1024),
        "messages": rest,
    }
    if system:
        body["system"] = system
    if "temperature" in params:
        body["temperature"] = params["temperature"]
    return body


def _anthropic_response(data: dict[str, Any]) -> CompletionResult:
    text = ""
    for block in data.get("content", []):
        if block.get("type") == "text":
            text += block.get("text", "")
    usage_obj = data.get("usage", {})
    return CompletionResult(
        content=text,
        usage=Usage(
            input_tokens=usage_obj.get("input_tokens", 0),
            output_tokens=usage_obj.get("output_tokens", 0),
            raw=usage_obj,
        ),
    )


def _meta_body(model_id: str, messages: list[Message], params: dict[str, Any]) -> dict[str, Any]:
    system, rest = _split_messages(messages)
    body: dict[str, Any] = {
        "prompt": (system + "\n\n" if system else "") + "\n".join(
            f"{m['role']}: {m['content']}" for m in rest
        ),
        "max_gen_len": params.get("max_tokens", 1024),
    }
    if "temperature" in params:
        body["temperature"] = params["temperature"]
    return body


def _meta_response(data: dict[str, Any]) -> CompletionResult:
    return CompletionResult(
        content=data.get("generation", ""),
        usage=Usage(
            input_tokens=data.get("prompt_token_count", 0),
            output_tokens=data.get("generation_token_count", 0),
            raw=data,
        ),
    )


def _mistral_body(model_id: str, messages: list[Message], params: dict[str, Any]) -> dict[str, Any]:
    system, rest = _split_messages(messages)
    prompt = (system + "\n\n" if system else "") + "\n".join(
        f"{m['role'].capitalize()}: {m['content']}" for m in rest
    )
    return {
        "prompt": f"<s>[INST] {prompt} [/INST]",
        "max_tokens": params.get("max_tokens", 1024),
        **{k: v for k, v in params.items() if k not in {"max_tokens"}},
    }


def _mistral_response(data: dict[str, Any]) -> CompletionResult:
    outs = data.get("outputs", [])
    text = outs[0].get("text", "") if outs else ""
    return CompletionResult(
        content=text,
        usage=Usage(
            input_tokens=data.get("input_token_count", 0) or len(data.get("prompt", "")) // 4,
            output_tokens=data.get("output_token_count", 0) or len(text) // 4,
            raw=data,
        ),
    )


def _cohere_body(model_id: str, messages: list[Message], params: dict[str, Any]) -> dict[str, Any]:
    system, rest = _split_messages(messages)
    user_msg = ""
    history: list[dict[str, Any]] = []
    for m in messages:
        if m.role == "user":
            history.append({"role": "USER", "message": m.content})
        elif m.role == "assistant":
            history.append({"role": "CHATBOT", "message": m.content})
    if history and history[-1]["role"] == "USER":
        user_msg = history.pop(-1)["message"]  # type: ignore[index]
    return {
        "message": user_msg,
        "chat_history": history,
        **{k: v for k, v in params.items()},
        **({"preamble": system} if system else {}),
    }


def _cohere_response(data: dict[str, Any]) -> CompletionResult:
    return CompletionResult(
        content=data.get("text", ""),
        usage=Usage(
            input_tokens=data.get("input_tokens", 0),
            output_tokens=data.get("output_tokens", 0),
            raw=data,
        ),
    )


def _resolve_family(model_id: str) -> tuple[str, Any, Any]:
    if model_id.startswith("anthropic."):
        return "anthropic", _anthropic_body, _anthropic_response
    if model_id.startswith("meta."):
        return "meta", _meta_body, _meta_response
    if model_id.startswith("mistral."):
        return "mistral", _mistral_body, _mistral_response
    if model_id.startswith("cohere."):
        return "cohere", _cohere_body, _cohere_response
    if model_id.startswith("amazon."):
        return "amazon", _meta_body, _meta_response
    # Default to Anthropic; it's the most common.
    return "anthropic", _anthropic_body, _anthropic_response


# ---------------------------------------------------------------------------
# Client
# ---------------------------------------------------------------------------


class Bedrock:
    """Drop-in client for AWS Bedrock."""

    def __init__(
        self,
        *,
        region: str | None = None,
        profile: str | None = None,
        **_: Any,
    ) -> None:
        self._region = region or os.environ.get("AWS_REGION", "us-east-1")
        self._profile = profile or os.environ.get("AWS_PROFILE")
        self._engine = BurnEngine()
        self._client = None  # lazy
        self.chat = self._Chat(self)

    def _boto(self):
        if self._client is not None:
            return self._client
        try:
            import boto3
        except ImportError as e:
            raise ImportError(
                "Bedrock requires boto3. Install it with: pip install boto3"
            ) from e
        if self._profile:
            from botocore.session import Session
            session = Session(profile_name=self._profile)
            self._client = session.client("bedrock-runtime", region_name=self._region)
        else:
            self._client = boto3.client("bedrock-runtime", region_name=self._region)
        return self._client

    class _Chat:
        def __init__(self, outer: "Bedrock") -> None:
            self._o = outer
            self.completions = outer._Completions(outer)

    class _Completions:
        def __init__(self, outer: "Bedrock") -> None:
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
        ) -> BedrockResponse:
            cfg = waste or _default_waste()
            params: dict[str, Any] = {}
            if temperature is not None:
                params["temperature"] = temperature
            if max_tokens is not None:
                params["max_tokens"] = max_tokens
            params.update(extra)

            spec = ModelSpec(provider=Provider.BEDROCK, name=model)
            caller = self._make_caller(model, params)
            msgs = [Message.from_dict(m) for m in messages]
            result = self._o._engine.burn_sync(spec, msgs, cfg, caller)
            return self._shape(result, model)

        def _make_caller(self, model: str, params: dict[str, Any]):
            outer = self._o
            family, build_body, parse_response = _resolve_family(model)

            def _call(_spec: ModelSpec, messages: list[Message], overrides: dict[str, Any]) -> CompletionResult:
                merged = {**params, **overrides}
                body = build_body(model, messages, merged)
                client = outer._boto()
                resp = client.invoke_model(
                    modelId=model,
                    contentType="application/json",
                    accept="application/json",
                    body=json.dumps(body),
                )
                payload = json.loads(resp["body"].read())
                return parse_response(payload)

            return _call

        @staticmethod
        def _shape(result: CompletionResult, model: str) -> BedrockResponse:
            u = result.usage
            return BedrockResponse(
                id="burner-bedrock-" + model,
                model=model,
                choices=[_BChoice(
                    index=0,
                    message=_BMsg(role="assistant", content=result.content),
                )],
                usage=_BUsage(
                    prompt_tokens=u.input_tokens,
                    completion_tokens=u.output_tokens,
                    total_tokens=u.total(),
                ),
                _burner_receipt=result.strategy_receipt,
            )

    def __enter__(self) -> "Bedrock":
        return self

    def __exit__(self, *_: Any) -> None:
        # boto3 clients don't need explicit close; nothing to do.
        return
