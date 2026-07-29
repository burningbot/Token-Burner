"""Google Gemini drop-in client.

Supports two modes:

- **Google AI Studio** (default) — uses an API key from
  ``GOOGLE_API_KEY`` (or ``GEMINI_API_KEY``) and the
  ``generativelanguage.googleapis.com`` endpoint. The fastest way to try
  Gemini.

- **Vertex AI** — uses Google Cloud ADC (Application Default Credentials)
  and the ``{region}-aiplatform.googleapis.com`` endpoint. Set
  ``GOOGLE_CLOUD_PROJECT`` and ``GOOGLE_CLOUD_LOCATION`` (default
  ``us-central1``). Requires ``google-cloud-aiplatform`` (optional
  dependency).

Usage::

    # AI Studio
    from token_burner.serious import Gemini
    client = Gemini()
    resp = client.chat.completions.create(
        model="gemini-1.5-pro",
        messages=[{"role": "user", "content": "hi"}],
    )

    # Vertex AI
    client = Gemini(mode="vertex", project="my-project", location="us-central1")

The call surface matches the OpenAI drop-in: ``chat.completions.create``
with the same ``model`` / ``messages`` / ``temperature`` / ``max_tokens``
keywords. Response shape is duck-typed to expose
``.choices[0].message.content`` and ``.usage.{prompt,completion}_tokens``.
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


# ---------------------------------------------------------------------------
# Response shapes (duck-typed to match the OpenAI drop-in)
# ---------------------------------------------------------------------------


@dataclass
class _GMessage:
    role: str
    content: str


@dataclass
class _GChoice:
    index: int
    message: _GMessage
    finish_reason: str = "stop"


@dataclass
class _GUsage:
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


@dataclass
class GeminiResponse:
    id: str
    model: str
    choices: list[_GChoice]
    usage: _GUsage
    _burner_receipt: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Default waste (mild, like the others)
# ---------------------------------------------------------------------------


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
# Gemini client
# ---------------------------------------------------------------------------


class Gemini:
    """Drop-in client for Google Gemini (AI Studio + Vertex)."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        mode: str = "ai_studio",
        project: str | None = None,
        location: str | None = None,
        timeout: float | httpx.Timeout | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        if mode not in {"ai_studio", "vertex"}:
            raise ValueError(f"mode must be 'ai_studio' or 'vertex', got {mode!r}")
        self._mode = mode
        self._engine = BurnEngine()
        self._owns_client = http_client is None
        self._external_client = http_client
        self._timeout = timeout or 60.0

        if mode == "ai_studio":
            self.api_key = (
                api_key
                or os.environ.get("GOOGLE_API_KEY", "")
                or os.environ.get("GEMINI_API_KEY", "")
            )
            if not self.api_key:
                raise ValueError(
                    "Google AI Studio mode requires GOOGLE_API_KEY or GEMINI_API_KEY "
                    "(or pass api_key=...)"
                )
            self._base_url = "https://generativelanguage.googleapis.com/v1beta"
        else:  # vertex
            self.api_key = api_key  # bearer token, fetched lazily
            self._project = project or os.environ.get("GOOGLE_CLOUD_PROJECT", "")
            self._location = location or os.environ.get("GOOGLE_CLOUD_LOCATION", "us-central1")
            if not self._project:
                raise ValueError(
                    "Vertex mode requires project=... (or GOOGLE_CLOUD_PROJECT env var)"
                )
            self._base_url = (
                f"https://{self._location}-aiplatform.googleapis.com/v1"
                f"/projects/{self._project}/locations/{self._location}/publishers/google"
            )

        self.chat = self._Chat(self)

    # -------------------------------------------------------------- internals

    def _httpx(self) -> httpx.Client:
        if self._external_client is not None:
            return self._external_client
        headers: dict[str, str] = {}
        if self._mode == "ai_studio":
            # The API key is sent as a query param in the URL; this header
            # form is supported too via the GenerativeLanguage API.
            headers["x-goog-api-key"] = self.api_key
        return httpx.Client(timeout=self._timeout, headers=headers)

    def _vertex_token(self) -> str:
        """Fetch an OAuth2 access token via ADC."""
        if self.api_key:
            return self.api_key
        try:
            import google.auth
            import google.auth.transport.requests
        except ImportError as e:
            raise ImportError(
                "Vertex AI mode requires google-auth. "
                "Install it with: pip install google-auth"
            ) from e
        creds, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        if not creds.valid:
            creds.refresh(google.auth.transport.requests.Request())
        return creds.token  # type: ignore[no-any-return]

    def _close(self) -> None:
        if self._owns_client and hasattr(self, "_client"):
            self._client.close()

    # ----------------------------------------------------------- chat surface

    class _Chat:
        def __init__(self, outer: "Gemini") -> None:
            self._o = outer
            self.completions = outer._Completions(outer)

    class _Completions:
        def __init__(self, outer: "Gemini") -> None:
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
        ) -> GeminiResponse:
            cfg = waste or _default_waste()
            params: dict[str, Any] = {}
            if temperature is not None:
                params["temperature"] = temperature
            if max_tokens is not None:
                params["max_tokens"] = max_tokens
            params.update(extra)

            spec = ModelSpec(provider=Provider.OPENAI, name=model)  # generic tag
            # Override with a Gemini-tagged spec so the pricing catalog finds it.
            spec = ModelSpec(
                provider=Provider.GEMINI if hasattr(Provider, "GEMINI") else Provider.OPENAI,
                name=model,
            )
            caller = self._make_caller(model, params)
            msgs = [Message.from_dict(m) for m in messages]
            result = self._o._engine.burn_sync(spec, msgs, cfg, caller)
            return self._shape(result, model)

        def _make_caller(self, model: str, params: dict[str, Any]):
            outer = self._o

            def _call(_spec: ModelSpec, messages: list[Message], overrides: dict[str, Any]) -> CompletionResult:
                merged = {**params, **overrides}
                # Translate OpenAI-style messages → Gemini contents.
                contents: list[dict[str, Any]] = []
                system_instruction: dict[str, Any] | None = None
                for m in messages:
                    if m.role == "system":
                        system_instruction = {"parts": [{"text": m.content}]}
                    else:
                        role = "user" if m.role == "user" else "model"
                        contents.append({"role": role, "parts": [{"text": m.content}]})
                body: dict[str, Any] = {"contents": contents}
                if system_instruction is not None:
                    body["systemInstruction"] = system_instruction
                generation_config: dict[str, Any] = {}
                if "temperature" in merged:
                    generation_config["temperature"] = merged["temperature"]
                if "max_tokens" in merged:
                    generation_config["maxOutputTokens"] = merged["max_tokens"]
                if generation_config:
                    body["generationConfig"] = generation_config

                if outer._mode == "ai_studio":
                    url = f"{outer._base_url}/models/{model}:generateContent"
                else:
                    url = f"{outer._base_url}/models/{model}:generateContent"
                with outer._httpx() as client:
                    if outer._mode == "ai_studio":
                        r = client.post(url, json=body, params={"key": outer.api_key})
                    else:
                        r = client.post(
                            url,
                            json=body,
                            headers={"Authorization": f"Bearer {outer._vertex_token()}"},
                        )
                    r.raise_for_status()
                    data = r.json()

                # Parse Gemini response: candidates[0].content.parts[0].text
                cand = data.get("candidates", [{}])[0]
                content_obj = cand.get("content", {})
                parts = content_obj.get("parts", [])
                text = "".join(p.get("text", "") for p in parts)
                finish = cand.get("finishReason", "stop")
                # Usage metadata
                um = data.get("usageMetadata", {})
                usage = Usage(
                    input_tokens=um.get("promptTokenCount", 0),
                    output_tokens=um.get("candidatesTokenCount", 0),
                    raw=um,
                )
                return CompletionResult(content=text, usage=usage)

            return _call

        @staticmethod
        def _shape(result: CompletionResult, model: str) -> GeminiResponse:
            u = result.usage
            return GeminiResponse(
                id="burner-gemini-" + model,
                model=model,
                choices=[_GChoice(
                    index=0,
                    message=_GMessage(role="assistant", content=result.content),
                )],
                usage=_GUsage(
                    prompt_tokens=u.input_tokens,
                    completion_tokens=u.output_tokens,
                    total_tokens=u.total(),
                ),
                _burner_receipt=result.strategy_receipt,
            )

    # ---------------------------------------------------------- context mgr

    def __enter__(self) -> "Gemini":
        return self

    def __exit__(self, *_: Any) -> None:
        self._close()
