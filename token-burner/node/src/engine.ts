/**
 * The BurnEngine: composes plans, dispatches calls.
 *
 * The engine is HTTP-agnostic. It takes a Caller and uses it. The
 * serious-mode clients adapt the real SDKs to this Caller shape.
 */
import {
  BurnPlan,
  CompletionResult,
  Message,
  ModelSpec,
  StrategyName,
  Usage,
  WasteConfig,
  composePlans,
  shouldBurn,
  strategyList,
} from "./core.js";
import { planFor } from "./strategies.js";
import { BurnerMeter } from "./metrics.js";

export type Caller = (
  model: ModelSpec,
  messages: Message[],
  params: Record<string, unknown>,
) => Promise<CompletionResult>;

export type SyncCaller = (
  model: ModelSpec,
  messages: Message[],
  params: Record<string, unknown>,
) => CompletionResult;

export class BurnEngine {
  readonly meter: BurnerMeter;

  constructor(meter: BurnerMeter = new BurnerMeter()) {
    this.meter = meter;
  }

  async burn(
    model: ModelSpec,
    messages: Message[],
    config: WasteConfig,
    caller: Caller,
  ): Promise<CompletionResult> {
    if (!shouldBurn(config)) {
      const result = await caller(model, [...messages], {});
      this.meter.record(model, result.usage, { burned: false });
      return result;
    }

    const strategies = strategyList(config);
    const plan = composePlans(strategies.map((s) => planFor(s, messages, config)));
    const resolved = [...plan.extraMessages, ...messages];
    const params = { ...plan.constraints };

    const calls = Array.from({ length: 1 + plan.extraCalls }, () =>
      caller(model, [...resolved], { ...params }),
    );
    const results = await Promise.all(calls);

    const final = this.synthesize(results, strategies, config);
    for (const r of results) {
      this.meter.record(model, r.usage, {
        burned: true,
        strategies: strategies.map((s) => s as string),
      });
    }
    return final;
  }

  burnSync(
    model: ModelSpec,
    messages: Message[],
    config: WasteConfig,
    caller: SyncCaller,
  ): CompletionResult {
    if (!shouldBurn(config)) {
      const result = caller(model, [...messages], {});
      this.meter.record(model, result.usage, { burned: false });
      return result;
    }

    const strategies = strategyList(config);
    const plan = composePlans(strategies.map((s) => planFor(s, messages, config)));
    const resolved = [...plan.extraMessages, ...messages];
    const params = { ...plan.constraints };

    const results: CompletionResult[] = [];
    for (let i = 0; i < 1 + plan.extraCalls; i++) {
      results.push(caller(model, [...resolved], { ...params }));
    }

    const final = this.synthesize(results, strategies, config);
    for (const r of results) {
      this.meter.record(model, r.usage, {
        burned: true,
        strategies: strategies.map((s) => s as string),
      });
    }
    return final;
  }

  private synthesize(
    results: CompletionResult[],
    strategies: StrategyName[],
    config: WasteConfig,
  ): CompletionResult {
    if (results.length === 0) {
      throw new Error("synthesize called with empty results");
    }

    const usage: Usage = results.reduce<Usage>(
      (acc, r) => ({
        inputTokens: acc.inputTokens + r.usage.inputTokens,
        outputTokens: acc.outputTokens + r.usage.outputTokens,
        raw: { ...(acc.raw ?? {}), ...(r.usage.raw ?? {}) },
      }),
      { inputTokens: 0, outputTokens: 0 },
    );

    let chosen: CompletionResult;
    if (strategies.includes("redundancy")) {
      chosen = results.reduce((a, b) => (a.content.length >= b.content.length ? a : b));
    } else if (strategies.includes("ensemble")) {
      const content = results.map((r) => r.content).join("\n\n---\n\n");
      chosen = { content, usage, strategyReceipt: [] };
    } else if (strategies.includes("recursion")) {
      chosen = { ...results[results.length - 1]!, usage };
    } else {
      chosen = results.reduce((a, b) => (a.content.length >= b.content.length ? a : b));
    }

    const receipt: string[] = strategies.map((s) => `${s}@${config.intensity ?? "bonfire"}`);
    return { ...chosen, strategyReceipt: receipt };
  }
}
