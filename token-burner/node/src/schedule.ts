/**
 * Burn schedule: the temporal axis of the furnace.
 *
 * Combines three orthogonal knobs:
 *
 * - **window**: how long the campaign lasts (milliseconds).
 * - **cadence**: when firing is *allowed* (business hours, always on, cron, ...).
 * - **distribution**: how the calls are spread inside the window
 *   (burst, steady, front-loaded, back-loaded, wave).
 *
 * A schedule is a pure value object: it does not sleep, fire, or import
 * the network. The campaign runtime asks it for the next fire time.
 */

export type Cadence =
  | "continuous"
  | "always_on"
  | "business_hours"
  | "nightly"
  | "cron";

export const CADENCES: readonly Cadence[] = [
  "continuous",
  "always_on",
  "business_hours",
  "nightly",
  "cron",
];

export type Distribution =
  | "burst"
  | "steady"
  | "front"
  | "back"
  | "wave";

export const DISTRIBUTIONS: readonly Distribution[] = [
  "burst",
  "steady",
  "front",
  "back",
  "wave",
];

export interface BurnSchedule {
  /** Total campaign duration in milliseconds. */
  windowMs: number;
  cadence: Cadence;
  distribution: Distribution;
  /** Only used when cadence === "cron". Standard 5-field cron expression. */
  cron?: string;
  /** Only used when cadence === "business_hours". (startHour, endHour) in 24h. */
  businessHours?: [number, number];
  /** Days-of-week mask for business_hours: 0=Mon..6=Sun. Default: 0..4. */
  businessDays?: number[];
  /** Only used when cadence === "nightly". (startHour, endHour) in 24h. */
  nightlyHours?: [number, number];
  /** Seed for distribution determinism. */
  seed?: number;
}

// ---------------------------------------------------------------------------
// Window parsing
// ---------------------------------------------------------------------------

const WINDOW_RE = /^(\d+(?:\.\d+)?)\s*(ms|s|m|h|d)?$/i;

export function parseWindow(value: number | string): number {
  if (typeof value === "number") return value * 1000; // treat raw int as seconds
  const s = value.trim().toLowerCase();
  if (s.endsWith("ms")) return parseFloat(s.slice(0, -2));
  const m = s.match(WINDOW_RE);
  if (!m) throw new Error(`cannot parse window: ${value}`);
  const n = parseFloat(m[1]!);
  switch ((m[2] || "s").toLowerCase()) {
    case "ms":
      return n;
    case "s":
      return n * 1000;
    case "m":
      return n * 60_000;
    case "h":
      return n * 3_600_000;
    case "d":
      return n * 86_400_000;
    default:
      return n * 1000;
  }
}

// ---------------------------------------------------------------------------
// Tiny cron parser — 5-field, minute precision
// ---------------------------------------------------------------------------

function expandField(
  field: string,
  lo: number,
  hi: number,
): Set<number> {
  const out = new Set<number>();
  for (const part of field.split(",")) {
    let base = part;
    let step = 1;
    if (part.includes("/")) {
      const [b, s] = part.split("/", 2);
      base = b!;
      step = parseInt(s!, 10);
    }
    let start: number;
    let end: number;
    if (base === "*") {
      start = lo;
      end = hi;
    } else if (base.includes("-")) {
      const [a, b] = base.split("-", 2);
      start = parseInt(a!, 10);
      end = parseInt(b!, 10);
    } else {
      const v = parseInt(base, 10);
      if (v < lo || v > hi) {
        throw new Error(`cron field out of range: ${part}`);
      }
      out.add(v);
      continue;
    }
    for (let v = start; v <= end; v += step) {
      if (v >= lo && v <= hi) out.add(v);
    }
  }
  return out;
}

export function cronMatch(expr: string | undefined, dt: Date): boolean {
  if (!expr) return true;
  const parts = expr.split(/\s+/);
  if (parts.length !== 5) {
    throw new Error(`cron expression must have 5 fields, got: ${expr}`);
  }
  const minutes = expandField(parts[0]!, 0, 59);
  const hours = expandField(parts[1]!, 0, 23);
  const doms = expandField(parts[2]!, 1, 31);
  const months = expandField(parts[3]!, 1, 12);
  const dows = expandField(parts[4]!, 0, 6);
  if (!minutes.has(dt.getMinutes())) return false;
  if (!hours.has(dt.getHours())) return false;
  if (!months.has(dt.getMonth() + 1)) return false;
  // Vixie cron OR rule: dom/dow interact.
  // cron weekday: Sun=0, Mon=1, ..., Sat=6. JS getDay(): Sun=0..Sat=6.
  const jsDow = dt.getDay();
  const inDom = doms.has(dt.getDate());
  const inDow = dows.has(jsDow);
  if (inDom && inDow) return true;
  if (inDom && parts[2] !== "*") return true;
  if (inDow && parts[4] !== "*") return true;
  return false;
}

