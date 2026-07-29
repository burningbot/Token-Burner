/**
 * OpenAI-compatible drop-in client (Node).
 *
 * Same wire format as the official OpenAI Chat Completions endpoint,
 * but ``baseUrl`` is configurable. This single class covers a long
 * list of providers and self-hosted servers:
 *
 * - **OpenAI** (default base URL)
 * - **OpenRouter** — https://openrouter.ai/api/v1
 * - **Together AI** — https://api.together.xyz/v1
 * - **Groq** — https://api.groq.com/openai/v1
 * - **DeepSeek** — https://api.deepseek.com/v1
 * - **Mistral** — https://api.mistral.ai/v1
 * - **Ollama** — http://localhost:11434/v1
 * - **vLLM** — http://localhost:8000/v1
 * - **llama.cpp server** — http://localhost:8080/v1
 * - **LM Studio** — http://localhost:1234/v1
 * - **Any other OpenAI-compatible endpoint**
 *
 * Use it directly:
 *
 *     import { OpenAICompatible } from "token-burner";
 *     const client = new OpenAICompatible({
 *       baseUrl: "https://openrouter.ai/api/v1",
 *       apiKey: "sk-or-...",
 *     });
 *
 * Or use one of the preset factory functions for the common cases.
 */
import { OpenAI as BaseOpenAI } from "./openai.js";
import { ModelSpec, Provider, type Message } from "../core.js";
import type { BurnConfig, CompletionResult } from "../engine.js";

export interface OpenAICompatibleOptions {
  apiKey?: string;
  baseUrl?: string;
  provider?: Provider;
  defaultHeaders?: Record<string, string>;
}

export class OpenAICompatible extends BaseOpenAI {
  protected readonly providerTag: Provider;

  constructor(opts: OpenAICompatibleOptions = {}) {
    super({
      apiKey: opts.apiKey,
      baseURL: opts.baseUrl ?? "https://api.openai.com/v1",
      defaultHeaders: opts.defaultHeaders,
    });
    this.providerTag = opts.provider ?? Provider.OPENAI;
  }
}

// ---------------------------------------------------------------------------
// Presets
// ---------------------------------------------------------------------------

type PresetOptions = {
  apiKey?: string;
  baseUrl?: string;
  defaultHeaders?: Record<string, string>;
};

type PresetFactory = (opts?: PresetOptions) => OpenAICompatible;

function makePreset(
  baseUrl: string,
  envVar: string,
  provider: Provider,
): PresetFactory {
  return (opts: PresetOptions = {}) => {
    return new OpenAICompatible({
      apiKey: opts.apiKey ?? process?.env?.[envVar] ?? "",
      baseUrl: opts.baseUrl ?? baseUrl,
      defaultHeaders: opts.defaultHeaders,
      provider,
    });
  };
}

export const openrouter = makePreset(
  "https://openrouter.ai/api/v1",
  "OPENROUTER_API_KEY",
  Provider.OPENAI,
);
export const together = makePreset(
  "https://api.together.xyz/v1",
  "TOGETHER_API_KEY",
  Provider.OPENAI,
);
export const groq = makePreset(
  "https://api.groq.com/openai/v1",
  "GROQ_API_KEY",
  Provider.OPENAI,
);
export const deepseek = makePreset(
  "https://api.deepseek.com/v1",
  "DEEPSEEK_API_KEY",
  Provider.OPENAI,
);
export const mistralOpenAI = makePreset(
  "https://api.mistral.ai/v1",
  "MISTRAL_API_KEY",
  Provider.OPENAI,
);
export const ollama = makePreset(
  "http://localhost:11434/v1",
  "OLLAMA_API_KEY",
  Provider.OPENAI,
);
export const vllm = makePreset(
  "http://localhost:8000/v1",
  "VLLM_API_KEY",
  Provider.OPENAI,
);
export const llamacpp = makePreset(
  "http://localhost:8080/v1",
  "LLAMACPP_API_KEY",
  Provider.OPENAI,
);
export const lmstudio = makePreset(
  "http://localhost:1234/v1",
  "LMSTUDIO_API_KEY",
  Provider.OPENAI,
);
