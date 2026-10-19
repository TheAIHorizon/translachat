# TranslaChat — API Reference

Every HTTP endpoint and WebSocket message as implemented in `backend/` and
`frontend/src/lib/`. Run the backend locally first (`docs/README.md`), then hit
`GET http://localhost:8400/health`. All docs live in the same `docs/` folder.

The wire protocol is a single JSON envelope everywhere (HTTP and WebSocket):

```json
{ "type": "<string>", "data": { ... } }
```

## Conventions

- **Room codes** are normalized to lowercase on join; the store uses them as the
  dictionary key.
- **Source language** of each message is detected (`services/lang_detect.py`,
  Unicode-script based, with the sender's reading language as a disambiguating
  hint).
- **Translations** are keyed by `target_lang` (e.g. `"en"`, `"es"`).
- **Persistence**: v1 rooms are password-protected. Setting a passphrase
  (`POST /api/rooms/{code}/persist`) mints a `room_token`; the token is stored
  (`identity.ts`) and sent in the `hello` payload and via
  `Authorization: Bearer {token}` on privileged calls. Passphrases are stored as
  argon2id hashes, never in plaintext.
- **Tokens** are in-memory on the backend, 24-hour TTL (`room_tokens.py`).

---

## Health & info

### `GET /health`

Liveness + backend probe (engine, ollama, openai, forge). Used by the front-end
status pills.

```bash
curl http://localhost:8400/health
```
```json
{ "ok": true, "service": "translachat-backend", "version": "0.2.0",
  "backends": { "engine": true, "ollama": true, "openai": true, "forge": true } }
```

### `GET /api/info`

Minimal service/version probe.

```bash
curl http://localhost:8400/api/info
```
```json
{ "service": "translachat-backend", "version": "0.1.0" }
```

---

## Models

### `GET /api/models`

The model registry (`services/models_registry.py`), so the UI can render model
selection. Returns model specs + the default keys.

```bash
curl http://localhost:8400/api/models
```
```json
{
  "models": [
    { "key": "aya-expanse-8b-local", "label": "Aya Expanse 8B (Ollama)",
      "provider": "ollama", "model": "aya-expanse-8b" },
    { "key": "translategemma-coyote", "label": "Coyote Translation",
      "provider": "openai", "model": "translategemma-7b-it-q4" }
  ],
  "defaults": ["aya-expanse-8b-local", "translategemma-coyote", "qwen35-latest-local"]
}
```

---

## Rooms

### `GET /api/rooms/{code}`

Returns whether the room is persistent.

```bash
curl http://localhost:8400/api/rooms/pjdr
```
```json
{ "code": "pjdr", "persistent": false }
```

### `POST /api/rooms/{code}/persist`

Make a room persistent (set a passphrase). Optional `current_passphrase` to
change an existing one.

```bash
curl -X POST http://localhost:8400/api/rooms/pjdr/persist \
  -H "Content-Type: application/json" \
  -d '{"passphrase": "mypassword"}'
```
```json
{ "ok": true, "code": "pjdr", "persistent": true, "token": "<issued token>" }
```

### `POST /api/rooms/{code}/unlock`

Verify a passphrase and issue a `token` (recovery path when no token is stored).

```bash
curl -X POST http://localhost:8400/api/rooms/pjdr/unlock \
  -H "Content-Type: application/json" -d '{"passphrase": "mypassword"}'
```
```json
{ "ok": true, "token": "<issued token>" }
```

### `DELETE /api/rooms/{code}`

Delete the room.

```bash
curl -X DELETE http://localhost:8400/api/rooms/pjdr \
  -H "Authorization: Bearer <room_token>"
```
```json
{ "ok": true }
```

### `DELETE /api/rooms/{code}/messages`

Delete all messages in the room.

```bash
curl -X DELETE http://localhost:8400/api/rooms/pjdr/messages \
  -H "Authorization: Bearer <room_token>"
```
```json
{ "ok": true, "deleted": 12 }
```

---

## Exports

### `GET /api/rooms/{code}/export.md`

Full room history as Markdown, `?token=<room_token>` (default `en`).

```bash
curl -H "Content-Type: application/json" \
  "http://localhost:8400/api/rooms/pjdr/export.md?token=<room_token>"
```

### `GET /api/rooms/{code}/export.json`

Full room history as JSON, `?token=<room_token>`.

```bash
curl -H "Content-Type: application/json" \
  "http://localhost:8400/api/rooms/pjdr/export.json?token=<room_token>"
```
```json
{
  "room": "pjdr",
  "exported_at": "2026-10-18T00:00:00+00:00",
  "messages": [
    {
      "id": "3e6a...", "user_uid": "u_abcd", "name": "Alice",
      "reading_lang": "zh", "created_at": "2026-10-18T00:00:00+00:00",
      "translations": {
        "en": { "model_key": "aya-expanse-8b-local", "translation": "hello" },
        "es": { "model_key": "translategemma-coyote", "translation": "hola" }
      }
    }
  ]
}
```

---

## Documents (v2+)

Documents convert through Sanctum Forge as canonical markdown with block IDs
(see `docs/ARCHITECTURE.md#6`).

### `POST /api/rooms/{code}/documents`

Import a file (multipart: `file`, `uploaded_by_uid`, `uploaded_by_name`,
`reading_lang`; `Authorization: Bearer` optional for persistent docs). Returns a
`DocumentSummary`.

```bash
curl -X POST http://localhost:8400/api/rooms/pjdr/documents \
  -F "file=@report.pdf" -F "uploaded_by_uid=u_abcd" \
  -F "uploaded_by_name=Alice" -F "reading_lang=zh"
```
```json
{
  "id": "3e6a...", "room_id": "pjdr", "filename": "report.pdf",
  "created_at": "...", "upload_uid": "u_abcd",
  "blocks": [
    { "id": "b_001", "text": "Q1 sales rose 12%...", "auth_lang": "zh",
      "translations": { "en": "Q1 sales rose 12%...", "es": "..." } }
  ]
}
```

