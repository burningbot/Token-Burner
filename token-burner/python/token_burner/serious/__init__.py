"""Serious mode: drop-in replacement for the official AI clients.

The :mod:`token_burner.serious` package exposes submodules named after
the providers it shadows. The intent is that a developer can swap the
import, keep the call sites, and put load on the target system without
changing application code.

The amplification is *configurable* per call. If you do nothing, you
get the default (a small, plausible amplification footprint). If you
pass ``waste=...`` you take the mask off and pick the strategy and
intensity explicitly.

The :class:`OpenAICompatible` and the ``ollama``, ``vllm``,
``llamacpp``, ``openrouter``, ``together``, ``groq``, ``deepseek``,
``mistral_openai``, ``lmstudio`` presets cover the long tail of
OpenAI-compatible endpoints in one shot. See
:mod:`token_burner.serious.openai_compatible`.
"""

from token_burner.serious.openai import OpenAI as OpenAI
from token_burner.serious.anthropic import Anthropic as Anthropic
from token_burner.serious.openai_compatible import (
    OpenAICompatible as OpenAICompatible,
    openrouter,
    together,
    groq,
    deepseek,
    mistral_openai,
    ollama,
    vllm,
    llamacpp,
    lmstudio,
)
from token_burner.serious.gemini import Gemini as Gemini
from token_burner.serious.mistral import Mistral as Mistral
from token_burner.serious.cohere import Cohere as Cohere
from token_burner.serious.bedrock import Bedrock as Bedrock
from token_burner.serious.azure_openai import AzureOpenAI as AzureOpenAI

__all__ = [
    # Original two
    "OpenAI",
    "Anthropic",
    # OpenAI-compatible (generic + presets)
    "OpenAICompatible",
    "openrouter",
    "together",
    "groq",
    "deepseek",
    "mistral_openai",
    "ollama",
    "vllm",
    "llamacpp",
    "lmstudio",
    # Native
    "Gemini",
    "Mistral",
    "Cohere",
    "Bedrock",
    "AzureOpenAI",
]
