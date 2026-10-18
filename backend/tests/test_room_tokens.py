"""Unit tests for the ephemeral room-token store (room_tokens).

The token is the single secret a v1 room uses to look itself up offline
(no DB/Engine needed for these). Behaviour is grounded in the real
implementation: tokens are bound to the lower-cased room code, carry a
24h TTL, and expire -> stale tokens become invalid (the API treats that as
a 404).
"""
import time
from dataclasses import replace  # frozen dataclass: use replace() for a new entry

from app.services import room_tokens

# _Entry is a frozen dataclass, so we make tokens expire by advancing the
# module's clock rather than by mutating a frozen instance.


class Clock:
    """A controllable time source for the room-token store."""

    def __init__(self, start: float):
        self.start = start

    def time(self) -> float:
        return self.start


def test_expired_token_is_invalid(monkeypatch):
    """A token past its 24h TTL is treated as invalid (matches the 404 API path)."""
    token = room_tokens.issue("expired")
    base = time.time()
    monkeypatch.setattr(room_tokens, "time", Clock(base + 24 * 3600 + 1))
    assert room_tokens.check(token, "expired") is False


def test_issue_runs_gc_and_drops_expired(monkeypatch):
    """Issueing a new token triggers GC that prunes expired entries."""
    token = room_tokens.issue("expired")
    base = time.time()
    monkeypatch.setattr(room_tokens, "time", Clock(base + 24 * 3600 + 1))
    room_tokens.issue("fresh")  # runs _gc() and removes the now-stale one
    assert token not in room_tokens._tokens
    assert list(room_tokens._tokens)  # fresh entry kept


def test_check_token_same_room():
    """An issued token validates for its own room code."""
    token = room_tokens.issue("rooma")
    assert room_tokens.check(token, "rooma") is True


def test_room_codes_are_case_insensitive():
    """The store normalises room codes; 'RoomA' and 'rooma' are the same."""
    token = room_tokens.issue("RoomA")
    assert room_tokens.check(token, "rooma") is True
    assert room_tokens.check(token, "ROOMA") is True


def test_token_only_opens_its_own_room():
    """A token bound to one room does not open a different room."""
    rooma = room_tokens.issue("rooma")
    assert room_tokens.check(rooma, "roomb") is False


def test_check_unknown_token_is_false():
    assert room_tokens.check("nonexistent-token", "rooma") is False


def test_check_blank_token_is_false():
    assert room_tokens.check(None, "rooma") is False


def test_revoke_for_room_invalidates_tokens():
    """Revoking a room clears its tokens so a later check fails."""
    token = room_tokens.issue("rooma")
    assert room_tokens.revoke_for_room("rooma") is None  # mutates the store, returns nothing
    assert room_tokens.check(token, "rooma") is False


def test_expired_token_invalid_after_clock_advances():
    """A token past its TTL is treated as invalid (matches the 404 API path)."""
    token = room_tokens.issue("expired")
    entry = room_tokens._tokens[token]
    expires_at = replace(entry, expires_at=time.time() - 1)  # frozen: build a new entry
    room_tokens._tokens[token] = expires_at
    assert room_tokens.check(token, "expired") is False


def test_expired_token_invalid_after_ttl():
    """A token past its TTL is treated as invalid (matches the 404 API path)."""
    token = room_tokens.issue("expired")
    entry = room_tokens._tokens[token]
    expires_at = replace(entry, expires_at=time.time() - 1)  # frozen: build a new entry
    room_tokens._tokens[token] = expires_at
    assert room_tokens.check(token, "expired") is False
