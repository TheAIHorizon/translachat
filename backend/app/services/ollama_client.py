"""Direct Ollama client — native `/api/chat` endpoint.

Used as a dev-friendly fallback and for multi-model compare against models
that are locally pulled. In production the preferred path is Engine, but for
a two-browser dev loop we want translation to work even when Engine is down.
"""
from __future__ import annotations

import logging
import time

import httpx

from ..config import settings
from .text_clean import clean_translation

logger = logging.getLogger(__name__)

_TIMEOUT = httpx.Timeout(
    connect=settings.translation_connect_timeout,
    read=settings.translation_read_timeout,
    write=30.0,
    pool=60.0,
)


async def ollama_health() -> bool:
    if not settings.ollama_enabled:
        return False
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{settings.ollama_url}/api/tags")
            return resp.status_code == 200
    except Exception:
        return False


async def translate(
    text: str,
    source_lang_label: str,
    target_lang_label: str,
    model: str,
) -> tuple[str, int]:
    """Translate via Ollama /api/chat. Returns (translated_text, latency_ms)."""
    system_prompt = (
        f"Translate the user's message from {source_lang_label} to {target_lang_label}. "
        f"Respond with the translation ONLY. No preamble. No trailing notes. No "
        f"parenthetical explanations. No quotation marks. No 'Note:' additions. "
        f"No mention of the source text or the translation process. Just the "
        f"translated text, nothing else."
    )
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": text},
        ],
        "stream": False,
        "options": {
            "temperature": 0.2,
            "num_ctx": 4096,
        },
    }

    started = time.time()
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        resp = await client.post(f"{settings.ollama_url}/api/chat", json=payload)
        resp.raise_for_status()
        data = resp.json()
    latency_ms = int((time.time() - started) * 1000)

    content = (data.get("message") or {}).get("content", "").strip()
    content = clean_translation(content)
    if not content:
        raise RuntimeError(f"Ollama {model} returned empty content")
    return content, latency_ms


# clean_translation() (text_clean.py) already strips the
# <think>...</think> block via its _THINK pattern, so this
# module-level helper is redundant and has been removed.
