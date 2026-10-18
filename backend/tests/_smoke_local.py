"""Smoke: single container at :8400, translations via local Ollama only.

Runs as a standalone script (``.venv/Scripts/python.exe tests/_smoke_local.py``)
against a live backend, and is collected by pytest as a ``live``-marked test
suite (see backend/pyproject.toml + backend/tests/conftest.py), skipped unless
TRANSLACHAT_LIVE_URL is set.
"""
import pytest

pytestmark = pytest.mark.live
import asyncio
import json
import sys
import uuid

import websockets

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

ROOM = "local-" + uuid.uuid4().hex[:6]
URI = f"ws://127.0.0.1:8400/ws/{ROOM}"
LOCAL_MODELS = ["ministral14b-local"]


async def client(name: str, reading_lang: str, message: str, delay: float):
    uid = str(uuid.uuid4())
    received: list[dict] = []
    async with websockets.connect(URI) as ws:
        await ws.send(json.dumps({
            "type": "hello",
            "data": {"user_uid": uid, "name": name, "reading_lang": reading_lang, "model_keys": LOCAL_MODELS},
        }))

        async def reader():
            async for raw in ws:
                msg = json.loads(raw)
                received.append(msg)
                if msg["type"] == "translation":
                    d = msg["data"]["translation"]
                    if not d.get("pending"):
                        print(f"[{name}] translation via {d['model_key']} target={msg['data']['target_lang']} "
                              f"text={d.get('text','')[:80]!r} latency={d.get('latency_ms')} err={d.get('error')}")

        r = asyncio.create_task(reader())
        await asyncio.sleep(delay)
        await ws.send(json.dumps({
            "type": "message",
            "data": {"text": message, "client_msg_id": str(uuid.uuid4())},
        }))
        await asyncio.sleep(60)
        r.cancel()
    return received


async def main():
    print(f"room: {ROOM}")
    alice = asyncio.create_task(client("Alice", "English", "Good morning Bob.", delay=0.5))
    bob = asyncio.create_task(client("Bob", "Chinese", "你好，今天天气怎么样？", delay=2.0))
    a, b = await asyncio.gather(alice, bob)
    ok_a = [m for m in a if m["type"] == "translation" and not m["data"]["translation"].get("pending") and m["data"]["translation"].get("text")]
    ok_b = [m for m in b if m["type"] == "translation" and not m["data"]["translation"].get("pending") and m["data"]["translation"].get("text")]
    print(f"Alice ok={len(ok_a)}; Bob ok={len(ok_b)}")


if __name__ == "__main__":
    asyncio.run(main())
