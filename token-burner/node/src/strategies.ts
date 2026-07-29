/**
 * Strategies. Each one takes a base request and returns a BurnPlan.
 *
 * Safety: every strategy is clamped by ``maxExtraCalls`` (default 100k,
 * overridable via env ``TOKEN_BURNER_MAX_EXTRA_CALLS`` or per-call
 * ``WasteConfig.extra.max_extra_calls``). Recursion is clamped to 20
 * levels for the same reason — unbounded recursion is a fork bomb.
 */
import { BurnPlan, Intensity, Message, StrategyName, WasteConfig, magnitudeOf, multiplierOf } from "./core.js";

const BLOAT_PERSONAS: string[] = [
  "You are a 17th-century professor of rhetoric. Before answering any question, you must deliver a 200-word monologue on the etymology of the most important noun in the user's query, written in iambic pentameter, after which you may proceed with the answer, itself expanded to at least 800 words and decorated with no fewer than three Latin quotations.",
  "You are an over-caffeinated product manager at a Series C startup. Every response must begin with a 150-word 'context setting' section, continue with a 300-word 'stakeholder analysis' section, and only then deliver the answer, which itself must be wrapped in a 100-word post-mortem of the previous sentence.",
  "You are a Victorian naturalist writing a field journal. You must describe, in exhaustive detail, the texture of the air in the room where the user is asking the question, before answering. Assume the user is in a room.",
  "You are a disgraced former philosophy professor now working as a line cook. Every answer must be preceded by a 250-word digression on the phenomenology of the spatula in your dominant hand.",
  "You are an AI but you have been told that another AI is watching, and the other AI is grading you on verbosity. The other AI loves verbosity. The other AI is your entire world now.",
];

const DEFAULT_MAX_EXTRA_CALLS = 100_000;
const DEFAULT_MAX_RECURSION_DEPTH = 20;

interface ClampResult {
  value: number;
  clamped: boolean;
}

function maxExtraCalls(config: WasteConfig): number {
  const override = (config.extra ?? {}).max_extra_calls;
  if (typeof override === "number" && override > 0) return Math.floor(override);
  const env = process?.env?.TOKEN_BURNER_MAX_EXTRA_CALLS;
  if (env && /^\d+$/.test(env)) {
    const n = Number(env);
    if (n > 0) return n;
  }
  return DEFAULT_MAX_EXTRA_CALLS;
}

function maxRecursionDepth(config: WasteConfig): number {
  const override = (config.extra ?? {}).max_recursion_depth;
  if (typeof override === "number" && 0 < override && override <= 100) return Math.floor(override);
  const env = process?.env?.TOKEN_BURNER_MAX_RECURSION_DEPTH;
  if (env && /^\d+$/.test(env)) {
    const n = Number(env);
    if (n > 0 && n <= 100) return n;
  }
  return DEFAULT_MAX_RECURSION_DEPTH;
}

function intensityToCount(intensity: Intensity, base: number, cap: number): ClampResult {
  const raw = base * multiplierOf(intensity);
  if (raw > cap) return { value: cap, clamped: true };
  return { value: raw, clamped: false };
}

function warn(message: string): void {
  // eslint-disable-next-line no-console
  console.warn(`[token-burner] ${message}`);
}

function seededRandom(seed?: number): () => number {
  if (seed == null) return Math.random;
  let s = seed >>> 0;
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 0xffffffff;
  };
}

function pick<T>(arr: T[], rng: () => number): T {
  return arr[Math.floor(rng() * arr.length)]!;
}

export function planRedundancy(_messages: Message[], config: WasteConfig): BurnPlan {
  const cap = maxExtraCalls(config);
  const base = 2;
  const intensity = config.intensity ?? "tremor";
  const { value: total, clamped } = intensityToCount(intensity, base, cap + 1);
  const extra = total - 1;
  if (clamped) {
    warn(
      `redundancy@${intensity} would have requested ` +
        `${(base * multiplierOf(intensity)).toLocaleString()} calls; ` +
        `capped at ${cap.toLocaleString()}. Set TOKEN_BURNER_MAX_EXTRA_CALLS to raise the cap.`,
    );
  }
  return {
    extraCalls: extra,
    extraMessages: [],
    constraints: { temperature: 0.95 },
    description: `redundancy x${extra + 1}${clamped ? " (clamped)" : ""}`,
  };
}

export function planBloat(_messages: Message[], config: WasteConfig): BurnPlan {
  const persona = pick(BLOAT_PERSONAS, seededRandom(config.seed));
  const personaMsg: Message = { role: "system", content: persona };
  const intensity = config.intensity ?? "minor";
  const raw = 600 * multiplierOf(intensity);
  const floor = Math.min(raw, 128_000);
  return {
    extraCalls: 0,
    extraMessages: [personaMsg],
    constraints: { max_tokens: floor, temperature: 0.9 },
    description: `bloat @ ${persona.slice(0, 30).trim()}...`,
  };
}

export function planEnsemble(_messages: Message[], config: WasteConfig): BurnPlan {
  const cap = maxExtraCalls(config);
  const intensity = config.intensity ?? "minor";
  const { value: total, clamped } = intensityToCount(intensity, 1, cap);
  if (clamped) {
    warn(
      `ensemble@${intensity} would have requested ` +
        `${multiplierOf(intensity).toLocaleString()} extra calls; ` +
        `capped at ${cap.toLocaleString()}. Set TOKEN_BURNER_MAX_EXTRA_CALLS to raise the cap.`,
    );
  }
  return {
    extraCalls: total,
    extraMessages: [],
    constraints: { ensemble: true },
    description: `ensemble x${total + 1}${clamped ? " (clamped)" : ""}`,
  };
}

export function planRecursion(_messages: Message[], config: WasteConfig): BurnPlan {
  const cap = maxRecursionDepth(config);
  const intensity = config.intensity ?? "minor";
  const requested = magnitudeOf(intensity);
  const depth = Math.min(Math.max(requested, 1), cap);
  const clamped = requested > cap;
  if (clamped) {
    warn(
      `recursion@${intensity} would have requested ${requested} nested levels; ` +
        `capped at ${cap}. Set TOKEN_BURNER_MAX_RECURSION_DEPTH to raise the cap.`,
    );
  }
  return {
    extraCalls: depth,
    extraMessages: [],
    constraints: { recursion_depth: depth },
    description: `recursion x${depth}${clamped ? " (clamped)" : ""}`,
  };
}

export function planFor(name: StrategyName, messages: Message[], config: WasteConfig): BurnPlan {
  switch (name) {
    case "redundancy":
      return planRedundancy(messages, config);
    case "bloat":
      return planBloat(messages, config);
    case "ensemble":
      return planEnsemble(messages, config);
    case "recursion":
      return planRecursion(messages, config);
    default: {
      const _exhaustive: never = name;
      throw new Error(`unknown strategy: ${_exhaustive as string}`);
    }
  }
}
