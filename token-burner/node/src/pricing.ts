/**
 * Pricing catalog for popular models.
 *
 * Approximate, deliberately conservative numbers — actual invoices are
 * the ground truth. Used by ``price()`` to compute a receipt in USD.
 *
 * The catalog covers flagships, mini/nano variants, embeddings, and
 * the common fine-tunes seen in production. Numbers reflect published
 * list prices at the time of the library release; they will drift.
 * Update at your leisure; the receipt is a satire, not a tax form.
 */
import { ModelSpec, Provider } from "./core.js";

const CATALOG: Record<string, [number, number]> = {
  // ---------------------------------------------------------------- OpenAI
  "openai:gpt-4o": [0.005, 0.015],
  "openai:gpt-4o-2024-08-06": [0.005, 0.015],
  "openai:gpt-4o-mini": [0.00015, 0.0006],
  "openai:gpt-4o-mini-2024-07-18": [0.00015, 0.0006],
  "openai:gpt-4-turbo": [0.01, 0.03],
  "openai:gpt-4-turbo-2024-04-09": [0.01, 0.03],
  "openai:gpt-4": [0.03, 0.06],
  "openai:gpt-4-32k": [0.06, 0.12],
  "openai:gpt-3.5-turbo": [0.0005, 0.0015],
  "openai:gpt-3.5-turbo-0125": [0.0005, 0.0015],
  "openai:gpt-3.5-turbo-instruct": [0.0015, 0.002],
  "openai:o1": [0.015, 0.06],
  "openai:o1-2024-12-17": [0.015, 0.06],
  "openai:o1-preview": [0.015, 0.06],
  "openai:o1-mini": [0.003, 0.012],
  "openai:o3-mini": [0.0011, 0.0044],
  "openai:o4-mini": [0.0011, 0.0044],
  "openai:text-embedding-3-small": [0.00002, 0.0],
  "openai:text-embedding-3-large": [0.00013, 0.0],
  "openai:text-embedding-ada-002": [0.0001, 0.0],
  // ---------------------------------------------------------------- Anthropic
  "anthropic:claude-opus-4-7": [0.015, 0.075],
  "anthropic:claude-opus-4-0": [0.015, 0.075],
  "anthropic:claude-sonnet-4-5": [0.003, 0.015],
  "anthropic:claude-sonnet-4-0": [0.003, 0.015],
  "anthropic:claude-3-7-sonnet-20250219": [0.003, 0.015],
  "anthropic:claude-3-5-sonnet-20241022": [0.003, 0.015],
  "anthropic:claude-3-5-sonnet-20240620": [0.003, 0.015],
  "anthropic:claude-3-5-haiku-20241022": [0.001, 0.005],
  "anthropic:claude-3-opus-20240229": [0.015, 0.075],
  "anthropic:claude-3-sonnet-20240229": [0.003, 0.015],
  "anthropic:claude-3-haiku-20240307": [0.00025, 0.00125],
  "anthropic:claude-haiku-4-5": [0.001, 0.005],
  // ---------------------------------------------------------------- Google Gemini
  "gemini:gemini-2.0-flash": [0.0001, 0.0004],
  "gemini:gemini-2.0-flash-exp": [0.0, 0.0],
  "gemini:gemini-2.0-pro-exp-02-05": [0.0, 0.0],
  "gemini:gemini-1.5-pro": [0.00125, 0.005],
  "gemini:gemini-1.5-pro-latest": [0.00125, 0.005],
  "gemini:gemini-1.5-flash": [0.000075, 0.0003],
  "gemini:gemini-1.5-flash-latest": [0.000075, 0.0003],
  "gemini:gemini-1.5-flash-8b": [0.0000375, 0.00015],
  "gemini:gemini-1.0-pro": [0.0005, 0.0015],
  "gemini:gemini-embedding-001": [0.000025, 0.0],
  "gemini:text-embedding-004": [0.000025, 0.0],
  // ---------------------------------------------------------------- Mistral
  "mistral:mistral-large-latest": [0.002, 0.006],
  "mistral:mistral-large-2407": [0.002, 0.006],
  "mistral:mistral-medium-latest": [0.00275, 0.0081],
  "mistral:mistral-small-latest": [0.001, 0.003],
  "mistral:mistral-small-2409": [0.001, 0.003],
  "mistral:mistral-tiny": [0.00025, 0.00025],
  "mistral:ministral-8b-latest": [0.0002, 0.0002],
  "mistral:ministral-3b-latest": [0.00004, 0.00004],
  "mistral:codestral-latest": [0.0003, 0.0009],
  "mistral:codestral-2405": [0.0003, 0.0009],
  "mistral:pixtral-12b-2409": [0.00015, 0.00015],
  "mistral:mistral-embed": [0.0001, 0.0],
  // ---------------------------------------------------------------- Cohere
  "cohere:command-r-plus": [0.0025, 0.01],
  "cohere:command-r-plus-08-2024": [0.0025, 0.01],
  "cohere:command-r": [0.00015, 0.0006],
  "cohere:command-r-08-2024": [0.00015, 0.0006],
  "cohere:command-light": [0.0003, 0.0006],
  "cohere:command-light-nightly": [0.0003, 0.0006],
  "cohere:command": [0.001, 0.002],
  "cohere:command-nightly": [0.001, 0.002],
  "cohere:embed-english-v3.0": [0.0001, 0.0],
  "cohere:embed-multilingual-v3.0": [0.0001, 0.0],
  "cohere:embed-english-light-v3.0": [0.0001, 0.0],
  // ---------------------------------------------------------------- Bedrock
  "bedrock:anthropic.claude-3-5-sonnet-20241022-v2:0": [0.003, 0.015],
  "bedrock:anthropic.claude-3-5-haiku-20241022-v1:0": [0.001, 0.005],
  "bedrock:anthropic.claude-3-opus-20240229-v1:0": [0.015, 0.075],
  "bedrock:anthropic.claude-3-sonnet-20240229-v1:0": [0.003, 0.015],
  "bedrock:anthropic.claude-3-haiku-20240307-v1:0": [0.00025, 0.00125],
  "bedrock:meta.llama3-70b-instruct-v1:0": [0.00265, 0.0035],
  "bedrock:meta.llama3-8b-instruct-v1:0": [0.0003, 0.0006],
  "bedrock:meta.llama3-1-70b-instruct-v1:0": [0.00265, 0.0035],
  "bedrock:meta.llama3-1-8b-instruct-v1:0": [0.00022, 0.00022],
  "bedrock:meta.llama3-2-90b-instruct-v1:0": [0.002, 0.002],
  "bedrock:meta.llama3-2-11b-instruct-v1:0": [0.00035, 0.00035],
  "bedrock:meta.llama3-2-3b-instruct-v1:0": [0.00015, 0.00015],
  "bedrock:meta.llama3-2-1b-instruct-v1:0": [0.0001, 0.0001],
  "bedrock:mistral.mistral-large-2407-v1:0": [0.0045, 0.0135],
  "bedrock:mistral.mistral-small-2402-v1:0": [0.001, 0.003],
  "bedrock:mistral.mistral-7b-instruct-v0:2": [0.00015, 0.0002],
  "bedrock:mistral.mixtral-8x7b-instruct-v0:1": [0.00045, 0.0007],
  "bedrock:cohere.command-r-plus-v1:0": [0.003, 0.015],
  "bedrock:cohere.command-r-v1:0": [0.0005, 0.0015],
  "bedrock:amazon.nova-pro-v1:0": [0.0008, 0.0032],
  "bedrock:amazon.nova-lite-v1:0": [0.00006, 0.00024],
  "bedrock:amazon.nova-micro-v1:0": [0.000035, 0.00014],
  "bedrock:amazon.nova-premier-v1:0": [0.0025, 0.01],
  "bedrock:amazon.titan-text-premier-v1:0": [0.0005, 0.0015],
  "bedrock:amazon.titan-text-express-v1": [0.0002, 0.0006],
  "bedrock:amazon.titan-text-lite-v1": [0.00015, 0.0002],
  "bedrock:amazon.titan-embed-text-v1": [0.0001, 0.0],
  "bedrock:amazon.titan-embed-text-v2:0": [0.0002, 0.0],
  // ---------------------------------------------------------------- Azure
  "azure:gpt-4o": [0.005, 0.015],
  "azure:gpt-4o-mini": [0.00015, 0.0006],
  "azure:gpt-4-turbo": [0.01, 0.03],
  "azure:gpt-35-turbo": [0.0005, 0.0015],
  "azure:gpt-35-turbo-instruct": [0.0015, 0.002],
  "azure:o1": [0.015, 0.06],
  "azure:o1-mini": [0.003, 0.012],
  "azure:o3-mini": [0.0011, 0.0044],
  "azure:text-embedding-3-small": [0.00002, 0.0],
  "azure:text-embedding-3-large": [0.00013, 0.0],
  "azure:text-embedding-ada-002": [0.0001, 0.0],
};

export function lookup(provider: Provider, name: string): [number, number] | null {
  return CATALOG[`${provider}:${name}`] ?? null;
}

export function register(
  provider: Provider | string,
  name: string,
  inputPer1k: number,
  outputPer1k: number,
): void {
  const key = `${provider}:${name}`;
  CATALOG[key] = [inputPer1k, outputPer1k];
}

export function allModels(provider?: Provider): string[] {
  const prefix = provider ? `${provider}:` : "";
  const out: string[] = [];
  for (const k of Object.keys(CATALOG)) {
    if (k.startsWith(prefix)) {
      out.push(k.slice(prefix.length));
    }
  }
  return out.sort();
}

export function price(model: ModelSpec, inputTokens: number, outputTokens: number): number {
  const rate =
    lookup(model.provider, model.name) ??
    [model.inputPricePer1k ?? 0, model.outputPricePer1k ?? 0];
  return (inputTokens / 1000) * rate[0] + (outputTokens / 1000) * rate[1];
}
