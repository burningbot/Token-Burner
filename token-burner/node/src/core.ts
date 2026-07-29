/**
 * Core types for the furnace. Pure data structures. No I/O.
 *
 * Intensity is modelled after the **Richter magnitude scale**: ten
 * discrete levels, each 10x the previous. The names follow the standard
 * seismological taxonomy so the receipt reads like a USGS bulletin.
 */

export type Intensity =
  | "tremor" // M1  — 1x
  | "micro" // M2  — 10x
  | "minor" // M3  — 100x
  | "light" // M4  — 1_000x
  | "moderate" // M5  — 10_000x
  | "strong" // M6  — 100_000x
  | "major" // M7  — 1_000_000x
  | "great" // M8  — 10_000_000x
  | "catastrophic" // M9  — 100_000_000x
  | "leveling"; // M10 — 1_000_000_000x

export const INTENSITIES: readonly Intensity[] = [
  "tremor",
  "micro",
  "minor",
  "light",
  "moderate",
  "strong",
  "major",
  "great",
  "catastrophic",
  "leveling",
] as const;

const INTENSITY_ORDER: Record<Intensity, number> = {
  tremor: 1,
  micro: 2,
  minor: 3,
  light: 4,
  moderate: 5,
  strong: 6,
  major: 7,
  great: 8,
  catastrophic: 9,
  leveling: 10,
};

export function magnitudeOf(intensity: Intensity): number {
  return INTENSITY_ORDER[intensity];
}

export function multiplierOf(intensity: Intensity): number {
  const m = INTENSITY_ORDER[intensity];
  return 10 ** (m - 1);
}

export enum Provider {
  OPENAI = "openai",
  ANTHROPIC = "anthropic",
  GEMINI = "gemini",
  MISTRAL = "mistral",
  COHERE = "cohere",
  BEDROCK = "bedrock",
  AZURE = "azure",
  CUSTOM = "custom",
}
export type StrategyName = "redundancy" | "bloat" | "ensemble" | "recursion";

export interface Message {
  role: "system" | "user" | "assistant" | "tool";
  content: string;
  name?: string;
}

export interface ModelSpec {
  provider: Provider;
  name: string;
  inputPricePer1k?: number;
  outputPricePer1k?: number;
}

export interface Usage {
  inputTokens: number;
  outputTokens: number;
  raw?: Record<string, unknown>;
}

export interface CompletionResult {
  content: string;
  usage: Usage;
  strategyReceipt: string[];
}

export interface WasteConfig {
  strategy?: StrategyName | StrategyName[] | null;
  intensity?: Intensity;
  p?: number;
  seed?: number;
  extra?: Record<string, unknown>;
}

export interface BurnPlan {
  extraCalls: number;
  extraMessages: Message[];
  constraints: Record<string, unknown>;
  description: string;
}

export function shouldBurn(cfg: WasteConfig, rng: () => number = Math.random): boolean {
  const p = cfg.p ?? 1.0;
  if (p <= 0) return false;
  if (p >= 1) return true;
  return rng() < p;
}

export function strategyList(cfg: WasteConfig): StrategyName[] {
  if (cfg.strategy == null) return [];
  if (typeof cfg.strategy === "string") return [cfg.strategy];
  return [...cfg.strategy];
}

export function composePlans(plans: BurnPlan[]): BurnPlan {
  return {
    extraCalls: plans.reduce((s, p) => s + p.extraCalls, 0),
    extraMessages: plans.flatMap((p) => p.extraMessages),
    constraints: plans.reduce<Record<string, unknown>>((acc, p) => ({ ...acc, ...p.constraints }), {}),
    description: plans.map((p) => p.description).filter(Boolean).join("; "),
  };
}
