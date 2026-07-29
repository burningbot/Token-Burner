"""Pricing catalog for popular models.

Approximate, deliberately conservative numbers — actual invoices are the
ground truth. Used by ``price()`` to compute a receipt in USD.

The catalog covers flagships, mini/nano variants, embeddings, and the
common fine-tunes seen in production. Numbers reflect published list
prices at the time of the library release; they will drift. They always
drift. Update at your leisure; the receipt is a satire, not a tax form.
"""

from __future__ import annotations

from token_burner.core import ModelSpec, Provider

# Format: (Provider, model_name) -> (USD per 1K input, USD per 1K output)
_CATALOG: dict[tuple[Provider, str], tuple[float, float]] = {
    # ---------------------------------------------------------------- OpenAI
    (Provider.OPENAI, "gpt-4o"): (0.005, 0.015),
    (Provider.OPENAI, "gpt-4o-2024-08-06"): (0.005, 0.015),
    (Provider.OPENAI, "gpt-4o-2024-05-13"): (0.005, 0.015),
    (Provider.OPENAI, "gpt-4o-mini"): (0.00015, 0.0006),
    (Provider.OPENAI, "gpt-4o-mini-2024-07-18"): (0.00015, 0.0006),
    (Provider.OPENAI, "gpt-4-turbo"): (0.010, 0.030),
    (Provider.OPENAI, "gpt-4-turbo-2024-04-09"): (0.010, 0.030),
    (Provider.OPENAI, "gpt-4-turbo-preview"): (0.010, 0.030),
    (Provider.OPENAI, "gpt-4"): (0.030, 0.060),
    (Provider.OPENAI, "gpt-4-32k"): (0.060, 0.120),
    (Provider.OPENAI, "gpt-3.5-turbo"): (0.0005, 0.0015),
    (Provider.OPENAI, "gpt-3.5-turbo-0125"): (0.0005, 0.0015),
    (Provider.OPENAI, "gpt-3.5-turbo-instruct"): (0.0015, 0.002),
    (Provider.OPENAI, "o1"): (0.015, 0.060),
    (Provider.OPENAI, "o1-2024-12-17"): (0.015, 0.060),
    (Provider.OPENAI, "o1-preview"): (0.015, 0.060),
    (Provider.OPENAI, "o1-mini"): (0.003, 0.012),
    (Provider.OPENAI, "o1-mini-2024-09-12"): (0.003, 0.012),
    (Provider.OPENAI, "o3-mini"): (0.0011, 0.0044),
    (Provider.OPENAI, "o3-mini-2025-01-31"): (0.0011, 0.0044),
    (Provider.OPENAI, "o4-mini"): (0.0011, 0.0044),
    (Provider.OPENAI, "text-embedding-3-small"): (0.00002, 0.0),
    (Provider.OPENAI, "text-embedding-3-large"): (0.00013, 0.0),
    (Provider.OPENAI, "text-embedding-ada-002"): (0.0001, 0.0),
    # ---------------------------------------------------------------- Anthropic
    (Provider.ANTHROPIC, "claude-opus-4-7"): (0.015, 0.075),
    (Provider.ANTHROPIC, "claude-opus-4-0"): (0.015, 0.075),
    (Provider.ANTHROPIC, "claude-sonnet-4-5"): (0.003, 0.015),
    (Provider.ANTHROPIC, "claude-sonnet-4-0"): (0.003, 0.015),
    (Provider.ANTHROPIC, "claude-3-7-sonnet-20250219"): (0.003, 0.015),
    (Provider.ANTHROPIC, "claude-3-5-sonnet-20241022"): (0.003, 0.015),
    (Provider.ANTHROPIC, "claude-3-5-sonnet-20240620"): (0.003, 0.015),
    (Provider.ANTHROPIC, "claude-3-5-haiku-20241022"): (0.001, 0.005),
    (Provider.ANTHROPIC, "claude-3-opus-20240229"): (0.015, 0.075),
    (Provider.ANTHROPIC, "claude-3-sonnet-20240229"): (0.003, 0.015),
    (Provider.ANTHROPIC, "claude-3-haiku-20240307"): (0.00025, 0.00125),
    (Provider.ANTHROPIC, "claude-haiku-4-5"): (0.001, 0.005),
    # ---------------------------------------------------------------- Google
    (Provider.GEMINI, "gemini-2.0-flash"): (0.0001, 0.0004),
    (Provider.GEMINI, "gemini-2.0-flash-exp"): (0.0, 0.0),  # free during preview
    (Provider.GEMINI, "gemini-2.0-pro-exp-02-05"): (0.0, 0.0),  # free during preview
    (Provider.GEMINI, "gemini-1.5-pro"): (0.00125, 0.005),
    (Provider.GEMINI, "gemini-1.5-pro-latest"): (0.00125, 0.005),
    (Provider.GEMINI, "gemini-1.5-flash"): (0.000075, 0.0003),
    (Provider.GEMINI, "gemini-1.5-flash-latest"): (0.000075, 0.0003),
    (Provider.GEMINI, "gemini-1.5-flash-8b"): (0.0000375, 0.00015),
    (Provider.GEMINI, "gemini-1.0-pro"): (0.0005, 0.0015),
    (Provider.GEMINI, "gemini-nano"): (0.0, 0.0),  # on-device
    (Provider.GEMINI, "gemini-embedding-001"): (0.000025, 0.0),
    (Provider.GEMINI, "text-embedding-004"): (0.000025, 0.0),
    # ---------------------------------------------------------------- Mistral
    (Provider.MISTRAL, "mistral-large-latest"): (0.002, 0.006),
    (Provider.MISTRAL, "mistral-large-2407"): (0.002, 0.006),
    (Provider.MISTRAL, "mistral-medium-latest"): (0.00275, 0.0081),
    (Provider.MISTRAL, "mistral-small-latest"): (0.001, 0.003),
    (Provider.MISTRAL, "mistral-small-2409"): (0.001, 0.003),
    (Provider.MISTRAL, "mistral-tiny"): (0.00025, 0.00025),
    (Provider.MISTRAL, "ministral-8b-latest"): (0.0002, 0.0002),
    (Provider.MISTRAL, "ministral-3b-latest"): (0.00004, 0.00004),
    (Provider.MISTRAL, "codestral-latest"): (0.0003, 0.0009),
    (Provider.MISTRAL, "codestral-2405"): (0.0003, 0.0009),
    (Provider.MISTRAL, "pixtral-12b-2409"): (0.00015, 0.00015),
    (Provider.MISTRAL, "mistral-embed"): (0.0001, 0.0),
    # ---------------------------------------------------------------- Cohere
    (Provider.COHERE, "command-r-plus"): (0.0025, 0.01),
    (Provider.COHERE, "command-r-plus-08-2024"): (0.0025, 0.01),
    (Provider.COHERE, "command-r"): (0.00015, 0.0006),
    (Provider.COHERE, "command-r-08-2024"): (0.00015, 0.0006),
    (Provider.COHERE, "command-light"): (0.0003, 0.0006),
    (Provider.COHERE, "command-light-nightly"): (0.0003, 0.0006),
    (Provider.COHERE, "command"): (0.001, 0.002),
    (Provider.COHERE, "command-nightly"): (0.001, 0.002),
    (Provider.COHERE, "embed-english-v3.0"): (0.0001, 0.0),
    (Provider.COHERE, "embed-multilingual-v3.0"): (0.0001, 0.0),
    (Provider.COHERE, "embed-english-light-v3.0"): (0.0001, 0.0),
    # ---------------------------------------------------------------- Bedrock
    # Bedrock-hosted models reuse Anthropic/Meta/Mistral/Cohere pricing.
    (Provider.BEDROCK, "anthropic.claude-3-5-sonnet-20241022-v2:0"): (0.003, 0.015),
    (Provider.BEDROCK, "anthropic.claude-3-5-haiku-20241022-v1:0"): (0.001, 0.005),
    (Provider.BEDROCK, "anthropic.claude-3-opus-20240229-v1:0"): (0.015, 0.075),
    (Provider.BEDROCK, "anthropic.claude-3-sonnet-20240229-v1:0"): (0.003, 0.015),
    (Provider.BEDROCK, "anthropic.claude-3-haiku-20240307-v1:0"): (0.00025, 0.00125),
    (Provider.BEDROCK, "meta.llama3-70b-instruct-v1:0"): (0.00265, 0.0035),
    (Provider.BEDROCK, "meta.llama3-8b-instruct-v1:0"): (0.0003, 0.0006),
    (Provider.BEDROCK, "meta.llama3-1-70b-instruct-v1:0"): (0.00265, 0.0035),
    (Provider.BEDROCK, "meta.llama3-1-8b-instruct-v1:0"): (0.00022, 0.00022),
    (Provider.BEDROCK, "meta.llama3-2-90b-instruct-v1:0"): (0.002, 0.002),
    (Provider.BEDROCK, "meta.llama3-2-11b-instruct-v1:0"): (0.00035, 0.00035),
    (Provider.BEDROCK, "meta.llama3-2-3b-instruct-v1:0"): (0.00015, 0.00015),
    (Provider.BEDROCK, "meta.llama3-2-1b-instruct-v1:0"): (0.0001, 0.0001),
    (Provider.BEDROCK, "mistral.mistral-large-2407-v1:0"): (0.0045, 0.0135),
    (Provider.BEDROCK, "mistral.mistral-small-2402-v1:0"): (0.001, 0.003),
    (Provider.BEDROCK, "mistral.mistral-7b-instruct-v0:2"): (0.00015, 0.0002),
    (Provider.BEDROCK, "mistral.mixtral-8x7b-instruct-v0:1"): (0.00045, 0.0007),
    (Provider.BEDROCK, "cohere.command-r-plus-v1:0"): (0.003, 0.015),
    (Provider.BEDROCK, "cohere.command-r-v1:0"): (0.0005, 0.0015),
    (Provider.BEDROCK, "amazon.nova-pro-v1:0"): (0.0008, 0.0032),
    (Provider.BEDROCK, "amazon.nova-lite-v1:0"): (0.00006, 0.00024),
    (Provider.BEDROCK, "amazon.nova-micro-v1:0"): (0.000035, 0.00014),
    (Provider.BEDROCK, "amazon.nova-premier-v1:0"): (0.0025, 0.01),
    (Provider.BEDROCK, "amazon.titan-text-premier-v1:0"): (0.0005, 0.0015),
    (Provider.BEDROCK, "amazon.titan-text-express-v1"): (0.0002, 0.0006),
    (Provider.BEDROCK, "amazon.titan-text-lite-v1"): (0.00015, 0.0002),
    (Provider.BEDROCK, "amazon.titan-embed-text-v1"): (0.0001, 0.0),
    (Provider.BEDROCK, "amazon.titan-embed-text-v2:0"): (0.0002, 0.0),
    # ---------------------------------------------------------------- Azure
    # Azure prices mirror OpenAI. Listed explicitly so the catalog lookup
    # works without an extra mapping.
    (Provider.AZURE, "gpt-4o"): (0.005, 0.015),
    (Provider.AZURE, "gpt-4o-mini"): (0.00015, 0.0006),
    (Provider.AZURE, "gpt-4-turbo"): (0.010, 0.030),
    (Provider.AZURE, "gpt-35-turbo"): (0.0005, 0.0015),
    (Provider.AZURE, "gpt-35-turbo-instruct"): (0.0015, 0.002),
    (Provider.AZURE, "o1"): (0.015, 0.060),
    (Provider.AZURE, "o1-mini"): (0.003, 0.012),
    (Provider.AZURE, "o3-mini"): (0.0011, 0.0044),
    (Provider.AZURE, "text-embedding-3-small"): (0.00002, 0.0),
    (Provider.AZURE, "text-embedding-3-large"): (0.00013, 0.0),
    (Provider.AZURE, "text-embedding-ada-002"): (0.0001, 0.0),
}


