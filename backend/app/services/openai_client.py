"""OpenAI-compatible client — used to reach CoyoteGPT / OpenWebUI.

CoyoteGPT exposes `/api/chat/completions` in the OpenAI chat format. Many of
the highest-quality translation models (e.g. translategemma 27B q8) are only
pulled there, so we route a subset of model keys through this client.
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


def _headers() -> dict[str, str]:
    h = {"Content-Type": "application/json"}
    if settings.openai_api_key:
        h["Authorization"] = f"Bearer {settings.openai_api_key}"
    return h


async def openai_health() -> bool:
    if not settings.openai_enabled:
        return False
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{settings.openai_base_url}/models", headers=_headers())
            return resp.status_code == 200
    except Exception:
        return False


async def translate(
    text: str,
    source_lang_label: str,
    target_lang_label: str,
    model: str,
) -> tuple[str, int]:
    """Translate via an OpenAI-compatible endpoint. Returns (text, latency_ms)."""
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
        "temperature": 0.2,
        "stream": False,
    }

    started = time.time()
    async with httpx.AsyncClient(timeout=_TIMEOUT) as client:
        resp = await client.post(
            f"{settings.openai_base_url}/chat/completions",
            headers=_headers(),
            json=payload,
        )
        resp.raise_for_status()
        data = resp.json()
    latency_ms = int((time.time() - started) * 1000)

    choices = data.get("choices") or []
    if not choices:
        raise RuntimeError(f"OpenAI-compat {model}: no choices in response")
    content = (choices[0].get("message") or {}).get("content", "").strip()
    content = clean_translation(content)
    if not content:
        raise RuntimeError(f"OpenAI-compat {model}: empty content")
    return content, latency_ms
