# TranslaChat — Product Requirements

**Status:** Draft v0.1 — awaiting approval
**Owner:** lafintiger
**Part of:** Sanctum Suite
**Last updated:** 2026-04-19

---

## 1. Overview

TranslaChat is a two-person, browser-based, translated chat application that grows into a collaborative bilingual document workspace. Two people type in their own languages and each sees the other's messages rendered in their preferred language — with the option to compare translations from multiple local models side-by-side.

Later phases add: opt-in persistence, collaborative bilingual document editing with RAG-grounded chat, image/vision ingestion, and real-time voice translation.

TranslaChat is a member of the **Sanctum Suite**. It uses open-source local models for safety, privacy, and consistency, via two shared services:
- **Sanctum Engine** — the suite's LLM service (wraps Ollama, handles retries, JSON repair, capability-based model routing).
- **Sanctum Forge** — a new Sanctum service for document conversion (any format ↔ markdown). See `FORGE_SPEC.md`.

---

## 2. Goals

- Let any two people talk to each other in real time, in different languages, without configuring anything beyond "type here, I want to read in X."
- Make it easy for a learner to compare how different translation models handle the same sentence.
- Let participants collaborate on a shared document in their own languages, with live bilingual updates.
- Keep conversations and documents private by default: no accounts, no analytics, ephemeral unless explicitly saved.
- Fit cleanly into the Sanctum Suite's architectural conventions so any future Sanctum app benefits from Forge/Engine.

## 3. Non-goals

- No user accounts, email, or OAuth in v1. Persistence uses a per-room passphrase.
- No cloud / frontier models by default. (BYO-OpenAI-key can be a future opt-in.)
- No group chats (>2 participants) in v1. Architected so it can be added later without a rewrite.
- No video calling.
- No monetization / paid tiers baked into v1.
- No content moderation layer in v1 — this is a private-conversation tool, not a public forum.

---

## 4. Target users

| Persona | Why they use it |
|---|---|
| **Bilingual couple / family** | Intimate conversations where both partners want to express themselves natively. |
| **Language learner + native speaker** | Learner compares translation models, studies phrasing, practices in writing. |
| **International collaborator** | Two co-workers drafting a spec, resume, grant, or paper together — each contributing in their own language. |
| **Traveler (later, with voice)** | Face-to-face conversations via phone held between two people. |
| **ESL teacher + student** | Structured bilingual document discussion with highlight-to-chat edits. |

---

## 5. Success criteria

Measurable targets for v1 (text chat + basic doc workspace):

| Metric | Target |
|---|---|
| p50 translation latency (fast model) | ≤ 3 s |
| p95 translation latency | ≤ 10 s |
| Time from `https://…/` to first message sent | ≤ 30 s |
| 2-person text-chat message delivery | ≥ 99 % |
| Bilingual block edit → other-user-visible | ≤ 10 s median |
| Doc import (up to 20 pages, non-OCR) | ≤ 15 s |
| Daily idle server memory per active room | ≤ 50 MB |

---

## 6. Suite architecture

```
┌─────────────────────────────────────────────────────────┐
│                   Browser (React 19 + TS)                │
│   chat pane  │  doc pane (Monaco + Yjs CRDT)  │  voice   │
└───────────────────┬─────────────────────────────────────┘
                    │ WebSocket (rooms) + HTTP
┌───────────────────▼─────────────────────────────────────┐
│             TranslaChat backend (FastAPI)                │
│   rooms │ messages │ translations fanout │ RAG retriever │
└──────────┬────────────────────────────────┬─────────────┘
           │                                │
  ┌────────▼─────────┐            ┌─────────▼────────────┐
  │   Sanctum Engine │            │    Sanctum Forge      │
  │   (port 8100)    │            │    (port 8200)        │
  │ translate/embed/ │            │ import any doc → md  │
  │ reason/ocr/stt   │            │ export md → any       │
  └────────┬─────────┘            └──────────────────────┘
           │
  ┌────────▼─────────┐
  │     Ollama       │
  │  (local models)  │
  └──────────────────┘

           ┌──────────────────────────┐
           │ Postgres + pgvector       │
           │ rooms, messages, docs,    │
           │ embeddings                │
           └──────────────────────────┘
```

