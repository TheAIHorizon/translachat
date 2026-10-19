"""Document persistence + on-demand block translation.

Documents live under a room. In v2 they exist for both ephemeral and
persistent rooms — but for ephemeral rooms the DB write is still happening
(so the doc survives the room's in-memory lifecycle and so both users can
see the same blocks via REST). Rooms that are never persisted + have a doc
will eventually be garbage-collected by a future sweeper task (post-v2).
"""
from __future__ import annotations

import logging
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from ..database import session_factory
from ..models.db import Block as BlockRow
from ..models.db import BlockTranslation as BlockTranslationRow
from ..models.db import Document as DocumentRow
from ..models.db import Room as RoomRow
from .forge_client import ForgeImport
from .lang_detect import detect_lang_with_hint, lang_label
from .models_registry import BY_KEY
from .translation_fanout import translate_one

logger = logging.getLogger(__name__)


async def _ensure_room_row(session, room_code: str) -> RoomRow:
    """Make sure a Room row exists (ephemeral rooms don't create one on chat)."""
    row = await session.get(RoomRow, room_code.lower())
    if row is None:
        row = RoomRow(id=room_code.lower(), persistent=False)
        session.add(row)
        await session.flush()
    return row


async def save_document(
    room_code: str,
    filename: str,
    mime: str | None,
    uploaded_by_uid: str,
    uploaded_by_name: str,
    imported: ForgeImport,
    original_lang_hint: str = "English",
) -> dict[str, Any]:
    """Persist a Forge import result; return a UI-friendly dict."""
    doc_id = str(uuid.uuid4())
    first_block_sample = ""
    for b in imported.blocks:
        if b.get("kind") in ("heading", "paragraph"):
            first_block_sample = b.get("text") or ""
            if first_block_sample:
                break
    original_lang = detect_lang_with_hint(first_block_sample, original_lang_hint)

    async with session_factory()() as session:
        async with session.begin():
            await _ensure_room_row(session, room_code)
            doc_row = DocumentRow(
                id=doc_id,
                room_id=room_code.lower(),
                filename=filename,
                mime=mime,
                uploaded_by_uid=uploaded_by_uid,
                uploaded_by_name=uploaded_by_name,
                original_lang=original_lang,
                backend=imported.stats.get("backend", ""),
                bytes_in=int(imported.stats.get("bytes_in") or 0),
                canonical_md=imported.markdown,
            )
            session.add(doc_row)
            for b in imported.blocks:
                session.add(BlockRow(
                    id=b["id"],
                    document_id=doc_id,
                    order=int(b["order"]),
                    kind=b["kind"],
                    level=b.get("level"),
                    text=b["text"],
                    original_text=b["text"],
                    auth_lang=original_lang,
                    detected_lang=b.get("detected_lang"),
                ))

    return await get_document(doc_id)


