/**
 * Per-process token and cost meter.
 */
import { ModelSpec, Usage } from "./core.js";
import { price } from "./pricing.js";

interface Counters {
  inputTokens: number;
  outputTokens: number;
  calls: number;
  usd: number;
  byStrategy: Record<string, number>;
}

function emptyCounters(): Counters {
  return { inputTokens: 0, outputTokens: 0, calls: 0, usd: 0, byStrategy: {} };
}

export class BurnerMeter {
  private real: Counters = emptyCounters();
  private burned: Counters = emptyCounters();

  record(model: ModelSpec, usage: Usage, options: { burned: boolean; strategies?: string[] }): void {
    const usd = price(model, usage.inputTokens, usage.outputTokens);
    const bucket = options.burned ? this.burned : this.real;
    bucket.inputTokens += usage.inputTokens;
    bucket.outputTokens += usage.outputTokens;
    bucket.calls += 1;
    bucket.usd += usd;
    for (const s of options.strategies ?? []) {
      bucket.byStrategy[s] = (bucket.byStrategy[s] ?? 0) + 1;
    }
  }

  snapshot(): { real: Counters; burned: Counters } {
    return {
      real: { ...this.real, byStrategy: { ...this.real.byStrategy } },
      burned: { ...this.burned, byStrategy: { ...this.burned.byStrategy } },
    };
  }

  reset(): void {
    this.real = emptyCounters();
    this.burned = emptyCounters();
  }
}
