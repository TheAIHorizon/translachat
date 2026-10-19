# TranslaChat

Two-person translated chat — local-first, no accounts, private by default.
Part of the [Sanctum Suite](https://github.com/TheAIHorizon).

> **Status:** Implemented end-to-end.
> - **v0** — text chat with multi-model side-by-side translations.
> - **v1** — persistent, passphrase-protected rooms (argon2id hashes, 24 h
>   in-memory tokens; `.md`/`.json` export).
> - **v2+** — collaborative bilingual documents via Sanctum Forge
>   (import → markdown blocks → per-block translations).
> See [docs/PRD.md](docs/PRD.md) and [docs/ROADMAP.md](docs/ROADMAP.md).

---

## What v0 does

- Two browsers join the same room via URL.
- Each person picks the language they want to *read* in — they keep typing in whatever language they want.
- Every message is translated side-by-side by 1-N selected models; pick defaults in the entry screen and toggle mid-chat.
- Per-translation elapsed-time counter, per-row retry, auto-reconnect with exponential backoff, typing indicator, history replay.
- **Persistent rooms (v1):** a passphrase locks the room; messages,
  translations, and documents are stored (passphrases as argon2id hashes) and
  survive restarts — 24 h in-memory tokens, plus `.md`/`.json` export. Non-
  persistent (v0) rooms still drop when everyone disconnects.
- Three translation backends, routed by model key:
  - **Sanctum Engine** (`http://localhost:8100`) — the PRD-primary path. Falls back silently if not running.
  - **Local Ollama** (`http://localhost:11434`) — direct, for dev.
  - **OpenAI-compatible** (CoyoteGPT / OpenWebUI) — for remote/large models.

---

## Ports (non-conflicting with ACH)

| Service          | Port  |
|------------------|-------|
| backend (HTTP+WS)| `8400`|
| frontend (Vite)  | `5400`|
| postgres         | `5450`|
| *(unchanged)* ACH backend 8000, ACH engine 8100, ACH postgres 5433, ACH frontend 5173 |

---

## Quick start (dev)

**Prerequisites:** Docker Desktop, Node 22+, Python 3.11/3.12, and either Ollama locally at `:11434` *or* a reachable OpenAI-compatible endpoint.

```bash
# 0. (one-time) copy env template
cp .env.example .env
# edit .env and set TRANSLACHAT_OPENAI_API_KEY if you want CoyoteGPT

# 1. backend deps + run (any of these)
# option A — docker compose:
TRANSLACHAT_OPENAI_API_KEY=sk-... docker compose up -d --build

# option B — uvicorn (faster iteration):
cd backend
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
TRANSLACHAT_OPENAI_API_KEY=sk-... .venv/Scripts/python.exe -m uvicorn app.main:app --port 8400 --reload

# 2. frontend
cd frontend
npm install
npm run dev
# open http://localhost:5400
```

Then share the URL (with `?room=<code>`) with the other person.

### Model selection

- Default selection includes `translategemma-coyote`, `gemma4-coyote`, `ministral-local`.
- Edit [backend/app/services/models_registry.py](backend/app/services/models_registry.py) to add / remove / reorder. The frontend reads from `GET /api/models` so no frontend rebuild is needed after restart.

---

## Verifying the stack

```bash
# backend reachable + which translation backends are alive
curl http://localhost:8400/health
# → {"ok":true,"backends":{"engine":...,"ollama":...,"openai":...,"forge":...}}

# pretty-print available models
curl http://localhost:8400/api/models

# pytest (fast, no network)
cd backend && .venv/Scripts/python.exe -m pytest tests/ -v

# frontend typecheck + production build
cd frontend && npx tsc --noEmit && npm run build

# end-to-end WS smoke (two synthetic clients exchanging translated messages)
cd backend && .venv/Scripts/python.exe tests/_smoke_ws.py          # direct → 8400
cd backend && .venv/Scripts/python.exe tests/_smoke_ws_dev_proxy.py # via vite → 5400
```

---

## Architecture

```
┌───────────────────────────────┐
│  React 19 + Vite + Tailwind   │  :5400 (dev)
└──────────────┬────────────────┘
               │ HTTP + WebSocket
┌──────────────▼────────────────┐
│     FastAPI backend           │  :8400
│  /ws/{room}  /api/models      │
└──┬───────────┬────────────────┘
   │           │
┌──▼──┐    ┌───▼───┐
│Engine│   │Ollama │
│:8100 │   │:11434 │
└──────┘   └───────┘
   │
┌──▼───────────────────────────┐
│  Sanctum Forge (v2+ docs)    │  :8200
│  import → markdown blocks    │
└──────────────────────────────┘
```

- **`backend/app/ws/rooms.py`** — in-memory room manager, translation fanout per message.
- **`backend/app/services/translation_fanout.py`** — dispatches one call per (model, target-lang) concurrently; streams results back as they resolve.
- **`backend/app/services/{engine,ollama,openai}_client.py`** — the three translation backends.
- **`backend/app/services/documents.py`** — block-level bilingual documents (documents → blocks → block_translations), imported through **Sanctum Forge** (v2+).
- **`backend/app/services/persistence.py`** — v1 persistence: argon2id passphrases, message/translation storage, `.md`/`.json` export.
- **`frontend/src/lib/ws.ts`** — resilient WebSocket (20 s ping, exponential-backoff reconnect).
- **`frontend/src/pages/{RoomEntry,Chat}.tsx`** — entry form + chat UI.
- **`shared/protocol.ts`** — wire protocol; mirrored in [backend/app/schemas/ws.py](backend/app/schemas/ws.py) and [frontend/src/lib/protocol.ts](frontend/src/lib/protocol.ts).

---

## Known limitations

- Persistence (v1, passphrase-protected rooms) and bilingual documents (v2+)
  are implemented; see [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and
  [docs/API.md](docs/API.md). Still open:
- Latin-script source language is hard to disambiguate without the reader's
  explicit pick; the entry UI's reading-language choice handles the important half.
- No rate limiting yet; a natural next step before a public URL.
