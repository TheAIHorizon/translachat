# TranslaChat — Code Review

Read the full stack end-to-end: config → main → database → models → health/rooms/documents APIs → the WebSocket room handler → persistence + document services → model registry + LLM clients, and the whole frontend (protocol/ws/identity/api/store/App/RoomEntry/Chat/DocPane).

## Headline

The architecture is clean, well-typed, and mostly idiomatic async. But there is one
structural bug that limits the app, plus a cluster of smaller issues.

## The connection limit (likely a bug)

`backend/app/ws/rooms.py`

```python
_connection_guard = asyncio.Semaphore(1)   # one ws connection per room

async def handle_connection(ws, room_code):
    async with _connection_guard:          # held for the ENTIRE connection
        if len(Rooms.connected) >= 1:      # busy -> return
            ...
```

Two problems:

1. `len(Rooms.connected) >= 1` counts distinct *room keys* in the Counter, not
   connections in this room. The very first connection passes (Counter empty),
   then the counter has one key and every subsequent connection — to *any* room,
   and even a second user in the *same* room — gets `BUSY_CONNECTION`. For a
   two-person translated chat (the whole point of the product, and the design of
   the `peers`/`otherPeers`/per-`reading_lang` broadcast layer) this caps live
   participants at one.

2. `Semaphore(1)` is held for the entire handler lifetime (it wraps the
   `while True` receive loop too), so connections are fully serialized even apart
   from the count check.

Suggested fix: scope the semaphore to the setup/initial-join phase only, and base
the guard on the per-room connection count (`Rooms.connected[room_code]`), e.g.
allow a couple of participants rather than one. `Rooms.join` already
de-duplicates reconnections by `uid`, so duplicate-tab handling is partly there.

## Backend notes

`config.py` — solid. `database.py` startup migrations and URL normalization are a
nice touch. `models/db.py` schema is clean and well-documented. pgvector is
scaffolded but unused — fine for the stated v1 scope.

`health.py` good; the `lifespan` hook is the right pattern.

`api/rooms.py`, `api/documents.py` — clean REST surface, good error shaping
(KeyError → 404, `verify_passphrase` returning False → unlock). One gap worth
adding: no retry/backoff on the `health`/`backend_health` calls, so a blipping
backend flips the status pill but the WS layer keeps working anyway.

`persistence.py` — the `session.begin()` atomic patterns are correct.
`verify_passphrase`'s bare `except Exception` swallows argon2 detail; at minimum
log the exception type. `export_json` uses `datetime.utcnow()` (deprecated in
3.12+); use `datetime.now(timezone.utc)` for forward-compat.

`services/documents.py` — the block service is well-structured. Two design calls
to be aware of:
- Block translations are unique per `(block_id, target_lang)` — one model wins per
  language per block. Chat translations are unique per
  `(message_id, target_lang, model_key)` — multiple models per message. That
  asymmetry is real: a document block has one translation per language; a chat
  message can have several. Worth making explicit.
- The block-translation cache key does not include block *text*, but
  `update_block` clears translations on edit, so the cache stays correct in
  practice.

`models_registry` + `ollama_client` + `openai_client` — parallel, well-matched
clients. `_strip_thinking` in `ollama_client.py` looks redundant: `clean_translation`
already strips `<think>` per its test. Confirm whether it's dead code.

## Frontend notes

`protocol.ts` is a clean typed event union; `ws.ts` (reconnect with jittered
backoff, hello resends, heartbeat) and `identity.ts` (stable uid, per-room token)
are solid. `api.ts`'s token-injection via a request header is clean.

`store.ts` (Zustand) is the strongest piece: `upsertMessage`/`applyTranslation`
preserve translation ordering, and `applyBlockUpdate` correctly marks stale peer
translations (`pending=true`) when a block edits.

`App.tsx` join flow (fetch room info → unlock modal when persistent w/o token) and
`Chat.tsx` event dispatch are coherent. `RoomEntry.tsx` (model multi-select,
random room gen, `canSubmit`) and `DocPane.tsx` (per-block translate/revert/delete
UI, drag-drop import) render the full feature surface well.

Minor: `Chat.tsx` `handleFiles` per-file `try/except` is good; nothing to fix
there.

## Priorities

1. Fix the connection limit (one item above) — it caps participants.
2. `verify_passphrase` — log the real exception instead of `Exception`.
3. `export_json` — `datetime.now(timezone.utc)` for 3.12+ (non-blocking).
4. Confirm `_strip_thinking` is dead or drop it.
5. Consider documenting the single-model-per-block vs multi-model-per-chat
   translation asymmetry so it isn't an accident.
