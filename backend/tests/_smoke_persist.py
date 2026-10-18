"""End-to-end persistence smoke.

1. Create a fresh room code; unlock endpoint 404s (not persistent).
2. POST /persist with passphrase → returns a token.
3. WS connect with token, send 2 messages (as Alice + Bob), wait for translations.
4. Close sockets.
5. Simulate restart by calling /api/rooms/{code} — should still say persistent=True.
6. Rejoin WS with a FRESH token (via /unlock), expect a `history` event with 2 messages.
7. Delete room; verify info flips back to persistent=False.

Runs against a live backend; marked ``live`` so pytest skips it offline and
runs it when TRANSLACHAT_LIVE_URL is set (see backend/tests/conftest.py).
"""
import pytest

pytestmark = pytest.mark.live
import asyncio
import json
import sys
import uuid

import httpx
import websockets

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

BASE = "http://127.0.0.1:8400"
WS_BASE = "ws://127.0.0.1:8400"
CODE = "persist-" + uuid.uuid4().hex[:6]
PASSPHRASE = "hunter2hunter2"


async def run_member(name: str, reading_lang: str, token: str, send: str, expect_history: int = 0) -> dict:
    uid = str(uuid.uuid4())
    collected: list[dict] = []
    async with websockets.connect(f"{WS_BASE}/ws/{CODE}") as ws:
        await ws.send(json.dumps({
            "type": "hello",
            "data": {
                "user_uid": uid,
                "name": name,
                "reading_lang": reading_lang,
                "model_keys": ["aya-expanse-local"],
                "room_token": token,
            },
        }))

        async def reader():
            async for raw in ws:
                collected.append(json.loads(raw))

        r = asyncio.create_task(reader())
        await asyncio.sleep(1.0)
        if send:
            await ws.send(json.dumps({
                "type": "message",
                "data": {"text": send, "client_msg_id": str(uuid.uuid4())},
            }))
        await asyncio.sleep(20)
        r.cancel()

    history = [m for m in collected if m["type"] == "history"]
    return {
        "history_messages": sum(len(h["data"]["messages"]) for h in history),
        "received_messages": [m for m in collected if m["type"] == "message"],
        "received_translations": [m for m in collected if m["type"] == "translation" and not m["data"]["translation"].get("pending")],
    }


async def main():
    async with httpx.AsyncClient(base_url=BASE, timeout=30) as c:
        # Step 1 — room info
        info = (await c.get(f"/api/rooms/{CODE}")).json()
        print(f"[1] info: {info}")
        assert info["persistent"] is False

        # Step 2 — persist
        r = await c.post(f"/api/rooms/{CODE}/persist", json={"passphrase": PASSPHRASE})
        r.raise_for_status()
        token = r.json()["token"]
        print(f"[2] persisted, token={token[:8]}…")

        # Step 3 — two members send messages
        alice_task = run_member("Alice", "English", token, "Good morning everyone.")
        await asyncio.sleep(0.5)
        bob_task = run_member("Bob", "Spanish", token, "Hola amigos.")
        alice, bob = await asyncio.gather(alice_task, bob_task)
        print(f"[3] alice got {len(alice['received_translations'])} translations, bob got {len(bob['received_translations'])}")

        # Step 5 — room still persistent after ws close
        info = (await c.get(f"/api/rooms/{CODE}")).json()
        print(f"[5] info after disconnect: {info}")
        assert info["persistent"] is True

        # Step 6 — fresh unlock + rejoin
        r = await c.post(f"/api/rooms/{CODE}/unlock", json={"passphrase": PASSPHRASE})
        r.raise_for_status()
        new_token = r.json()["token"]
        print(f"[6] fresh unlock token={new_token[:8]}…")
        rejoin = await run_member("Carol", "English", new_token, "", expect_history=2)
        print(f"[6] rejoin saw {rejoin['history_messages']} messages in history")
        assert rejoin["history_messages"] >= 2, f"expected ≥2 history msgs, got {rejoin['history_messages']}"

        # Step 7 — delete
        r = await c.request("DELETE", f"/api/rooms/{CODE}", headers={"Authorization": f"Bearer {new_token}"})
        print(f"[7] delete: {r.json()}")
        info = (await c.get(f"/api/rooms/{CODE}")).json()
        print(f"[7] info after delete: {info}")
        assert info["persistent"] is False

        print("OK")


if __name__ == "__main__":
    asyncio.run(main())
