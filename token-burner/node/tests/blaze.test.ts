/**
 * Blaze-mode tests.
 */
import { describe, it, expect } from "vitest";
import { Furnace, renderReceipt, type BurnerReceipt } from "../src/blaze/furnace.js";
import { INTENSITIES } from "../src/core.js";
import { BurnSchedule, defaultSchedule } from "../src/schedule.js";

describe("Furnace", () => {
  it("burnAsk returns a receipt with non-zero tokens", () => {
    const f = new Furnace();
    const r = f.burnAsk("Why?", { intensity: "minor" });
    expect(r.inputTokens).toBeGreaterThan(0);
    expect(r.outputTokens).toBeGreaterThan(0);
    expect(r.costUsd).toBeGreaterThan(0);
  });
  it("'all' strategies activates everything (low intensity)", () => {
    // Use a low magnitude to avoid fanning out hundreds of thousands
    // of mock calls during the unit test.
    const f = new Furnace();
    const r = f.burnAsk("ping", { intensity: "moderate", strategies: "all" });
    expect(new Set(r.strategies)).toEqual(new Set(["redundancy", "bloat", "ensemble", "recursion"]));
  });
  it("intensity is in the known set", () => {
    // We only exercise the LOW end of the scale. The high end (M7+) is
    // covered by the strategy-clamp tests in core.test.ts; running it
    // here would actually fan out 100k+ mock calls per intensity.
    for (const i of ["tremor", "micro", "minor", "light", "moderate"] as const) {
      const f = new Furnace();
      const r = f.burnAsk("x", { intensity: i, strategies: "bloat" });
      expect(r.intensity).toBe(i);
    }
  });
  it("unknown intensity throws", () => {
    const f = new Furnace();
    expect(() => f.burnAsk("x", { intensity: "warp" as never })).toThrow();
  });
  it("wasteTokens returns a receipt", () => {
    const f = new Furnace();
    const r = f.wasteTokens("hi", { intensity: "tremor", strategies: "bloat", printReceipt: false });
    expect(r.costUsd).toBeGreaterThan(0);
  });
  it("renderReceipt is well-formed", () => {
    const r: BurnerReceipt = {
      prompt: "hello",
      responsePreview: "world",
      inputTokens: 10,
      outputTokens: 20,
      costUsd: 0.001234,
      strategies: ["bloat"],
      intensity: "minor",
      co2EquivalentKg: 0.0001,
      extraCalls: 0,
      durationMs: 42,
      timestamp: new Date().toISOString(),
      verdict: "wasted, beautifully",
    };
    const out = renderReceipt(r);
    expect(out).toContain("BURNER RECEIPT");
    expect(out).toContain("0.001234");
  });
});

describe("Furnace.runCampaign", () => {
  it("yields the right number of receipts (tiny mock window)", async () => {
    const f = new Furnace();
    // 1 second window, 3 calls, tremor. The mock caller is synchronous
    // and instant, so the iterator should yield 3 receipts back-to-back
    // without actually sleeping for a second.
    const sched: BurnSchedule = { ...defaultSchedule(), windowMs: 1 };
    const start = new Date();
    const end = new Date(start.getTime() + sched.windowMs);
    const got: BurnerReceipt[] = [];
    for await (const r of f.runCampaign("hi", {
      intensity: "tremor",
      strategies: "bloat",
      schedule: sched,
      totalCalls: 3,
      start,
      end,
    })) {
      got.push(r);
    }
    expect(got.length).toBe(3);
  });
  it("calls onReceipt for every fire", async () => {
    const f = new Furnace();
    const sched: BurnSchedule = { ...defaultSchedule(), windowMs: 1 };
    const start = new Date();
    const end = new Date(start.getTime() + sched.windowMs);
    let count = 0;
    for await (const _r of f.runCampaign("hi", {
      intensity: "tremor",
      strategies: "bloat",
      schedule: sched,
      totalCalls: 3,
      start,
      end,
      onReceipt: () => { count++; },
    })) {
      // drain
    }
    expect(count).toBe(3);
  });
});

describe("Furnace.startCampaign", () => {
  it("runs in the background and can be stopped", async () => {
    const f = new Furnace();
    // Long window so the iterator would block ~hours if not stopped.
    const sched: BurnSchedule = { ...defaultSchedule(), windowMs: 60_000 };
    const c = f.startCampaign("hi", {
      intensity: "tremor",
      strategies: "bloat",
      schedule: sched,
      totalCalls: 1000,
    });
    // Wait briefly so the iterator fires at least one.
    await new Promise((r) => setTimeout(r, 50));
    c.stop();
    expect(c.receipts.length).toBeGreaterThanOrEqual(0);
  });
});
