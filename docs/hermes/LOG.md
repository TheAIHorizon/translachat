# TranslaChat — backend test-suite log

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
