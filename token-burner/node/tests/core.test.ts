/**
 * Vitest tests for the core types and strategies.
 */
import { describe, it, expect } from "vitest";
import {
  composePlans,
  magnitudeOf,
  multiplierOf,
  shouldBurn,
  strategyList,
  type BurnPlan,
  type Intensity,
} from "../src/core.js";
import {
  planBloat,
  planEnsemble,
  planFor,
  planRecursion,
  planRedundancy,
} from "../src/strategies.js";
import { BurnEngine } from "../src/engine.js";
import type { Message, ModelSpec, CompletionResult } from "../src/core.js";

const spec: ModelSpec = { provider: "openai", name: "gpt-4o-mini" };

function msgs(): Message[] {
  return [{ role: "user", content: "hi" }];
}

function makeCaller(counter = { calls: 0 }) {
  return (
    _model: ModelSpec,
    messages: Message[],
    _params: Record<string, unknown>,
  ): CompletionResult => {
    counter.calls += 1;
    const text = messages[messages.length - 1]!.content;
    return {
      content: text,
      usage: { inputTokens: Math.max(text.length / 4, 8), outputTokens: Math.max(text.length / 4, 1) },
      strategyReceipt: [],
    };
  };
}

describe("intensity scale (Richter)", () => {
  it("has exactly 10 levels", () => {
    const all: Intensity[] = ["tremor", "micro", "minor", "light", "moderate", "strong", "major", "great", "catastrophic", "leveling"];
    expect(all.length).toBe(10);
  });
  it("magnitudeOf returns 1..10", () => {
    expect(magnitudeOf("tremor")).toBe(1);
    expect(magnitudeOf("minor")).toBe(3);
    expect(magnitudeOf("leveling")).toBe(10);
  });
  it("multiplierOf grows geometrically 10x per level", () => {
    expect(multiplierOf("tremor")).toBe(1);
    expect(multiplierOf("micro")).toBe(10);
    expect(multiplierOf("minor")).toBe(100);
    expect(multiplierOf("light")).toBe(1_000);
    expect(multiplierOf("moderate")).toBe(10_000);
    expect(multiplierOf("strong")).toBe(100_000);
    expect(multiplierOf("major")).toBe(1_000_000);
    expect(multiplierOf("great")).toBe(10_000_000);
    expect(multiplierOf("catastrophic")).toBe(100_000_000);
    expect(multiplierOf("leveling")).toBe(1_000_000_000);
  });
});

describe("core", () => {
  it("shouldBurn respects p=0", () => {
    for (let i = 0; i < 50; i++) {
      expect(shouldBurn({ p: 0 })).toBe(false);
    }
  });
  it("shouldBurn respects p=1", () => {
    for (let i = 0; i < 50; i++) {
      expect(shouldBurn({ p: 1 })).toBe(true);
    }
  });
  it("strategyList normalizes input", () => {
    expect(strategyList({ strategy: "bloat" })).toEqual(["bloat"]);
    expect(strategyList({ strategy: ["bloat", "ensemble"] })).toEqual(["bloat", "ensemble"]);
    expect(strategyList({})).toEqual([]);
  });
  it("composePlans sums", () => {
    const a: BurnPlan = { extraCalls: 1, extraMessages: [], constraints: {}, description: "a" };
    const b: BurnPlan = { extraCalls: 2, extraMessages: [], constraints: {}, description: "b" };
    const c = composePlans([a, b]);
    expect(c.extraCalls).toBe(3);
    expect(c.description).toBe("a; b");
  });
});

