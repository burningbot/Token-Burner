/**
 * Google Gemini drop-in client (Node).
 *
 * Supports two modes:
 *
 * - **Google AI Studio** (default) — uses an API key from
 *   ``GOOGLE_API_KEY`` (or ``GEMINI_API_KEY``) and the
 *   ``generativelanguage.googleapis.com`` endpoint.
 *
 * - **Vertex AI** — uses Google Cloud ADC (Application Default
 *   Credentials) and the ``{region}-aiplatform.googleapis.com``
 *   endpoint.
 */
import { ModelSpec, Provider, type Message, type WasteConfig } from "../core.js";
import { BurnEngine, type CompletionResult, type Usage } from "../engine.js";
import { defaultWaste } from "./openai.js";

export interface GeminiOptions {
  apiKey?: string;
  mode?: "ai_studio" | "vertex";
  project?: string;
  location?: string;
  /** Optional fetch implementation (defaults to global fetch). */
  fetchImpl?: typeof fetch;
}

const AI_STUDIO_BASE = "https://generativelanguage.googleapis.com/v1beta";

function resolveApiKey(opts: GeminiOptions): string {
  return (
    opts.apiKey
    || process?.env?.GOOGLE_API_KEY
    || process?.env?.GEMINI_API_KEY
    || ""
  );
}

function buildContents(messages: Message[]): { contents: unknown[]; systemInstruction?: unknown } {
  const contents: unknown[] = [];
  let systemInstruction: { parts: { text: string }[] } | undefined;
  for (const m of messages) {
    if (m.role === "system") {
      const text = m.content;
      if (systemInstruction) {
        systemInstruction.parts[0]!.text += "\n\n" + text;
      } else {
        systemInstruction = { parts: [{ text }] };
      }
    } else {
      const role = m.role === "user" ? "user" : "model";
      contents.push({ role, parts: [{ text: m.content }] });
    }
  }
  return { contents, ...(systemInstruction ? { systemInstruction } : {}) };
}

function parseGeminiResponse(data: any): CompletionResult {
  const cand = data?.candidates?.[0] ?? {};
  const parts: Array<{ text?: string }> = cand?.content?.parts ?? [];
  const text = parts.map((p) => p.text ?? "").join("");
  const um = data?.usageMetadata ?? {};
  const usage: Usage = {
    inputTokens: Number(um.promptTokenCount ?? 0),
    outputTokens: Number(um.candidatesTokenCount ?? 0),
    raw: um,
  };
  return { content: text, usage };
}

async function vertexToken(override?: string): Promise<string> {
  if (override) return override;
  // Lazy require: do not pull in google-auth unless the user is in vertex mode.
  // We provide a minimal ADC: most users run with GOOGLE_APPLICATION_CREDENTIALS
  // and we shell out to gcloud to get a token. This keeps the dependency
  // surface small. For a richer flow, import google-auth-library yourself and
  // pass the token.
  const { execFile } = await import("node:child_process");
  const { promisify } = await import("node:util");
  const pexec = promisify(execFile);
  try {
    const { stdout } = await pexec("gcloud", [
      "auth",
      "print-access-token",
    ]);
    return stdout.trim();
  } catch {
    throw new Error(
      "Vertex AI mode requires gcloud CLI on PATH or pass apiKey=<bearer>. " +
        "Run: gcloud auth login && gcloud config set project <project>",
    );
  }
}

export class Gemini {
  readonly chat: { completions: GeminiCompletions };
  private readonly mode: "ai_studio" | "vertex";
  private readonly apiKey: string;
  private readonly baseUrl: string;
  private readonly project: string;
  private readonly location: string;
  private readonly engine: BurnEngine;
  private readonly fetchImpl: typeof fetch;