**Key decisions:**
- **Everything LLM-shaped goes through Sanctum Engine.** No direct Ollama calls from TranslaChat.
- **Everything document-shaped goes through Sanctum Forge.** TranslaChat never parses PDFs/DOCX itself.
- **One Engine per machine** for v1. Multi-engine (per-user self-host) deferred.
- **Hosted default**, because most users don't have the GPU to run models locally. Self-host recipe provided.

---

## 7. Product scope by phase

Each phase must be shippable on its own and testable before the next begins.

### v0 — Foundation rewrite (MVP)
Replicates the current Heroku app on proper footing.
- React 19 + TS + Vite + Tailwind front.
- FastAPI backend, WebSocket rooms, docker-compose.
- Auto-detect source language (script-based).
- Per-peer target language preference with sender-side fallback.
- Multi-model side-by-side translations with per-model toggles and retry.
- Message history replay on reconnect.
- Typing indicator, timestamps, elapsed-time counters, pending placeholders.
- Auto-reconnect with exponential backoff.
- Stable per-browser user_id; sender's messages always right-aligned.
- All LLM calls through Sanctum Engine (task capability `translation`).
- Ephemeral rooms; clear-chat-for-everyone button.

### v1 — Persistence
- Opt-in per room: "Keep this conversation".
- Passphrase unlocks the room from any browser (no account).
- Persistent storage in Postgres.
- Explicit delete-room action (hard delete, no soft/tombstone).
- Export chat as `.md` or `.json`.
- Clear-chat respects persistence setting.

### v2 — Documents (read-only)
- Drag-drop any supported file (PDF, DOCX, HTML, TXT, MD, EPUB, PPTX, ODT, RTF).
- Forge converts to canonical markdown.
- Both participants see a shared doc pane alongside chat.
- Read-only rendering; Monaco editor in preview mode.
- Toggle: "view in original language" vs "view translated".
- Each user's view is translated to their own reading language on demand (block-level).

### v3 — Collaborative bilingual editing
- Monaco + Yjs CRDT.
- Block-level authoring language tracking: every paragraph/list-item/heading has an `auth_lang` field.
- Edits in any language update that block's `auth_lang` + canonical text.
- Other users' views get a translated cache for that block; re-translates only on change.
- Cursors and selections visible per user, color-coded.
- Undo/redo per user.
- Conflict-free concurrent editing (CRDT).
- Quick "Revert block to original language" action.

### v4 — RAG-grounded chat
- Forge emits structured blocks with embeddings.
- Backend embeds each block via Engine (`nomic-embed-text`).
- Chat messages that appear to reference the doc (`/ask` prefix or auto-detected references) retrieve top-k relevant blocks and pass them to the translation model as context.
- Answers cite the block IDs they draw from; clicking a citation scrolls + highlights in the doc pane.

### v5 — Highlight-to-chat edits
- Select text in the doc pane → "Discuss selection" button appears.
- Selection becomes an inline reference in the chat composer.
- Chat natural language edit requests ("make this longer", "reference §3 here", "tighten this paragraph") parse to structured edit actions.
- Proposed edits render as a diff preview in the doc pane.
- Accept / reject / modify per proposal; cross-user approval for the other participant's proposed edits.
- All proposals recorded in the chat as auditable actions.

### v6 — Voice I/O (push-to-talk)
- Whisper STT (via Engine or dedicated worker) transcribes user audio.
- Piper TTS (or equivalent) speaks incoming translated messages aloud.
- Per-user toggles for auto-transcribe and auto-speak.
- Still message-oriented: hit mic, speak, release, transcription + translation happens.

### v7 — Near-real-time voice translation
- Streaming STT (Whisper streaming).
- Chunked translation (send partial transcripts through Engine).
- Streaming TTS of the translation.
- Latency target: ≤ 3 s from end-of-utterance to other user hearing translated audio.

### Beyond v7 (tentative, not scoped)
- Group rooms (>2 participants).
- Vision/image input in chat (photo → OCR via Forge + translation).
- Phone-optimized layout polish.
- Mobile apps (Tauri or native).
- BYO-key frontier models toggle.

---

## 8. UX flows

### 8.1 Join a room (v0)
1. User visits `https://translachat.example/`.
2. Picks a name. Enters a room code (or clicks "random"). Optionally picks "I want to read in: X" and translation models (defaults reasonable).
3. Clicks **Enter**. URL updates to `?room=<code>`.
4. Lands in chat. If alone, banner: "Share this link." If a peer is present, pill shows `Queen reads Chinese (auto)`.

