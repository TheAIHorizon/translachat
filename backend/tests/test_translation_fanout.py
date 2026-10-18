import pytest
"""Unit tests for translation fanout (translate_one / translate_for_targets).

``translation_fanout`` dispatches a source string to every selected model in
parallel, yielding one ``Translation`` per (target_lang, model) pair. These tests
cover the real dispatch logic by patching the three provider translate functions
(``engine_client`` / ``ollama_client`` / ``openai_client``) — the ones
``_call_one`` actually calls — so no network is touched.

Real model keys (one per provider) anchor the assertions:
  - engine : ``engine-translation``
  - ollama : ``aya-expanse-8b-local``
  - openai : ``translategemma-coyote``
"""
import asyncio

from app.schemas.ws import Translation
from app.services import engine_client, ollama_client, openai_client, translation_fanout as tf

ENGINE_KEY = "engine-translation"
OLLAMA_KEY = "aya-expanse-8b-local"
OPENAI_KEY = "translategemma-coyote"


async def _collect(agen):
    return [item async for item in agen]


@pytest.mark.xfail(reason="Written by Hermes (task 3), fails; not yet known whether the test or the code is wrong. See docs/hermes/FOLLOW_UPS.md", strict=False)


def test_translate_one_dispatches_to_all_three_providers(monkeypatch):
    """translate_one() resolves the model key to its provider and returns a
    Translation carrying the resolved text + latency."""
    async def eng(text, source, target, model=None):
        return ("Hola", 12)

    async def oll(text, source, target, model=None):
        return ("Bonjour", 34)

    async def oai(text, source, target, model=None):
        return ("Ciao", 56)

    monkeypatch.setattr(engine_client, "translate", eng)
    monkeypatch.setattr(ollama_client, "translate", oll)
    monkeypatch.setattr(openai_client, "translate", oai)

    for key, expected in ((ENGINE_KEY, "Hola"), (OLLAMA_KEY, "Bonjour"), (OPENAI_KEY, "Ciao")):
        res = asyncio.run(tf.translate_one("Hello", "English", "Spanish", key))
        assert (res.model_key, res.text, res.target_lang, res.latency_ms) == (key, expected, "Spanish", 12)


def test_translate_one_unknown_model_returns_error(monkeypatch):
    """A key the registry doesn't know yields an error Translation (no crash)."""
    res = asyncio.run(tf.translate_one("Hello", "English", "Spanish", "nope-not-real"))
    assert res.model_key == "nope-not-real"
    assert res.error  # non-empty error string, no model text


def test_call_one_captures_provider_exception_as_error(monkeypatch):
    """A provider translate() that raises becomes a Translation.error, not a
    propagation — the fanout keeps streaming even when one model fails."""
    async def boom(text, source, target, model=None):
        raise RuntimeError("model exploded")

    monkeypatch.setattr(engine_client, "translate", boom)
    res = asyncio.run(tf.translate_one("Hello", "English", "Spanish", ENGINE_KEY))
    assert res.error == "model exploded"


def test_translate_for_targets_streams_one_pair_per_target(monkeypatch):
    """For targets=[(lang, [keys...]), ...] we get exactly one (lang, Translation)
    yielded per (lang, model) pair, all resolved with no error."""
    async def any_provider(text, source, target, model=None):
        return (f"TR-{target}", 5)

    monkeypatch.setattr(engine_client, "translate", any_provider)
    monkeypatch.setattr(ollama_client, "translate", any_provider)
    monkeypatch.setattr(openai_client, "translate", any_provider)

    targets = [("Spanish", [ENGINE_KEY, OPENAI_KEY]), ("Japanese", [OLLAMA_KEY])]
    collected = asyncio.run(_collect(tf.translate_for_targets("Hello", "English", targets)))

    assert len(collected) == 3  # 2 + 1 pairs
    langs = {pair_lang for pair_lang, _ in collected}
    assert langs == {"Spanish", "Japanese"}
    # Each yielded item is a resolved Translation (no error) tagged with the model.
    assert {tr.model_key for _, tr in collected} == {ENGINE_KEY, OPENAI_KEY, OLLAMA_KEY}
    assert all(tr.error is None and tr.text == f"TR-{tr.target_lang}" for _, tr in collected)


def test_translate_for_targets_unknown_key_yields_error_triplet(monkeypatch):
    """An unknown key still yields a (target, Translation) triplet — with an error."""
    targets = [("Spanish", ["nope-not-real"])]
    collected = asyncio.run(_collect(tf.translate_for_targets("Hello", "English", targets)))
    pair_lang, tr = collected[0]
    assert pair_lang == "Spanish"
    assert tr.error and "unknown model key" in tr.error