async def list_documents(room_code: str) -> list[dict[str, Any]]:
    async with session_factory()() as session:
        q = await session.execute(
            select(DocumentRow)
            .where(DocumentRow.room_id == room_code.lower())
            .order_by(DocumentRow.created_at.desc())
        )
        rows = q.scalars().all()
    return [
        {
            "id": r.id,
            "filename": r.filename,
            "mime": r.mime,
            "original_lang": r.original_lang,
            "bytes_in": r.bytes_in,
            "backend": r.backend,
            "uploaded_by_name": r.uploaded_by_name,
            "uploaded_by_uid": r.uploaded_by_uid,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


async def get_document(doc_id: str) -> dict[str, Any]:
    async with session_factory()() as session:
        q = await session.execute(
            select(DocumentRow)
            .where(DocumentRow.id == doc_id)
            .options(selectinload(DocumentRow.blocks).selectinload(BlockRow.translations))
        )
        row = q.scalar_one_or_none()
        if row is None:
            raise KeyError(doc_id)

        blocks = []
        for b in row.blocks:
            translations: dict[str, dict[str, Any]] = {}
            for t in b.translations:
                translations[t.target_lang] = {
                    "model_key": t.model_key,
                    "model_label": t.model_label,
                    "text": t.text,
                    "error": t.error,
                    "latency_ms": t.latency_ms,
                    "target_lang": t.target_lang,
                }
            blocks.append({
                "id": b.id,
                "order": b.order,
                "kind": b.kind,
                "level": b.level,
                "text": b.text,
                "original_text": b.original_text,
                "auth_lang": b.auth_lang,
                "detected_lang": b.detected_lang,
                "edited_by_uid": b.edited_by_uid,
                "edited_at": b.edited_at.isoformat() if b.edited_at else None,
                "translations": translations,
            })
    return {
        "id": row.id,
        "room_id": row.room_id,
        "filename": row.filename,
        "mime": row.mime,
        "original_lang": row.original_lang,
        "backend": row.backend,
        "bytes_in": row.bytes_in,
        "uploaded_by_name": row.uploaded_by_name,
        "uploaded_by_uid": row.uploaded_by_uid,
        "created_at": row.created_at.isoformat(),
        "blocks": blocks,
    }


async def update_block(
    doc_id: str,
    block_id: str,
    new_text: str,
    auth_lang: str,
    editor_uid: str,
) -> dict[str, Any]:
    """Persist an edit: new text, new auth_lang, clear stale translations.

    Returns a dict describing the updated block (with empty translations map).
    """
    from datetime import datetime as _dt, timezone
    async with session_factory()() as session:
        async with session.begin():
            block = await session.get(BlockRow, block_id)
            if block is None or block.document_id != doc_id:
                raise KeyError(block_id)
            block.text = new_text
            block.auth_lang = auth_lang
            block.edited_by_uid = editor_uid
            # `datetime.now(timezone.utc)` is tz-aware; `_dt.utcnow()` returns a
            # naive datetime and is deprecated in Python 3.12+.
            block.edited_at = _dt.now(timezone.utc)

            # Translations are now stale — drop them. Callers will re-translate on demand.
            from sqlalchemy import delete as sa_delete
            await session.execute(
                sa_delete(BlockTranslationRow).where(BlockTranslationRow.block_id == block_id)
            )

    return {
        "id": block_id,
        "document_id": doc_id,
        "text": new_text,
        "auth_lang": auth_lang,
        "edited_by_uid": editor_uid,
        "translations": {},
    }


async def revert_block(doc_id: str, block_id: str) -> dict[str, Any]:
    """Restore a block to its original text (as first imported)."""
    async with session_factory()() as session:
        async with session.begin():
            block = await session.get(BlockRow, block_id)
            if block is None or block.document_id != doc_id:
                raise KeyError(block_id)
            block.text = block.original_text
            block.auth_lang = block.detected_lang or block.auth_lang
            block.edited_by_uid = None
            block.edited_at = None

            from sqlalchemy import delete as sa_delete
            await session.execute(
                sa_delete(BlockTranslationRow).where(BlockTranslationRow.block_id == block_id)
            )

        # Re-read
        await session.refresh(block)
        return {
            "id": block_id,
            "document_id": doc_id,
            "text": block.text,
            "auth_lang": block.auth_lang,
            "edited_by_uid": None,
            "translations": {},
        }


async def delete_document(doc_id: str) -> bool:
    async with session_factory()() as session:
        async with session.begin():
            row = await session.get(DocumentRow, doc_id)
            if row is None:
                return False
            await session.delete(row)
    return True


async def translate_block(
    doc_id: str,
    block_id: str,
    target_lang: str,
    model_key: str,
) -> dict[str, Any]:
    """Translate a single block on demand; cache the result per (block, lang).

    If a cached translation exists for this block+target_lang AND the same
    model_key, we return it without calling the model again. If the stored
    translation was from a different model, we overwrite (one model wins per
    target lang per block in v2; multi-model per block is a future extension).
    """
    async with session_factory()() as session:
        block = await session.get(BlockRow, block_id)
        if block is None or block.document_id != doc_id:
            raise KeyError(block_id)
        source_text = block.text
        source_lang = block.detected_lang or block.auth_lang or "en"

        # Cache check
        q = await session.execute(
            select(BlockTranslationRow).where(
                (BlockTranslationRow.block_id == block_id)
                & (BlockTranslationRow.target_lang == target_lang)
            )
        )
        cached = q.scalar_one_or_none()
        if cached is not None and cached.model_key == model_key and cached.text and not cached.error:
            return _tr_row_to_dict(cached)

    # Call the model outside the session (translate_one can take many seconds)
    spec = BY_KEY.get(model_key)
    if spec is None:
        raise ValueError(f"unknown model_key: {model_key}")

    tr = await translate_one(source_text, source_lang, target_lang, model_key)

    # Persist / update
    async with session_factory()() as session:
        async with session.begin():
            q = await session.execute(
                select(BlockTranslationRow).where(
                    (BlockTranslationRow.block_id == block_id)
                    & (BlockTranslationRow.target_lang == target_lang)
                )
            )
            row = q.scalar_one_or_none()
            if row is None:
                row = BlockTranslationRow(
                    block_id=block_id,
                    target_lang=target_lang,
                    model_key=tr.model_key,
                    model_label=tr.model_label,
                    text=tr.text or "",
                    error=tr.error,
                    latency_ms=tr.latency_ms,
                )
                session.add(row)
            else:
                row.model_key = tr.model_key
                row.model_label = tr.model_label
                row.text = tr.text or ""
                row.error = tr.error
                row.latency_ms = tr.latency_ms

    # Return the freshly-saved row as a dict (read-back avoids session binding)
    return {
        "block_id": block_id,
        "target_lang": target_lang,
        "model_key": tr.model_key,
        "model_label": tr.model_label,
        "text": tr.text,
        "error": tr.error,
        "latency_ms": tr.latency_ms,
    }


def _tr_row_to_dict(row: BlockTranslationRow) -> dict[str, Any]:
    return {
        "block_id": row.block_id,
        "target_lang": row.target_lang,
        "model_key": row.model_key,
        "model_label": row.model_label,
        "text": row.text,
        "error": row.error,
        "latency_ms": row.latency_ms,
    }


# Helper used by the UI label when showing "original in X" vs "my reading lang".
def original_lang_label(code_or_label: str | None) -> str:
    if not code_or_label:
        return "unknown"
    return lang_label(code_or_label)
