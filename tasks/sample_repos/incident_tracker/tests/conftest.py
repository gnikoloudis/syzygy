"""Pytest configuration for the Incident Tracker benchmark repo."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


@pytest.fixture(autouse=True)
def _reset_incident_store() -> None:
    """Reset the in-memory incident store between tests when reset_store() exists."""
    try:
        from app import store as store_mod
    except Exception:
        return
    reset_fn = getattr(store_mod, "reset_store", None)
    if callable(reset_fn):
        reset_fn()
