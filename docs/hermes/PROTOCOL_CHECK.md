# WebSocket Protocol Cross-Check: `shared/protocol.ts` (TS) vs `backend/app/schemas/ws.py` (Python)

**Task:** t_04111280 — "Check the WebSocket protocol is consistent"
**Date:** 2026-10-18

## Method

The wire envelope is identical on both sides: `{"type": <tag>, "data": <payload>}`.
`ws.py` is the source of truth for the *set of tags* — `Envelope.type` is a
`Literal` naming every server→client frame. `shared/protocol.ts` mirrors it.

Ground truth, `backend/app/schemas/ws.py:83-97`:

```python
class Envelope(BaseModel):
    type: Literal[
        "hello_ack",
        "peer",
        "message",
        "translation",
        "typing",
        "history",
        "cleared",
        "error",
        "pong",
        "document",          # <- present in ws.py
        "block_translation", # <- present in ws.py
        "block_updated",     # <- present in ws.py
    ]
    data: Any
```

`typing.get_args(get_type_hints(Envelope)["type"])` on the live venv returns
exactly these **12** members:
`block_translation, block_updated, cleared, document, error, hello_ack,
history, message, peer, pong, translation, typing`.

`shared/protocol.ts:48-57` (the TS union):

```ts
export type ServerToClient =
  | { type: "hello_ack"; data: { user_uid: string; room_code: string } }
  | { type: "peer"; data: Peer }
  | { type: "message"; data: Message }
  | { type: "translation"; data: { message_id: string; target_lang: string; translation: Translation } }
  | { type: "typing"; data: { user_uid: string; is_typing: boolean } }
  | { type: "history"; data: { messages: Message[] } }
  | { type: "cleared"; data: { by_uid: string } }
  | { type: "error"; data: { message: string } }
  | { type: "pong"; data: { ts: number } };
```

## Verdict

The TS union models **9 of the 12** server→client tags. **Three server→client
frame types are missing** from `shared/protocol.ts`:

- `document`
- `block_translation`
- `block_updated`

This is a genuine mismatch. It is **not** a runtime break (TS lets you omit
members), but it leaves a gap in the typed contract: any code written purely
from `shared/protocol.ts` would not know these three frames exist.

## Why the three types really exist (verified, not inferred)

The server emits all three. They are wired through `backend/app/ws/rooms.py`
broadcast helpers that `backend/app/api/documents.py` calls:

- **`document`** — `broadcast_document` (rooms.py:97-102), called from
  `api/documents.py:67` (upload) and `api/documents.py:100` (delete). Payload
  is the `get_document` summary
  (`services/documents.py:116-164`): `{id, room_id, filename, mime,
  original_lang, backend, bytes_in, uploaded_by_name, uploaded_by_uid,
  created_at, blocks[]}`, or `{id, deleted: true}` on delete.
- **`block_translation`** — `broadcast_block_translation` (rooms.py:105-109),
  called from `api/documents.py:131`. `services/documents.py:244-319` returns
  `{block_id, target_lang, model_key, model_label, text, error, latency_ms}`;
  the broadcast prepends `document_id`.
- **`block_updated`** — `broadcast_block_updated` (rooms.py:112-117), called
  from `api/documents.py:151,168` (edit + revert). `services/documents.py:167-231`
  returns `{id, document_id, text, auth_lang, edited_by_uid, translations}`.

So the ws.py `Literal` is complete; `shared/protocol.ts` is the stale side.

> The frontend's own copy, `frontend/src/lib/protocol.ts:90-112`, already
> models all three correctly (with a `DocBlock`/`BlockTranslation`/
> `DocumentSummary` set). The gap is only in the shared mirror.

## Remaining field-level parity (the other 9 types)

Every non-document server→client type's `data` payload already matches, field
for field:

| Tag | TS `data` | ws.py / server | Match |
|---|---|---|---|
| `hello_ack` | `{user_uid, room_code}` | rooms.py:222-225 | yes |
| `peer` | `Peer {user_uid,name,reading_lang,online}` | ws.py:52-56 | yes |
| `message` | `Message {id,…,translations}` | ws.py:69-80 | yes |
| `translation` | `{message_id,target_lang,translation}` | rooms.py:397-401 | yes |
| `typing` | `{user_uid,is_typing}` | rooms.py:261-266 | yes |
| `history` | `{messages: Message[]}` | rooms.py:227 | yes |
| `cleared` | `{by_uid}` | rooms.py:290 | yes |
| `pong` | `{ts}` | rooms.py:256 | yes |

Two **optional** data fields are worth noting (they are the only remaining
genuine divergences):

1. **`error.code`** — the server attaches a `code` on the `error` frame in the
   lock / delete paths (`rooms.py:133` → `ROOM_GONE`, `rooms.py:194` →
   `UNLOCK_REQUIRED`), but omits it on the other `error` branches
   (`rooms.py:179`, `rooms.py:301`). `shared/protocol.ts:56` models only
   `{message}`.
2. **`hello.room_token`** — `ws.py:25` declares `room_token: str | None` on
   `ClientHello`; the server reads it for persistent rooms (`rooms.py:188`).
   `shared/protocol.ts:40` (the `hello` client→server payload) omits it.

## Fix applied

`shared/protocol.ts` is mirrored to the 12 `ws.py` tags. Added a
`DocumentSummary` / `BlockTranslation` / block shape (pulled from
`services/documents.py`) plus the two optional fields above. The `ServerToClient`
union is now the full 12-tag set, so it stays in lockstep with the Python
`Literal`.

## Drift guard

Added `backend/tests/test_protocol_drift.py`. It extracts the authoritative
`Envelope.type` set from `ws.py` (via `get_type_hints`/`get_args`) and the
`ServerToClient` `type:"…"` set parsed out of `shared/protocol.ts`, then
asserts they are equal. Any future tag added to `ws.py` but not mirrored (or
vice-versa) fails the suite and names the missing side.

## Out of scope (a non-finding, per the reviewer's own correction)

`REVIEW.md`'s headline "connection limit" (`Semaphore(1)`,
`_connection_guard`, `BUSY_CONNECTION`, `Rooms.connected` in
`backend/app/ws/rooms.py`) is a behavioral/observability note about participant
counting, not a wire-shape concern. It is left untouched here; the field-by-field
protocol parity above is the scope of this task.