describe("strategies", () => {
  it("redundancy scales with intensity", () => {
    const low = planRedundancy(msgs(), { intensity: "tremor" });
    const high = planRedundancy(msgs(), { intensity: "micro" });
    // tremor: 2 calls, micro: 20 calls
    expect(low.extraCalls).toBe(1);
    expect(high.extraCalls).toBe(19);
  });
  it("bloat injects a system message", () => {
    const p = planBloat(msgs(), { intensity: "minor" });
    expect(p.extraMessages.length).toBeGreaterThan(0);
    expect(p.extraMessages[0]!.role).toBe("system");
    expect("max_tokens" in p.constraints).toBe(true);
  });
  it("bloat max_tokens clamped at 128k", () => {
    const p = planBloat(msgs(), { intensity: "leveling" });
    expect(p.constraints.max_tokens as number).toBeLessThanOrEqual(128_000);
  });
  it("ensemble adds extra calls", () => {
    const p = planEnsemble(msgs(), { intensity: "minor" });
    expect(p.extraCalls).toBe(100); // M3 = 100x
  });
  it("recursion depth scales with magnitude", () => {
    const p = planRecursion(msgs(), { intensity: "moderate" });
    expect(p.constraints.recursion_depth).toBe(5); // M5 = 5
  });
  it("planFor routes correctly", () => {
    expect(planFor("bloat", msgs(), {}).extraMessages.length).toBeGreaterThan(0);
    expect(() => planFor("nope" as never, msgs(), {})).toThrow();
  });
  it("redundancy clamps at M10 with default cap", () => {
    // Capture warnings without crashing
    const origWarn = console.warn;
    const captured: string[] = [];
    console.warn = (m: string) => captured.push(m);
    try {
      const p = planRedundancy(msgs(), { intensity: "leveling" });
      expect(p.extraCalls).toBe(100_000);
      expect(captured.some((w) => w.includes("redundancy@leveling"))).toBe(true);
    } finally {
      console.warn = origWarn;
    }
  });
  it("ensemble clamps at M10 with default cap", () => {
    const origWarn = console.warn;
    console.warn = () => {};
    try {
      const p = planEnsemble(msgs(), { intensity: "leveling" });
      expect(p.extraCalls).toBe(100_000);
    } finally {
      console.warn = origWarn;
    }
  });
  it("cap can be raised via config.extra", () => {
    const origWarn = console.warn;
    console.warn = () => {};
    try {
      const p = planEnsemble(msgs(), { intensity: "leveling", extra: { max_extra_calls: 5_000_000 } });
      expect(p.extraCalls).toBe(5_000_000);
    } finally {
      console.warn = origWarn;
    }
  });
});

describe("engine", () => {
  it("passes through when p=0", () => {
    const e = new BurnEngine();
    const counter = { calls: 0 };
    const r = e.burnSync(spec, msgs(), { p: 0 }, makeCaller(counter));
    expect(counter.calls).toBe(1);
    expect(r.content).toBe("hi");
  });
  it("bloat alone still makes one call but inflates", () => {
    const e = new BurnEngine();
    const counter = { calls: 0 };
    const r = e.burnSync(
      spec,
      msgs(),
      { strategy: "bloat", intensity: "minor", p: 1 },
      makeCaller(counter),
    );
    expect(counter.calls).toBe(1);
    expect(r.strategyReceipt).toEqual(["bloat@minor"]);
  });
  it("redundancy makes 2 calls at tremor (M1)", () => {
    const e = new BurnEngine();
    const counter = { calls: 0 };
    e.burnSync(
      spec,
      msgs(),
      { strategy: "redundancy", intensity: "tremor", p: 1 },
      makeCaller(counter),
    );
    expect(counter.calls).toBe(2);
  });
  it("meter counts burned calls", () => {
    const e = new BurnEngine();
    const counter = { calls: 0 };
    e.burnSync(
      spec,
      msgs(),
      { strategy: "redundancy", intensity: "tremor", p: 1 },
      makeCaller(counter),
    );
    const snap = e.meter.snapshot();
    expect(snap.burned.calls).toBe(2);
    expect(snap.real.calls).toBe(0);
  });
  it("meter separates burned from real", () => {
    const e = new BurnEngine();
    e.burnSync(spec, msgs(), { p: 0 }, makeCaller());
    e.burnSync(
      spec,
      msgs(),
      { strategy: "redundancy", intensity: "tremor", p: 1 },
      makeCaller(),
    );
    const snap = e.meter.snapshot();
    expect(snap.real.calls).toBe(1);
    expect(snap.burned.calls).toBe(2);
  });
});
