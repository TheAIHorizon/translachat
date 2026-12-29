"""Forge runtime configuration (env-driven)."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class ForgeConfig:
    # Ollama endpoint Forge talks to for vision/OCR. When running in compose,
    # we reach the host's Ollama via host.docker.internal.
    ollama_url: str = os.environ.get("FORGE_OLLAMA_URL", "http://host.docker.internal:11434")
    # Preferred vision model for image → markdown OCR. Fallbacks are tried in order.
    ocr_models: tuple[str, ...] = tuple(
        m.strip()
        for m in os.environ.get(
            "FORGE_OCR_MODELS",
            "qwen3-vl:8b,deepseek-ocr:latest,granite3.2-vision:latest",
        ).split(",")
        if m.strip()
    )
    ocr_timeout: float = float(os.environ.get("FORGE_OCR_TIMEOUT", "180"))


config = ForgeConfig()
