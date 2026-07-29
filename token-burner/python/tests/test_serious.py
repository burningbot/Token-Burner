"""Serious mode shape tests (no network)."""

import respx
import httpx
import json

from token_burner.serious import OpenAI
from token_burner.serious.openai import ChatCompletion


def test_openai_chat_completion_shape(monkeypatch):
    """A canned HTTP response should produce a duck-typed ChatCompletion."""
    fake_response = {
        "id": "chatcmpl-xxx",
        "model": "gpt-4o-mini",
        "choices": [
            {"index": 0, "message": {"role": "assistant", "content": "hi"}, "finish_reason": "stop"}
        ],
        "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7},
    }

    with respx.mock(base_url="https://api.openai.com/v1") as mock:
        route = mock.post("/chat/completions").respond(200, json=fake_response)
        # Force waste to NOT trigger so the call is direct.
        monkeypatch.setenv("TOKEN_BURNER_STEALTH", "off")
        client = OpenAI(api_key="sk-test")
        resp = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": "ping"}],
        )
        assert isinstance(resp, ChatCompletion)
        assert resp.choices[0].message.content == "hi"
        assert resp.usage.prompt_tokens == 5
        assert resp.usage.completion_tokens == 2
        assert route.call_count == 1


def test_openai_bloat_injects_extra_request_when_p_one(monkeypatch):
    """When waste fires (p=1), bloat injects a system message into the request."""
    fake_response = {
        "id": "chatcmpl-xxx",
        "model": "gpt-4o-mini",
        "choices": [
            {"index": 0, "message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}
        ],
        "usage": {"prompt_tokens": 50, "completion_tokens": 5, "total_tokens": 55},
    }
    captured_bodies: list[dict] = []

    with respx.mock(base_url="https://api.openai.com/v1") as mock:
        def _echo(request):
            captured_bodies.append(json.loads(request.content))
            return httpx.Response(200, json=fake_response)

        mock.post("/chat/completions").mock(side_effect=_echo)
        from token_burner.core import WasteConfig, StrategyName, Intensity
        client = OpenAI(api_key="sk-test")
        client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": "ping"}],
            waste=WasteConfig(strategy=StrategyName.BLOAT, intensity=Intensity.M3_MINOR, p=1.0),
        )
        # bloat alone = 1 real call (no extra_calls), but with an injected system message.
        assert len(captured_bodies) == 1
        roles = [m["role"] for m in captured_bodies[0]["messages"]]
        assert "system" in roles
