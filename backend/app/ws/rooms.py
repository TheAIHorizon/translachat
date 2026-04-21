"""Ephemeral in-memory rooms (v0).

A Room holds:
  - its code
  - up to N connected Members (v0 targets 2, but we don't hard-cap)
  - a replay buffer of recent Messages so rejoin/reconnect replays history

Persistence arrives in v1 (Postgres). v0 is fully ephemeral.
"""
from __future__ import annotations

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass, field

from fastapi import WebSocket

from ..schemas.ws import Envelope, Message, Peer, Translation
from ..services import persistence, room_tokens
from ..services.lang_detect import detect_lang_with_hint, lang_label
from ..services.models_registry import default_model_keys
from ..services.translation_fanout import translate_for_targets, translate_one

logger = logging.getLogger(__name__)


REPLAY_LIMIT = 200  # keep the last N messages in memory per room


@dataclass
class Member:
    user_uid: str
    name: str
    reading_lang: str
    model_keys: list[str]
    ws: WebSocket
    is_typing: bool = False
    connected_at: float = field(default_factory=time.time)


@dataclass
class Room:
    code: str
    members: dict[str, Member] = field(default_factory=dict)  # user_uid → Member
    history: list[Message] = field(default_factory=list)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    # Keep most recent disconnected members' preferences so reconnect restores them
    last_seen: dict[str, dict] = field(default_factory=dict)
    # True when the DB considers this room persistent; refreshed on create
    # and whenever a member successfully persists the room via REST.
    persistent: bool = False
    history_loaded: bool = False


class RoomManager:
    def __init__(self) -> None:
        self._rooms: dict[str, Room] = {}
        self._lock = asyncio.Lock()

    async def get_or_create(self, code: str) -> Room:
        code = code.lower()
        async with self._lock:
            room = self._rooms.get(code)
            if room is None:
                room = Room(code=code)
                self._rooms[code] = room
        # Refresh persistence state from DB + lazy-load history once per process.
        if not room.history_loaded:
            try:
                if await persistence.is_persistent(code):
                    room.persistent = True
                    history = await persistence.load_history(code)
                    if history:
                        room.history = history
            except Exception as exc:
                logger.warning("failed to load persistent room %s: %s", code, exc)
            room.history_loaded = True
        return room

    def get(self, code: str) -> Room | None:
        return self._rooms.get(code.lower())

    async def drop_if_empty(self, code: str) -> None:
        async with self._lock:
            room = self._rooms.get(code)
            if room is not None and not room.members and not room.persistent:
                # Ephemeral rooms disappear when empty.
                # Persistent rooms stay resident so the history cache warms once.
                del self._rooms[code]


manager = RoomManager()


async def broadcast_document(code: str, doc_summary: dict) -> None:
    """Notify room members about a new/updated/deleted document."""
    room = manager.get(code)
    if room is None:
        return
    await _broadcast(room, "document", doc_summary)


async def broadcast_block_translation(code: str, doc_id: str, tr: dict) -> None:
    room = manager.get(code)
    if room is None:
        return
    await _broadcast(room, "block_translation", {"document_id": doc_id, **tr})


async def broadcast_block_updated(code: str, doc_id: str, block: dict) -> None:
    """Emit a block_updated event with the fresh block state."""
    room = manager.get(code)
    if room is None:
        return
    await _broadcast(room, "block_updated", {"document_id": doc_id, **block})


async def mark_room_persistent(code: str) -> None:
    """Flip the in-memory flag so subsequent messages persist immediately."""
    room = manager.get(code) or await manager.get_or_create(code)
    room.persistent = True


async def kick_everyone(code: str, reason: str = "room deleted") -> None:
    """Close every active WebSocket in a room (used after delete)."""
    room = manager.get(code)
    if room is None:
        return
    for m in list(room.members.values()):
        try:
            await _send(m.ws, "error", {"message": reason, "code": "ROOM_GONE"})
            await m.ws.close(code=4410)
        except Exception:
            pass
    room.members.clear()
    await manager.drop_if_empty(code)


# ─── Helpers ───────────────────────────────────────────────────────

async def _send(ws: WebSocket, envelope_type: str, data) -> None:
    try:
        await ws.send_json(Envelope(type=envelope_type, data=data).model_dump())
    except Exception as exc:
        logger.debug("send failed: %s", exc)


async def _broadcast(room: Room, envelope_type: str, data, *, skip_uid: str | None = None) -> None:
    for uid, m in list(room.members.items()):
        if skip_uid and uid == skip_uid:
            continue
        await _send(m.ws, envelope_type, data)


