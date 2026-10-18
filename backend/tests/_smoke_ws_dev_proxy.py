"""Full-path smoke test: connect via the Vite dev server (port 5400) which
proxies the WS to backend 8400. Two clients exchange translated messages.

Requires both backend (8400) and Vite dev server (5400) running.

Collected by pytest as a ``live``-marked suite (see backend/tests/conftest.py);
skipped offline unless TRANSLACHAT_LIVE_URL is set.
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


ROOM = "dev-" + uuid.uuid4().hex[:6]
URI = f"ws://127.0.0.1:5400/ws/{ROOM}"


async def client(name: str, reading_lang: str, message: str, delay: float):
    uid = str(uuid.uuid4())
    received: list[dict] = []
    async with websockets.connect(URI) as ws:
        await ws.send(json.dumps({
            "type": "hello",
            "data": {
                "user_uid": uid,
                "name": name,
                "reading_lang": reading_lang,
                "model_keys": ["translategemma-coyote"],
            },
        }))

        async def reader():
            async for raw in ws:
                msg = json.loads(raw)
                received.append(msg)
                if msg["type"] == "translation":
                    d = msg["data"]["translation"]
                    print(f"[{name}] TRANSLATION model={d['model_key']} target={msg['data']['target_lang']} "
                          f"pending={d.get('pending', False)} text={d.get('text','')[:80]!r} err={d.get('error')}")
                elif msg["type"] in ("message", "peer"):
                    print(f"[{name}] {msg['type']}: {str(msg['data'])[:120]}")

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
    print(f"room via dev proxy: {ROOM}")
    alice = asyncio.create_task(client("Alice", "English", "Good morning, the weather is nice today.", delay=0.5))
    bob = asyncio.create_task(client("Bob", "Chinese", "谢谢你，祝你今天愉快。", delay=2.0))
    a, b = await asyncio.gather(alice, bob)
    ok_translations_a = [m for m in a if m["type"] == "translation" and not m["data"]["translation"].get("pending") and m["data"]["translation"].get("text")]
    ok_translations_b = [m for m in b if m["type"] == "translation" and not m["data"]["translation"].get("pending") and m["data"]["translation"].get("text")]
    print(f"Alice got {len(ok_translations_a)} completed translations")
    print(f"Bob   got {len(ok_translations_b)} completed translations")


if __name__ == "__main__":
    asyncio.run(main())
