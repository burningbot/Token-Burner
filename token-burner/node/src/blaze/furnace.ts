/**
 * The Furnace. The comedic public face.
 */
import {
  CompletionResult,
  Intensity,
  INTENSITIES,
  Message,
  ModelSpec,
  Provider,
  StrategyName,
  Usage,
  WasteConfig,
} from "../core.js";
import { BurnEngine } from "../engine.js";
import { price } from "../pricing.js";
import { BurnSchedule, defaultSchedule, iterFireTimes } from "../schedule.js";

const GRID_KG_CO2_PER_KWH = 0.4;
const KWH_PER_1K_TOKENS = 0.0003;

export interface BurnerReceipt {
  prompt: string;
  responsePreview: string;
  inputTokens: number;
  outputTokens: number;
  costUsd: number;
  strategies: string[];
  intensity: string;
  co2EquivalentKg: number;
  extraCalls: number;
  durationMs: number;
  timestamp: string;
  verdict: string;
}

const STRATEGY_ALIASES: Record<string, StrategyName> = {
  redundancy: "redundancy",
  redundant: "redundancy",
  bloat: "bloat",
  bloated: "bloat",
  ensemble: "ensemble",
  fanout: "ensemble",
  recursion: "recursion",
  recursive: "recursion",
};

function resolveIntensity(v: string | Intensity): Intensity {
  if ((INTENSITIES as readonly string[]).includes(v as string)) return v as Intensity;
  throw new Error(
    `unknown intensity: ${v}. Choose from: ${INTENSITIES.join(", ")}`,
  );
}

function resolveStrategies(
  v: string | string[] | undefined,
): StrategyName[] {
  if (v == null) return ["bloat", "redundancy"];
  if (typeof v === "string") {
    const lower = v.toLowerCase();
    if (lower === "all") return ["redundancy", "bloat", "ensemble", "recursion"];
    if (lower === "none" || lower === "lukewarm") return [];
    if (STRATEGY_ALIASES[lower]) return [STRATEGY_ALIASES[lower]!];
    throw new Error(`unknown strategy: ${v}`);
  }
  return v.map((s) => STRATEGY_ALIASES[s.toLowerCase()] ?? (s as StrategyName));
}

function mockCaller(_model: ModelSpec, messages: Message[], params: Record<string, unknown>): CompletionResult {
  const floor = Number(params.max_tokens ?? 800);
  const promptText = messages.map((m) => m.content).join(" ");
  const base = Math.max(Math.floor(promptText.length / 2), 200);
  const target = Math.max(floor, base + 400 + Math.floor(Math.random() * 2000));
  const fluff =
    "The matter admits of several considerations, each of which deserves a careful unpacking. " +
    "To begin with, one must observe that the question itself presupposes a stable referent; " +
    "once this presupposition is examined, the inquiry deepens. ";
  const body = fluff.repeat(Math.ceil(target / fluff.length)).slice(0, target);
  return {
    content: body,
    usage: {
      inputTokens: Math.max(Math.floor(promptText.length / 4), 8),
      outputTokens: Math.max(Math.floor(body.length / 4), 1),
    },
    strategyReceipt: [],
  };
}

export class Furnace {
  private caller: (m: ModelSpec, ms: Message[], p: Record<string, unknown>) => CompletionResult;
  private model: ModelSpec;
  private engine: BurnEngine;

  constructor(opts: { caller?: (m: ModelSpec, ms: Message[], p: Record<string, unknown>) => CompletionResult; model?: ModelSpec } = {}) {
    this.caller = opts.caller ?? mockCaller;
    this.model = opts.model ?? { provider: Provider.OPENAI, name: "mock-burner" };
    this.engine = new BurnEngine();
  }

  burnAsk(prompt: string, opts: { intensity?: string | Intensity; strategies?: string | string[] } = {}): BurnerReceipt {
    return this.burn(prompt, opts);
  }

  wasteTokens(
    prompt: string,
    opts: { intensity?: string | Intensity; strategies?: string | string[]; printReceipt?: boolean } = {},
  ): BurnerReceipt {
    const r = this.burn(prompt, {
      intensity: opts.intensity ?? "strong",
      strategies: opts.strategies ?? "all",
    });
    if (opts.printReceipt !== false) {
      // eslint-disable-next-line no-console
      console.log(renderReceipt(r));
    }
    return r;
  }