### 8.2 Send a message (v0)
1. User types → typing indicator fires on peer's screen.
2. On send: original appears on both sides (right for sender, left for receiver).
3. Pending translation row appears on both sides with elapsed-time counter.
4. Translations resolve one by one; sender sees what peer sees, for every enabled model.
5. Retry button on empty/errored translations.

### 8.3 Save & return to a room (v1)
1. In sidebar: "Keep this conversation" toggle → prompts for a passphrase.
2. On next visit, same URL → modal: "This room is saved. Enter passphrase to unlock."
3. Full history replays. Peer's presence may or may not be restored depending on their action.

### 8.4 Import a document (v2)
1. User drops `notes.pdf` into the chat or clicks the doc icon.
2. Backend → Forge `/import` → canonical markdown with block IDs.
3. Doc pane slides in from the right (desktop) or becomes a bottom tab (mobile).
4. Both users see the doc. Each sees it in their own reading language (translated on demand, cached).

### 8.5 Edit the document bilingually (v3)
1. User A (English) edits a paragraph → block's `auth_lang = en`, canonical updates.
2. User B (Chinese) sees the same paragraph re-translate to Chinese within ~5 s.
3. User B edits a different paragraph in Chinese → that block's `auth_lang = zh-Hant`, User A sees it re-translate to English.
4. Export: pick target language → Forge renders everything in that language to DOCX / PDF / MD.

### 8.6 Highlight-to-chat edit (v5)
1. User A selects a paragraph in the doc pane.
2. Clicks "Discuss" → composer shows `[§ selected block]`.
3. Types: "make this two sentences shorter".
4. Model proposes a rewrite → inline diff in doc pane.
5. User A accepts → canonical updates → User B sees re-translated.

---

## 9. Data model (v1 scope)

```
Room
  id (room code, lowercase, unique)
  passphrase_hash (nullable)          -- null = ephemeral
  persistent (bool)
  created_at, updated_at
  cleared_at (nullable)

Message
  id, room_id, user_uid, author_name
  text                                -- as typed
  source_lang                         -- auto-detected or declared
  ts
  translations: { model_key: { text, target_lang, error? } }

Document (v2+)
  id, room_id, filename, mime, original_lang
  canonical_md                        -- working copy
  blocks: [Block]
  created_at, updated_at

Block (v3+)
  id, document_id, order, kind (p, h1, li, code…)
  auth_lang                           -- whoever last edited
  canonical_text
  translations: { lang_code: { text, model_key, ts } }
  embedding: vector                   -- for v4 RAG

User (browser-local only, no DB table)
  uid (localStorage)
  name (localStorage)
  per-room settings (models, reading lang, persistence enabled)
```

All identifiers are UUIDs where not specified. Passphrases are stored as `argon2id` hashes. No plaintext.

---

## 10. Model strategy

Capability-based routing via Sanctum Engine. App requests a capability; Engine picks the best available model.

| Capability | Preferred models | Fallback |
|---|---|---|
| `translation` | `translategemma:27b-it-q8_0`, `translategemma:27b-it-fp16` | any `gemma` model, then any reasoning model |
| `embedding` | `nomic-embed-text` | **required** — hard dependency |
| `reasoning` (edit intent, RAG synthesis) | `qwen3:8b`, `gemma4:31b-it-q8_0` | any Ollama model |
| `vision` (v6+, images) | `deepseek-ocr`, `glm-ocr`, `llava` | — |
| `ocr` | `deepseek-ocr` | Tesseract in Forge |
| `stt` (v6+) | Whisper (faster-whisper or whisper.cpp) | — |
| `tts` (v6+) | Piper | — |

Multi-model comparison in the translation pane is first-class: user picks 1–N models, each produces its own row with its own retry/toggle/target-label.

---

## 11. Non-functional requirements

