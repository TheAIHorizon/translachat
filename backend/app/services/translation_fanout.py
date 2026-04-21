"""Translation fanout: dispatch a source message to every selected model,
in parallel, producing one translation per (model, target_lang) pair.

Contract:
  translate_for_targets(text, source_lang_label, targets)
    → yields (target_lang, model_key, Translation) as each call resolves.

Each call runs concurrently in its own task; the caller iterates on the
resulting async queue so partial results can be streamed to the WebSocket
client as soon as they're ready.
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator

from ..schemas.ws import Translation
from . import engine_client, ollama_client, openai_client
from .lang_detect import lang_label
from .models_registry import BY_KEY, ModelSpec

logger = logging.getLogger(__name__)


async def _call_one(
    spec: ModelSpec,
    text: str,
    source_lang_label: str,
    target_lang_label: str,
) -> Translation:
    try:
        if spec.provider == "engine":
            translated, latency = await engine_client.translate(
                text, source_lang_label, target_lang_label, model=spec.model or None,
            )
        elif spec.provider == "ollama":
            translated, latency = await ollama_client.translate(
                text, source_lang_label, target_lang_label, model=spec.model,
            )
        elif spec.provider == "openai":
            translated, latency = await openai_client.translate(
                text, source_lang_label, target_lang_label, model=spec.model,
            )
        else:
            raise RuntimeError(f"unknown provider: {spec.provider}")
        return Translation(
            model_key=spec.key,
            model_label=spec.label,
            text=translated,
            target_lang=target_lang_label,
            latency_ms=latency,
        )
    except Exception as exc:
        logger.warning("translation failed key=%s target=%s: %s", spec.key, target_lang_label, exc)
        return Translation(
            model_key=spec.key,
            model_label=spec.label,
            text="",
            target_lang=target_lang_label,
            error=str(exc)[:300],
        )


async def translate_for_targets(
    text: str,
    source_lang: str,
    targets: list[tuple[str, list[str]]],  # [(target_lang_code_or_label, [model_key,...]), ...]
) -> AsyncIterator[tuple[str, Translation]]:
    """Stream (target_lang, Translation) pairs as each call resolves."""
    source_label = lang_label(source_lang)

    queue: asyncio.Queue[tuple[str, Translation] | None] = asyncio.Queue()

    async def runner(target_lang: str, model_key: str) -> None:
        spec = BY_KEY.get(model_key)
        target_label = lang_label(target_lang)
        if spec is None:
            await queue.put((
                target_lang,
                Translation(
                    model_key=model_key,
                    model_label=model_key,
                    text="",
                    target_lang=target_label,
                    error=f"unknown model key: {model_key}",
                ),
            ))
            return
        result = await _call_one(spec, text, source_label, target_label)
        await queue.put((target_lang, result))

    tasks: list[asyncio.Task] = []
    count = 0
    for target_lang, model_keys in targets:
        for mk in model_keys:
            tasks.append(asyncio.create_task(runner(target_lang, mk)))
            count += 1

    async def sentinel() -> None:
        await asyncio.gather(*tasks, return_exceptions=True)
        await queue.put(None)

    asyncio.create_task(sentinel())

    received = 0
    while received < count:
        item = await queue.get()
        if item is None:
            break
        received += 1
        yield item


async def translate_one(
    text: str,
    source_lang: str,
    target_lang: str,
    model_key: str,
) -> Translation:
    """Retry path: translate one (text, target, model) tuple and return."""
    spec = BY_KEY.get(model_key)
    target_label = lang_label(target_lang)
    if spec is None:
        return Translation(
            model_key=model_key,
            model_label=model_key,
            text="",
            target_lang=target_label,
            error=f"unknown model key: {model_key}",
        )
    return await _call_one(spec, text, lang_label(source_lang), target_label)
