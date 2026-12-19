"""Unit tests must never use the workstation's model configuration."""

import pytest


@pytest.fixture(autouse=True)
def no_inference_defaults(monkeypatch):
    import os

    for name in tuple(os.environ):
        if name.startswith("MED_"):
            monkeypatch.delenv(name, raising=False)
