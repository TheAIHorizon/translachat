"""TranslaChat-side wrapper over sanctum_engine_client.

TranslaChat used to ship its own copy of this module. Engine now lives in
its own repo at https://github.com/SanctumSuite/sanctum-engine, and every
app in the Sanctum Suite consumes it through the published client package.

This module re-exports the client functions with TranslaChat's settings
applied (engine_url, read timeout), so existing call sites — especially
translation_fanout.py and api/health.py — continue to work unchanged.
"""
from __future__ import annotations

import logging

from sanctum_engine_client import engine_client as _client

from ..config import settings

logger = logging.getLogger(__name__)


async def engine_health() -> bool:
    """Is Engine reachable? Honors settings.engine_enabled feature flag."""
    if not settings.engine_enabled:
        return False
    return await _client.engine_health(base_url=settings.engine_url)


async def translate(
    text: str,
    source_lang_label: str,
    target_lang_label: str,
    model: str | None = None,
) -> tuple[str, int]:
    """Translate `text` via Sanctum Engine. Returns (translated_text, latency_ms).

    Signature mirrors TranslaChat's previous in-tree engine_client.translate so
    translation_fanout.py's call sites didn't need to change.
    """
    return await _client.translate(
        text=text,
        source_lang_label=source_lang_label,
        target_lang_label=target_lang_label,
        model=model,
        base_url=settings.engine_url,
        read_timeout=settings.translation_read_timeout,
    )
