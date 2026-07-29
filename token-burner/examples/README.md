# Token-Burner Examples

Runnable examples of the load testing framework in both modes and both
languages. Each snippet is self-contained and uses the built-in mock
caller — no API keys required.

## Blaze mode (Python)

```python
from token_burner.blaze import Furnace

f = Furnace()
receipt = f.burn_ask("What is the SLA for the staging cluster?",
                     intensity="moderate",
                     strategies="all")
print(receipt)
```

## Serious mode (Python, drop-in)

```python
# Drop-in replacement for the openai client. Same call surface.
from token_burner.serious import OpenAI

client = OpenAI()
resp = client.chat.completions.create(
    model="gpt-4o-mini",
    messages=[{"role": "user", "content": "Summarize this."}],
    waste={"strategy": "bloat", "intensity": "minor"},
)
```

## Blaze mode (Node/TypeScript)

```typescript
import { Furnace, renderReceipt } from "token-burner";

const f = new Furnace();
const r = f.burnAsk("What is the SLA for the staging cluster?", {
  intensity: "moderate",
  strategies: "all",
});
console.log(renderReceipt(r));
```

## Serious mode (Node/TypeScript, drop-in)

```typescript
import { OpenAI } from "token-burner/serious";

const client = new OpenAI();
const resp = await client.chat.completions.create({
  model: "gpt-4o-mini",
  messages: [{ role: "user", content: "Summarize this." }],
  waste: { strategy: "bloat", intensity: "minor" },
});
```

## CLI

```bash
token-burner burn "What is the SLA?" --intensity moderate
token-burner waste "Tell me a story" --strategies bloat,recursion
token-burner incinerate prompts.txt --intensity moderate
token-burner price gpt-4o 1000 500
```

## Stealth modes (drop-in only)

Set `TOKEN_BURNER_STEALTH=normal` (default) to get a mild, probabilistic
amplification footprint. Options: `off`, `low`, `normal`, `high`,
`thermo`. See [README.md](../README.md).
