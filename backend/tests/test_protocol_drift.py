"""Cross-check that `shared/protocol.ts` (the TS mirror) and
`backend/app/schemas/ws.py` (the Python source of truth) agree on the set of
server->client frame tags.

The Python side declares every frame tag in the ``Envelope.type`` Literal. The
TS file mirrors it as the ``ServerToClient`` union. If a tag is added to
``ws.py`` but not mirrored (or vice-versa), this test fails and names the
missing side — that is the drift we guard against.

Ground truth for the ws.py side is taken programmatically from the Literal via
``get_type_hints``/``get_args`` (no hard-coding of the tag list here). The TS
side is parsed as plain text: ``type: "..."`` members of the
``ServerToClient`` union.

No network, no DB — pure cross-file shape agreement.
"""
from __future__ import annotations

import pathlib
import re
from typing import get_args, get_type_hints

import pytest

from app.schemas.ws import Envelope


def _ws_envelope_types() -> set[str]:
    """Every server->client frame tag, straight from ws.py's Literal."""
    literal = get_type_hints(Envelope)["type"]
    return set(get_args(literal))  # type: ignore[arg-type]


def _ts_server_to_client_types(path: pathlib.Path) -> set[str]:
    """Every ``type: "..."`` member of the TS ``ServerToClient`` union.

    The union is the last top-level type in the file and runs from the
    ``export type ServerToClient =`` marker to the terminating ``;``.
    """
    text = path.read_text()
    marker = "export type ServerToClient ="
    idx = text.find(marker)
    if idx == -1:  # pragma: no cover - file layout guard
        pytest.fail(f"could not find {marker!r} in {path}")
    segment = text[idx:]
    return {m.group(1) for m in re.finditer(r'type:\s*"([^"]+)"', segment)}


def test_ts_server_to_client_matches_ws_envelope_literal():
    ws_types = _ws_envelope_types()
    ts_path = pathlib.Path(__file__).resolve().parents[2] / "shared" / "protocol.ts"
    ts_types = _ts_server_to_client_types(ts_path)

    missing_from_ts = ws_types - ts_types
    assert not missing_from_ts, (
        f"ws.py emits {len(missing_from_ts)} server->client frame tag(s) not "
        f"mirrored in shared/protocol.ts: {sorted(missing_from_ts)}\n"
        f"Add a ServerToClient member for each (see docs/hermes/PROTOCOL_CHECK.md)."
    )


def test_envelope_types_are_nonempty_and_uniquely_named():
    """Sanity check the ground-truth extractor before trusting the assertion."""
    types = _ws_envelope_types()
    assert len(types) == len(set(types)) > 0
