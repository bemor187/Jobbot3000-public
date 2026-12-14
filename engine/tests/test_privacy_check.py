"""tools/privacy_check.py keeps personal details out of git (docs/KEEP_PRIVATE.md)."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[2] / "tools" / "privacy_check.py"
spec = importlib.util.spec_from_file_location("privacy_check", TOOL)
privacy_check = importlib.util.module_from_spec(spec)
sys.modules["privacy_check"] = privacy_check
spec.loader.exec_module(privacy_check)


@pytest.fixture
def scanner():
    return privacy_check.Scanner(terms=["Pat Example", "Acme Widgets"], allow=["you@gmail.com", "100.64.0.7"])


# Real-looking samples are put together at run time, so this file never holds one and passes the check itself.
AT = "@"
DOT = "."


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("# Pat Example", "private term 'Pat Example'"),
        ("Worked at ACME   widgets for years", "private term 'Acme Widgets'"),
        (f"Email me at pat.real{AT}gmail.com", "email "),
        ("Call (772) 486-" + "2291 today", "phone number "),
        (f"Review at http://100{DOT}101.102.103:8765", "private network address "),
        (f"Router 192{DOT}168.4.20", "private network address "),
        ("token ghp" + "_abcdefghijklmnopqrstuvwxyz0123", "GitHub token"),
        ("JOBBOT_SMTP_PASSWORD" + "=abcd-efgh-ijkl", "filled-in secret setting"),
        ("export JOBBOT_OPERATOR_TOKEN" + "=s3cretvalue", "filled-in secret setting"),
        ("-----BEGIN OPENSSH PRIVATE " + "KEY-----", "private key"),
    ],
)
def test_personal_details_and_secrets_are_caught(scanner, line, expected):
    assert any(problem.startswith(expected) for problem in scanner.line_problems(line))


def test_a_push_range_with_options_is_split(monkeypatch):
    seen = []
    monkeypatch.setattr(privacy_check, "scan_added_lines", lambda scanner, args: seen.append(args) or [])
    assert privacy_check.main(["--push", "abc123 --not --remotes"]) == 0
    assert seen == [["abc123", "--not", "--remotes"]]


@pytest.mark.parametrize(
    "line",
    [
        "Contact ada@example.com or jordan@Example.com",
        "Fort Pierce, FL | (555) 123-4567 | {{EMAIL}}",
        "Office 772-555-0199",
        "JOBBOT_SMTP_FROM=you@gmail.com",
        "monkeypatch.setenv('JOBBOT_OLLAMA_URL', 'http://100.64.0.7:1234')",
        "Bound to 127.0.0.1 and 0.0.0.0",
        "JOBBOT_SMTP_PASSWORD=",
        'TOKEN = re.compile(r"[a-z0-9]+")',
        "Patrick Examples is someone else",
        "Co-Authored-By: Claude <noreply@anthropic.com>",
    ],
)
def test_placeholders_fakes_and_code_pass(scanner, line):
    assert scanner.line_problems(line) == []


@pytest.mark.parametrize(
    "path",
    [".env", "ops/jobbot.env", "data/jobbot.sqlite", "data/.key", "private/profile.json",
     "engine/private/notes.md", "resume.pdf", "uploads/Resume.docx", "certs/server.pem"],
)
def test_private_files_are_blocked(scanner, path):
    assert scanner.path_problem(path)


@pytest.mark.parametrize("path", ["ops/mac/jobbot.env.example", "ops/jobbot-email.env.example", "engine/jobbot/store.py"])
def test_examples_and_code_files_are_allowed(scanner, path):
    assert scanner.path_problem(path) is None


def test_terms_come_from_a_private_file_and_the_environment(monkeypatch, tmp_path):
    terms = tmp_path / "terms.txt"
    terms.write_text("# comment\nPat Example\nab\n", encoding="utf-8")
    monkeypatch.setenv("JOBBOT_PRIVATE_TERMS_FILE", str(terms))
    monkeypatch.setenv("JOBBOT_PRIVATE_TERMS", "Acme Widgets\n")
    assert set(privacy_check.load_terms()) == {"Pat Example", "Acme Widgets"}


def test_the_repository_is_clean(monkeypatch, tmp_path):
    """The same check CI runs. A private terms list, when one exists, is not used here."""
    empty = tmp_path / "terms.txt"
    empty.write_text("", encoding="utf-8")
    monkeypatch.setenv("JOBBOT_PRIVATE_TERMS_FILE", str(empty))
    monkeypatch.delenv("JOBBOT_PRIVATE_TERMS", raising=False)
    assert privacy_check.main(["--all"]) == 0


def test_gitignore_keeps_private_paths_out():
    ignored = (TOOL.parents[1] / ".gitignore").read_text(encoding="utf-8").split()
    for pattern in ("data/", "private/", ".env", "*.env", "*.pdf", "*.docx", "*.key", "*.sqlite"):
        assert pattern in ignored
