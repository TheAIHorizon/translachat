"""Pydantic WebSocket message-shape tests.

These pin the wire contract that is mirrored in the frontend
`shared/protocol.ts`. They assert the *shape* and *default* behaviour of the
client->server and server->client models, plus the ``Envelope`` type union
that every WS frame is tagged with.

No network, no DB — pure schema validation.
"""
import pytest
from pydantic import ValidationError

from app.schemas.ws import (
    ClientHello,
    ClientMessage,
    ClientTyping,
    ClientClear,
    ClientSetModels,
    Envelope,
    Message,
    Peer,
    Translation,
)


# ─── Client -> Server ───────────────────────────────────────────────

def test_client_hello_defaults():
    """A hello only needs a uid + name; the rest carry sensible defaults."""
    hello = ClientHello(user_uid="u1", name="Alice")
    assert hello.user_uid == "u1"
    assert hello.name == "Alice"
    assert hello.reading_lang == "English"          # default reading target
    assert hello.model_keys == []                   # empty list by default
    assert hello.room_token is None                 # ephemeral room, no token yet


def test_client_hello_explicit_values_roundtrip():
    hello = ClientHello(
        user_uid="u1", name="Alice", reading_lang="Spanish",
        model_keys=["aya-expanse-local", "gemma4-coyote"], room_token="tok-123",
    )
    dumped = hello.model_dump()
    restored = ClientHello.model_validate(dumped)
    assert restored == hello
    assert restored.reading_lang == "Spanish"
    assert restored.model_keys == ["aya-expanse-local", "gemma4-coyote"]
    assert restored.room_token == "tok-123"


def test_client_message_requires_fields():
    msg = ClientMessage(text="Hello", client_msg_id="abc")
    assert msg.text == "Hello" and msg.client_msg_id == "abc"
    # Every required field is, in fact, required.
    with pytest.raises(ValidationError):
        ClientMessage(client_msg_id="abc")


def test_client_set_models_and_typing_shapes():
    sm = ClientSetModels(model_keys=["a", "b"])
    assert sm.model_dump() == {"model_keys": ["a", "b"]}
    typing = ClientTyping(is_typing=True)
    assert typing.model_dump() == {"is_typing": True}


def test_client_clear_is_empty():
    # Server acks a clear with a payload; an empty client model round-trips.
    assert ClientClear().model_dump() == {}


# ─── Server -> Client ───────────────────────────────────────────────

def test_translation_defaults():
    """model_key/model_label/target_lang are the required identity fields;
    text/error/latency_ms/pending carry the resolved-row defaults."""
    tr = Translation(model_key="k1", model_label="L", target_lang="es")
    assert tr.model_key == "k1"
    assert tr.model_label == "L"
    assert tr.target_lang == "es"
    assert tr.text == ""            # nothing translated yet
    assert tr.error is None
    assert tr.latency_ms is None
    assert tr.pending is False


def test_translation_pending_placeholder():
    """The UI seeds pending rows (spinner) before a translation resolves."""
    pending = Translation(model_key="k1", model_label="L", target_lang="es", pending=True)
    assert pending.pending is True
    assert pending.text == ""  # nothing resolved yet


def test_peer_full_roundtrip():
    peer = Peer(user_uid="u2", name="Bob", reading_lang="Chinese", online=True)
    assert peer.model_dump() == {
        "user_uid": "u2", "name": "Bob", "reading_lang": "Chinese", "online": True,
    }


def test_message_full_roundtrip_and_dump():
    msg = Message(
        id="m1", room_id="r", user_uid="u1", author_name="Alice",
        text="Hola", source_lang="es", ts=1_700_000_000.0,
        translations={"en": [
            Translation(model_key="k", model_label="L", text="Hello", target_lang="en", latency_ms=120),
        ]},
    )
    dumped = msg.model_dump()
    restored = Message.model_validate(dumped)
    assert restored == msg
    # ts survives as a unix float; the nested translation list is intact.
    assert restored.translations["en"][0].text == "Hello"
    assert restored.translations["en"][0].latency_ms == 120


def test_message_translations_default_empty():
    msg = Message(id="m", room_id="r", user_uid="u", author_name="A",
                  text="x", source_lang="en", ts=1.0)
    assert msg.translations == {}  # default_factory


# ─── Envelope union ─────────────────────────────────────────────────

# Every string in the Literal union is a valid envelope type.
VALID_TYPES = [
    "hello_ack", "peer", "message", "translation", "typing",
    "history", "cleared", "error", "pong",
    "document", "block_translation", "block_updated",
]


@pytest.mark.parametrize("etype", VALID_TYPES)
def test_envelope_accepts_all_literal_types(etype):
    env = Envelope(type=etype, data={"x": 1})
    assert env.type == etype
    # Re-parsing the dumped envelope is a stable round trip (mirrors the wire).
    assert Envelope.model_validate(env.model_dump()) == env


def test_envelope_rejects_unknown_type():
    with pytest.raises(ValidationError):
        Envelope(type="not-a-real-type", data={})


def test_envelope_wraps_real_translation_payload():
    """A realistic server->client 'translation' frame round-trips through the
    Envelope (data is an opaque payload carrying a resolved Translation)."""
    tr = Translation(model_key="k", model_label="L", text="你好", target_lang="zh", latency_ms=99)
    frame = Envelope(type="translation", data={"message_id": "m1", "target_lang": "zh", "translation": tr.model_dump()})
    restored = Envelope.model_validate(frame.model_dump())
    assert restored.type == "translation"
    assert restored.data["translation"]["text"] == "你好"
    assert restored.data["translation"]["latency_ms"] == 99