def _peer_payload(m: Member) -> dict:
    return Peer(
        user_uid=m.user_uid,
        name=m.name,
        reading_lang=m.reading_lang,
        online=True,
    ).model_dump()


# ─── Lifecycle ─────────────────────────────────────────────────────

async def handle_connection(ws: WebSocket, room_code: str) -> None:
    await ws.accept()

    # We expect a "hello" envelope first.
    try:
        hello = await ws.receive_json()
    except Exception as exc:
        logger.info("ws closed before hello: %s", exc)
        return

    if hello.get("type") != "hello":
        await _send(ws, "error", {"message": "expected hello as first message"})
        await ws.close(code=4400)
        return

    payload = hello.get("data") or {}
    user_uid = str(payload.get("user_uid") or uuid.uuid4())
    name = str(payload.get("name") or "Anon").strip() or "Anon"
    reading_lang = str(payload.get("reading_lang") or "English")
    model_keys = list(payload.get("model_keys") or []) or default_model_keys()
    room_token = payload.get("room_token") or None

    room = await manager.get_or_create(room_code)

    # Persistent rooms require a valid unlock token in the hello payload.
    if room.persistent and not room_tokens.check(room_token, room.code):
        await _send(ws, "error", {"message": "room is persistent — unlock first", "code": "UNLOCK_REQUIRED"})
        await ws.close(code=4401)
        return

    # Replace prior connection by same user_uid (reconnect).
    prior = room.members.get(user_uid)
    if prior is not None:
        try:
            await prior.ws.close(code=4000)
        except Exception:
            pass
        room.members.pop(user_uid, None)

    member = Member(
        user_uid=user_uid,
        name=name,
        reading_lang=reading_lang,
        model_keys=model_keys,
        ws=ws,
    )
    room.members[user_uid] = member
    room.last_seen[user_uid] = {"name": name, "reading_lang": reading_lang, "model_keys": model_keys}
    logger.info(
        "room=%s member joined uid=%s name=%s lang=%s models=%s",
        room.code, user_uid[:8], name, reading_lang, model_keys,
    )

    # Acknowledge, send history replay + current peers.
    await _send(ws, "hello_ack", {
        "user_uid": user_uid,
        "room_code": room.code,
    })
    if room.history:
        await _send(ws, "history", {"messages": [m.model_dump() for m in room.history]})
    # Send every current member (including self) as a peer event so UI can render presence.
    for m in room.members.values():
        await _send(ws, "peer", _peer_payload(m))
    # Announce this member to others.
    await _broadcast(room, "peer", _peer_payload(member), skip_uid=user_uid)

    try:
        await _receive_loop(room, member)
    finally:
        room.members.pop(user_uid, None)
        offline = Peer(user_uid=user_uid, name=name, reading_lang=reading_lang, online=False)
        await _broadcast(room, "peer", offline.model_dump())
        await manager.drop_if_empty(room.code)


async def _receive_loop(room: Room, member: Member) -> None:
    ws = member.ws
    while True:
        try:
            raw = await ws.receive_json()
        except Exception as exc:
            logger.info("ws receive ended uid=%s: %s", member.user_uid, exc)
            return

        kind = raw.get("type")
        data = raw.get("data") or {}

        if kind == "ping":
            await _send(ws, "pong", {"ts": time.time()})
            continue

        if kind == "typing":
            member.is_typing = bool(data.get("is_typing"))
            await _broadcast(
                room,
                "typing",
                {"user_uid": member.user_uid, "is_typing": member.is_typing},
                skip_uid=member.user_uid,
            )
            continue

        if kind == "setModels":
            keys = list(data.get("model_keys") or [])
            if keys:
                member.model_keys = keys
                room.last_seen[member.user_uid] = {
                    **room.last_seen.get(member.user_uid, {}),
                    "model_keys": keys,
                }
                logger.info(
                    "room=%s uid=%s updated models=%s",
                    room.code, member.user_uid[:8], keys,
                )
            continue

        if kind == "clear":
            room.history.clear()
            if room.persistent:
                try:
                    await persistence.clear_messages(room.code)
                except Exception as exc:
                    logger.warning("clear_messages failed: %s", exc)
            await _broadcast(room, "cleared", {"by_uid": member.user_uid})
            continue

        if kind == "message":
            await _handle_message(room, member, data)
            continue

        if kind == "retry":
            await _handle_retry(room, member, data)
            continue

        await _send(ws, "error", {"message": f"unknown type: {kind}"})


# ─── Message flow ──────────────────────────────────────────────────

