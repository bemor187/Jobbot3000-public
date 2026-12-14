"""Back up and restore the database, outbox and key (issue #111)."""

from __future__ import annotations

import json
import sqlite3

import pytest

from jobbot import backup, store
from jobbot.cli import main
from test_engine import client, profile  # noqa: F401  (pytest fixtures)


def _make(client, profile):
    return client.post("/api/v1/profiles", json={"profile": profile}, headers={}).json()["id"]


def _point_at(monkeypatch, folder):
    monkeypatch.setenv("JOBBOT_DATA_DIR", str(folder))


def test_round_trip_with_key(client, profile, tmp_path, monkeypatch):
    profile_id = _make(client, profile)
    (tmp_path / "outbox" / "note.md").write_text("confirmation", encoding="utf-8")
    folder, lines = backup.backup(tmp_path / "backups", include_key=True)
    assert "1 profiles, 1 outbox files" in lines[0]
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["key_included"] is True and manifest["profiles"] == 1
    assert (folder / ".key").read_bytes() == (tmp_path / ".key").read_bytes()

    fresh = tmp_path / "fresh"
    _point_at(monkeypatch, fresh)
    lines = backup.restore(folder)
    assert "Restored 1 profiles and 1 outbox files" in lines[0]
    assert any("reads the restored profiles" in line for line in lines)
    assert store.get_profile(profile_id)["profile"]["identity"] == profile["identity"]
    assert (fresh / "outbox" / "note.md").read_text(encoding="utf-8") == "confirmation"


def test_key_left_out_by_default(client, profile, tmp_path, monkeypatch):
    _make(client, profile)
    folder, lines = backup.backup(tmp_path / "backups")
    assert not (folder / ".key").exists()
    assert any("key is not in this backup" in line for line in lines)
    fresh = tmp_path / "fresh"
    _point_at(monkeypatch, fresh)
    lines = backup.restore(folder)
    assert any("No key is in place yet" in line for line in lines)
    assert not (fresh / ".key").exists()


def test_restore_warns_when_the_key_is_wrong(client, profile, tmp_path, monkeypatch):
    _make(client, profile)
    folder, _ = backup.backup(tmp_path / "backups")
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    from cryptography.fernet import Fernet

    (fresh / ".key").write_bytes(Fernet.generate_key())
    _point_at(monkeypatch, fresh)
    lines = backup.restore(folder)
    assert any("can't read these profiles" in line for line in lines)


def test_restore_refuses_to_overwrite(client, profile, tmp_path):
    _make(client, profile)
    folder, _ = backup.backup(tmp_path / "backups")
    before = (tmp_path / "jobbot.sqlite").read_bytes()
    with pytest.raises(backup.BackupError, match="already exists"):
        backup.restore(folder)
    assert (tmp_path / "jobbot.sqlite").read_bytes() == before


def test_restore_refuses_a_different_key(client, profile, tmp_path, monkeypatch):
    _make(client, profile)
    folder, _ = backup.backup(tmp_path / "backups", include_key=True)
    fresh = tmp_path / "fresh"
    fresh.mkdir()
    from cryptography.fernet import Fernet

    (fresh / ".key").write_bytes(Fernet.generate_key())
    _point_at(monkeypatch, fresh)
    with pytest.raises(backup.BackupError, match="different key"):
        backup.restore(folder)
    assert not (fresh / "jobbot.sqlite").exists()


def test_restore_refuses_a_damaged_backup(client, profile, tmp_path, monkeypatch):
    _make(client, profile)
    folder, _ = backup.backup(tmp_path / "backups")
    with (folder / "jobbot.sqlite").open("ab") as handle:
        handle.write(b"extra")
    _point_at(monkeypatch, tmp_path / "fresh")
    with pytest.raises(backup.BackupError, match="manifest"):
        backup.restore(folder)


def test_backup_with_nothing_to_back_up(tmp_path, monkeypatch):
    _point_at(monkeypatch, tmp_path / "empty")
    with pytest.raises(backup.BackupError, match="Nothing to back up"):
        backup.backup(tmp_path / "backups")


def test_backup_is_consistent_while_open(client, profile, tmp_path):
    _make(client, profile)
    holder = sqlite3.connect(tmp_path / "jobbot.sqlite")
    try:
        holder.execute("BEGIN")
        holder.execute("INSERT INTO usage (profile_id, day, count) VALUES ('x', '2026-12-13', 1)")
        folder, _ = backup.backup(tmp_path / "backups")
    finally:
        holder.rollback()
        holder.close()
    copy = sqlite3.connect(folder / "jobbot.sqlite")
    try:
        assert copy.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert copy.execute("SELECT COUNT(*) FROM usage WHERE profile_id = 'x'").fetchone()[0] == 0
    finally:
        copy.close()


def test_cli_backup_and_restore(client, profile, tmp_path, monkeypatch, capsys):
    _make(client, profile)
    assert main(["backup", "--to", str(tmp_path / "backups"), "--include-key"]) == 0
    folder = next((tmp_path / "backups").iterdir())
    assert main(["restore", "--from", str(folder)]) == 1
    assert "Restore refused" in capsys.readouterr().out
    _point_at(monkeypatch, tmp_path / "fresh")
    assert main(["restore", "--from", str(folder)]) == 0
    assert "Restored 1 profiles" in capsys.readouterr().out