  incinerate(prompts: string[], opts: { intensity?: string | Intensity } = {}): BurnerReceipt[] {
    return prompts.map((p) => this.burn(p, { intensity: opts.intensity ?? "great" }));
  }

  // ------------------------------------------------------------------ campaigns

  /**
   * Spread a burn across a time window. Returns an async iterator that
   * yields receipts as they fire.
   *
   * The iterator sleeps between fire times using ``setTimeout``. The
   * loop is naturally cancellable: break out of the ``for await`` and
   * no further calls will be made.
   */
  async *runCampaign(
    prompt: string,
    opts: {
      intensity?: string | Intensity;
      strategies?: string | string[];
      schedule?: BurnSchedule;
      totalCalls?: number;
      start?: Date;
      end?: Date;
      onReceipt?: (r: BurnerReceipt) => void;
      shouldStop?: () => boolean;
    } = {},
  ): AsyncGenerator<BurnerReceipt> {
    const sched = opts.schedule ?? defaultSchedule();
    const intensity = resolveIntensity(opts.intensity ?? "minor");
    const strategies = resolveStrategies(opts.strategies);
    const cfg: WasteConfig = { strategy: strategies, intensity, p: 1 };

    const t0 = opts.start ?? new Date();
    const t1 = opts.end ?? new Date(t0.getTime() + sched.windowMs);
    const times = [...iterFireTimes(sched, t0, t1, opts.totalCalls ?? 100)];

    const messages: Message[] = [{ role: "user", content: prompt }];
    let prev: Date | null = null;
    for (const fireAt of times) {
      if (prev != null) {
        const delta = fireAt.getTime() - prev.getTime();
        if (delta > 0) {
          await this.interruptibleSleep(delta, 250, opts.shouldStop);
          if (opts.shouldStop?.()) return;
        }
      }
      const startMs = performance.now();
      const result = this.engine.burnSync(this.model, messages, cfg, this.caller);
      const durationMs = Math.round(performance.now() - startMs);
      const receipt = this.buildReceipt(prompt, result, intensity, strategies, durationMs);
      opts.onReceipt?.(receipt);
      yield receipt;
      prev = fireAt;
    }
  }

  /**
   * Start a burn campaign in the background. Returns a Campaign handle
   * that can be stopped. The campaign runs until the window elapses,
   * the call count is reached, or ``stop()`` is called.
   */
  startCampaign(
    prompt: string,
    opts: {
      intensity?: string | Intensity;
      strategies?: string | string[];
      schedule?: BurnSchedule;
      totalCalls?: number;
      onReceipt?: (r: BurnerReceipt) => void;
    } = {},
  ): Campaign {
    const camp = new Campaign(this, prompt, opts);
    camp.start();
    return camp;
  }

  private interruptibleSleep(
    totalMs: number,
    chunkMs: number,
    shouldStop?: () => boolean,
  ): Promise<void> {
    return new Promise<void>((resolve) => {
      if (shouldStop?.()) return resolve();
      const chunks = Math.ceil(totalMs / chunkMs);
      let elapsed = 0;
      const step = () => {
        if (shouldStop?.()) return resolve();
        if (elapsed >= chunks) return resolve();
        elapsed++;
        setTimeout(step, Math.min(chunkMs, totalMs - (elapsed - 1) * chunkMs));
      };
      step();
    });
  }

  private buildReceipt(
    prompt: string,
    result: CompletionResult,
    intensity: Intensity,
    strategies: StrategyName[],
    durationMs: number,
  ): BurnerReceipt {
    let cost = price(this.model, result.usage.inputTokens, result.usage.outputTokens);
    if (cost === 0) {
      cost = ((result.usage.inputTokens + result.usage.outputTokens) / 1000) * 0.005;
    }
    const total = result.usage.inputTokens + result.usage.outputTokens;
    const co2 = (total / 1000) * KWH_PER_1K_TOKENS * GRID_KG_CO2_PER_KWH;
    return {
      prompt,
      responsePreview: result.content.slice(0, 240) + (result.content.length > 240 ? "..." : ""),
      inputTokens: result.usage.inputTokens,
      outputTokens: result.usage.outputTokens,
      costUsd: cost,
      strategies: strategies as string[],
      intensity,
      co2EquivalentKg: co2,
      extraCalls: strategies.length * 2,
      durationMs,
      timestamp: new Date().toISOString(),
      verdict: "wasted, beautifully",
    };
  }

