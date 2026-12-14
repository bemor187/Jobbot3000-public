"""The launchd agent for running Jobbot3000 on the M3 Mac (issue #118)."""

from __future__ import annotations

import os
import plistlib
import shutil
import stat
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
MAC = ROOT / "ops" / "mac"
SH = shutil.which("sh")


def test_plist_parses_and_runs_the_wrapper():
    text = (MAC / "com.jobbot3000.serve.plist").read_text(encoding="utf-8")
    filled = text.replace("__REPO__", "/Users/someone/Jobbot3000").replace("__HOME__", "/Users/someone")
    agent = plistlib.loads(filled.encode("utf-8"))
    assert agent["Label"] == "com.jobbot3000.serve"
    assert agent["ProgramArguments"] == ["/bin/sh", "/Users/someone/Jobbot3000/ops/mac/run-jobbot.sh"]
    assert agent["WorkingDirectory"] == "/Users/someone/Jobbot3000/engine"
    assert agent["RunAtLoad"] is True
    assert agent["KeepAlive"] == {"SuccessfulExit": False}
    assert agent["StandardOutPath"].startswith("/Users/someone/Library/Logs/jobbot3000/")
    assert "EnvironmentVariables" not in agent


def test_no_secrets_in_the_service_files():
    for name in ("com.jobbot3000.serve.plist", "run-jobbot.sh", "install-service.sh", "jobbot.env.example"):
        text = (MAC / name).read_text(encoding="utf-8")
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("#") or "=" not in stripped:
                continue
            key, _, value = stripped.partition("=")
            if any(word in key for word in ("TOKEN", "PASSWORD", "API_KEY")):
                assert value == "", f"{name}: {key} has a value"


def test_doc_has_the_launchctl_steps():
    doc = (ROOT / "ops" / "MODEL_ON_MAC.md").read_text(encoding="utf-8")
    for needle in (
        "ops/mac/install-service.sh",
        "launchctl bootout gui/$(id -u)/com.jobbot3000.serve",
        "launchctl print gui/$(id -u)/com.jobbot3000.serve",
        "~/.jobbot3000/jobbot.env",
        "~/Library/Logs/jobbot3000/serve.log",
    ):
        assert needle in doc


@pytest.mark.skipif(SH is None, reason="needs a POSIX shell")
def test_scripts_parse():
    for name in ("run-jobbot.sh", "install-service.sh"):
        subprocess.run([SH, "-n", str(MAC / name)], check=True)


@pytest.mark.skipif(SH is None or os.name == "nt", reason="needs a POSIX shell")
def test_wrapper_loads_the_env_file_and_starts_serve(tmp_path):
    repo = tmp_path / "repo"
    (repo / "ops" / "mac").mkdir(parents=True)
    shutil.copy(MAC / "run-jobbot.sh", repo / "ops" / "mac" / "run-jobbot.sh")
    venv_bin = repo / "engine" / ".venv" / "bin"
    venv_bin.mkdir(parents=True)
    fake = venv_bin / "python"
    fake.write_text('#!/bin/sh\necho "cwd=$(pwd) args=$* model=$JOBBOT_MODEL_API"\n', encoding="utf-8")
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    home = tmp_path / "home"
    (home / ".jobbot3000").mkdir(parents=True)
    (home / ".jobbot3000" / "jobbot.env").write_text("JOBBOT_PORT=9001\nJOBBOT_MODEL_API=openai\n", encoding="utf-8")
    env = {"HOME": str(home), "PATH": os.environ.get("PATH", "/usr/bin:/bin")}
    result = subprocess.run([SH, str(repo / "ops" / "mac" / "run-jobbot.sh")], env=env, capture_output=True, text=True, check=True)
    assert f"cwd={repo / 'engine'}" in result.stdout
    assert "args=-m jobbot serve --host 127.0.0.1 --port 9001" in result.stdout
    assert "model=openai" in result.stdout


@pytest.mark.skipif(SH is None or os.name == "nt", reason="needs a POSIX shell")
def test_wrapper_stops_without_a_venv(tmp_path):
    repo = tmp_path / "repo"
    (repo / "ops" / "mac").mkdir(parents=True)
    shutil.copy(MAC / "run-jobbot.sh", repo / "ops" / "mac" / "run-jobbot.sh")
    env = {"HOME": str(tmp_path), "PATH": os.environ.get("PATH", "/usr/bin:/bin")}
    result = subprocess.run([SH, str(repo / "ops" / "mac" / "run-jobbot.sh")], env=env, capture_output=True, text=True)
    assert result.returncode == 1
    assert "No virtual environment" in result.stderr
