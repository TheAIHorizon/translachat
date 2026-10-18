"""Unit tests for the model catalogue (models_registry).

Covers the three-way identity map (``MODEL_LABELS`` / ``BY_KEY`` /
``list_models_public``), the default model list, and the invariant that
every label has exactly one key and every provider/label/model combo is
unique — the shape that lets a client pick a model and the server map it
back by key.
"""
import pytest

from app.services.models_registry import (
    BY_KEY,
    MODELS,
    default_model_keys,
    list_models_public,
)


def test_by_key_matches_models():
    """BY_KEY and MODELS encode the same keys and share the same objects."""
    assert set(BY_KEY) == {m.key for m in MODELS}
    for spec in MODELS:
        assert BY_KEY[spec.key] is spec


def test_all_keys_present():
    """Every catalogue entry is reachable via BY_KEY (12 models, 12 keys)."""
    assert len(MODELS) == len(BY_KEY) == len(list_models_public()) == 12


@pytest.mark.parametrize("key", list(BY_KEY))
def test_by_key_entry_shape(key):
    """Each catalogued model exposes the four public fields and self-identifies."""
    entry = BY_KEY[key]
    assert entry.key == key
    assert entry.provider in {"engine", "ollama", "openai"}
    assert entry.label and isinstance(entry.label, str)
    # Engine models have no OpenAI/Ollama model id; the others do.
    if entry.provider == "engine":
        assert entry.model == ""
    else:
        assert entry.model  # non-empty model id


def test_provider_coverage_all_three_backends():
    providers = {m.provider for m in MODELS}
    assert providers == {"engine", "ollama", "openai"}


def test_label_and_model_columns_are_unique():
    """No two rows may share a label or a (provider, model) — the client
    relies on label uniqueness for its dropdown."""
    labels = [m.label for m in MODELS]
    combos = [(m.provider, m.model) for m in MODELS]
    assert len(set(labels)) == len(labels)
    assert len(set(combos)) == len(combos)


def test_list_models_public_shape_and_count():
    """The public view is the catalogue flattened to field dicts."""
    public = list_models_public()
    assert len(public) == 12
    assert all(set(d) == {"key", "label", "provider", "model"} for d in public)
    # Round-trip: each public entry's key is a BY_KEY key and re-resolves.
    public_keys = {entry["key"] for entry in public}
    assert public_keys == set(BY_KEY)
    for entry in public:
        assert BY_KEY[entry["key"]].key == entry["key"]


def test_default_keys_are_a_subset_of_known_keys():
    defaults = default_model_keys()
    known = set(BY_KEY)
    assert defaults  # non-empty
    assert set(defaults) <= known
    # The room defaults name the fast local, the coyote, and the 8B local.
    assert defaults == ["aya-expanse-8b-local", "translategemma-coyote", "qwen35-latest-local"]
