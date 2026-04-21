"""Health endpoints — reports which translation backends are reachable."""
from __future__ import annotations

import asyncio

from fastapi import APIRouter

from ..services import engine_client, forge_client, ollama_client, openai_client

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict:
    engine, ollama, openai, forge = await asyncio.gather(
        engine_client.engine_health(),
        ollama_client.ollama_health(),
        openai_client.openai_health(),
        forge_client.forge_health(),
    )
    return {
        "ok": True,
        "service": "translachat-backend",
        "version": "0.2.0",
        "backends": {
            "engine": engine,
            "ollama": ollama,
            "openai": openai,
            "forge": forge,
        },
    }
