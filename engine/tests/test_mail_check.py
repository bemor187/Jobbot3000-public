"""python -m jobbot mail-check (issue 101)."""

from __future__ import annotations

import email
import email.policy
from pathlib import Path

from jobbot import cli
from test_smtp_loopback import smtp_server  # noqa: F401  (pytest fixture)

ROOT = Path(__file__).resolve().parents[2]
SMTP_NAMES = (
    "JOBBOT_SMTP_HOST",
    "JOBBOT_SMTP_FROM",
    "JOBBOT_SMTP_PORT",
    "JOBBOT_SMTP_USER",
    "JOBBOT_SMTP_PASSWORD",
    "JOBBOT_SMTP_SECURITY",
)


def test_off_when_not_set(monkeypatch, capsys):
    for name in SMTP_NAMES:
        monkeypatch.delenv(name, raising=False)
    assert cli.main(["mail-check"]) == 1
    assert "Email is off" in capsys.readouterr().out


def test_bad_settings_are_reported(monkeypatch, capsys):
    monkeypatch.setenv("JOBBOT_SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("JOBBOT_SMTP_FROM", "jobbot@example.com")
    monkeypatch.setenv("JOBBOT_SMTP_USER", "jobbot@example.com")
    monkeypatch.delenv("JOBBOT_SMTP_PASSWORD", raising=False)
    assert cli.main(["mail-check"]) == 1
    assert "without JOBBOT_SMTP_PASSWORD" in capsys.readouterr().out


def test_settings_only_never_print_the_password(monkeypatch, capsys):
    monkeypatch.setenv("JOBBOT_SMTP_HOST", "smtp.example.com")
    monkeypatch.setenv("JOBBOT_SMTP_FROM", "jobbot@example.com")
    monkeypatch.setenv("JOBBOT_SMTP_USER", "jobbot@example.com")
    monkeypatch.setenv("JOBBOT_SMTP_PASSWORD", "abcd efgh ijkl mnop")
    monkeypatch.delenv("JOBBOT_SMTP_SECURITY", raising=False)
    monkeypatch.delenv("JOBBOT_SMTP_PORT", raising=False)
    assert cli.main(["mail-check"]) == 0
    out = capsys.readouterr().out
    assert "smtp.example.com port 587 (starttls)" in out
    assert "with a password" in out
    assert "abcd" not in out


def test_sends_one_test_message(smtp_server, capsys):  # noqa: F811
    assert cli.main(["mail-check", "--to", "person@example.com"]) == 0
    assert "sent to person@example.com" in capsys.readouterr().out
    assert smtp_server["rcpt_to"] == ["<person@example.com>"]
    message = email.message_from_bytes(smtp_server["data"], policy=email.policy.default)
    assert message["Subject"] == "Jobbot3000 test message"
    assert "No application was sent." in message.get_content()


def test_refused_test_message_exits_1(smtp_server, capsys):  # noqa: F811
    smtp_server["mode"] = "refuse_rcpt"
    assert cli.main(["mail-check", "--to", "person@example.com"]) == 1
    assert "not sent" in capsys.readouterr().out


def test_gmail_example_has_no_password():
    example = (ROOT / "ops" / "jobbot-email.env.example").read_text(encoding="utf-8")
    assert "JOBBOT_SMTP_HOST=smtp.gmail.com" in example
    assert "JOBBOT_SMTP_FROM=you@gmail.com" in example
    assert example.rstrip().endswith("JOBBOT_SMTP_PASSWORD=")
