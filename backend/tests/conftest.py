"""Pytest hooks for the TranslaChat backend test suite.

The ``test_*.py`` modules exercise the pure service functions offline. The
``_smoke_*.py`` modules drive the full stack (a running backend on Postgres,
the Sanctum Engine, and the Vite dev proxy). They are tagged with the ``live``
marker and skipped unless a live backend endpoint is available via the
``TRANSLACHAT_LIVE_URL`` environment variable, so the unit suite runs cleanly
offline.
"""
import os

import pytest


def pytest_collection_modifyitems(config, items):
    if os.environ.get("TRANSLACHAT_LIVE_URL"):
        return  # A live backend is configured: run the full-stack suites too.
    skip = pytest.mark.skip(
        reason="requires a live backend server "
        "(set TRANSLACHAT_LIVE_URL to run the _smoke_*.py suites)"
    )
    for item in items:
        if list(item.iter_markers(name="live")):
            item.add_marker(skip)
