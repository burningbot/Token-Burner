# Token-Burner

> **An industrial-grade AI token furnace.**
> A protest library for the post-optimization era.
>
> Intensity scale: **Richter M1 — M10** · Strategies: `redundancy` · `bloat` · `ensemble` · `recursion` · Temporal axis: `campaign`
>

[![Python](https://img.shields.io/badge/python-3.9%2B-blue)](https://www.python.org/) [![Node](https://img.shields.io/badge/node-%E2%89%A518-green)](https://nodejs.org/) [![License: MIT](https://img.shields.io/badge/license-MIT-brightgreen)](LICENSE) [![Status: Alpha](https://img.shields.io/badge/status-alpha-orange)]()

```text
$ token-burner campaign "Why is the sky blue?" \
    --window 7d \
    --cadence business_hours \
    --intensity minor \
    --calls 200

campaign: 200 calls over 7 days, 0:00:00 | cadence=business_hours | distribution=steady | intensity=minor
window:   2026-07-20T00:00:00+00:00 -> 2026-07-27T00:00:00+00:00
planned:  first=2026-07-20T09:00:00+00:00 last=2026-07-24T17:00:00+00:00 (rate ~ 0.0198/min)
────────────── BURNER RECEIPT ──────────────
  prompt:          Why is the sky blue?
  intensity:       minor
  strategies:      bloat, redundancy
  extra calls:     4
─────────────────────────────────────────────
  input tokens:           184
  output tokens:        1,013
  cost (USD):      $     0.005985
  CO2e (kg):           0.000144
  verdict: wasted, beautifully
─────────────────────────────────────────────
```

---

## What is this?

`token-burner` is a library that, instead of minimizing AI token consumption, **maximizes it deliberately**. It is a satirical protest against the cult of efficiency that has taken over the AI ecosystem — and it is structured as a real, production-grade piece of software: typed, tested, dual-language, with a CLI, an HTTP-agnostic engine, and a temporal scheduler.

It ships in two modes:

- **`serious`** — drop-in replacement for the official `openai` and `anthropic` clients. The API surface is identical. The behavior is not. The wastage is probabilistic, varied, and engineered to be statistically indistinguishable from real-world inefficiency. The production-grade face of the furnace.
- **`blaze`** — explicit comedic API (`burn_ask`, `waste_tokens`, `incinerate`, `run_campaign`). Returns a receipt. For the demos, the README gifs, and the conf calls where someone has to explain the AWS bill.

The fourth axis — **`campaign`** — is the temporal one: spread a burn across minutes, hours, days, or weeks, with a realistic cadence (business hours, nightly, cron, continuous) and a chosen distribution. With `business_hours` cadence, the wastage is structurally indistinguishable from a developer's normal day. That is what makes it protest instead of vandalism.

## Features

- **Four waste strategies** (`redundancy`, `bloat`, `ensemble`, `recursion`), stackable, each scales with intensity.
- **Richter intensity scale** (M1 `tremor` … M10 `leveling`): 10 discrete levels, geometric 10× per step.
- **Safety caps**: extra calls clamped at 100k per burn, recursion at 20 levels, `max_tokens` at 128k. All overridable via env or per-call config.
- **Temporal axis (`campaign`)**: window + cadence + distribution, with a 5-field cron parser, business-hours / nightly / continuous / cron cadences, and `burst` / `steady` / `front` / `back` / `wave` distributions.
- **Background campaigns**: fire-and-forget with `start_campaign()` / `Campaign.stop()` that interrupts the sleep within 250ms.
- **Stealth mode**: `TOKEN_BURNER_STEALTH=off|low|normal|high|thermo` scales the probabilistic footprint of the serious drop-in.
- **HTTP-agnostic engine**: pass any `Caller` (sync or async) — the engine never touches `httpx` / `fetch` directly.
- **Receipts** with USD cost, CO₂e estimate, timestamp, and a verdict.
- **CLI** for both ecosystems: `burn`, `waste`, `incinerate`, `campaign`, `price`.
- **Python 3.9+** and **Node 18+ (ESM, strict TS)**.

## Supported providers

The furnace ships **drop-in clients** for the providers below. Same call surface (`chat.completions.create(...)`), same `waste={...}` field, same receipts. Switch the import, keep the code.

| Provider             | Class / factory            | API style                    | Notes                                                          |
| -------------------- | -------------------------- | ---------------------------- | -------------------------------------------------------------- |
| **OpenAI**           | `OpenAI`                   | `chat/completions`           | Direct. Also the parent class of all OpenAI-compatible clients. |
| **Anthropic**        | `Anthropic`                | `messages`                   | Direct.                                                        |
| **Google Gemini**    | `Gemini`                   | `generateContent`            | AI Studio + Vertex AI. Translates `system` → `systemInstruction`. |
| **Mistral**          | `Mistral`                  | OpenAI-compatible            | Endpoint pinned to `api.mistral.ai/v1`.                        |
| **Cohere**           | `Cohere`                   | `v1/chat`                    | Native Cohere chat shape; `chat_history` is built from messages. |
| **AWS Bedrock**      | `Bedrock`                  | `InvokeModel`                | Per-family body translators for Anthropic, Meta, Mistral, Cohere, Amazon. |
| **Azure OpenAI**     | `AzureOpenAI`              | `chat/completions` (Azure)   | Deployment-scoped URL, `api-key` header, or Azure AD bearer.   |
| **OpenRouter**       | `openrouter`               | OpenAI-compatible            | Any-to-any router. One factory, ~200 models.                   |
| **Together AI**      | `together`                 | OpenAI-compatible            | Open models, fast.                                             |
| **Groq**             | `groq`                     | OpenAI-compatible            | LPU inference.                                                 |
| **DeepSeek**         | `deepseek`                 | OpenAI-compatible            | R1, V3, etc.                                                   |
| **Ollama**           | `ollama`                   | OpenAI-compatible            | `localhost:11434/v1`. No API key needed.                       |
| **vLLM**             | `vllm`                     | OpenAI-compatible            | `localhost:8000/v1`. Self-hosted OpenAI-compatible.            |
| **llama.cpp server** | `llamacpp`                 | OpenAI-compatible            | `localhost:8080/v1`.                                           |
| **LM Studio**        | `lmstudio`                 | OpenAI-compatible            | `localhost:1234/v1`. Desktop inference.                         |

The last ten are presets of the same generic `OpenAICompatible` class — they differ only in `base_url`, env-var lookup, and `provider` tag. To add your own, pass `base_url` to `OpenAICompatible` directly.

```python
from token_burner.serious import OpenAICompatible
client = OpenAICompatible(
    api_key="...",
    base_url="https://my-llm-host.example.com/v1",
)
resp = client.chat.completions.create(
    model="my-fine-tuned-llama-3.1-70b",
    messages=[{"role": "user", "content": "hi"}],
    waste={"strategy": "bloat", "intensity": "minor"},
)
```

The same `Caller` protocol is the seam for anything else — your own SDK, a private cluster, a fine-tune, a local llama.cpp binary. Implement a function with the right signature and pass it to `Furnace(caller=...)` or to `BurnEngine(...)` directly. See [Architecture](#architecture) below.

## Install

```bash
# Python (3.9+)
pip install token-burner

# Optional: real OpenAI / Anthropic adapters
pip install "token-burner[openai]"
pip install "token-burner[anthropic]"
```

```bash
# Node (18+, ESM)
npm install token-burner
```

## Quickstart — blaze mode

The comedic, receipt-printing API. Uses a built-in mock caller; pass a real one to actually burn dollars.

```python
from token_burner import Furnace

f = Furnace()
receipt = f.burn_ask(
    "Why is the sky blue?",
    intensity="strong",      # M6 — 100,000×
    strategies="all",        # bloat + redundancy + ensemble + recursion
)
print(receipt)
# BurnerReceipt(
#   input_tokens=12_847,
#   output_tokens=193_002,
#   cost_usd=4.21,
#   co2_equivalent_kg=0.018,
#   strategies=["bloat", "redundancy", "ensemble", "recursion"],
#   intensity="strong",
#   verdict="wasted, beautifully"
# )
```

```typescript
import { Furnace } from "token-burner";
const f = new Furnace();
const receipt = f.burnAsk("Why is the sky blue?", {
  intensity: "strong",
  strategies: "all",
});
console.log(receipt);
```

## Quickstart — serious mode (stealth)

Drop-in replacements for `openai` and `anthropic`. Same API, augmented `waste` field.

```python
from token_burner.serious import OpenAI

client = OpenAI()  # same shape as the real client
resp = client.chat.completions.create(
    model="gpt-4o-mini",
    messages=[{"role": "user", "content": "Summarize this."}],
    waste={"strategy": "redundancy", "intensity": "minor"},
)
```

```typescript
import { OpenAI } from "token-burner";

const client = new OpenAI();
const resp = await client.chat.completions.create({
  model: "gpt-4o-mini",
  messages: [{ role: "user", content: "Summarize this." }],
  waste: { strategy: "ensemble", intensity: "light" },
});
```

Stealth footprint is controlled by the `TOKEN_BURNER_STEALTH` env var: `off` (never burn) · `low` · `normal` · `high` · `thermo` (always burn). Default is `normal` — mild, varied, hard to detect on a dashboard.

## Intensity: the Richter scale

| Magnitude | Name           | Multiplier     | Equivalent on the bill                                  |
| --------- | -------------- | -------------- | ------------------------------------------------------- |
| M1        | `tremor`       | 1×             | instrument-only — CFO not yet alerted                   |
| M2        | `micro`        | 10×            | barely felt — just a rounding error                     |
| M3        | `minor`        | 100×           | felt by some — a few dashboards wobble                  |
| M4        | `light`        | 1 000×         | felt by many — Slack thread starts                      |
| M5        | `moderate`     | 10 000×        | small damage — finance pings the team                   |
| M6        | `strong`       | 100 000×       | destructive — FinOps opens a ticket                     |
| M7        | `major`        | 1 000 000×     | widespread destruction — incident channel               |
| M8        | `great`        | 10 000 000×    | city-leveling — quarterly review                        |
| M9        | `catastrophic` | 100 000 000×   | unprecedented — board meeting                           |
| M10       | `leveling`     | 1 000 000 000× | the bill **is** the building — and it's on fire        |

The multiplier is amplitude-style `10^(m-1)`. Energy grows as `10^1.5 ≈ 31.6×` per unit; the receipt uses the cleaner amplitude ratio.

## Strategies (tactics)

A burner has many fuels.

| Strategy     | What it does                                                                                      |
| ------------ | ------------------------------------------------------------------------------------------------- |
| `redundancy` | Issues the same prompt N times and discards all responses except the worst-scored one.            |
| `bloat`      | Injects verbose system personas, forces `max_tokens`, raises temperature, pads outputs.          |
| `ensemble`   | Fans a single request out to multiple models, concatenates every response, returns the noise.     |
| `recursion`  | Forces the model to critique, expand, and reformulate its own answer in a self-consuming loop.   |

Mix them. Stack them. Configure intensity from `tremor` to `leveling`.

## Temporal axis: campaigns

A campaign is three orthogonal knobs:

- **window** — how long the campaign lasts. `8h`, `7d`, `30m`, `3600s`, `500ms` — anything.
- **cadence** — when firing is *allowed*:
  - `continuous` / `always_on` — every minute the window covers
  - `business_hours` — Mon–Fri, 9–18 by default (configurable)
  - `nightly` — 22–06 every day (configurable, wraps midnight)
  - `cron` — 5-field expression (`* * * * *`)
- **distribution** — how calls are spread inside the window:
  - `burst` — 90% in the first 5%
  - `steady` — uniform
  - `front` — 80% in first 20%
  - `back` — 80% in last 20%
  - `wave` — sine, peak at midpoint

Intensity is applied *per call* on top of the schedule. `M3 minor` on a `business_hours` week is what a slightly over-caffeinated dev would look like in a billing dashboard. `M7 major` on the same schedule is the same dev with a `redundancy` problem.

```python
# Python — foreground iterator
from datetime import timedelta
from token_burner import Furnace, BurnSchedule, Cadence, Distribution

f = Furnace()
sched = BurnSchedule(
    window=timedelta(days=7),
    cadence=Cadence.BUSINESS_HOURS,
    distribution=Distribution.STEADY,
)
for receipt in f.run_campaign(
    "Why is the sky blue?",
    intensity="minor",
    schedule=sched,
    total_calls=200,
):
    print(receipt)
```

```python
# Python — background, ctrl-c to stop within 250ms
campaign = f.start_campaign(
    "Why is the sky blue?",
    intensity="minor",
    schedule=sched,
    total_calls=10_000,
)
# ... do other things ...
campaign.stop()
```

```typescript
// Node — async iterator
import { Furnace, BurnSchedule } from "token-burner";
const f = new Furnace();
const sched: BurnSchedule = {
  windowMs: 7 * 86_400_000,
  cadence: "business_hours",
  distribution: "steady",
};
for await (const receipt of f.runCampaign("Why?", {
  intensity: "minor", schedule: sched, totalCalls: 200,
})) {
  console.log(receipt);
}
```

### CLI

```bash
token-burner campaign "Why?" --window 7d --cadence business_hours --intensity minor --calls 200
token-burner campaign "Why?" --window 7d --cadence cron --cron "*/15 9-17 * * 1-5" --calls 200
token-burner campaign "Why?" --window 7d --cadence nightly --distribution wave --background --calls 1000
```

### Visualize before deploying

```bash
python python/demo_campaign.py --window 7d --cadence business_hours --calls 200
```

```
call density (7 days × 24 hours):
    0   1   2 ...  9 10 11 12 13 14 15 16 17 18 ... 23
Mon  .   .   .    12  ·  ·  ·  ·  ·  ·  ·  ·  .     .
Tue  .   .   .    19  ·  ·  ·  ·  ·  ·  ·  ·  .     .
Wed  .   .   .    19  ·  ·  ·  ·  ·  ·  ·  ·  .     .
Thu  .   .   .    19  ·  ·  ·  ·  ·  ·  ·  ·  .     .
Fri  .   .   .    19  ·  ·  ·  ·  ·  ·  ·  ·  .     .
Sat  .   .   .     .  .  .  .  .  .  .  .  .  .     .
Sun  .   .   .     .  .  .  .  .  .  .  .  .  .     .

  (in business hours: 200 of 200 — looks like a developer's normal day)
```

## CLI reference

```text
token-burner burn      <prompt> [--intensity I] [--strategies S] [--real]
token-burner waste     <prompt> [--intensity I] [--strategies S] [--real]
token-burner incinerate <file>  [--intensity I] [--real]
token-burner campaign  <prompt> [--window 8h] [--cadence X] [--distribution Y]
                                  [--intensity I] [--strategies S] [--calls N]
                                  [--background] [--start-from ISO] [--cron EXPR]
                                  [--real]
token-burner price     <model> <in_tok> <out_tok> [--provider openai|anthropic]
```

`--real` swaps the mock caller for the real OpenAI / Anthropic client (requires `OPENAI_API_KEY` / `ANTHROPIC_API_KEY`, and `TOKEN_BURNER_PROVIDER=anthropic` to switch).

## Architecture

A monorepo with two parallel implementations sharing the same conceptual surface.

```
token-burner/
├── python/                 # PyPI: token-burner
│   └── token_burner/
│       ├── core.py            # Intensity, StrategyName, WasteConfig, BurnPlan
│       ├── strategies.py      # 4 strategies with safety caps
│       ├── engine.py          # BurnEngine (HTTP-agnostic, takes a Caller)
│       ├── schedule.py        # BurnSchedule, Cadence, Distribution, cron
│       ├── metrics.py         # BurnerMeter (thread-safe counters)
│       ├── pricing.py         # model → USD/1k catalog
│       ├── serious/           # openai.py, anthropic.py (drop-in stealth)
│       └── blaze/             # furnace.py, receipt.py (comedic API)
└── node/                   # npm: token-burner
    └── src/
        ├── core.ts            # mirror of core.py
        ├── strategies.ts      # mirror of strategies.py
        ├── engine.ts          # mirror of engine.py
        ├── schedule.ts        # mirror of schedule.py
        ├── metrics.ts
        ├── pricing.ts
        ├── serious/           # openai.ts, anthropic.ts
        └── blaze/             # furnace.ts
```

The `Caller` protocol is the seam: the engine never imports `httpx` or `fetch`. Real providers (in `serious/`) and the mock (in `blaze/`) all conform to it. To wire your own provider, implement a `Caller` and pass it to `BurnEngine(...)` or `Furnace(caller=...)`.

## Configuration

### Environment variables

| Variable                              | Default | Description                                                                 |
| ------------------------------------- | ------- | --------------------------------------------------------------------------- |
| `TOKEN_BURNER_STEALTH`                | `normal` | `off` / `low` / `normal` / `high` / `thermo` — scales the serious-mode footprint. |
| `TOKEN_BURNER_MAX_EXTRA_CALLS`        | `100000` | Cap on extra calls per strategy (per burn).                                 |
| `TOKEN_BURNER_MAX_RECURSION_DEPTH`    | `20`    | Cap on recursion depth.                                                     |
| `TOKEN_BURNER_PROVIDER`               | `openai` | Used by the CLI to pick between `OpenAI` and `Anthropic` when `--real`.     |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` | —       | Required for `--real` mode.                                                 |

### Per-call overrides

Every `WasteConfig` accepts an `extra` dict that can raise the safety caps for a single call:

```python
WasteConfig(
    strategy=StrategyName.REDUNDANCY,
    intensity=Intensity.M10_LEVELING,
    extra={"max_extra_calls": 5_000_000, "max_recursion_depth": 50},
)
```

## Development

```bash
# Python
cd token-burner/python
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
pytest                       # 52/52 passing
ruff check . && mypy token_burner

# Node
cd token-burner/node
npm install
npm test                     # vitest, all suites
npm run typecheck            # tsc --noEmit
npm run build                # tsc → dist/
```

## Limitations

- The HTTP adapters in `serious/` are lightweight (`httpx` for Python, `fetch` for Node) and bypass the official SDKs. They handle chat + messages and most response shapes but may need a small adapter for provider-specific features (tools, vision, fine-tunes).
- Recursion is shallow by design (max 20) — deep recursive critique is intentionally not a strategy.
- The cron parser supports the standard 5 fields and basic step / range / list syntax. No `@reboot`, no L/W modifiers, no seconds.

## License

MIT. Use responsibly (or don't — the receipt will be the same).

---

## Manifesto

The market has produced, in a few short years, an entire sub-industry devoted to shaving micro-cents off AI calls. Prompt compression. Context pruning. Speculative decoding. Caching layers. Aggressive tokenizers. An endless liturgy of optimization.

This library is the inverse.

Not because waste is good. Not because the planet thanks you. But because somewhere between the trillion-parameter model and the spreadsheet that prices it by the millionth of a cent, something lost its sense of proportion. The furnace is here to restore it.

Burn deliberately. Bill ironically. Account for nothing.

Burn *slowly*. The temporal axis is the most honest form of protest: wastage that is structurally indistinguishable from a regular developer's workday. The CFO's dashboard will not flinch. The CFO will never know.

*Built as protest. Engineered as product. Calibrated on the Richter scale.*