### `GET /api/rooms/{code}/documents`

List the room's documents (room-scoped).

```bash
curl http://localhost:8400/api/rooms/pjdr/documents
```
```json
{ "documents": [ { "id": "3e6a...", "filename": "report.pdf", "block_count": 7 } ] }
```

### `GET /api/rooms/{code}/documents/{doc_id}`

Full document with all blocks and cached translations.

```bash
curl http://localhost:8400/api/rooms/pjdr/documents/3e6a
```
```json
{ "id": "3e6a...", "room_id": "pjdr", "filename": "report.pdf",
  "blocks": [ { "id": "b_001", "text": "Q1 sales...", "auth_lang": "zh" } ] }
```

### `DELETE /api/rooms/{code}/documents/{doc_id}`

Delete a document.

```bash
curl -X DELETE http://localhost:8400/api/rooms/pjdr/documents/3e6a \
  -H "Authorization: Bearer <room_token>"
```
```json
{ "ok": true }
```

### `POST /api/rooms/{code}/documents/{doc_id}/blocks/{block_id}/translate`

Translate a single block to `target_lang` (optionally `model_key`). Returns the
`BlockTranslation`.

```bash
curl -X POST http://localhost:8400/api/rooms/pjdr/documents/3e6a/blocks/b_001/translate \
  -H "Content-Type: application/json" \
  -d '{"target_lang": "en", "model_key": "aya-expanse-8b-local"}'
```
```json
{
  "id": "3e6a...", "user_uid": "u_abcd", "reading_lang": "zh",
  "auth_lang": "zh", "edited_by_uid": null,
  "translations": { "en": "Q1 sales rose 12%..." }
}
```

### `PATCH /api/rooms/{code}/documents/{doc_id}/blocks/{block_id}`

Update a block: `{ text, auth_lang, editor_uid }`.

```bash
curl -X PATCH http://localhost:8400/api/rooms/pjdr/documents/3e6a/blocks/b_001 \
  -H "Content-Type: application/json" \
  -d '{"text": "Q1 sales rose 15%", "auth_lang": "zh", "editor_uid": "u_abcd"}'
```

### `POST /api/rooms/{code}/documents/{doc_id}/blocks/{block_id}/revert`

Revert a block to its original imported text.

```bash
curl -X POST http://localhost:8400/api/rooms/pjdr/documents/3e6a/blocks/b_001/revert
```
```json
{ "id": "3e6a...", "user_uid": "u_abcd", "auth_lang": "zh" }
```

> **One translation per block vs. several per chat.** A document block caches one
> translation per `target_lang` (a `block_translations` row keyed by
> `(block_id, target_lang)`), because a block is authored once. A chat message
> can have several translations — one per model — because it is re-translated
> whenever a new model is selected.

---

## WebSocket

Connect: `ws://localhost:8400/ws/{room_code}`. A single authenticated
participant per room. Messages carry a `token` in the `hello` payload for
persistent rooms. The frontend keeps it alive with a 20 s ping/pong heartbeat
(`lib/ws.ts`).

### Client → Server (7)

| Event | Purpose |
|---|---|
| `hello` | Join: `{ user_uid, name, reading_lang, model_keys, room_token? }` |
| `message` | Send chat text |
| `typing` | Typing indicator: `{ user_uid, is_typing }` |
| `retry` | Resend a message by id |
| `clear` | Clear the chat (optionally `{ by_uid }`) |
| `setModels` | Change selected models |
| `ping` | Keepalive (server replies `pong`) |

### Server → Client (12)

| Event | Purpose |
|---|---|
| `hello_ack` | Confirms the join: `{ user_uid, room_code }` |
| `peer` | Presence broadcast of a joined member |
| `message` | A chat message with its translations |
| `translation` | A newly resolved translation |
| `typing` | Typing indicator |
| `history` | Replayed history on reconnect (up to `REPLAY_LIMIT` = 200) |
| `cleared` | Room cleared by a user |
| `error` | `{ message, code? }` |
| `pong` | Keepalive echo: `{ ts }` |
| `document` | A document summary (import) |
| `block_translation` | A block translation |
| `block_updated` | A block edit (`{ text, auth_lang?, edited_by_uid?, translations? }`) |

### Worked example: send a message

Send →
```json
{ "type": "message", "data": { "text": "hello", "model_keys": ["aya-expanse-8b-local", "translategemma-coyote"] } }
```
Everyone receives the message plus each selected model's translation:
```json
{
  "type": "message",
  "data": {
    "id": "3e6a...", "user_uid": "u_abcd", "name": "Alice",
    "reading_lang": "zh",
    "translations": {
      "en": { "model_key": "aya-expanse-8b-local", "translation": "你好" },
      "es": { "model_key": "translategemma-coyote", "translation": "Hola" }
    }
  }
}
```

### Reconnection

`lib/ws.ts` backs off with jitter on drop and resends `hello`. On reconnect the
server (1) dedupes by `user_uid`, (2) replays the recent `history`, (3) re-broadcasts
`peer`s for presence, and (4) marks stale peer translations
`pending=true` (see `state/store.ts`) until refreshed.

---

## Notes

- The FastAPI app also auto-serves `/openapi.json`, `/docs`, and `/redoc`
  (Swagger UI) plus the SPA at `/`.
- Version strings differ by intent: `GET /health` reports the service release
  (`"0.2.0"`); `GET /api/info` reports the FastAPI app version
  (`app.version` = `"0.1.0"`).
