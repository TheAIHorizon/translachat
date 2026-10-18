"""Manual smoke test — not run by pytest (leading underscore).

Run with the backend already up (``.venv/Scripts/python.exe
tests/_smoke_translate.py``). Collected by pytest as a ``live``-marked suite
(see backend/tests/conftest.py) and skipped offline unless
TRANSLACHAT_LIVE_URL is set.
"""
import pytest

pytestmark = pytest.mark.live
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.services import ollama_client, openai_client


async def main():
    print("-- ollama local -->")
    try:
        out, ms = await ollama_client.translate(
            "Hello, how are you today?",
            "English",
            "Chinese",
            model="translategemma:27b-it-q4_K_M",
        )
        print(f"  ok [{ms}ms]: {out!r}")
    except Exception as e:
        print(f"  ERR: {e}")

    print("-- coyotegpt openai-compat -->")
    try:
        out, ms = await openai_client.translate(
            "你好，今天过得怎么样？",
            "Chinese",
            "English",
            model="gemma4-31b",
        )
        print(f"  ok [{ms}ms]: {out!r}")
    except Exception as e:
        print(f"  ERR: {e}")


if __name__ == "__main__":
    asyncio.run(main())
