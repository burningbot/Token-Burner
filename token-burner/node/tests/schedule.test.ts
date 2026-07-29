/**
 * Burn schedule tests.
 */
import { describe, it, expect } from "vitest";
import {
  BurnSchedule,
  CADENCES,
  DISTRIBUTIONS,
  cronMatch,
  defaultSchedule,
  iterFireTimes,
  parseWindow,
  plan,
  ratePerMinute,
} from "../src/schedule.js";

describe("parseWindow", () => {
  it("parses integer seconds", () => {
    expect(parseWindow(3600)).toBe(3_600_000);
  });
  it("parses shorthand", () => {
    expect(parseWindow("8h")).toBe(8 * 3_600_000);
    expect(parseWindow("30m")).toBe(30 * 60_000);
    expect(parseWindow("7d")).toBe(7 * 86_400_000);
    expect(parseWindow("45s")).toBe(45_000);
    expect(parseWindow("500ms")).toBe(500);
  });
  it("rejects garbage", () => {
    expect(() => parseWindow("nope")).toThrow();
  });
});

describe("defaultSchedule", () => {
  it("returns an 8h continuous steady schedule", () => {
    const s = defaultSchedule();
    expect(s.windowMs).toBe(8 * 3_600_000);
    expect(s.cadence).toBe("continuous");
    expect(s.distribution).toBe("steady");
  });
});

describe("CADENCES and DISTRIBUTIONS", () => {
  it("exposes the same canonical names as Python", () => {
    expect(new Set(CADENCES)).toEqual(
      new Set(["continuous", "always_on", "business_hours", "nightly", "cron"]),
    );
    expect(new Set(DISTRIBUTIONS)).toEqual(
      new Set(["burst", "steady", "front", "back", "wave"]),
    );
  });
});

describe("cronMatch", () => {
  it("matches every minute when expr is empty", () => {
    const dt = new Date("2026-07-20T09:00:00Z");
    expect(cronMatch(undefined, dt)).toBe(true);
  });
  it("matches the right minute/hour", () => {
    const expr = "0 9 * * *"; // 9:00 every day
    const a = new Date(2026, 6, 20, 9, 0); // Mon
    const b = new Date(2026, 6, 20, 9, 1);
    const c = new Date(2026, 6, 20, 10, 0);
    expect(cronMatch(expr, a)).toBe(true);
    expect(cronMatch(expr, b)).toBe(false);
    expect(cronMatch(expr, c)).toBe(false);
  });
  it("respects the cron weekday convention (Sun=0)", () => {
    const expr = "0 9 * * 1"; // Mon 9:00
    const mon = new Date(2026, 6, 20, 9, 0); // Mon
    const tue = new Date(2026, 6, 21, 9, 0); // Tue
    expect(cronMatch(expr, mon)).toBe(true);
    expect(cronMatch(expr, tue)).toBe(false);
  });
});

describe("plan — distribution", () => {
  it("steady is roughly uniform across the window", () => {
    const s: BurnSchedule = {
      windowMs: 4 * 3_600_000,
      cadence: "continuous",
      distribution: "steady",
      seed: 42,
    };
    const start = new Date(Date.UTC(2026, 6, 20, 9, 0));
    const end = new Date(start.getTime() + s.windowMs);
    const times = plan(s, start, end, 40);
    const byHour = [0, 0, 0, 0];
    for (const t of times) {
      let idx = Math.floor((t.getTime() - start.getTime()) / 3_600_000);
      if (idx >= byHour.length) idx = byHour.length - 1;
      byHour[idx]! += 1;
    }
    for (const n of byHour) {
      expect(n).toBeGreaterThanOrEqual(7);
      expect(n).toBeLessThanOrEqual(13);
    }
  });
  it("front loads 80% into the first 20%", () => {
    const s: BurnSchedule = {
      windowMs: 8 * 3_600_000,
      cadence: "continuous",
      distribution: "front",
      seed: 1,
    };
    const start = new Date(Date.UTC(2026, 6, 20, 9, 0));
    const end = new Date(start.getTime() + s.windowMs);
    const times = plan(s, start, end, 50);
    // 20% of the 8h window = 1.6h
    const firstFifth = start.getTime() + 0.2 * s.windowMs;
    const inFirst = times.filter((t) => t.getTime() < firstFifth).length;
    expect(inFirst).toBeGreaterThanOrEqual(40);
  });
  it("burst dumps 90% in the first 5% of the window", () => {
    const s: BurnSchedule = {
      windowMs: 3_600_000,
      cadence: "continuous",
      distribution: "burst",
      seed: 7,
    };
    const start = new Date(Date.UTC(2026, 6, 20, 9, 0));
    const end = new Date(start.getTime() + s.windowMs);
    const times = plan(s, start, end, 50);
    const earlyCut = start.getTime() + 0.05 * 3_600_000;
    const early = times.filter((t) => t.getTime() < earlyCut).length;
    expect(early).toBeGreaterThanOrEqual(40);
  });
});

describe("plan — cadence", () => {
  it("business_hours only allows 9-18 on weekdays", () => {
    const s: BurnSchedule = {
      windowMs: 7 * 86_400_000, // 7 days
      cadence: "business_hours",
      distribution: "steady",
      businessHours: [9, 18],
      businessDays: [0, 1, 2, 3, 4], // Mon-Fri
      seed: 1,
    };
    const start = new Date(2026, 6, 20, 0, 0); // Mon
    const end = new Date(start.getTime() + s.windowMs);
    const times = plan(s, start, end, 100);
    for (const t of times) {
      const dow = t.getDay();
      // Mon=1..Sun=0
      expect([1, 2, 3, 4, 5]).toContain(dow);
      const h = t.getHours();
      expect(h).toBeGreaterThanOrEqual(9);
      expect(h).toBeLessThan(18);
    }
  });
  it("nightly skips the daytime", () => {
    const s: BurnSchedule = {
      windowMs: 86_400_000,
      cadence: "nightly",
      distribution: "steady",
      nightlyHours: [22, 6],
      seed: 1,
    };
    const start = new Date(2026, 6, 20, 0, 0);
    const end = new Date(start.getTime() + s.windowMs);
    const times = plan(s, start, end, 24);
    for (const t of times) {
      const h = t.getHours();
      expect(h >= 22 || h < 6).toBe(true);
    }
  });
});

describe("iterFireTimes and ratePerMinute", () => {
  it("yields a generator of dates", () => {
    const s = defaultSchedule();
    const start = new Date();
    const end = new Date(start.getTime() + s.windowMs);
    const arr = [...iterFireTimes(s, start, end, 5)];
    expect(arr.length).toBe(5);
  });
  it("ratePerMinute matches the window/calls ratio", () => {
    const s: BurnSchedule = {
      windowMs: 60_000,
      cadence: "continuous",
      distribution: "steady",
    };
    expect(ratePerMinute(s, 60)).toBe(60);
  });
});
