"""Registry of translation models the frontend can pick from.

Each entry has:
  - key: stable slug the UI uses
  - label: human-friendly name for the UI
  - provider: which backend handles the call ("engine" | "ollama" | "openai")
  - model: the provider-specific model identifier

Advertised to the UI via GET /api/models. The WebSocket translation_fanout
dispatches each model_key to the matching provider.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict


@dataclass(frozen=True)
class ModelSpec:
    key: str
    label: str
    provider: str  # "engine" | "ollama" | "openai"
    model: str


MODELS: list[ModelSpec] = [
    # Via coyotegpt (OpenAI-compatible) — the fast + reliable path
    ModelSpec(
        key="translategemma-coyote",
        label="TranslateGemma 27B · CoyoteGPT (q8)",
        provider="openai",
        model="translategemma:27b-it-q8_0",
    ),
    ModelSpec(
        key="gemma4-coyote",
        label="Gemma4 31B · CoyoteGPT",
        provider="openai",
        model="gemma4-31b",
    ),
    ModelSpec(
        key="qwen35-coyote",
        label="Qwen3.5 122B · CoyoteGPT",
        provider="openai",
        model="qwen3.5-122b",
    ),
    # Via local Ollama (direct) — fit-within-24GB options that load reliably.
    ModelSpec(
        key="aya-expanse-8b-local",
        label="Aya-Expanse 8B · local (best default)",
        provider="ollama",
        model="aya-expanse:8b",
    ),
    ModelSpec(
        key="aya-expanse-local",
        label="Aya-Expanse 32B · local (needs fresh Ollama)",
        provider="ollama",
        model="aya-expanse:32b-q4_K_M",
    ),
    ModelSpec(
        key="glm47-flash-local",
        label="GLM-4.7 Flash · local",
        provider="ollama",
        model="glm-4.7-flash:latest",
    ),
    ModelSpec(
        key="ministral14b-local",
        label="Ministral-3 14B · local",
        provider="ollama",
        model="ministral-3:14b",
    ),
    ModelSpec(
        key="qwen35-latest-local",
        label="Qwen3.5 8B · local (fast)",
        provider="ollama",
        model="qwen3.5:latest",
    ),
    ModelSpec(
        key="ministral3b-local",
        label="Ministral-3 3B · local (fastest)",
        provider="ollama",
        model="ministral-3:3b",
    ),
    # Heavier locals — keep them selectable, but they can fail to load on 24 GB VRAM
    # without `num_gpu` partial offload. The UI surfaces load errors via retry.
    ModelSpec(
        key="translategemma-local",
        label="TranslateGemma 27B · local (q4, needs Ollama fix)",
        provider="ollama",
        model="translategemma:27b-it-q4_K_M",
    ),
    ModelSpec(
        key="qwen35-27b-local",
        label="Qwen3.5 27B · local (large)",
        provider="ollama",
        model="qwen3.5:27b",
    ),
    # Via Sanctum Engine (capability-routed) — PRD primary when Engine is up
    ModelSpec(
        key="engine-translation",
        label="Sanctum Engine (capability: translation)",
        provider="engine",
        model="",
    ),
]


BY_KEY: dict[str, ModelSpec] = {m.key: m for m in MODELS}


def list_models_public() -> list[dict]:
    """Shape returned by GET /api/models."""
    return [asdict(m) for m in MODELS]


def default_model_keys() -> list[str]:
    """Models selected by default for a new room."""
    return ["aya-expanse-8b-local", "translategemma-coyote", "qwen35-latest-local"]