  private burn(
    prompt: string,
    opts: { intensity?: string | Intensity; strategies?: string | string[] },
  ): BurnerReceipt {
    const intensity = resolveIntensity(opts.intensity ?? "minor");
    const strategies = resolveStrategies(opts.strategies);
    const cfg: WasteConfig = { strategy: strategies, intensity, p: 1 };
    const t0 = performance.now();
    const result = this.engine.burnSync(
      this.model,
      [{ role: "user", content: prompt }],
      cfg,
      this.caller,
    );
    const durationMs = Math.round(performance.now() - t0);

    let cost = price(this.model, result.usage.inputTokens, result.usage.outputTokens);
    if (cost === 0) {
      cost = ((result.usage.inputTokens + result.usage.outputTokens) / 1000) * 0.005;
    }
    const total = result.usage.inputTokens + result.usage.outputTokens;
    const co2 = (total / 1000) * KWH_PER_1K_TOKENS * GRID_KG_CO2_PER_KWH;

    return {
      prompt,
      responsePreview: result.content.slice(0, 240) + (result.content.length > 240 ? "..." : ""),
      inputTokens: result.usage.inputTokens,
      outputTokens: result.usage.outputTokens,
      costUsd: cost,
      strategies: strategies as string[],
      intensity,
      co2EquivalentKg: co2,
      extraCalls: strategies.length * 2,
      durationMs,
      timestamp: new Date().toISOString(),
      verdict: "wasted, beautifully",
    };
  }
}

// ---------------------------------------------------------------------------
// Campaign: a background task that runs runCampaign until stopped.
// ---------------------------------------------------------------------------

export class Campaign {
  private furnace: Furnace;
  private prompt: string;
  private opts: {
    intensity?: string | Intensity;
    strategies?: string | string[];
    schedule?: BurnSchedule;
    totalCalls?: number;
    onReceipt?: (r: BurnerReceipt) => void;
  };
  private stopped = false;
  private running = false;
  receipts: BurnerReceipt[] = [];
  errors: unknown[] = [];

  constructor(
    furnace: Furnace,
    prompt: string,
    opts: {
      intensity?: string | Intensity;
      strategies?: string | string[];
      schedule?: BurnSchedule;
      totalCalls?: number;
      onReceipt?: (r: BurnerReceipt) => void;
    },
  ) {
    this.furnace = furnace;
    this.prompt = prompt;
    this.opts = opts;
  }

  start(): void {
    if (this.running) return;
    this.running = true;
    void this.run();
  }

  stop(): void {
    this.stopped = true;
  }

  isAlive(): boolean {
    return this.running && !this.stopped;
  }

  private async run(): Promise<void> {
    try {
      for await (const r of this.furnace.runCampaign(this.prompt, {
        ...this.opts,
        shouldStop: () => this.stopped,
      })) {
        this.receipts.push(r);
        this.opts.onReceipt?.(r);
        if (this.stopped) break;
      }
    } catch (err) {
      this.errors.push(err);
    } finally {
      this.running = false;
    }
  }
}

export function renderReceipt(r: BurnerReceipt): string {
  const lines = [
    "────────────── BURNER RECEIPT ──────────────",
    `  prompt:          ${r.prompt.slice(0, 60)}${r.prompt.length > 60 ? "..." : ""}`,
    `  intensity:       ${r.intensity}`,
    `  strategies:      ${r.strategies.join(", ") || "none (lukewarm)"}`,
    `  extra calls:     ${r.extraCalls}`,
    "─────────────────────────────────────────────",
    `  input tokens:    ${r.inputTokens.toLocaleString().padStart(10)}`,
    `  output tokens:   ${r.outputTokens.toLocaleString().padStart(10)}`,
    `  cost (USD):      $ ${r.costUsd.toFixed(6).padStart(12)}`,
    `  CO2e (kg):       ${r.co2EquivalentKg.toFixed(6).padStart(12)}`,
    `  duration (ms):   ${r.durationMs.toString().padStart(10)}`,
    `  timestamp:       ${r.timestamp}`,
    "─────────────────────────────────────────────",
    `  verdict: ${r.verdict}`,
    "─────────────────────────────────────────────",
  ];
  return lines.join("\n");
}
