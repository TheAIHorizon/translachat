# TranslaChat — Architecture

How the pieces fit together, as they are implemented today. This is a two-person,
browser-based translated chat that grows into a collaborative bilingual document
workspace. For the API surface see [API.md](API.md).

---

## 1. Layered overview

Three layers, each independently deployable, following the Sanctum Suite layout:

```mermaid
flowchart TD
    subgraph FE["Frontend (React 19 + TS + Vite + Tailwind) :5400 dev / :5400 prod"]
        App["App.tsx join flow"]
        Chat["Chat + DocPane + Composer"]
        Store["Zustand store: useRoom"]
        WS["ws.ts — resilient WebSocket"]
        API["api.ts — REST helpers"]
    end

    subgraph BE["Backend (FastAPI) :8400"]
        Router["routers: health, models, rooms, documents"]
        WSH["ws/rooms.py handle_connection"]
        Fanout["services/translation_fanout.py"]
        Persist["services/persistence.py"]
        DocsSvc["services/documents.py"]
        Registry["services/models_registry.py"]
        LangDetect["services/lang_detect.py"]
    end

    subgraph EX["External services"]
        Engine["Sanctum Engine :8100 (LLM, capability-routed)"]
        Ollama["Ollama :11434 (direct /api/chat)"]
        Coyote["CoyoteGPT / OpenWebUI (OpenAI-compatible)"]
        Forge["Sanctum Forge :8200 (doc import/export)"]
        PG["Postgres + pgvector :5450"]
    end

    FE -->|"HTTP + WebSocket" BE
    BE --> Fanout --> Registry
    Fanout --> Engine
    Fanout --> Ollama
    Fanout --> Coyote
    BE --> DocsSvc --> Forge
    Persist --> PG
    DocsSvc --> PG
    WSH --> Fanout
    WH |-.->|persist| Persist
```

### The wire protocol is shared in one place

`shared/protocol.ts` is the TS source of truth for message shapes; it is mirrored
manually in `backend/app/schemas/ws.py`. The live frontend re-declares them in
`frontend/src/lib/protocol.ts`. All three are kept in sync, and a test
(`backend/tests/test_protocol_drift.py`) parses the two files and fails loudly on
drift. The wire envelope is always `{ "type": <str>, "data": <payload> }`.

---

## 2. The three translation backends

Every message is translated side-by-side by 1–N models. Which model is actually
used is chosen by a `model_key` from the registry
(`backend/app/services/models_registry.py`), and each key carries a `provider`.
`translation_fanout.py` fans a message out to **every selected (model,
target-language) pair, running concurrently**, and streams each result back over
WebSocket as soon as it resolves (partial results, not a batch wait).

| Provider | Used for | Client |
|---|---|---|
| `openai` | CoyoteGPT / OpenWebUI — the fast + reliable path (e.g. `translategemma-coyote`) | `openai_client.py` → `/chat/completions` |
| `ollama` | local models pulled in Ollama (e.g. `aya-expanse-8b-local`) | `ollama_client.py` → `/api/chat` |
| `engine` | Sanctum Engine capability routing (PRD primary when Engine is up) | `engine_client.py` → Engine `/task` |

`GET /api/models` returns the registry so the UI can render model selection without
a rebuild. Translation is routed purely by model key; no model is called directly
from TranslaChat — all LLM work goes through one of these three clients.

Health is reported by `GET /health`, which probes all four backends (engine,
ollama, openai, forge) so the front-end "backend status" pills are accurate:

```json
{ "ok": true, "service": "translachat-backend", "version": "0.2.0",
  "backends": { "engine": true, "ollama": true, "openai": true, "forge": true } }
```

---

## 3. Language detection

`services/lang_detect.py` does cheap, deterministic, **model-free** source-language
detection by counting Unicode scripts (HAN→zh, HIRAGANA/KATAKANA→ja, HANGUL→ko,
CYRILLIC→ru, etc.). It falls back to `en` for plain Latin. Because Latin cannot
distinguish English/Spanish/French/etc., `detect_lang_with_hint()` uses the
sender's **reading language** as a hint to disambiguate. This is the "I want to
read in X" preference wired through the room.

---

## 4. The WebSocket room model

`backend/app/ws/rooms.py` is the heart of the real-time layer.

- A `RoomManager` keeps in-memory `Room` objects keyed by room code (code lowercased).
- Each `Room` holds its connected `Member`s and a replay buffer (`REPLAY_LIMIT = 200`
  messages) so reconnects replay history.
