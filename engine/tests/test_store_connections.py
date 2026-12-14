"""Store connections close after each call and roll back on error (issue 35)."""

from __future__ import annotations

import sqlite3

import pytest

from jobbot import store


def test_connection_is_closed_after_the_block(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBBOT_DATA_DIR", str(tmp_path))
    with store.connect() as connection:
        connection.execute("SELECT 1").fetchone()
    with pytest.raises(sqlite3.ProgrammingError):
        connection.execute("SELECT 1")


def test_error_inside_the_block_rolls_back_and_closes(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBBOT_DATA_DIR", str(tmp_path))
    with pytest.raises(RuntimeError):
        with store.connect() as connection:
            connection.execute(
                "INSERT INTO profiles (id, tier, ciphertext, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                ("rolled-back", "free", b"x", "t", "t"),
            )
            raise RuntimeError("stop")
    with pytest.raises(sqlite3.ProgrammingError):
        connection.execute("SELECT 1")
    with store.connect() as fresh:
        assert fresh.execute("SELECT COUNT(*) FROM profiles WHERE id = 'rolled-back'").fetchone()[0] == 0


def test_saved_profile_survives_the_close(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBBOT_DATA_DIR", str(tmp_path))
    profile_id = store.save_profile({"name": "Sample"}, "free")
    with store.connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM profiles WHERE id = ?", (profile_id,)).fetchone()[0] == 1
