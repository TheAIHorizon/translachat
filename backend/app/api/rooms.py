"""REST endpoints for persistent rooms.

Ephemeral rooms never touch these endpoints — they live entirely in the
in-memory RoomManager. Calling /persist is what graduates a room from
ephemeral to persistent.

Endpoints:
  GET    /api/rooms/{code}             — room info (persistent?)
  POST   /api/rooms/{code}/persist     — set a passphrase, make persistent
  POST   /api/rooms/{code}/unlock      — verify passphrase, return token
  DELETE /api/rooms/{code}             — hard delete (requires unlock token)
  DELETE /api/rooms/{code}/messages    — clear all messages (requires token)
  GET    /api/rooms/{code}/export.md   — markdown export (requires token)
  GET    /api/rooms/{code}/export.json — json export (requires token)
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Header, HTTPException, Query
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field

from ..services import persistence, room_tokens
from ..ws.rooms import kick_everyone, mark_room_persistent

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/rooms", tags=["rooms"])


class PersistRequest(BaseModel):
    passphrase: str = Field(..., min_length=6, max_length=256)
    # If the room is already persistent, the caller must prove they know the
    # existing passphrase before changing it.
    current_passphrase: str | None = None


class UnlockRequest(BaseModel):
    passphrase: str = Field(..., min_length=1, max_length=256)


def _require_token(authorization: str | None, code: str) -> None:
    """Validate an `Authorization: Bearer <token>` header against the room."""
    token = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    if not room_tokens.check(token, code):
        raise HTTPException(status_code=401, detail="missing or invalid room token")


@router.get("/{code}")
async def room_info(code: str) -> JSONResponse:
    code = code.lower()
    persistent = await persistence.is_persistent(code)
    return JSONResponse({"code": code, "persistent": persistent})


@router.post("/{code}/persist")
async def persist_room(code: str, body: PersistRequest) -> JSONResponse:
    code = code.lower()
    existing_persistent = await persistence.is_persistent(code)
    if existing_persistent:
        if not body.current_passphrase:
            raise HTTPException(status_code=401, detail="current_passphrase required to rotate")
        if not await persistence.verify_passphrase(code, body.current_passphrase):
            raise HTTPException(status_code=401, detail="current passphrase incorrect")
    await persistence.set_room_persistent(code, body.passphrase)
    await mark_room_persistent(code)
    # Issue a fresh token for the caller so they can keep acting on the room.
    token = room_tokens.issue(code)
    return JSONResponse({"ok": True, "code": code, "persistent": True, "token": token})


@router.post("/{code}/unlock")
async def unlock_room(code: str, body: UnlockRequest) -> JSONResponse:
    code = code.lower()
    if not await persistence.is_persistent(code):
        raise HTTPException(status_code=404, detail="room is not persistent")
    if not await persistence.verify_passphrase(code, body.passphrase):
        raise HTTPException(status_code=401, detail="incorrect passphrase")
    token = room_tokens.issue(code)
    return JSONResponse({"ok": True, "token": token})


@router.delete("/{code}")
async def delete_room(code: str, authorization: str | None = Header(default=None)) -> JSONResponse:
    code = code.lower()
    _require_token(authorization, code)
    ok = await persistence.delete_room(code)
    if ok:
        room_tokens.revoke_for_room(code)
        await kick_everyone(code, reason="room was deleted")
    return JSONResponse({"ok": ok})


@router.delete("/{code}/messages")
async def clear_room_messages(code: str, authorization: str | None = Header(default=None)) -> JSONResponse:
    code = code.lower()
    _require_token(authorization, code)
    deleted = await persistence.clear_messages(code)
    return JSONResponse({"ok": True, "deleted": deleted})


@router.get("/{code}/export.md")
async def export_md(code: str, token: str = Query(...)) -> PlainTextResponse:
    code = code.lower()
    if not room_tokens.check(token, code):
        raise HTTPException(status_code=401, detail="invalid token")
    body = await persistence.export_markdown(code)
    return PlainTextResponse(
        body,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="translachat-{code}.md"'},
    )


@router.get("/{code}/export.json")
async def export_json(code: str, token: str = Query(...)) -> JSONResponse:
    code = code.lower()
    if not room_tokens.check(token, code):
        raise HTTPException(status_code=401, detail="invalid token")
    body = await persistence.export_json(code)
    return PlainTextResponse(
        body,
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="translachat-{code}.json"'},
    )
