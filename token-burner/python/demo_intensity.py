"""Side-by-side comparison of all 10 Richter intensities.

The demo uses *bloat only* so the cost scales visibly but no actual
fan-out happens (bloat injects a system message; it does not add calls).
For raw call-count scaling see demo_intensity_calls.py.
"""
import sys
from pathlib import Path

# Make the local package importable, regardless of CWD.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from token_burner.blaze import Furnace

PROMPT = "O que é um transformer?"
STRATEGIES = ["bloat"]

print(f"prompt    : {PROMPT!r}")
print(f"strategies: {STRATEGIES} (bloat only — no fan-out, just verbose prompts)")
print("=" * 78)

f = Furnace()
for intensity in [
    "tremor", "micro", "minor", "light", "moderate",
    "strong", "major", "great", "catastrophic", "leveling",
]:
    r = f.burn_ask(PROMPT, intensity=intensity, strategies=STRATEGIES)
    total = r.input_tokens + r.output_tokens
    bar = "█" * min(int(r.cost_usd * 10), 60)
    print(
        f"{intensity:<14} "
        f"tokens={total:>9,}  "
        f"usd=${r.cost_usd:>8.4f}  "
        f"{bar}"
    )
