/**
 * Tests for the new provider adapters (OpenAI-compatible presets, Gemini).
 *
 * Uses fetch mocking to assert the right URL/body is sent. The mock
 * transport is injected via the constructor's ``fetchImpl`` option so
 * no network is touched.
 */
import { describe, it, expect, vi } from "vitest";
import {
  openrouter,
  together,
  groq,
  deepseek,
  ollama,
  vllm,
  lmstudio,
  llamacpp,
  OpenAICompatible,
} from "../src/serious/openai_compatible.js";
import { Gemini } from "../src/serious/gemini.js";
import { Provider } from "../src/core.js";
import { lookup, register, allModels } from "../src/pricing.js";

interface FetchCall {
  url: string;
  init: RequestInit;
  body: any;
}

function makeFetch(responder: (body: any) => any) {
  const calls: FetchCall[] = [];
  const fn: typeof fetch = async (input: any, init?: RequestInit) => {
    const url = String(input);
    const text = init?.body ? String(init.body) : "";
    let parsed: any = null;
    try { parsed = JSON.parse(text); } catch { /* not JSON */ }
    calls.push({ url, init: init ?? {}, body: parsed });
    return new Response(JSON.stringify(responder(parsed)), {
      status: 200,
      headers: { "Content-Type": "application/json" },
    });
  };
  return { fn: fn as typeof fetch, calls };
}

describe("OpenAICompatible — presets", () => {
  it("openrouter is callable and documented", () => {
    expect(typeof openrouter).toBe("function");
    expect(openrouter.__doc__ ?? openrouter.toString()).toBeTruthy();
  });
  it("ollama targets localhost:11434", () => {
    const c = ollama({ apiKey: "" });
    expect((c as any).baseUrl).toBe("http://localhost:11434/v1");
  });
  it("vllm targets localhost:8000", () => {
    const c = vllm({ apiKey: "" });
    expect((c as any).baseUrl).toBe("http://localhost:8000/v1");
  });
  it("llamacpp targets localhost:8080", () => {
    const c = llamacpp({ apiKey: "" });
    expect((c as any).baseUrl).toBe("http://localhost:8080/v1");
  });
  it("lmstudio targets localhost:1234", () => {
    const c = lmstudio({ apiKey: "" });
    expect((c as any).baseUrl).toBe("http://localhost:1234/v1");
  });
  it("together targets api.together.xyz", () => {
    const c = together({ apiKey: "" });
    expect((c as any).baseUrl).toBe("https://api.together.xyz/v1");
  });
  it("groq targets api.groq.com", () => {
    const c = groq({ apiKey: "" });
    expect((c as any).baseUrl).toBe("https://api.groq.com/openai/v1");
  });
  it("deepseek targets api.deepseek.com", () => {
    const c = deepseek({ apiKey: "" });
    expect((c as any).baseUrl).toBe("https://api.deepseek.com/v1");
  });
});

describe("OpenAICompatible — generic", () => {
  it("accepts a custom base URL", () => {
    const c = new OpenAICompatible({
      apiKey: "x",
      baseUrl: "https://example.com/v1",
    });
    expect((c as any).baseUrl).toBe("https://example.com/v1");
  });
  it("tags the provider as openai by default", () => {
    const c = new OpenAICompatible({ apiKey: "x" });
    expect((c as any).providerTag).toBe(Provider.OPENAI);
  });
});

describe("Gemini", () => {
  const fakeGeminiResponse = {
    candidates: [
      {
        content: { parts: [{ text: "pong" }], role: "model" },
        finishReason: "STOP",
      },
    ],
    usageMetadata: { promptTokenCount: 12, candidatesTokenCount: 4, totalTokenCount: 16 },
  };

  it("requires GOOGLE_API_KEY in AI Studio mode", () => {
    // Clear env to make sure.
    const saved = process.env.GOOGLE_API_KEY;
    delete process.env.GOOGLE_API_KEY;
    delete process.env.GEMINI_API_KEY;
    try {
      expect(() => new Gemini()).toThrow(/GOOGLE_API_KEY/);
    } finally {
      if (saved != null) process.env.GOOGLE_API_KEY = saved;
    }
  });

  it("posts to the right URL with the api key as query param", async () => {
    const { fn, calls } = makeFetch(() => fakeGeminiResponse);
    const c = new Gemini({ apiKey: "AIza-test", fetchImpl: fn });
    const resp = await c.chat.completions.create({
      model: "gemini-1.5-flash",
      messages: [{ role: "user", content: "ping" }],
      waste: { strategy: null, intensity: "tremor", p: 0 } as any,
    });
    expect(calls.length).toBeGreaterThanOrEqual(1);
    expect(calls[0]!.url).toContain("generativelanguage.googleapis.com");
    expect(calls[0]!.url).toContain("models/gemini-1.5-flash:generateContent");
    expect(calls[0]!.url).toContain("key=AIza-test");
    expect((resp as any).choices[0].message.content).toBe("pong");
  });

  it("moves system messages to systemInstruction", async () => {
    const { fn, calls } = makeFetch(() => fakeGeminiResponse);
    const c = new Gemini({ apiKey: "AIza-test", fetchImpl: fn });
    await c.chat.completions.create({
      model: "gemini-1.5-pro",
      messages: [
        { role: "system", content: "be terse" },
        { role: "user", content: "ping" },
      ],
      waste: { strategy: null, intensity: "tremor", p: 0 } as any,
    });
    const body = calls[0]!.body;
    expect(body.systemInstruction).toEqual({ parts: [{ text: "be terse" }] });
    expect(body.contents).toEqual([{ role: "user", parts: [{ text: "ping" }] }]);
  });

  it("Vertex mode requires a project", () => {
    const saved = process.env.GOOGLE_CLOUD_PROJECT;
    delete process.env.GOOGLE_CLOUD_PROJECT;
    try {
      expect(() => new Gemini({ mode: "vertex" })).toThrow(/project/);
    } finally {
      if (saved != null) process.env.GOOGLE_CLOUD_PROJECT = saved;
    }
  });
});

describe("pricing catalog", () => {
  it("covers all providers", () => {
    for (const p of [
      Provider.OPENAI, Provider.ANTHROPIC, Provider.GEMINI,
      Provider.MISTRAL, Provider.COHERE, Provider.BEDROCK, Provider.AZURE,
    ]) {
      expect(allModels(p).length).toBeGreaterThan(0);
    }
  });
  it("register adds an unknown model", () => {
    register("custom", "my-fine-tune", 0.001, 0.002);
    const rate = lookup(Provider.CUSTOM, "my-fine-tune");
    expect(rate).toEqual([0.001, 0.002]);
  });
  it("gemini-1.5-pro is known", () => {
    const r = lookup(Provider.GEMINI, "gemini-1.5-pro");
    expect(r).not.toBeNull();
    expect(r![0]).toBeGreaterThan(0);
  });
});
