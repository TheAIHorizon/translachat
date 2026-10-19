"""Persistence service for v1.

- Room CRUD + passphrase hashing (argon2id)
- Message + translation save
- Chat export as .md / .json
- Clear messages / delete room

Kept narrow; the WebSocket handler calls these helpers without owning a session.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from sqlalchemy import delete as sa_delete
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import session_factory
from ..models.db import Message as MessageRow
from ..models.db import Room as RoomRow
from ..models.db import Translation as TranslationRow
from ..schemas.ws import Message as WSMessage
from ..schemas.ws import Translation as WSTranslation

logger = logging.getLogger(__name__)

_ph = PasswordHasher()


# ─── Rooms ──────────────────────────────────────────────────────────

async def get_room(session: AsyncSession, code: str) -> RoomRow | None:
    return await session.get(RoomRow, code.lower())


async def set_room_persistent(code: str, passphrase: str) -> RoomRow:
    """Create or update a room as persistent with the given passphrase.

    If the room already exists and has a passphrase, callers should have
    verified the current passphrase before calling this (guarded at the API
    layer). This is idempotent — setting the same passphrase twice is fine.
    """
    code = code.lower()
    pp_hash = _ph.hash(passphrase)
    async with session_factory()() as session:
        async with session.begin():
            existing = await session.get(RoomRow, code)
            if existing is None:
                existing = RoomRow(id=code, persistent=True, passphrase_hash=pp_hash)
                session.add(existing)
            else:
                existing.persistent = True
                existing.passphrase_hash = pp_hash
        await session.refresh(existing)
        return existing


async def verify_passphrase(code: str, passphrase: str) -> bool:
    code = code.lower()
    async with session_factory()() as session:
        room = await session.get(RoomRow, code)
        if room is None or not room.persistent or not room.passphrase_hash:
            return False
        try:
            return _ph.verify(room.passphrase_hash, passphrase)
        except VerifyMismatchError:
            return False
        except Exception as exc:
            logger.warning("argon2 verify raised: %s", exc)
            return False


async def is_persistent(code: str) -> bool:
    async with session_factory()() as session:
        room = await session.get(RoomRow, code.lower())
        return bool(room and room.persistent)


async def delete_room(code: str) -> bool:
    """Hard delete the room and all associated messages/translations.

    Returns True if the room existed and was deleted.
    """
    code = code.lower()
    async with session_factory()() as session:
        async with session.begin():
            room = await session.get(RoomRow, code)
            if room is None:
                return False
            await session.delete(room)
    return True


async def clear_messages(code: str) -> int:
    """Delete all messages in a room; keep the room itself. Returns count deleted."""
    code = code.lower()
    async with session_factory()() as session:
        async with session.begin():
            room = await session.get(RoomRow, code)
            if room is None:
                return 0
            result = await session.execute(sa_delete(MessageRow).where(MessageRow.room_id == code))
            # Use tz-aware `now(timezone.utc)` — `utcnow()` is deprecated in 3.12+
            # and returns a naive datetime, which trips linters and can corrupt
            # tz-aware storage in newer drivers.
            await session.execute(
                update(RoomRow).where(RoomRow.id == code).values(cleared_at=datetime.now(timezone.utc))
            )
            return int(result.rowcount or 0)


# ─── Messages + translations ───────────────────────────────────────

async def save_message(ws_msg: WSMessage) -> None:
    """Insert a new message (initial pending placeholders in translations).

    The `translations` dict on the WSMessage at this point holds pending rows
    (pending=True). We insert them so retrieval on rejoin shows the same
    structure the live UI had.
    """
    async with session_factory()() as session:
        async with session.begin():
            # Ensure the room exists (it must, otherwise caller shouldn't persist).
            room = await session.get(RoomRow, ws_msg.room_id)
            if room is None or not room.persistent:
                logger.debug("save_message skipped — room %s not persistent", ws_msg.room_id)
                return

            msg_row = MessageRow(
                id=ws_msg.id,
                room_id=ws_msg.room_id,
                user_uid=ws_msg.user_uid,
                author_name=ws_msg.author_name,
                text=ws_msg.text,
                source_lang=ws_msg.source_lang,
                ts=datetime.fromtimestamp(ws_msg.ts),
            )
            session.add(msg_row)
            for target_lang, rows in ws_msg.translations.items():
                for tr in rows:
                    session.add(TranslationRow(
                        message_id=ws_msg.id,
                        target_lang=target_lang,
                        model_key=tr.model_key,
                        model_label=tr.model_label,
                        text=tr.text or "",
                        error=tr.error,
                        latency_ms=tr.latency_ms,
                    ))


async def upsert_translation(message_id: str, target_lang: str, tr: WSTranslation) -> None:
    """Update-or-insert a translation row for a completed translation event."""
    async with session_factory()() as session:
        async with session.begin():
            # Check if row exists
            q = await session.execute(
                select(TranslationRow).where(
                    (TranslationRow.message_id == message_id)
                    & (TranslationRow.target_lang == target_lang)
                    & (TranslationRow.model_key == tr.model_key)
                )
            )
            row = q.scalar_one_or_none()
            if row is None:
                # Message might not exist yet if the room only just became persistent
                # after the message was sent. Skip silently in that case.
                msg_exists = await session.get(MessageRow, message_id)
                if msg_exists is None:
                    return
                session.add(TranslationRow(
                    message_id=message_id,
                    target_lang=target_lang,
                    model_key=tr.model_key,
                    model_label=tr.model_label,
                    text=tr.text or "",
                    error=tr.error,
                    latency_ms=tr.latency_ms,
                ))
            else:
                row.text = tr.text or ""
                row.error = tr.error
                row.latency_ms = tr.latency_ms
                row.model_label = tr.model_label


async def load_history(code: str, limit: int = 500) -> list[WSMessage]:
    """Load the most recent `limit` messages with their translations.

    Returns a list of WSMessage suitable for the `history` WebSocket event.
    """
    code = code.lower()
    async with session_factory()() as session:
        q = await session.execute(
            select(MessageRow)
            .where(MessageRow.room_id == code)
            .order_by(MessageRow.ts.asc())
            .limit(limit)
        )
        msg_rows = q.scalars().all()
        if not msg_rows:
            return []
        ids = [m.id for m in msg_rows]
        tq = await session.execute(
            select(TranslationRow).where(TranslationRow.message_id.in_(ids))
        )
        trans_rows = tq.scalars().all()

    by_msg: dict[str, dict[str, list[WSTranslation]]] = {}
    for tr in trans_rows:
        bucket = by_msg.setdefault(tr.message_id, {}).setdefault(tr.target_lang, [])
        bucket.append(WSTranslation(
            model_key=tr.model_key,
            model_label=tr.model_label,
            text=tr.text,
            target_lang=tr.target_lang,
            error=tr.error,
            latency_ms=tr.latency_ms,
            pending=False,
        ))

    out: list[WSMessage] = []
    for m in msg_rows:
        out.append(WSMessage(
            id=m.id,
            room_id=m.room_id,
            user_uid=m.user_uid,
            author_name=m.author_name,
            text=m.text,
            source_lang=m.source_lang,
            ts=m.ts.timestamp(),
            translations=by_msg.get(m.id, {}),
        ))
    return out


# ─── Export ────────────────────────────────────────────────────────

async def export_markdown(code: str) -> str:
    msgs = await load_history(code, limit=10_000)
    lines: list[str] = [f"# TranslaChat — room `{code.lower()}`", ""]
    for m in msgs:
        ts = datetime.fromtimestamp(m.ts).isoformat(sep=" ", timespec="seconds")
        lines.append(f"## {m.author_name} · {ts} · _{m.source_lang}_")
        lines.append("")
        lines.append(m.text)
        for target_lang, rows in m.translations.items():
            for tr in rows:
                if tr.text:
                    lines.append("")
                    lines.append(f"> **{target_lang} · {tr.model_label}**")
                    lines.append(f"> {tr.text.replace(chr(10), chr(10) + '> ')}")
        lines.append("")
    return "\n".join(lines)


async def export_json(code: str) -> str:
    msgs = await load_history(code, limit=10_000)
    payload = {
        "room": code.lower(),
        # `datetime.now(timezone.utc)` is tz-aware (3.12+); `utcnow()` returns a
        # naive datetime and is deprecated. `.replace("+00:00", "Z")` keeps the
        # existing "Z" UTC suffix in the export contract.
        "exported_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "messages": [m.model_dump() for m in msgs],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)
