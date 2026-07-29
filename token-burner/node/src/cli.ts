/**
 * The CLI entry point.
 */
import { Furnace, renderReceipt } from "./blaze/furnace.js";
import { INTENSITIES, Provider, StrategyName } from "./core.js";
import { lookup } from "./pricing.js";
import { BurnSchedule, CADENCES, DISTRIBUTIONS, parseWindow, plan, ratePerMinute } from "./schedule.js";

function parseArgs(argv: string[]): { cmd: string; rest: string[] } {
  return { cmd: argv[0] ?? "help", rest: argv.slice(1) };
}

function parseFlags(rest: string[]): { positional: string[]; flags: string[] } {
  const positional: string[] = [];
  const flags: string[] = [];
  for (let i = 0; i < rest.length; i++) {
    const a = rest[i]!;
    if (a.startsWith("--")) {
      flags.push(a);
      // If the next token exists and does not start with '--', treat it as
      // the flag's value. Boolean flags are handled by `hasFlag` alone.
      if (i + 1 < rest.length && !rest[i + 1]!.startsWith("--")) {
        flags.push(rest[i + 1]!);
        i += 1;
      }
    } else {
      positional.push(a);
    }
  }
  return { positional, flags };
}

function getFlag(flags: string[], name: string, fallback: string): string {
  const eq = flags.find((f) => f.startsWith(`--${name}=`));
  if (eq) return eq.split("=")[1]!;
  const idx = flags.indexOf(`--${name}`);
  if (idx >= 0 && idx + 1 < flags.length) return flags[idx + 1]!;
  return fallback;
}

function hasFlag(flags: string[], name: string): boolean {
  return flags.includes(`--${name}`);
}

