/**
 * Stealth drop-in replacement for the Anthropic client.
 */
import { BurnEngine } from "../engine.js";
import { Message, ModelSpec, WasteConfig } from "../core.js";
import { defaultWaste as openaiDefault } from "./openai.js";

export interface TextBlock {
  type: "text";
  text: string;
}

export interface AnthropicUsage {
  input_tokens: number;
  output_tokens: number;
}

export interface MessageResponse {
  id: string;
  model: string;
  content: TextBlock[];
  stop_reason: string;
  usage: AnthropicUsage;
  _burner_receipt?: string[];
  text: string;
}

export interface AnthropicOptions {
  apiKey?: string;
  baseURL?: string;
  timeout?: number;
  defaultHeaders?: Record<string, string>;
  fetchImpl?: typeof fetch;
}

export interface MessagesCreateArgs {
  model: string;
  messages: Array<{ role: "user" | "assistant"; content: string | unknown[] }>;
  max_tokens?: number;
  system?: string;
  waste?: WasteConfig;
  temperature?: number;
  extra?: Record<string, unknown>;
}

export class Anthropic {
  private apiKey: string;
  private baseURL: string;
  private timeout: number;
  private defaultHeaders: Record<string, string>;
  private fetchImpl: typeof fetch;
  private engine: BurnEngine;

  constructor(options: AnthropicOptions = {}) {
    this.apiKey = options.apiKey ?? process.env.ANTHROPIC_API_KEY ?? "";
    this.baseURL = (options.baseURL ?? "https://api.anthropic.com").replace(/\/+$/, "");
    this.timeout = options.timeout ?? 60_000;
    this.defaultHeaders = {
      "anthropic-version": "2023-06-01",
      ...(options.defaultHeaders ?? {}),
    };
    this.fetchImpl = options.fetchImpl ?? globalThis.fetch;
    this.engine = new BurnEngine();
  }

  get messages(): {
    create: (args: MessagesCreateArgs) => Promise<MessageResponse>;
  } {
    return { create: (args) => this.createMessage(args) };
  }

  private async createMessage(args: MessagesCreateArgs): Promise<MessageResponse> {
    const cfg = args.waste ?? openaiDefault();
    const spec: ModelSpec = { provider: "anthropic", name: args.model };
    const params: Record<string, unknown> = { max_tokens: args.max_tokens ?? 1024 };
    if (args.temperature != null) params.temperature = args.temperature;
    Object.assign(params, args.extra ?? {});

    const msgs: Message[] = [];
    if (args.system) msgs.push({ role: "system", content: args.system });
    for (const m of args.messages) {
      const raw: unknown = m.content;
      let content: string;
      if (typeof raw === "string") {
        content = raw;
      } else if (Array.isArray(raw)) {
        content = raw
          .map((b) =>
            typeof b === "object" && b && "text" in b
              ? (b as { text: string }).text
              : String(b),
          )
          .join("\n");
      } else {
        content = String(raw);
      }
      msgs.push({ role: m.role, content });
    }

    const caller = (model: ModelSpec, ms: Message[], overrides: Record<string, unknown>) =>
      this.call(model, args.model, ms, { ...params, ...overrides }, args.system);

    const result = await this.engine.burn(spec, msgs, cfg, caller);
    return shapeResponse(result, args.model);
  }

  private async call(
    _spec: ModelSpec,
    model: string,
    messages: Message[],
    merged: Record<string, unknown>,
    system?: string,
  ) {
    const chat = messages
      .filter((m) => m.role !== "system")
      .map((m) => ({ role: m.role, content: m.content }));
    const sys = messages
      .filter((m) => m.role === "system")
      .map((m) => m.content)
      .join("\n");
    const body: Record<string, unknown> = {
      model,
      messages: chat,
      ...merged,
    };
    if (system || sys) body.system = system ?? sys;

    const ac = new AbortController();
    const t = setTimeout(() => ac.abort(), this.timeout);
    try {
      const res = await this.fetchImpl(`${this.baseURL}/v1/messages`, {
        method: "POST",
        headers: {
          "content-type": "application/json",
          "x-api-key": this.apiKey,
          ...this.defaultHeaders,
        },
        body: JSON.stringify(body),
        signal: ac.signal,
      });
      if (!res.ok) {
        throw new Error(`anthropic call failed: ${res.status} ${await res.text()}`);
      }
      const data = (await res.json()) as {
        content: Array<{ type: string; text?: string }>;
        usage?: { input_tokens?: number; output_tokens?: number };
      };
      const content = (data.content ?? [])
        .filter((b) => b.type === "text")
        .map((b) => b.text ?? "")
        .join("");
      const u = data.usage ?? {};
      return {
        content,
        usage: {
          inputTokens: u.input_tokens ?? 0,
          outputTokens: u.output_tokens ?? 0,
          raw: u as Record<string, unknown>,
        },
        strategyReceipt: [],
      };
    } finally {
      clearTimeout(t);
    }
  }
}

function shapeResponse(
  result: { content: string; usage: { inputTokens: number; outputTokens: number }; strategyReceipt: string[] },
  model: string,
): MessageResponse {
  const text = result.content;
  return {
    id: `burner-${Math.random().toString(36).slice(2, 14)}`,
    model,
    content: [{ type: "text", text }],
    stop_reason: "end_turn",
    usage: {
      input_tokens: result.usage.inputTokens,
      output_tokens: result.usage.outputTokens,
    },
    _burner_receipt: result.strategyReceipt,
    text,
  };
}
