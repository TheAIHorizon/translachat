# TranslaChat Roadmap

Phased delivery plan. Each phase is shippable on its own and must pass its acceptance criteria before the next phase starts.

---

## Phase v0 — Foundation rewrite (MVP)

**Goal:** 2-person translated chat on a proper Sanctum-compliant foundation.

### Deliverables
- React 19 + TS + Vite + Tailwind frontend.
- FastAPI backend with WebSocket rooms.
- Sanctum Engine client (`engine_client.run_task(capability="translation", ...)`).
- Ephemeral in-memory rooms; auto-detect source language; multi-model compare; per-model retry; history replay on reconnect; typing indicator; timestamps; pending placeholders; auto-reconnect.
- docker-compose.yml bringing up: postgres (empty for now), backend, engine (either local or a shared URL), ollama.

### Acceptance
- Two browsers join the same room via URL. Each picks a reading language.
- Both see live translation of each other's messages from ≥ 2 models side-by-side.
- Per-message retry works. Disconnect auto-recovers.
- Typecheck passes (`npx tsc --noEmit`). No direct Ollama calls anywhere in TranslaChat code.

### Dependencies
- Sanctum Engine running and reachable.
- At least one `translation`-capable model pulled in Ollama (`translategemma` preferred).

---

## Phase v1 — Persistence

**Goal:** Conversations can survive restarts, gated by a per-room passphrase.

### Deliverables
- Postgres schema: `rooms`, `messages`, `translations`.
- "Keep this conversation" toggle in sidebar with passphrase prompt.
- Rejoin flow: same URL + modal → enter passphrase → unlock + replay.
- Delete room (hard delete) + confirmation.
- Export conversation to `.md` or `.json`.

### Acceptance
- Toggling persistence persists messages through a `docker compose restart`.
- Passphrase is argon2id-hashed in DB; never logged.
- Delete truly deletes (verify with `SELECT COUNT` after).
- Exported `.md` round-trips: re-import should reconstruct a readable chat log.

---

## Phase v2 — Documents (read-only, Sanctum Forge shipped)

**Goal:** Import any supported file, display as a shared markdown doc pane in each user's reading language.

### Deliverables
- Sanctum Forge service (see `FORGE_SPEC.md`) deployed.
- Drag-drop into chat → Forge imports → doc pane opens.
- Block-level translation on demand (translated-cache per target language).
- Toggle: view in original language vs in my reading language.
- Doc persists with the room when persistence is on.

### Acceptance
- PDF (up to 20 pages), DOCX, HTML, MD, EPUB all import cleanly.
- Images render inline.
- Switching reading language re-renders the whole doc in ≤ 5 s (cached translations) / ≤ 30 s (cold).
- Forge `/health` check integrated into `docker compose ps`.

### Dependencies
- Forge built & published.

---

## Phase v3 — Collaborative bilingual editing

**Goal:** Both users edit the same doc, each in their own language, with live bilingual sync.

### Deliverables
- Monaco editor integrated with Yjs CRDT.
- `y-websocket` provider in backend for CRDT sync.
- Block-level `auth_lang` tracking.
- On block edit: update block's `auth_lang` + canonical; queue translation jobs for other languages in the room.
- Live cursors color-coded per user.
- Block-level undo/redo.
- "Revert block to original authoring language" action.

### Acceptance
- Two users edit concurrently without conflicts.
- Edits propagate to the other user's view in ≤ 10 s median.
- Refresh during editing preserves state (Yjs doc persisted server-side).
- Code blocks are never auto-translated.

---

## Phase v4 — RAG-grounded chat

**Goal:** Chat can reference the shared doc with grounded, cited answers.

### Deliverables
- Block embeddings via Engine (`capability="embedding"`, model `nomic-embed-text`) on block create/edit.
- pgvector index on block embeddings.
- Retrieval pipeline: message → top-k relevant blocks (hybrid: vector + text match).
- Citations: model output includes block IDs; UI renders them as clickable chips that scroll/highlight the doc pane.
- Opt-in via `/ask` chat prefix or auto-detected doc references.

### Acceptance
- Asking "what does the doc say about X" returns a grounded answer with ≥ 1 citation.
- Citation clicks scroll and visibly highlight the cited block.
- Translation of the answer happens after retrieval (so both users see the answer in their own language, sourced from the same blocks).

---

## Phase v5 — Highlight-to-chat edits

**Goal:** Select doc text, request edits in chat, preview & apply.

### Deliverables
- "Discuss" button appears on selection in doc pane.
- Selection surfaces as a block reference chip in the composer.
- Natural-language edit intents parsed via Engine (`capability="reasoning"`): "shorter", "longer", "formal", "reference §X", "translate to Y", etc.
- Proposed edits render inline as a diff in the doc pane.
- Accept / reject / modify actions.
- Cross-user approval: if the other user is online, they can veto proposals; otherwise proposals apply after sender confirmation.

### Acceptance
- "Make this paragraph shorter" produces a preview diff in ≤ 10 s.
- Accept applies the edit, which propagates as a normal bilingual block change (re-translates for other users).
- Every proposal is logged in the chat as a replay-able action.

---

## Phase v6 — Voice I/O (push-to-talk)

**Goal:** Speak instead of type; hear translated messages read aloud.

### Deliverables
- Mic button in composer; push-to-talk captures audio.
- STT via Engine (`capability="stt"`, Whisper under the hood) → transcribed text → normal message flow.
- Per-user toggle: auto-speak incoming translated messages (Piper TTS).
- Per-user voice & speed selection.

### Acceptance
- Push-to-talk → transcript appears in composer in ≤ 3 s.
- Auto-speak on incoming message starts audio in ≤ 2 s after translation resolves.
- No voice features when user disables mic/audio permissions.

### Dependencies
- Engine exposes `stt` and `tts` capabilities (may require Engine-side work).

---

## Phase v7 — Near-real-time voice translation

**Goal:** Hold up the phone between two people and have them "converse" with ≤ 3 s end-to-end latency.

### Deliverables
- Streaming STT (Whisper streaming) chunking every ~2 s.
- Chunked translation: Engine supports streaming translation responses.
- Streaming TTS: start playback before full translation arrives.
- Conversation mode UI: single tap toggles listen-speak-listen cycle.

### Acceptance
- Utterance end → other user hearing translated audio ≤ 3 s median.
- 60-second conversation holds together without audio cutoff.
- Works on a single phone (host mode) as well as two devices.

---

## Post-v7 (not scoped)

- Group rooms (>2 participants).
- Vision input in chat (photo OCR + translate).
- Mobile-optimized editor layout.
- Self-hostable one-command installer.
- BYO-key frontier model opt-in.
- Phrasebook / learning-mode: study flashcards from your own chat history.
