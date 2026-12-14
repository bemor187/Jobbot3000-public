"""Always-on service pieces (issue 157): readiness, backup pruning, service files."""

from __future__ import annotations

import configparser
import plistlib
from pathlib import Path

from jobbot import backup, store
from test_engine import client, profile  # noqa: F401  (pytest fixtures)

ROOT = Path(__file__).resolve().parents[2]


def test_ready_when_the_database_and_key_work(client, profile):
    client.post("/api/v1/profiles", json={"profile": profile})
    response = client.get("/api/v1/ready")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["ready"] is True
    assert body["checks"]["database"] == "ok"
    with store.connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM stripe_events").fetchone()[0] == 0


def test_not_ready_when_the_key_is_wrong(client, profile, tmp_path, monkeypatch):
    monkeypatch.setattr(store, "_load", lambda blob: {"other": True})
    response = client.get("/api/v1/ready")
    assert response.status_code == 503
    assert response.json()["checks"]["database"] == "failed: key"


def test_not_ready_when_storage_fails(client, monkeypatch):
    def broken():
        raise OSError("disk gone")

    monkeypatch.setattr(store, "ready_check", broken)
    response = client.get("/api/v1/ready")
    assert response.status_code == 503
    assert response.json()["checks"]["database"] == "failed: OSError"


def test_keep_removes_only_older_backup_folders(tmp_path):
    for stamp in ("20261201-031500", "20261202-031500", "20261203-031500"):
        folder = tmp_path / f"jobbot-backup-{stamp}"
        folder.mkdir()
        (folder / backup.MANIFEST).write_text("{}", encoding="utf-8")
    stranger = tmp_path / "jobbot-backup-notes"
    stranger.mkdir()
    (tmp_path / "other").mkdir()
    removed = backup.prune(tmp_path, keep=2)
    assert [item.name for item in removed] == ["jobbot-backup-20261201-031500"]
    left = sorted(item.name for item in tmp_path.iterdir())
    assert left == ["jobbot-backup-20261202-031500", "jobbot-backup-20261203-031500", "jobbot-backup-notes", "other"]


def test_backup_command_keeps_the_newest(client, profile, tmp_path):
    from jobbot.cli import main

    client.post("/api/v1/profiles", json={"profile": profile})
    target = tmp_path / "backups"
    old = target / "jobbot-backup-20000101-000000"
    old.mkdir(parents=True)
    (old / backup.MANIFEST).write_text("{}", encoding="utf-8")
    assert main(["backup", "--to", str(target), "--keep", "1"]) == 0
    folders = [item.name for item in target.iterdir()]
    assert len(folders) == 1 and folders[0] != old.name


def test_mac_backup_agent_runs_daily():
    text = (ROOT / "ops" / "mac" / "com.jobbot3000.backup.plist").read_text(encoding="utf-8")
    agent = plistlib.loads(text.replace("__REPO__", "/r").replace("__HOME__", "/h").encode())
    assert agent["ProgramArguments"] == ["/bin/sh", "/r/ops/mac/run-backup.sh"]
    assert agent["StartCalendarInterval"] == {"Hour": 3, "Minute": 15}
    script = (ROOT / "ops" / "mac" / "run-backup.sh").read_text(encoding="utf-8")
    assert "--keep" in script and "--include-key" not in script


def test_systemd_units_restart_and_back_up():
    def unit(name):
        parser = configparser.ConfigParser(strict=False, interpolation=None)
        parser.optionxform = str
        parser.read(ROOT / "systemd" / name, encoding="utf-8")
        return parser

    server = unit("jobbot.service")
    assert server["Service"]["Restart"] == "on-failure"
    assert server["Service"]["User"] == "<user>"
    assert server["Service"]["EnvironmentFile"] == "/etc/jobbot3000/jobbot.env"
    job = unit("jobbot-backup.service")
    assert "--keep 14" in job["Service"]["ExecStart"] and "--include-key" not in job["Service"]["ExecStart"]
    timer = unit("jobbot-backup.timer")
    assert timer["Timer"]["Persistent"] == "true"