async def _handle_message(room: Room, sender: Member, data: dict) -> None:
    text = str(data.get("text") or "").strip()
    client_msg_id = str(data.get("client_msg_id") or uuid.uuid4())
    if not text:
        return

    source_lang = detect_lang_with_hint(text, sender.reading_lang)
    message_id = str(uuid.uuid4())
    msg = Message(
        id=message_id,
        room_id=room.code,
        user_uid=sender.user_uid,
        author_name=sender.name,
        text=text,
        source_lang=source_lang,
        ts=time.time(),
        translations={},
    )

    # Target languages: PEERS' reading langs that differ from the source language.
    # Sender's own reading lang is not a target — if they typed, they already know
    # what they typed. The sender still wants to see "what the peer sees", so for
    # each peer target we union the sender's selected models into the model set.
    source_label_lc = lang_label(source_lang).lower()
    target_langs: set[str] = set()
    for m in room.members.values():
        if m.user_uid == sender.user_uid:
            continue
        if m.reading_lang and m.reading_lang.lower() != source_label_lc:
            target_langs.add(m.reading_lang)

    targets: list[tuple[str, list[str]]] = []
    for tl in target_langs:
        keys: set[str] = set()
        for m in room.members.values():
            if m.reading_lang == tl:
                keys.update(m.model_keys)
        keys.update(sender.model_keys)  # sender sees the same models as their peer
        if keys:
            targets.append((tl, sorted(keys)))
    logger.info(
        "fanout room=%s src=%s author=%s targets=%s",
        room.code, source_lang, sender.name, targets,
    )

    # Broadcast the raw message immediately (pending translations will follow).
    # Pre-seed pending placeholders so the UI can render a spinner row per model.
    pending_map: dict[str, list[Translation]] = {}
    for tl, keys in targets:
        from ..services.models_registry import BY_KEY
        pending_map[tl] = [
            Translation(
                model_key=k,
                model_label=(BY_KEY[k].label if k in BY_KEY else k),
                text="",
                target_lang=lang_label(tl),
                pending=True,
            )
            for k in keys
        ]
    msg.translations = pending_map

    room.history.append(msg)
    if len(room.history) > REPLAY_LIMIT:
        del room.history[: len(room.history) - REPLAY_LIMIT]

    if room.persistent:
        try:
            await persistence.save_message(msg)
        except Exception as exc:
            logger.warning("save_message failed: %s", exc)

    await _broadcast(room, "message", msg.model_dump())

    # Stream translations as they resolve.
    async for target_lang, tr in translate_for_targets(text, source_lang, targets):
        # Update the stored copy.
        rows = msg.translations.setdefault(target_lang, [])
        replaced = False
        for i, row in enumerate(rows):
            if row.model_key == tr.model_key:
                rows[i] = tr
                replaced = True
                break
        if not replaced:
            rows.append(tr)
        if room.persistent:
            try:
                await persistence.upsert_translation(msg.id, target_lang, tr)
            except Exception as exc:
                logger.warning("upsert_translation failed: %s", exc)
        await _broadcast(room, "translation", {
            "message_id": msg.id,
            "target_lang": target_lang,
            "translation": tr.model_dump(),
        })


async def _handle_retry(room: Room, member: Member, data: dict) -> None:
    message_id = str(data.get("message_id") or "")
    model_key = str(data.get("model_key") or "")
    if not message_id or not model_key:
        return
    target = None
    msg = next((m for m in room.history if m.id == message_id), None)
    if msg is None:
        return
    # Figure out which target_lang this model_key was attached to.
    for tl, rows in msg.translations.items():
        for row in rows:
            if row.model_key == model_key:
                target = tl
                break
        if target:
            break
    if target is None:
        return

    # Announce pending again so the UI can spin.
    from ..services.models_registry import BY_KEY
    label = BY_KEY[model_key].label if model_key in BY_KEY else model_key
    pending = Translation(
        model_key=model_key,
        model_label=label,
        text="",
        target_lang=lang_label(target),
        pending=True,
    )
    rows = msg.translations.setdefault(target, [])
    for i, row in enumerate(rows):
        if row.model_key == model_key:
            rows[i] = pending
            break
    await _broadcast(room, "translation", {
        "message_id": msg.id,
        "target_lang": target,
        "translation": pending.model_dump(),
    })

    tr = await translate_one(msg.text, msg.source_lang, target, model_key)
    for i, row in enumerate(rows):
        if row.model_key == model_key:
            rows[i] = tr
            break
    await _broadcast(room, "translation", {
        "message_id": msg.id,
        "target_lang": target,
        "translation": tr.model_dump(),
    })
