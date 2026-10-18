"""Manual WS smoke — two clients exchange messages in different languages.

Run with the backend already up on port 8400:
  .venv/Scripts/python.exe tests/_smoke_ws.py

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

# Force UTF-8 on Windows consoles.
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass


ROOM = "smoke-" + uuid.uuid4().hex[:6]
URI = f"ws://127.0.0.1:8400/ws/{ROOM}"


async def client(name: str, reading_lang: str, messages: list[str], wait_before_sending: float = 0.0) -> list[dict]:
    received: list[dict] = []
    uid = str(uuid.uuid4())
    async with websockets.connect(URI) as ws:
        await ws.send(json.dumps({
            "type": "hello",
            "data": {
                "user_uid": uid,
                "name": name,
                "reading_lang": reading_lang,
                "model_keys": ["translategemma-coyote", "ministral-local"],
            },
        }))

        async def reader():
            try:
                async for raw in ws:
                    msg = json.loads(raw)
                    received.append(msg)
                    print(f"[{name}] RX {msg['type']}: {str(msg.get('data'))[:200]}")
            except Exception as exc:
                print(f"[{name}] reader ended: {exc}")

        reader_task = asyncio.create_task(reader())
        await asyncio.sleep(wait_before_sending)

        for text in messages:
            await ws.send(json.dumps({
                "type": "message",
                "data": {"text": text, "client_msg_id": str(uuid.uuid4())},
            }))
            await asyncio.sleep(0.3)

        # Wait for translations to arrive.
        await asyncio.sleep(90)
        reader_task.cancel()
    return received


async def main():
    print(f"room: {ROOM}")
    # Alice reads English, Bob reads Chinese. They talk past each other.
    alice = asyncio.create_task(client(
        "Alice", "English",
        messages=["Hello Bob, nice to meet you!"],
        wait_before_sending=0.5,
    ))
    bob = asyncio.create_task(client(
        "Bob", "Chinese",
        messages=["你好 Alice，很高兴认识你！"],
        wait_before_sending=2.0,
    ))
    await asyncio.gather(alice, bob)


if __name__ == "__main__":
    asyncio.run(main())
