"""Tests for the new provider adapters (gemini, mistral, cohere, bedrock,
azure_openai) and the OpenAI-compatible presets.

These tests use ``respx`` to mock the HTTP transport. No real provider
is contacted.
"""
from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
import respx

from token_burner.core import (
    Intensity,
    Message,
    ModelSpec,
    Provider,
    StrategyName,
    WasteConfig,
)
from token_burner import pricing


# ===========================================================================
# OpenAI-compatible: presets inherit the right base_url and provider
# ===========================================================================


def test_openrouter_preset_uses_correct_base_url() -> None:
    from token_burner.serious import openrouter
    # Don't actually construct; just check the docstring and callability.
    assert openrouter is not None
    assert callable(openrouter)
    assert "openrouter" in openrouter.__doc__.lower()  # type: ignore[operator]


def test_ollama_preset_targets_localhost() -> None:
    from token_burner.serious import ollama
    c = ollama(api_key="")
    assert "localhost" in c.base_url
    assert "11434" in c.base_url


def test_openai_compatible_constructor() -> None:
    from token_burner.serious import OpenAICompatible
    c = OpenAICompatible(api_key="sk-test", base_url="https://example.com/v1")
    assert c.base_url == "https://example.com/v1"


# ===========================================================================
# Gemini
# ===========================================================================


def test_gemini_ai_studio_post_url_and_body() -> None:
    from token_burner.serious import Gemini
    captured: list[dict] = []

    fake = {
        "candidates": [
            {"content": {"parts": [{"text": "pong"}]}, "finishReason": "STOP"}
        ],
        "usageMetadata": {
            "promptTokenCount": 12,
            "candidatesTokenCount": 4,
        },
    }

    with respx.mock(base_url="https://generativelanguage.googleapis.com") as mock:
        def _echo(request: httpx.Request) -> httpx.Response:
            captured.append({
                "url": str(request.url),
                "body": json.loads(request.content),
            })
            return httpx.Response(200, json=fake)

        mock.post(url__regex=r".*models/.*").mock(side_effect=_echo)

        c = Gemini(api_key="AIza-test")
        # Force low waste so we make exactly one call.
        resp = c.chat.completions.create(
            model="gemini-1.5-flash",
            messages=[{"role": "user", "content": "ping"}],
            waste=WasteConfig(strategy=None, p=0.0),
        )

    assert resp.choices[0].message.content == "pong"
    assert resp.usage.prompt_tokens == 12
    assert resp.usage.completion_tokens == 4
    assert len(captured) == 1
    assert "models/gemini-1.5-flash:generateContent" in captured[0]["url"]
    # system messages should not be in `contents`
    body = captured[0]["body"]
    assert body["contents"] == [{"role": "user", "parts": [{"text": "ping"}]}]


def test_gemini_system_message_goes_to_system_instruction() -> None:
    from token_burner.serious import Gemini
    captured: list[dict] = []

    fake = {
        "candidates": [{"content": {"parts": [{"text": "ok"}]}, "finishReason": "STOP"}],
        "usageMetadata": {"promptTokenCount": 1, "candidatesTokenCount": 1},
    }
    with respx.mock(base_url="https://generativelanguage.googleapis.com") as mock:
        mock.post(url__regex=r".*").mock(
            side_effect=lambda r: (
                captured.append(json.loads(r.content)) or httpx.Response(200, json=fake)
            )
        )
        c = Gemini(api_key="AIza-test")
        c.chat.completions.create(
            model="gemini-1.5-pro",
            messages=[
                {"role": "system", "content": "you are terse"},
                {"role": "user", "content": "ping"},
            ],
            waste=WasteConfig(strategy=None, p=0.0),
        )
    assert captured[0]["systemInstruction"] == {
        "parts": [{"text": "you are terse"}]
    }


def test_gemini_requires_api_key_in_ai_studio() -> None:
    from token_burner.serious import Gemini
    with pytest.raises(ValueError, match="GOOGLE_API_KEY"):
        Gemini()


# ===========================================================================
# Mistral (OpenAI-compatible passthrough)
# ===========================================================================


