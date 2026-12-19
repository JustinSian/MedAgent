"""The bundled database must be reproducible without network or private files."""

import sqlite3
from contextlib import closing

import pytest

from app.kb import DB
from scripts.build_demo import build
from scripts.demo import configure


def dump(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as c:
        assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert c.execute("PRAGMA foreign_key_check").fetchall() == []
        return list(c.iterdump())


def test_public_corpus(tmp_path):
    candidate = tmp_path / "demo.db"
    build(candidate)
    assert dump(candidate) == dump(DB)
    with pytest.raises(FileExistsError):
        build(candidate)


def test_offline_launch_ignores_workstation_keys(monkeypatch, tmp_path):
    import os

    monkeypatch.setattr(
        os, "environ", {"MED_ENABLE_MODEL": "1", "MED_OPENAI_KEY": "discard", "PATH": "old"}
    )
    configure(None)
    assert "MED_ENABLE_MODEL" not in os.environ
    assert "MED_OPENAI_KEY" not in os.environ
    env = tmp_path / "test.env"
    env.write_text("PATH=bad\nMED_MODE=private\nMED_OPENAI_KEY='demo$test'\n", encoding="utf-8-sig")
    configure(env)
    assert os.environ["MED_MODE"] == "private"
    assert os.environ["MED_OPENAI_KEY"] == "demo$test"
    assert os.environ["PATH"] == "old"
    assert os.environ["MED_DB"] == "runtime/private.sqlite3"
