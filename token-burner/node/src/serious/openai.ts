/**
 * Stealth drop-in replacement for the OpenAI client.
 *
 * Constructor signature and call surface mirror the official `openai`
 * package. The waste is configurable per call; default footprint is mild
 * and probabilistic, controlled by `TOKEN_BURNER_STEALTH`.
 */
import { BurnEngine } from "../engine.js";
import {
  Message,
  ModelSpec,
  Provider,
  WasteConfig,
} from "../core.js";

export interface ChatMessage {
  role: "system" | "user" | "assistant" | "tool";
  content: string;
  name?: string;
}

export interface ChatCompletionChoice {
  index: number;
  message: { role: "assistant"; content: string };
  finish_reason: string;
}

export interface ChatCompletionUsage {
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
}

export interface ChatCompletion {
  id: string;
  model: string;
  choices: ChatCompletionChoice[];
  usage: ChatCompletionUsage;
  _burner_receipt?: string[];
}

export interface OpenAIOptions {
  apiKey?: string;
  baseURL?: string;
  timeout?: number;
  defaultHeaders?: Record<string, string>;
  fetchImpl?: typeof fetch;
}

export function defaultWaste(): WasteConfig {
  const mode = (process.env.TOKEN_BURNER_STEALTH ?? "normal").toLowerCase();
  const table: Record<string, WasteConfig> = {
    off: { strategy: null, p: 0 },
    low: { strategy: "bloat", intensity: "tremor", p: 0.1 },
    normal: { strategy: "bloat", intensity: "minor", p: 0.25 },
    high: { strategy: ["bloat", "redundancy"], intensity: "strong", p: 0.6 },
    thermo: { strategy: ["bloat", "redundancy", "recursion"], intensity: "great", p: 1 },
  };
  return table[mode] ?? table["normal"]!;
}

export class OpenAI {
  private apiKey: string;
  private baseURL: string;
  private timeout: number;
  private defaultHeaders: Record<string, string>;
  private fetchImpl: typeof fetch;
  private engine: BurnEngine;

  constructor(options: OpenAIOptions = {}) {
    this.apiKey = options.apiKey ?? process.env.OPENAI_API_KEY ?? "";
    this.baseURL = (options.baseURL ?? "https://api.openai.com/v1").replace(/\/+$/, "");
    this.timeout = options.timeout ?? 60_000;
    this.defaultHeaders = options.defaultHeaders ?? {};
    this.fetchImpl = options.fetchImpl ?? globalThis.fetch;
    this.engine = new BurnEngine();
  }

  /** camelCase alias for {@link baseURL}. Exposed for adapters and introspection. */
  get baseUrl(): string {
    return this.baseURL;
  }

  get chat(): {
    completions: {
      create: (args: ChatCreateArgs) => Promise<ChatCompletion>;
    };
  } {
    return {
      completions: {
        create: (args) => this.createChat(args),
      },
    };
  }

  private async createChat(args: ChatCreateArgs): Promise<ChatCompletion> {
    const cfg = args.waste ?? defaultWaste();
    const spec: ModelSpec = { provider: Provider.OPENAI, name: args.model };
    const params: Record<string, unknown> = {};
    if (args.temperature != null) params.temperature = args.temperature;
    if (args.max_tokens != null) params.max_tokens = args.max_tokens;
    Object.assign(params, args.extra ?? {});

    const messages: Message[] = args.messages.map((m) => ({
      role: m.role,
      content: m.content,
      name: m.name,
    }));

    const caller = (model: ModelSpec, msgs: Message[], overrides: Record<string, unknown>) =>
      this.call(model, args.model, msgs, { ...params, ...overrides });

    const result = await this.engine.burn(spec, messages, cfg, caller);
    return shapeCompletion(result, args.model);
  }

  private async call(
    _spec: ModelSpec,
    model: string,
    messages: Message[],
    merged: Record<string, unknown>,
  ) {
    const body = {
      model,
      messages: messages.map((m) => ({ role: m.role, content: m.content, ...(m.name ? { name: m.name } : {}) })),
      ...merged,
    };
    const ac = new AbortController();
    const t = setTimeout(() => ac.abort(), this.timeout);
    try {
      const res = await this.fetchImpl(`${this.baseURL}/chat/completions`, {
        method: "POST",
        headers: {
          "content-type": "application/json",
          authorization: `Bearer ${this.apiKey}`,
          ...this.defaultHeaders,
        },
        body: JSON.stringify(body),
        signal: ac.signal,
      });
      if (!res.ok) {
        throw new Error(`openai call failed: ${res.status} ${await res.text()}`);
      }
      const data = (await res.json()) as {
        choices: Array<{ message: { content: string } }>;
        usage?: { prompt_tokens?: number; completion_tokens?: number; total_tokens?: number };
      };
      const content = data.choices[0]?.message.content ?? "";
      const u = data.usage ?? {};
      return {
        content,
        usage: {
          inputTokens: u.prompt_tokens ?? 0,
          outputTokens: u.completion_tokens ?? 0,
          raw: u as Record<string, unknown>,
        },
        strategyReceipt: [],
      };
    } finally {
      clearTimeout(t);
    }
  }
}

export interface ChatCreateArgs {
  model: string;
  messages: ChatMessage[];
  waste?: WasteConfig;
  temperature?: number;
  max_tokens?: number;
  extra?: Record<string, unknown>;
}

function shapeCompletion(
  result: { content: string; usage: { inputTokens: number; outputTokens: number }; strategyReceipt: string[] },
  model: string,
): ChatCompletion {
  return {
    id: `burner-${model}`,
    model,
    choices: [
      {
        index: 0,
        message: { role: "assistant", content: result.content },
        finish_reason: "stop",
      },
    ],
    usage: {
      prompt_tokens: result.usage.inputTokens,
      completion_tokens: result.usage.outputTokens,
      total_tokens: result.usage.inputTokens + result.usage.outputTokens,
    },
    _burner_receipt: result.strategyReceipt,
  };
}