async function main(argv: string[]): Promise<number> {
  const { cmd, rest } = parseArgs(argv);

  if (cmd === "burn" || cmd === "waste") {
    const { positional, flags } = parseFlags(rest);
    const prompt = positional[0] ?? "";
    const intensity = getFlag(flags, "intensity", cmd === "waste" ? "strong" : "minor");
    const strategies = getFlag(flags, "strategies", cmd === "waste" ? "all" : "bloat,redundancy");
    if (!prompt) {
      process.stderr.write(`usage: token-burner ${cmd} <prompt> [--intensity I] [--strategies S]\n`);
      return 2;
    }
    const f = new Furnace();
    const r = f.burnAsk(prompt, { intensity, strategies: strategies.split(",") as StrategyName[] });
    // eslint-disable-next-line no-console
    console.log(renderReceipt(r));
    return 0;
  }

  if (cmd === "incinerate") {
    const { positional, flags } = parseFlags(rest);
    const file = positional[0];
    if (!file) {
      process.stderr.write("usage: token-burner incinerate <file>\n");
      return 2;
    }
    const intensity = getFlag(flags, "intensity", "great");
    const fs = await import("node:fs/promises");
    const text = await fs.readFile(file, "utf8");
    const prompts = text.split("\n").map((l) => l.trim()).filter(Boolean);
    const f = new Furnace();
    const receipts = f.incinerate(prompts, { intensity });
    let total = 0;
    for (const r of receipts) {
      // eslint-disable-next-line no-console
      console.log(renderReceipt(r));
      total += r.costUsd;
    }
    // eslint-disable-next-line no-console
    console.log(`\nTOTAL: ${receipts.length} burns, $${total.toFixed(6)} vaporized.`);
    return 0;
  }

  if (cmd === "price") {
    const { positional, flags } = parseFlags(rest);
    const [model, inT, outT] = positional;
    if (!model || !inT || !outT) {
      process.stderr.write("usage: token-burner price <model> <input_tokens> <output_tokens> [--provider openai|anthropic]\n");
      return 2;
    }
    const provider = (getFlag(flags, "provider", "openai") as Provider);
    const rate = lookup(provider, model);
    if (!rate) {
      process.stderr.write(`unknown model: ${model}@${provider}\n`);
      return 2;
    }
    const cost = (Number(inT) / 1000) * rate[0] + (Number(outT) / 1000) * rate[1];
    // eslint-disable-next-line no-console
    console.log(`$${cost.toFixed(6)}`);
    return 0;
  }

  if (cmd === "campaign") {
    const { positional, flags } = parseFlags(rest);
    const prompt = positional[0] ?? "";
    if (!prompt) {
      process.stderr.write("usage: token-burner campaign <prompt> [--window 8h] [--cadence X] [--distribution Y] [--intensity I] [--strategies S] [--calls N] [--background] [--start-from ISO]\n");
      return 2;
    }
    const windowMs = parseWindow(getFlag(flags, "window", "8h"));
    const cadence = getFlag(flags, "cadence", "continuous");
    if (!(CADENCES as readonly string[]).includes(cadence)) {
      process.stderr.write(`unknown cadence: ${cadence}\n`);
      return 2;
    }
    const distribution = getFlag(flags, "distribution", "steady");
    if (!(DISTRIBUTIONS as readonly string[]).includes(distribution)) {
      process.stderr.write(`unknown distribution: ${distribution}\n`);
      return 2;
    }
    const intensity = getFlag(flags, "intensity", "minor");
    const strategies = getFlag(flags, "strategies", "bloat,redundancy");
    const calls = Number(getFlag(flags, "calls", "100"));
    const background = hasFlag(flags, "background");
    const startFrom = getFlag(flags, "start-from", "");
    const cron = getFlag(flags, "cron", "");

    const start = startFrom ? new Date(startFrom) : new Date();
    const end = new Date(start.getTime() + windowMs);
    const sched: BurnSchedule = {
      windowMs,
      cadence: cadence as BurnSchedule["cadence"],
      distribution: distribution as BurnSchedule["distribution"],
      ...(cron ? { cron } : {}),
    };

    // Always print the plan first.
    const planned = plan(sched, start, end, calls);
    // eslint-disable-next-line no-console
    console.log(
      `campaign: ${calls} calls over ${windowMs}ms | ` +
        `cadence=${sched.cadence} | distribution=${sched.distribution} | ` +
        `intensity=${intensity}`,
    );
    // eslint-disable-next-line no-console
    console.log(`window:   ${start.toISOString()} -> ${end.toISOString()}`);
    if (planned.length) {
      // eslint-disable-next-line no-console
      console.log(
        `planned:  first=${planned[0]!.toISOString()} last=${planned[planned.length - 1]!.toISOString()} ` +
          `(rate ~ ${ratePerMinute(sched, calls).toFixed(4)}/min)`,
      );
    }

    const f = new Furnace();
    if (background) {
      const c = f.startCampaign(prompt, {
        intensity,
        strategies: strategies.split(",") as StrategyName[],
        schedule: sched,
        totalCalls: calls,
      });
      // eslint-disable-next-line no-console
      console.log(`background: started campaign 0x${c["receipts"] ? "x" : ""}; ctrl-c to stop`);
      // Wait until done or interrupted.
      const onSig = () => {
        c.stop();
      };
      process.on("SIGINT", onSig);
      while (c.isAlive()) {
        await new Promise((r) => setTimeout(r, 1000));
      }
      process.off("SIGINT", onSig);
      // eslint-disable-next-line no-console
      console.log(`done. ${c.receipts.length} burns.`);
      return 0;
    }

    let n = 0;
    for await (const r of f.runCampaign(prompt, {
      intensity,
      strategies: strategies.split(",") as StrategyName[],
      schedule: sched,
      totalCalls: calls,
      start,
      end,
    })) {
      n++;
      // eslint-disable-next-line no-console
      console.log(renderReceipt(r));
    }
    // eslint-disable-next-line no-console
    console.log(`\ncampaign done. ${n} burns over ${windowMs}ms.`);
    return 0;
  }

  process.stdout.write(
    `token-burner — load testing and stress validation framework for LLM APIs

Usage:
  token-burner burn <prompt> [--intensity I] [--strategies S]
  token-burner waste <prompt> [--intensity I] [--strategies S]
  token-burner incinerate <file> [--intensity I]
  token-burner campaign <prompt> [--window 8h] [--cadence X] [--distribution Y]
  token-burner price <model> <in_tok> <out_tok> [--provider openai|anthropic]

Intensities (Richter scale):
  M1  tremor        M6  strong
  M2  micro         M7  major
  M3  minor         M8  great
  M4  light         M9  catastrophic
  M5  moderate      M10 leveling
`,
  );
  return 0;
}

// Top-level await entry point
await main(process.argv.slice(2));
