"""HTTP client for Sanctum Engine (the primary, PRD-mandated path).

Mirrors the ACH pattern at backend/app/services/engine_client.py — we post to
`/task` with `task_type="generate_text"` and `model_preference="translation"`.

If a specific model is provided, we pass it as an override so the UI's
"multi-model compare" can pin a translation to a named model via Engine.
"""
from __future__ import annotations

import logging
import time

import httpx

from ..config import settings

logger = logging.getLogger(__name__)

_TIMEOUT = httpx.Timeout(
    connect=settings.translation_connect_timeout,
    read=settings.translation_read_timeout,
    write=30.0,
    pool=60.0,
)


async def engine_health() -> bool:
    """Is the Engine reachable?"""
    if not settings.engine_enabled:
        return False
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{settings.engine_url}/health")
            return resp.status_code == 200
    except Exception:
        return False


async def translate(
    text: str,
    source_lang_label: str,
    target_lang_label: str,
    model: str | None = None,
) -> tuple[str, int]:
    """Translate via Engine. Returns (translated_text, latency_ms)."""
    system_prompt = (
        f"Translate the following text from {source_lang_label} to {target_lang_label}. "
        f"Output ONLY the translation — no commentary, no quotes, no language labels."
    )

    payload: dict = {
        "task_type": "generate_text",
        "model_preference": "translation",
        "system_prompt": system_prompt,
        "user_prompt": text,
        "max_retries": 2,
    }
    if model:
        payload["model"] = model

    started = time.time()
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        resp = await client.post(f"{settings.engine_url}/task", json=payload)
        resp.raise_for_status()
        data = resp.json()
    latency_ms = int((time.time() - started) * 1000)

    if data.get("status") != "success":
        err = data.get("error", {})
        raise RuntimeError(
            f"Engine translate failed: {err.get('code', 'UNKNOWN')}: {err.get('message', '')}"
        )
    return data["result"], latency_ms
