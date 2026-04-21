"""REST endpoints for per-room documents.

POST   /api/rooms/{code}/documents              — upload a file (multipart)
GET    /api/rooms/{code}/documents              — list uploaded docs (summary)
GET    /api/rooms/{code}/documents/{id}          — full doc (blocks + cached trans)
DELETE /api/rooms/{code}/documents/{id}          — delete
POST   /api/rooms/{code}/documents/{id}/blocks/{block_id}/translate
       body: { target_lang, model_key }           — translate (or return cached)

All endpoints that mutate a persistent room require an Authorization Bearer
token (same one issued by /unlock). Ephemeral rooms don't require it.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ..services import documents, forge_client, persistence, room_tokens
from ..ws.rooms import broadcast_block_translation, broadcast_block_updated, broadcast_document

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/rooms", tags=["documents"])


async def _room_token_check(code: str, authorization: str | None) -> None:
    if not await persistence.is_persistent(code):
        return  # ephemeral rooms are open
    token = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    if not room_tokens.check(token, code):
        raise HTTPException(status_code=401, detail="room is persistent — unlock first")


@router.post("/{code}/documents")
async def upload_document(
    code: str,
    file: UploadFile = File(...),
    uploaded_by_uid: str = Form(...),
    uploaded_by_name: str = Form(...),
    reading_lang: str = Form("English"),
    authorization: str | None = Header(default=None),
) -> JSONResponse:
    code = code.lower()
    await _room_token_check(code, authorization)

    raw = await file.read()
    try:
        imported = await forge_client.import_file(file.filename or "doc", file.content_type, raw)
    except Exception as exc:
        logger.warning("forge import failed for %s: %s", file.filename, exc)
        raise HTTPException(status_code=400, detail=f"import failed: {exc}")

    doc = await documents.save_document(
        room_code=code,
        filename=file.filename or "doc",
        mime=file.content_type,
        uploaded_by_uid=uploaded_by_uid,
        uploaded_by_name=uploaded_by_name,
        imported=imported,
        original_lang_hint=reading_lang,
    )
    await broadcast_document(code, doc)
    return JSONResponse(doc)


@router.get("/{code}/documents")
async def list_docs(code: str) -> JSONResponse:
    code = code.lower()
    docs = await documents.list_documents(code)
    return JSONResponse({"documents": docs})


@router.get("/{code}/documents/{doc_id}")
async def get_doc(code: str, doc_id: str) -> JSONResponse:
    code = code.lower()
    try:
        doc = await documents.get_document(doc_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="document not found")
    if doc.get("room_id") != code:
        raise HTTPException(status_code=404, detail="document not found in room")
    return JSONResponse(doc)


@router.delete("/{code}/documents/{doc_id}")
async def delete_doc(
    code: str,
    doc_id: str,
    authorization: str | None = Header(default=None),
) -> JSONResponse:
    code = code.lower()
    await _room_token_check(code, authorization)
    ok = await documents.delete_document(doc_id)
    if ok:
        await broadcast_document(code, {"id": doc_id, "deleted": True})
    return JSONResponse({"ok": ok})


class BlockTranslateRequest(BaseModel):
    target_lang: str = Field(..., min_length=1, max_length=40)
    model_key: str = Field(..., min_length=1, max_length=80)


class BlockUpdateRequest(BaseModel):
    text: str = Field(..., max_length=20_000)
    auth_lang: str = Field(..., min_length=1, max_length=40)
    editor_uid: str = Field(..., max_length=64)


@router.post("/{code}/documents/{doc_id}/blocks/{block_id}/translate")
async def translate_block_endpoint(
    code: str,
    doc_id: str,
    block_id: str,
    body: BlockTranslateRequest,
) -> JSONResponse:
    code = code.lower()
    # Translation of a block on a persistent room doesn't require the token —
    # reading is free. Writes (delete, upload) remain gated.
    try:
        result = await documents.translate_block(doc_id, block_id, body.target_lang, body.model_key)
    except KeyError:
        raise HTTPException(status_code=404, detail="block not found")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    await broadcast_block_translation(code, doc_id, result)
    return JSONResponse(result)


@router.patch("/{code}/documents/{doc_id}/blocks/{block_id}")
async def update_block_endpoint(
    code: str,
    doc_id: str,
    block_id: str,
    body: BlockUpdateRequest,
    authorization: str | None = Header(default=None),
) -> JSONResponse:
    code = code.lower()
    await _room_token_check(code, authorization)
    try:
        result = await documents.update_block(
            doc_id, block_id, body.text, body.auth_lang, body.editor_uid,
        )
    except KeyError:
        raise HTTPException(status_code=404, detail="block not found")
    await broadcast_block_updated(code, doc_id, result)
    return JSONResponse(result)


@router.post("/{code}/documents/{doc_id}/blocks/{block_id}/revert")
async def revert_block_endpoint(
    code: str,
    doc_id: str,
    block_id: str,
    authorization: str | None = Header(default=None),
) -> JSONResponse:
    code = code.lower()
    await _room_token_check(code, authorization)
    try:
        result = await documents.revert_block(doc_id, block_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="block not found")
    await broadcast_block_updated(code, doc_id, result)
    return JSONResponse(result)