- On connect a client sends `hello`. The server replies with `hello_ack`, replays
  history, sends every current `peer` for presence, and announces the new member to
  the others.
- Reconnecting with the **same `user_uid`** replaces the prior connection (de-dup by
  uid), which is how a refresh restores a session cleanly.
- A 20 s keep-alive `ping`/`pong` loop keeps the socket alive; absence of a `pong`
  for 60 s drops the connection.
- `_receive_loop` handles `message`, `typing`, `retry`, `clear`, `setModels`, `ping`.

### Translation fanout rules (verified from `rooms.py`)

When someone sends a message:

1. Source language is detected (`detect_lang_with_hint`).
2. **Target languages = the peers' reading languages that differ from the source.**
   A user's own reading language is never a target — they already know what they
   typed. The sender nonetheless sees *what the peer sees*: for each peer target the
   sender's own model keys are unioned in, so the sender gets the same models their
   peer picked.
3. Every (target_lang, model) pair is translated in parallel; resolved rows stream
   to all clients as `translation` events.

For persistent rooms, each message and its translations are also written to Postgres
so they survive a restart and replay on rejoin.

---

## 5. Persistence (v1)

Persistence is implemented on top of the ephemeral in-memory rooms: a room that is
`persistent` additionally writes to Postgres.

`backend/app/services/persistence.py`:

- Passphrases are stored as **argon2id** hashes; no plaintext.
- REST flow: `POST /api/rooms/{code}/persist` sets a passphrase → a
  `room_token` is issued; `POST /api/rooms/{code}/unlock` verifies a passphrase and
  returns a token. The token (in-memory, 24 h TTL, see `room_tokens.py`) is sent in
  the `hello` payload; persistent rooms require a valid token on reconnect.
- Messages and translations are saved; `load_history()` replays them on reconnect.
- `export_markdown()` / `export_json()` produce `.md` / `.json` exports. The JSON
  export stamp is tz-aware (`datetime.now(timezone.utc)`).

`backend/app/models/db.py` schema: `rooms`, `messages`, `translations`.

`database.py` hand-rolls additive startup migrations (`ALTER TABLE ... IF NOT
EXISTS`) so live databases upgrade without a destructive recreate.

---

## 6. Documents (v2+)

Documents flow through **Sanctum Forge** (the shared conversion service):

1. The frontend drops a file; `POST /api/rooms/{code}/documents` streams it to Forge.
2. Forge converts the file to canonical **markdown with block IDs**.
3. The backend stores `documents` + `blocks` (+ `block_translations`) in Postgres and
   broadcasts a `document` frame so both participants see the same doc pane.

Editing is block-level with an `auth_lang` (the language a block was last written in).
Editing a block clears its translation cache; translations are re-run on demand via
`POST .../blocks/{block_id}/translate`. `PATCH` updates a block; `POST
.../blocks/{block_id}/revert` restores it to the original imported text. Because
translations are keyed per `(block_id, target_lang)`, a document block has one
translation per language — in contrast to a chat message, which can have several
(one per model). This asymmetry is intentional.

---

## 7. Frontend architecture

- `App.tsx` — entry: fetches `/api/models` + `/health`, prunes saved model keys that no
  longer exist, joins the room, and shows the unlock modal for persistent rooms without a
  stored token.
- `RoomEntry.tsx` / `Chat.tsx` — the join form and the chat + doc UI.
- `state/store.ts` — a single **Zustand** `useRoom` store holds peers, messages, typing,
  and documents. `applyTranslation` preserves per-model ordering; `applyBlockUpdate`
  marks stale peer translations (e.g. after an edit).
- `lib/ws.ts` (`RoomWs`) — a resilient WebSocket wrapper: exponential-backoff
  reconnect, a 20 s heartbeat, and `hello` resends.
- `lib/identity.ts` — a stable browser `user_id` and per-room token in storage.
- `lib/api.ts` — REST helpers that inject the `Authorization: Bearer` token;
  long calls (translation, export) set a 120 s timeout.

---

## 8. Ports

| Service | Port |
|---|---|
| backend (HTTP + WS) | `8400` |
| frontend (Vite dev) | `5400` |
| postgres | `5450` |
| Sanctum Engine | `8100` |
| Sanctum Forge | `8200` |
| Ollama | `11434` |
