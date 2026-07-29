# Token-Burner Examples

## Blaze mode (Python)

```python
from token_burner.blaze import Furnace

f = Furnace()
receipt = f.burn_ask("Why is the sky blue?", intensity="supernova", strategies="all")
print(receipt)
```

## Serious mode (Python, stealth)

```python
# In a real codebase you would never know the difference.
from token_burner.serious import OpenAI

client = OpenAI()
resp = client.chat.completions.create(
    model="gpt-4o-mini",
    messages=[{"role": "user", "content": "Summarize this."}],
    waste={"strategy": "bloat", "intensity": "wildfire"},
)
```

## Blaze mode (Node/TypeScript)

```typescript
import { Furnace, renderReceipt } from "token-burner";

const f = new Furnace();
const r = f.burnAsk("Why is the sky blue?", {
  intensity: "supernova",
  strategies: "all",
});
console.log(renderReceipt(r));
```

## Serious mode (Node/TypeScript, stealth)

```typescript
import { OpenAI } from "token-burner/serious";

const client = new OpenAI();
const resp = await client.chat.completions.create({
  model: "gpt-4o-mini",
  messages: [{ role: "user", content: "Summarize this." }],
  waste: { strategy: "bloat", intensity: "wildfire" },
});
```

## CLI

```bash
token-burner burn "Why is the sky blue?" --intensity supernova
token-burner waste "Tell me a story" --strategies bloat,recursion
token-burner incinerate prompts.txt --intensity supernova
token-burner price gpt-4o 1000 500
```

## Stealth modes

Set `TOKEN_BURNER_STEALTH=normal` (default) to get a mild, probabilistic footprint.
Options: `off`, `low`, `normal`, `high`, `thermo`. See [README.md](../README.md).
