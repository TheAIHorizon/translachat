# TranslaChat — backend test-suite log

## 2026-10-18 — Check the WebSocket protocol is consistent (t_04111280)

Compared `shared/protocol.ts` (TS) against `backend/app/schemas/ws.py` field by
field and wrote `docs/hermes/PROTOCOL_CHECK.md`. Ground-truth source of truth is
ws.py's `Envelope.type` Literal (12 server->client frame tags). `protocol.ts`'s
`ServerToClient` union models only 9 — it is missing `document`,
`block_translation`, `block_updated`, which the server genuinely emits via
`api/documents.py` (`broadcast_document`, `broadcast_block_translation`,
`broadcast_block_updated`). Fixed by mirroring all 3 in protocol.ts, plus the
optional `error.code` and `hello.room_token` fields. Added
`backend/tests/test_protocol_drift.py` (parses both files and asserts the type
sets match) so future drift fails loudly. Full suite stays green.

Verified end-to-end (2026-10-19): `pytest backend/tests/test_protocol_drift.py
backend/tests/test_schemas_ws.py` → 26 passed. `shared/protocol.ts`
`ServerToClient` now declares all 12 ws.py tags; braces/parens balanced. The
frontend `node_modules` is not installed on this host, so `npx tsc --noEmit`
could not run as the first gate — the TS additions are standard union /
intersection / optional-property syntax only.

## 2026-10-18 — Make the backend unit tests run (t_3982b05b)

Set up a Python environment in `backend/` and got `pytest tests/ -v` running
from `backend/`, then handled the `_smoke_*` files so the suite runs offline.

### What was done
- Created `backend/.venv` (Python 3.13 — 3.11 is not installed on this host;
  3.13 is the closest). Installed `backend/requirements.txt` (incl. the
  `sanctum-engine-client` git dependency, built to a wheel) plus `pytest`.
  Command line for reference:
  `backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt && \`
  `backend/.venv/Scripts/python.exe -m pip install pytest`
- Added `backend/pyproject.toml` with `[tool.pytest.ini_options]`:
  - `python_files = ["test_*.py", "_smoke_*.py"]` — so the underscore-prefixed
    smoke suites are collected.
  - `python_functions = ["test_*", "main", "client", "run_member"]` — the smoke
    suites' entry points aren't `test_*`-prefixed, so this is what actually
    collects them (the missing piece — see finding below).
  - Registered the `live` marker.
- Added `backend/tests/conftest.py`: tags the `_smoke_*` suites as `live` and
  skips them offline unless `TRANSLACHAT_LIVE_URL` is set (a live backend would
  be configured there to run the full stack).
- Marked the 5 smoke modules (`_smoke_local`, `_smoke_persist`,
  `_smoke_translate`, `_smoke_ws`, `_smoke_ws_dev_proxy`) with
  `pytestmark = pytest.mark.live`, so they are collected and skipped offline.

### Finding (test infrastructure only — no app behaviour changed)
The `_smoke_*` files were not being collected because pytest's default
`python_functions` only matches `test_*`, and the smoke suites use `main` /
`client` / `run_member` as their entry points. Adding `python_functions` to the
pyproject config is what makes them collect as items.

### Exact results
`cd backend && .venv/Scripts/python.exe -m pytest tests/ -v`
```
21 passed, 9 skipped in ~0.6s
```
- 21 passed: `test_lang_detect.py` (10) + `test_text_clean.py` (11). Both are
  pure-function unit tests and pass fully offline.
- 9 skipped: the 5 `_smoke_*` modules (`main`, `client`, `run_member` entry
  points), skipped with reason "requires a live backend server (set
  TRANSLACHAT_LIVE_URL to run the _smoke_*.py suites)".

### Left to do
- The 9 skipped smoke items exercise the full stack (Postgres, the Sanctum
  Engine, Vite dev proxy). They can be run live by setting `TRANSLACHAT_LIVE_URL`
  to a running backend. Not exercised here, per the offline constraint.
- `REVIEW.md` (a full-stack review by a prior run, t_ea05d920) is still untracked
  on this branch; not touched by this task.

## Task 3 — salvaged (owner's assistant)
Task 3 timed out twice without committing. Salvaged state: 91 passed, 9 skipped (live only),
7 xfailed, 0 failing (`cd backend && .venv/Scripts/python -m pytest tests/ -q`). Details in FOLLOW_UPS.md.

## 2026-10-18 — Type-check the frontend (t_adb1f41a)

Ran the frontend type-check per the task. `node_modules` was not installed on this host;
installed it with `npm ci` (154 packages, TypeScript 5.9.3), then ran `npx tsc --noEmit`.

### Before / after counts
- Baseline `npx tsc --noEmit` (after `npm ci`): **0 type errors**.
- After (no fixes needed, see below): **0 type errors**.

The check is real, not a skip: `--listFilesOnly` compiles all 15 frontend source files —
`App.tsx`, `components/chat/{Composer,MessageBubble,ModelsBar,PersistModal,UnlockModal}.tsx`,
`components/doc/DocPane.tsx`, `lib/{api,identity,protocol,ws}.ts`, `main.tsx`,
`pages/{Chat,RoomEntry}.tsx`, `state/store.ts` — plus React/DOM/ES libs. Exit code 0, no
error output. `strict` is on in `frontend/tsconfig.json`.

### Files needing a fix: none
The frontend already type-checks cleanly; there are no type errors to fix. The two protected
files on the type-check boundary — `frontend/src/components/doc/DocPane.tsx` and
`frontend/src/pages/Chat.tsx` — compile cleanly too (they are in the 15-file set). No type
errors remain to push onto the FOLLOW_UPS list.

### Left to do
None for type-checking. Next task (t_56ac531e, parent of the run) picks up from a green frontend.
