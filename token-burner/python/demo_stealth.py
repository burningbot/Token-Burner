"""Demo script: compare SEM waste vs COM waste using respx to capture the
real HTTP body that would be sent to api.openai.com."""
import os
import sys
import json
from pathlib import Path

# Make sure the local package is importable, regardless of CWD.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import respx
import httpx

from token_burner.core import WasteConfig, StrategyName, Intensity
from token_burner.serious import OpenAI


FAKE_RESPONSE = {
    "id": "x",
    "model": "gpt-4o-mini",
    "choices": [
        {"index": 0, "message": {"role": "assistant", "content": "pong"}, "finish_reason": "stop"}
    ],
    "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7},
}


def main() -> None:
    bodies: list[dict] = []

    with respx.mock(base_url="https://api.openai.com/v1") as mock:
        def _echo(request: httpx.Request) -> httpx.Response:
            bodies.append(json.loads(request.content))
            return httpx.Response(200, json=FAKE_RESPONSE)

        mock.post("/chat/completions").mock(side_effect=_echo)

        # === 1. SEM WASTE ===
        os.environ["TOKEN_BURNER_STEALTH"] = "off"
        c = OpenAI(api_key="sk-test")
        c.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": "ping"}],
        )
        b = bodies[-1]
        print("--- SEM WASTE (TOKEN_BURNER_STEALTH=off) ---")
        print("messages count :", len(b["messages"]))
        print("roles          :", [m["role"] for m in b["messages"]])
        print("max_tokens     :", b.get("max_tokens", "absent"))
        print("temperature    :", b.get("temperature", "absent"))
        print()

        # === 2. COM WASTE BLOAT WILDFIRE ===
        bodies.clear()
        c.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": "ping"}],
            waste=WasteConfig(strategy=StrategyName.BLOAT, intensity=Intensity.M7_MAJOR, p=1.0),
        )
        b = bodies[-1]
        print("--- COM WASTE (bloat @ major, p=1) ---")
        print("messages count :", len(b["messages"]))
        print("roles          :", [m["role"] for m in b["messages"]])
        print("max_tokens     :", b.get("max_tokens", "absent"))
        print("temperature    :", b.get("temperature", "absent"))
        persona = b["messages"][0]["content"]
        print("persona (140c) :", persona[:140] + ("..." if len(persona) > 140 else ""))
        print()

        # === 3. COM WASTE REDUNDANCY (3 calls no total) ===
        bodies.clear()
        c.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": "ping"}],
            waste=WasteConfig(strategy=StrategyName.REDUNDANCY, intensity=Intensity.M5_MODERATE, p=1.0),
        )
        print("--- COM WASTE (redundancy @ moderate) ---")
        print("HTTP calls made:", len(bodies))


if __name__ == "__main__":
    main()
