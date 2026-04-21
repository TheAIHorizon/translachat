"""In-memory unlock tokens issued after passphrase verification.

A client calls POST /api/rooms/{code}/unlock with a passphrase. On success we
mint an opaque token bound to that room and return it. The client then sends
the token in the WebSocket hello payload. The server rejects the connection
for persistent rooms without a valid token.

TTL is 24h — long enough for a chat session, short enough that a stolen
token from browser storage isn't long-lived. Tokens are regenerated per
browser, per room.
"""
from __future__ import annotations

import secrets
import time
from dataclasses import dataclass


_TTL_SECONDS = 24 * 3600


@dataclass(frozen=True)
class _Entry:
    room_code: str
    expires_at: float


_tokens: dict[str, _Entry] = {}


def _gc() -> None:
    now = time.time()
    expired = [t for t, e in _tokens.items() if e.expires_at <= now]
    for t in expired:
        _tokens.pop(t, None)


def issue(room_code: str) -> str:
    _gc()
    token = secrets.token_urlsafe(32)
    _tokens[token] = _Entry(room_code=room_code.lower(), expires_at=time.time() + _TTL_SECONDS)
    return token


def check(token: str | None, room_code: str) -> bool:
    if not token:
        return False
    entry = _tokens.get(token)
    if entry is None:
        return False
    if entry.expires_at <= time.time():
        _tokens.pop(token, None)
        return False
    return entry.room_code == room_code.lower()


def revoke_for_room(room_code: str) -> None:
    code = room_code.lower()
    doomed = [t for t, e in _tokens.items() if e.room_code == code]
    for t in doomed:
        _tokens.pop(t, None)