// ---------------------------------------------------------------------------
// BurnSchedule
// ---------------------------------------------------------------------------

function isInCadence(sched: BurnSchedule, dt: Date): boolean {
  if (sched.cadence === "continuous" || sched.cadence === "always_on") return true;
  if (sched.cadence === "business_hours") {
    const [sh, eh] = sched.businessHours ?? [9, 18];
    const days = sched.businessDays ?? [0, 1, 2, 3, 4];
    // JS getDay(): Sun=0..Sat=6. Convert to Python-style Mon=0..Sun=6.
    const pyDow = (dt.getDay() + 6) % 7;
    if (!days.includes(pyDow)) return false;
    return sh <= dt.getHours() && dt.getHours() < eh;
  }
  if (sched.cadence === "nightly") {
    const [sh, eh] = sched.nightlyHours ?? [22, 6];
    const h = dt.getHours();
    if (sh <= eh) return sh <= h && h < eh;
    return h >= sh || h < eh;
  }
  if (sched.cadence === "cron") {
    return cronMatch(sched.cron, dt);
  }
  return true;
}

function nextAllowed(sched: BurnSchedule, after: Date): Date {
  const dt = new Date(after.getTime());
  // up to 14 days of minute steps to skip weekends
  for (let i = 0; i < 14 * 24 * 60; i++) {
    if (isInCadence(sched, dt)) return dt;
    dt.setMinutes(dt.getMinutes() + 1);
    dt.setSeconds(0, 0);
  }
  return dt;
}

function seededRng(seed: number | undefined): () => number {
  if (seed == null) return Math.random;
  let s = seed >>> 0;
  return () => {
    s = (s * 1664525 + 1013904223) >>> 0;
    return s / 0xffffffff;
  };
}

function distributionPosition(
  sched: BurnSchedule,
  t: number,
  rng: () => number,
): number {
  switch (sched.distribution) {
    case "burst":
      if (t < 0.9) return rng() * 0.05;
      return 0.05 + rng() * 0.95;
    case "steady":
      return t;
    case "front":
      if (t < 0.8) return t * 0.25;
      return 0.20 + (t - 0.8) * 4.0;
    case "back":
      if (t < 0.2) return t * 0.25;
      return 0.20 + (t - 0.2) * 1.0;
    case "wave": {
      return 0.5 - 0.5 * Math.cos(t * Math.PI);
    }
  }
}

export function plan(
  sched: BurnSchedule,
  start: Date,
  end: Date,
  totalCalls: number,
): Date[] {
  if (end.getTime() <= start.getTime() || totalCalls <= 0) return [];
  const rng = seededRng(sched.seed);
  const duration = end.getTime() - start.getTime();
  const times: Date[] = [];
  for (let i = 0; i < totalCalls; i++) {
    const t = i / Math.max(totalCalls - 1, 1);
    const pos = distributionPosition(sched, t, rng);
    let fire = new Date(start.getTime() + pos * duration);
    fire = nextAllowed(sched, fire);
    times.push(fire);
  }
  times.sort((a, b) => a.getTime() - b.getTime());
  return times;
}

export function ratePerMinute(sched: BurnSchedule, totalCalls: number): number {
  if (sched.windowMs === 0) return Infinity;
  return totalCalls / (sched.windowMs / 60_000);
}

export function* iterFireTimes(
  sched: BurnSchedule,
  start: Date,
  end: Date,
  totalCalls: number,
): Generator<Date> {
  yield* plan(sched, start, end, totalCalls);
}

// ---------------------------------------------------------------------------
// Default schedule
// ---------------------------------------------------------------------------

export function defaultSchedule(): BurnSchedule {
  return {
    windowMs: 8 * 3_600_000, // 8h
    cadence: "continuous",
    distribution: "steady",
  };
}