  constructor(opts: GeminiOptions = {}) {
    this.mode = opts.mode ?? "ai_studio";
    if (this.mode !== "ai_studio" && this.mode !== "vertex") {
      throw new Error(`mode must be 'ai_studio' or 'vertex', got ${this.mode}`);
    }
    this.apiKey = resolveApiKey(opts);
    this.engine = new BurnEngine();
    this.fetchImpl = opts.fetchImpl ?? globalThis.fetch;
    this.project = opts.project ?? process?.env?.GOOGLE_CLOUD_PROJECT ?? "";
    this.location = opts.location ?? process?.env?.GOOGLE_CLOUD_LOCATION ?? "us-central1";

    if (this.mode === "ai_studio") {
      if (!this.apiKey) {
        throw new Error(
          "Google AI Studio mode requires GOOGLE_API_KEY or GEMINI_API_KEY (or pass apiKey=...)",
        );
      }
      this.baseUrl = AI_STUDIO_BASE;
    } else {
      if (!this.project) {
        throw new Error("Vertex mode requires project=... (or GOOGLE_CLOUD_PROJECT env var)");
      }
      this.baseUrl =
        `https://${this.location}-aiplatform.googleapis.com/v1` +
        `/projects/${this.project}/locations/${this.location}/publishers/google`;
    }

    this.chat = { completions: new GeminiCompletions(this) };
  }

  async callGemini(
    model: string,
    messages: Message[],
    params: Record<string, unknown>,
  ): Promise<CompletionResult> {
    const { contents, systemInstruction } = buildContents(messages);
    const body: any = { contents };
    if (systemInstruction) body.systemInstruction = systemInstruction;
    const generationConfig: Record<string, unknown> = {};
    if (params.temperature != null) generationConfig.temperature = params.temperature;
    if (params.max_tokens != null) generationConfig.maxOutputTokens = params.max_tokens;
    if (Object.keys(generationConfig).length) body.generationConfig = generationConfig;

    const url = `${this.baseUrl}/models/${model}:generateContent`;
    const headers: Record<string, string> = { "Content-Type": "application/json" };
    let finalUrl = url;
    if (this.mode === "ai_studio") {
      finalUrl += `?key=${encodeURIComponent(this.apiKey)}`;
    } else {
      headers.Authorization = `Bearer ${await vertexToken(this.apiKey)}`;
    }
    const r = await this.fetchImpl(finalUrl, {
      method: "POST",
      headers,
      body: JSON.stringify(body),
    });
    if (!r.ok) {
      const txt = await r.text().catch(() => "");
      throw new Error(`gemini: ${r.status} ${r.statusText} — ${txt.slice(0, 200)}`);
    }
    const data = await r.json();
    return parseGeminiResponse(data);
  }
}

class GeminiCompletions {
  constructor(private readonly outer: Gemini) {}

  async create(opts: {
    model: string;
    messages: Array<{ role: string; content: string }>;
    waste?: WasteConfig;
    temperature?: number;
    max_tokens?: number;
    [k: string]: unknown;
  }): Promise<{
    id: string;
    model: string;
    choices: Array<{ index: number; message: { role: string; content: string }; finish_reason: string }>;
    usage: { prompt_tokens: number; completion_tokens: number; total_tokens: number };
  }> {
    const cfg = opts.waste ?? defaultWaste();
    const params: Record<string, unknown> = {};
    if (opts.temperature != null) params.temperature = opts.temperature;
    if (opts.max_tokens != null) params.max_tokens = opts.max_tokens;
    for (const [k, v] of Object.entries(opts)) {
      if (["model", "messages", "waste"].includes(k)) continue;
      if (params[k] == null) params[k] = v;
    }

    const spec: ModelSpec = {
      provider: (Provider as any).GEMINI ?? Provider.OPENAI,
      name: opts.model,
    };
    const msgs: Message[] = opts.messages.map((m) => ({
      role: m.role as any,
      content: m.content,
    }));
    const caller = async (_s: ModelSpec, m: Message[], overrides: Record<string, unknown>) =>
      this.outer.callGemini(opts.model, m, { ...params, ...overrides });
    const result = await this.outer["engine"].burn(spec, msgs, cfg, caller as any);
    return {
      id: "burner-gemini-" + opts.model,
      model: opts.model,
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
    };
  }
}
