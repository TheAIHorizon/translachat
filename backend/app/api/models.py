"""Expose the model registry and sensible defaults to the frontend."""
from __future__ import annotations

from fastapi import APIRouter

from ..services.models_registry import default_model_keys, list_models_public

router = APIRouter(tags=["models"], prefix="/api")


@router.get("/models")
async def models() -> dict:
    return {
        "models": list_models_public(),
        "defaults": default_model_keys(),
    }
