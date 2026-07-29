"""Show call-count scaling at the LOW end of the Richter scale.

We stop at M4 because at M5+ redundancy@M5 = 20,000 calls and the demo
would block for several seconds. The cap (100k) and clamp warning kick in
at M5+; see the tests/CLI for that behavior.
"""
import sys
from pathlib import Path

# Make the local package importable, regardless of CWD.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from token_burner.blaze import Furnace

PROMPT = "O que é um transformer?"
STRATEGIES = ["redundancy"]  # base 2 calls per intensity, no other side effects

print(f"prompt    : {PROMPT!r}")
print(f"strategies: {STRATEGIES} (M1=2 calls, M2=20 calls, M3=200, M4=2000, M5=20000...)")
print("=" * 78)

f = Furnace()
for intensity in ["tremor", "micro", "minor", "light", "moderate"]:
    r = f.burn_ask(PROMPT, intensity=intensity, strategies=STRATEGIES)
    print(
        f"{intensity:<14} "
        f"tokens={r.input_tokens + r.output_tokens:>9,}  "
        f"usd=${r.cost_usd:>8.4f}"
    )

print()
print("Warning: M5+ triggers the cap. See:")
print("  TOKEN_BURNER_MAX_EXTRA_CALLS=20000 python -c '...'")
