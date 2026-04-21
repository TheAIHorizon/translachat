# TranslaChat

Translated chat and collaborative bilingual document workspace.
Part of the **Sanctum Suite** (open-source, local-first AI tooling).

## Key documents

- **PRD:** `docs/PRD.md` — full product requirements. Read before making changes.
- **Forge spec:** `docs/FORGE_SPEC.md` — Sanctum Forge document service (dependency).
- **ACH reference:** this project follows the same layered architecture as Sanctum Analyst (`../ACH/`). When in doubt about conventions, look there.

## Current status

- **Planning.** PRD and Forge spec written, awaiting implementation.
- A legacy precursor lives at `../simpletrans/` (deployed as "Pao's Magic Translator" on Heroku). It is **not** the codebase going forward — we rebuild on Sanctum Suite foundations.

## Architecture

Three layers, each independently deployable, in the Sanctum style:

- **Sanctum Engine** — shared LLM service (port 8100). All LLM calls from TranslaChat go through Engine.
- **Sanctum Forge** — shared document conversion service (port 8200). All file imports/exports go through Forge.
- **TranslaChat backend** — FastAPI + WebSocket rooms + Postgres/pgvector (port 8000). Rooms, messages, translation fanout, RAG retrieval, bilingual block storage.
- **TranslaChat frontend** — React 19 + TypeScript + Vite + Tailwind. Monaco (doc pane) + Yjs (CRDT). WebSocket client.

## Key principles

1. **Never call models directly.** All LLM invocations go through Sanctum Engine's `/task` API using a `capability` (`translation`, `embedding`, `reasoning`, `vision`, `ocr`).
2. **Never parse documents directly.** All file format handling goes through Sanctum Forge's `/import` and `/export`.
3. **Markdown is the canonical document format.** Internal storage, editing, diffs, and embeddings all operate on markdown blocks.
4. **Block-level bilingual model.** Each block has an `auth_lang` (the language it was most recently edited in) and a translation cache. No character-level cross-language CRDT.
5. **Passphrase-based persistence.** No accounts in v1. Room passphrases are argon2id-hashed.
6. **Test before moving on.** Each phase must be working end-to-end before the next begins. Each module must be verified before integration.

## Stack

- PostgreSQL 16 + pgvector (Docker).
- FastAPI (Python 3.11).
- React 19 + TypeScript + Vite 6 + Tailwind.
- Yjs (CRDT) + `y-websocket` sync provider.
- Monaco Editor for the document pane.
- Ollama (LLM runtime, behind Engine).
- Whisper + Piper for voice (v6+).

## Development practices

### Verification after changes
- **Backend:** `docker compose up -d --build translachat-backend` then check `docker compose logs --tail=20 translachat-backend` for startup errors.
- **Frontend TypeScript:** `npx tsc --noEmit` from `/frontend` before committing.
- **After significant changes:** `docker compose ps` to confirm all services healthy.

### Context management
- Large files (components over 500 LOC) must be read in chunks; don't assume a single read captured it all.
- Re-read a file before editing if more than ~10 messages have passed since the last read.
- For multi-file refactors, work in phases of ≤ 5 files; verify between phases.

### Code patterns
- **LLM calls:** always go through `backend/app/services/engine_client.run_task(capability=...)`. Use `model_preference="fast"` for translation work, `"reasoning"` for intent parsing / edit synthesis.
- **Document conversion:** always through `backend/app/services/forge_client.import_file(...)` / `forge_client.export(...)`.
- **Frontend API:** centralized in `frontend/src/lib/api.ts`. Long-running calls (translation, export) use `timeout: 120000`.
- **WebSocket message shapes:** defined in `shared/protocol.ts` (mirrored manually in `backend/app/schemas/ws.py` — verify both when changing the protocol).

### Git hygiene
- Commit messages describe the "why", not just the "what".
- Never commit `.env`, credentials, `node_modules`, or large binaries.
- `frontend/package-lock.json` is tracked.
- Keep commits scoped — feature work, refactors, and dependency bumps go in separate commits.

### Testing
- Backend: `cd backend && pytest tests/ -v`.
- Frontend: `npx tsc --noEmit` is the first gate; vitest tests added as features stabilize.
- Every new API endpoint gets a curl example in its PR description.
- End-to-end test: two browsers, same room code, exchange messages in different languages, verify translations on both sides.

## Repository layout (target, not yet scaffolded)

```
translachat/
├── docs/
│   ├── PRD.md
│   ├── FORGE_SPEC.md
│   └── ROADMAP.md
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── ws/               # WebSocket handlers
│   │   ├── services/
│   │   │   ├── engine_client.py
│   │   │   ├── forge_client.py
│   │   │   ├── translation_fanout.py
│   │   │   ├── rag.py
│   │   │   └── persistence.py
│   │   ├── models/           # SQLAlchemy
│   │   ├── schemas/          # Pydantic + WS protocol
│   │   └── api/              # HTTP endpoints
│   └── tests/
├── frontend/
│   ├── src/
│   │   ├── App.tsx
│   │   ├── lib/
│   │   │   ├── api.ts
│   │   │   ├── ws.ts
│   │   │   └── crdt.ts
│   │   ├── pages/
│   │   ├── components/
│   │   │   ├── chat/
│   │   │   ├── doc/
│   │   │   └── voice/
│   │   └── state/
│   └── package.json
├── shared/
│   └── protocol.ts            # WS message shapes
├── docker-compose.yml         # backend, postgres, optional: engine, forge
├── docker/
│   └── init-db.sql
├── .github/
│   └── workflows/
├── CLAUDE.md
├── LICENSE
└── README.md
```