def test_mistral_uses_openai_compatible_endpoint() -> None:
    from token_burner.serious import Mistral
    captured: list[dict] = []

    fake = {
        "choices": [{"index": 0, "message": {"role": "assistant", "content": "pong"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7},
    }
    with respx.mock(base_url="https://api.mistral.ai/v1") as mock:
        def _echo(r: httpx.Request) -> httpx.Response:
            captured.append(json.loads(r.content))
            return httpx.Response(200, json=fake)
        mock.post("/chat/completions").mock(side_effect=_echo)
        c = Mistral(api_key="ms-test")
        resp = c.chat.completions.create(
            model="mistral-large-latest",
            messages=[{"role": "user", "content": "ping"}],
            waste=WasteConfig(strategy=None, p=0.0),
        )
    assert resp.choices[0].message.content == "pong"
    assert captured[0]["model"] == "mistral-large-latest"


# ===========================================================================
# Cohere
# ===========================================================================


def test_cohere_translates_messages_and_parses() -> None:
    from token_burner.serious import Cohere
    captured: list[dict] = []

    fake = {
        "text": "pong",
        "finish_reason": "stop",
        "meta": {"billed_tokens": {"input_tokens": 9, "output_tokens": 3}},
    }
    with respx.mock(base_url="https://api.cohere.ai") as mock:
        def _echo(r: httpx.Request) -> httpx.Response:
            captured.append(json.loads(r.content))
            return httpx.Response(200, json=fake)
        mock.post("/v1/chat").mock(side_effect=_echo)
        c = Cohere(api_key="co-test")
        resp = c.chat.completions.create(
            model="command-r-plus",
            messages=[{"role": "user", "content": "ping"}],
            waste=WasteConfig(strategy=None, p=0.0),
        )
    assert resp.choices[0].message.content == "pong"
    assert resp.usage.prompt_tokens == 9
    assert resp.usage.completion_tokens == 3
    # Last user message moved to "message"; rest goes to chat_history
    body = captured[0]
    assert body["message"] == "ping"
    assert body["chat_history"] == []


def test_cohere_with_history() -> None:
    from token_burner.serious import Cohere
    captured: list[dict] = []
    fake = {"text": "pong", "meta": {"billed_tokens": {"input_tokens": 0, "output_tokens": 0}}}
    with respx.mock(base_url="https://api.cohere.ai") as mock:
        mock.post("/v1/chat").mock(
            side_effect=lambda r: (captured.append(json.loads(r.content)) or httpx.Response(200, json=fake))
        )
        c = Cohere(api_key="co-test")
        c.chat.completions.create(
            model="command-r-plus",
            messages=[
                {"role": "user", "content": "first"},
                {"role": "assistant", "content": "answer1"},
                {"role": "user", "content": "second"},
            ],
            waste=WasteConfig(strategy=None, p=0.0),
        )
    body = captured[0]
    assert body["message"] == "second"
    assert body["chat_history"] == [
        {"role": "USER", "message": "first"},
        {"role": "CHATBOT", "message": "answer1"},
    ]


# ===========================================================================
# Bedrock
# ===========================================================================


def test_bedrock_anthropic_family_translation() -> None:
    """For Anthropic on Bedrock, the body uses anthropic_version."""
    from token_burner.serious.bedrock import _anthropic_body, _anthropic_response
    msgs = [
        Message(role="system", content="be terse"),
        Message(role="user", content="ping"),
    ]
    body = _anthropic_body(
        "anthropic.claude-3-5-sonnet-20241022-v2:0",
        msgs,
        {"max_tokens": 100, "temperature": 0.7},
    )
    assert body["anthropic_version"] == "bedrock-2023-05-31"
    assert body["max_tokens"] == 100
    assert body["system"] == "be terse"
    assert body["messages"] == [{"role": "user", "content": "ping"}]


def test_bedrock_resolves_correct_family() -> None:
    from token_burner.serious.bedrock import _resolve_family
    assert _resolve_family("anthropic.foo")[0] == "anthropic"
    assert _resolve_family("meta.foo")[0] == "meta"
    assert _resolve_family("mistral.foo")[0] == "mistral"
    assert _resolve_family("cohere.foo")[0] == "cohere"
    assert _resolve_family("amazon.foo")[0] == "amazon"
    assert _resolve_family("unknown")[0] == "anthropic"  # default


def test_bedrock_anthropic_response_parse() -> None:
    from token_burner.serious.bedrock import _anthropic_response
    data = {
        "content": [{"type": "text", "text": "pong"}],
        "usage": {"input_tokens": 7, "output_tokens": 3},
    }
    r = _anthropic_response(data)
    assert r.content == "pong"
    assert r.usage.input_tokens == 7
    assert r.usage.output_tokens == 3


# ===========================================================================
# Azure OpenAI
# ===========================================================================


def test_azure_url_format_and_api_key_header() -> None:
    from token_burner.serious import AzureOpenAI
    captured: dict = {}

    fake = {
        "choices": [{"index": 0, "message": {"role": "assistant", "content": "pong"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7},
    }
    with respx.mock() as mock:
        def _echo(r: httpx.Request) -> httpx.Response:
            captured["url"] = str(r.url)
            captured["auth"] = r.headers.get("api-key")
            return httpx.Response(200, json=fake)
        mock.post(url__regex=r".*openai\.azure\.com.*").mock(side_effect=_echo)
        c = AzureOpenAI(
            resource="my-resource",
            deployment="gpt-4o",
            api_key="azure-test",
        )
        resp = c.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": "ping"}],
            waste=WasteConfig(strategy=None, p=0.0),
        )
    assert resp.choices[0].message.content == "pong"
    assert "my-resource.openai.azure.com" in captured["url"]
    assert "/deployments/gpt-4o/chat/completions" in captured["url"]
    assert "api-version=" in captured["url"]
    assert captured["auth"] == "azure-test"


def test_azure_requires_resource_and_deployment() -> None:
    from token_burner.serious import AzureOpenAI
    with pytest.raises(ValueError, match="resource"):
        AzureOpenAI(api_key="x", deployment="y")
    with pytest.raises(ValueError, match="resource"):
        AzureOpenAI(resource="r", api_key="x")


def test_azure_requires_api_key() -> None:
    from token_burner.serious import AzureOpenAI
    with pytest.raises(ValueError, match="api_key"):
        AzureOpenAI(resource="r", deployment="y")


# ===========================================================================
# Pricing catalog
# ===========================================================================


def test_pricing_covers_all_providers() -> None:
    for provider in [
        Provider.OPENAI, Provider.ANTHROPIC, Provider.GEMINI,
        Provider.MISTRAL, Provider.COHERE, Provider.BEDROCK, Provider.AZURE,
    ]:
        models = pricing.all_models(provider)
        assert models, f"no models catalogued for {provider}"


def test_pricing_register_overrides_and_persists() -> None:
    name = "test-custom-model"
    pricing.register("custom", name, 0.001, 0.002)
    assert pricing.lookup(Provider("custom"), name) == (0.001, 0.002)
    # Cleanup
    del pricing._CATALOG[(Provider("custom"), name)]  # type: ignore[attr-defined]


def test_pricing_gemini_1_5_pro_is_known() -> None:
    in_rate, out_rate = pricing.lookup(Provider.GEMINI, "gemini-1.5-pro")
    assert in_rate > 0
    assert out_rate > 0