- **Privacy.** No analytics, no telemetry, no third-party scripts on the page. Only WSS to our backend.
- **Offline-capable (nice-to-have v1).** If user self-hosts Engine + Forge, the app works fully offline on LAN.
- **Accessible.** WCAG AA for color contrast and focus states. Screen-reader labels on all interactive elements.
- **Internationalized UI.** App chrome itself translates to the user's reading language (English, Chinese, Spanish, French, Japanese at minimum).
- **Open source.** MIT or Apache-2.0 license. Repo public.
- **Reliability.** WebSocket keep-alive (server ping 15s, client heartbeat 20s). Infinite reconnect with exponential backoff.
- **Moderation.** Out of scope for v1. Rooms are private; we trust participants. Abuse report/delete to be revisited if we grow.

---

## 12. Dependencies on Sanctum Suite

| Dependency | Purpose | Without it… |
|---|---|---|
| **Sanctum Engine** | All LLM translation, embedding, reasoning, vision, STT | App cannot translate. Hard dependency. |
| **Sanctum Forge** | Document import/export across formats, OCR | Chat still works; doc features (v2+) disabled. |
| **Ollama** | Model runtime under Engine | Engine cannot serve; app degrades to "no translation available". |
| **Postgres + pgvector** | Persistence (v1+), embeddings (v4+) | Ephemeral-only mode still works in v0. |

---

## 13. Open questions (to resolve before implementation)

1. **Does v2 support image input in the chat pane** (drop a photo of a sign, get it OCR'd + translated), or is that deferred until the vision pass? Proposed: defer to v6 with voice, since both need similar STT/vision plumbing.
2. **Bilingual editing for code blocks** — do we translate comments and leave code alone, or leave code blocks untouched entirely? Proposed: untouched. Code blocks pass through verbatim.
3. **Diff granularity in v5** — block-level diffs, or line/sentence-level? Proposed: block-level in v5, line-level as a v5.5 polish.
4. **Export parity** — v2's export: do we support round-trip (PDF in → PDF out with same formatting)? Forge is a new service; round-trip fidelity is hard. Proposed: v2 exports to MD and HTML only; richer formats follow Forge maturity.
5. **Rate limits on hosted version** — open-source and free-to-use means risk of abuse. Proposed: per-IP rate limit on room creation (e.g. 5 rooms/hour/IP) and per-room model-call rate (e.g. 60/min/room). No user identification beyond IP in v1.
6. **Self-host packaging** — docker-compose + a single README, or a one-liner installer? Proposed: docker-compose matching ACH style; that's what the target audience uses.

---

## 14. Risks

- **Bilingual live editing is novel.** Block-level approach is tractable but untested at scale. Mitigation: v2 is read-only, so we get real doc UX in users' hands before attempting v3.
- **Translation quality varies by model.** Tiny/fast models can garble idioms. Mitigation: always keep the original visible; users can toggle models per-message; retry button.
- **Hosting GPU cost.** Serving translation at p50 ≤ 3s for arbitrary load requires GPU. Mitigation: start with CPU-friendly models (`translategemma:4b-it-q4_k_m` if published, else `gemma3:4b`); scale only if usage demands.
- **Voice latency gap vs Google/Microsoft.** Open-source STT+TTS is 2× slower. Mitigation: set expectations clearly — "near-real-time" not "zero-latency"; push-to-talk MVP before streaming.
- **Model availability drift.** Users self-hosting may lack `translategemma`. Mitigation: Engine's capability routing falls back; UI displays which model was actually used.
- **Abuse of free hosted tier.** Open tool + free hosting = risk. Mitigation: rate limits; take hosted offline if abused; self-host is the escape valve.

---

## 15. Glossary

- **Block** — the atomic unit of a document (paragraph, heading, list item, code block). Each has its own authoring language and translation cache.
- **auth_lang** — authoring language: whatever language a block was last edited in. Determines canonical text; all other languages are derived via translation.
- **Capability** — a Sanctum Engine concept. `translation`, `reasoning`, `embedding`, `vision`, `ocr`, `stt`, `tts`. Apps request capability; Engine picks model.
- **Forge** — Sanctum Forge, the document conversion service. See `FORGE_SPEC.md`.
- **Engine** — Sanctum Engine, the LLM service. Documented in ACH's `docs/PHASE0_SPEC.md`.
- **Room** — a conversation between two users, identified by a code. May be ephemeral or persistent (passphrase-gated).
- **Sanctum Suite** — the family of open-source local-AI apps under [TheAIHorizon](https://github.com/TheAIHorizon): Consilium, SanctumWriter, SanctumWriterPro, Sanctum Analyst (ACH), and now TranslaChat + Sanctum Forge.