def lookup(provider: Provider, name: str) -> tuple[float, float] | None:
    """Return (input_per_1k, output_per_1k) or None if unknown."""
    return _CATALOG.get((provider, name))


def register(
    provider: Provider | str,
    name: str,
    input_per_1k: float,
    output_per_1k: float,
) -> None:
    """Add or override a model in the pricing catalog at runtime.

    Useful for self-hosted models or finetunes not in the default
    catalog::

        from token_burner import pricing
        pricing.register("custom", "my-llama-3.1-70b", 0.0009, 0.0009)
    """
    if isinstance(provider, str):
        provider = Provider(provider)
    _CATALOG[(provider, name)] = (input_per_1k, output_per_1k)


def all_models(provider: Provider | None = None) -> list[str]:
    """List all model names in the catalog, optionally filtered by provider."""
    if provider is None:
        return sorted({name for p, name in _CATALOG})
    return sorted(name for p, name in _CATALOG if p == provider)


def price(model: ModelSpec, input_tokens: int, output_tokens: int) -> float:
    """USD cost for a single call. Falls back to zero for unknown models.

    The furnace never refuses to burn. The pricing layer, however, is
    content to remain ignorant — or to be taught via ``register()``.
    """
    rate = lookup(model.provider, model.name) or (
        model.input_price_per_1k,
        model.output_price_per_1k,
    )
    return (input_tokens / 1000.0) * rate[0] + (output_tokens / 1000.0) * rate[1]
