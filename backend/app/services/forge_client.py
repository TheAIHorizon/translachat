"""HTTP client for Sanctum Forge.

Minimal surface — v2 only imports. Export / OCR / detect come later.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import httpx

from ..config import settings

logger = logging.getLogger(__name__)


@dataclass
class ForgeImport:
    markdown: str
    blocks: list[dict[str, Any]]
    metadata: dict[str, Any]
    stats: dict[str, Any]


async def forge_health() -> bool:
    if not settings.forge_enabled:
        return False
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{settings.forge_url}/health")
            return resp.status_code == 200
    except Exception:
        return False


async def import_file(filename: str, mime: str | None, raw: bytes) -> ForgeImport:
    timeout = httpx.Timeout(
        connect=10.0,
        read=settings.forge_upload_timeout,
        write=30.0,
        pool=60.0,
    )
    async with httpx.AsyncClient(timeout=timeout) as client:
        files = {"file": (filename, raw, mime or "application/octet-stream")}
        resp = await client.post(f"{settings.forge_url}/import", files=files)
        resp.raise_for_status()
        body = resp.json()
    if not body.get("ok"):
        err = body.get("error") or {}
        raise RuntimeError(f"Forge import failed: {err.get('code', 'UNKNOWN')}: {err.get('message', '')}")
    data = body["data"]
    return ForgeImport(
        markdown=data["markdown"],
        blocks=data["blocks"],
        metadata=data.get("metadata", {}) or {},
        stats=data.get("stats", {}) or {},
    )
