#!/usr/bin/env python3
"""Keep personal files and details out of git (docs/KEEP_PRIVATE.md).

Standard library only, so the git hooks and CI can run it without the engine's virtualenv.

    python3 tools/privacy_check.py --staged          # what is about to be committed (pre-commit hook)
    python3 tools/privacy_check.py --push A..B       # the commits about to be pushed (pre-push hook)
    python3 tools/privacy_check.py --all             # every tracked file (CI)
    python3 tools/privacy_check.py --history         # every line ever added, in every commit (audit)

It reports, and exits 1 on:
- private terms: your real name, employers, schools, addresses, usernames. They are read from
  ~/.jobbot3000/private/terms.txt (or JOBBOT_PRIVATE_TERMS_FILE), one per line, and from the
  JOBBOT_PRIVATE_TERMS variable, one per line. That list never goes in the repository.
- emails, phone numbers and private-network addresses that are not known fakes
  (example.com addresses, 555 numbers, and the strings listed in .privacy-allow),
- secrets: tokens, private keys, and filled-in password settings,
- files that must never be committed: .env files, keys, databases, resumes, data/ and private/.
"""

from __future__ import annotations

import argparse
import fnmatch
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ALLOW_FILE = ROOT / ".privacy-allow"
DEFAULT_TERMS_FILE = Path.home() / ".jobbot3000" / "private" / "terms.txt"
SELF = "tools/privacy_check.py"

BLOCKED_PATHS = [
    ".env", "*.env", ".env.*", "*.key", "*.pem", "*.p12", "id_rsa*", "*.sqlite", "*.sqlite3", "*.db",
    "*.pdf", "*.docx", "*.doc", "data/*", "private/*", "*/private/*", "profiles/*", "resumes/*",
]
ALLOWED_PATHS = ["*.env.example", ".env.example", "*.example"]

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
FAKE_EMAIL_DOMAINS = re.compile(r"@(?:[a-z0-9-]+\.)*(?:example\.(?:com|org|net|local)|anthropic\.com|users\.noreply\.github\.com)$", re.I)
PHONE = re.compile(r"(?<![\d.])(?:\+?1[\s.-]?)?\(?([2-9]\d{2})\)?[\s.-]?(\d{3})[\s.-]?\d{4}(?![\d.])")
PRIVATE_IP = re.compile(
    r"(?<![\d.])(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01])|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7]))"
    r"\.\d{1,3}\.\d{1,3}(?![\d.])"
)
SECRETS = [
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}")),
    ("AWS key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("API key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{30,}")),
    ("Slack token", re.compile(r"\bxox[abpr]-[A-Za-z0-9-]{10,}")),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    # NAME=value as in .env files and shell; "NAME = value" in Python is code, not a setting.
    ("filled-in secret setting", re.compile(r"^\s*(?:export\s+)?[A-Z0-9_]*(?:PASSWORD|SECRET|TOKEN|API_KEY|DATA_KEY)=['\"]?[^\s'\"#$<{]{6,}", re.M)),
]


def load_allow() -> list[str]:
    if not ALLOW_FILE.exists():
        return []
    return [line.strip() for line in ALLOW_FILE.read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")]


def load_terms() -> list[str]:
    terms: list[str] = []
    path = Path(os.environ.get("JOBBOT_PRIVATE_TERMS_FILE") or DEFAULT_TERMS_FILE)
    if path.exists():
        terms.extend(path.read_text(encoding="utf-8").splitlines())
    terms.extend((os.environ.get("JOBBOT_PRIVATE_TERMS") or "").splitlines())
    return sorted({term.strip() for term in terms if len(term.strip()) >= 3 and not term.startswith("#")}, key=len, reverse=True)


def _term_pattern(term: str) -> re.Pattern[str]:
    escaped = re.escape(term).replace(r"\ ", r"\s+")
    return re.compile(rf"(?<![A-Za-z0-9]){escaped}(?![A-Za-z0-9])", re.I)


class Scanner:
    def __init__(self, terms: list[str] | None = None, allow: list[str] | None = None) -> None:
        self.terms = [(term, _term_pattern(term)) for term in (load_terms() if terms is None else terms)]
        self.allow = load_allow() if allow is None else allow

    def path_problem(self, path: str) -> str | None:
        name = path.split("/")[-1]
        if any(fnmatch.fnmatch(path, pattern) or fnmatch.fnmatch(name, pattern) for pattern in ALLOWED_PATHS):
            return None
        for pattern in BLOCKED_PATHS:
            if fnmatch.fnmatch(path, pattern) or fnmatch.fnmatch(name, pattern):
                return f"file type that must not be committed ({pattern})"
        return None

    def _allowed(self, text: str) -> bool:
        return any(item in text for item in self.allow)

    def line_problems(self, line: str) -> list[str]:
        found = []
        for term, pattern in self.terms:
            if pattern.search(line):
                found.append(f"private term '{term}'")
        for match in EMAIL.finditer(line):
            email = match.group(0)
            if not FAKE_EMAIL_DOMAINS.search(email) and not self._allowed(email):
                found.append(f"email {email}")
        for match in PHONE.finditer(line):
            if "555" in (match.group(1), match.group(2)) or self._allowed(match.group(0)):
                continue
            found.append(f"phone number {match.group(0).strip()}")
        for match in PRIVATE_IP.finditer(line):
            if not self._allowed(match.group(0)):
                found.append(f"private network address {match.group(0)}")
        for label, pattern in SECRETS:
            if pattern.search(line):
                found.append(label)
        return found

    def text_problems(self, path: str, text: str) -> list[str]:
        if path == SELF:
            return []
        out = []
        for number, line in enumerate(text.splitlines(), start=1):
            for problem in dict.fromkeys(self.line_problems(line)):
                out.append(f"{path}:{number}: {problem}")
        return out


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def _read(spec: str) -> str | None:
    try:
        data = subprocess.run(["git", "show", spec], cwd=ROOT, capture_output=True, check=True).stdout
    except subprocess.CalledProcessError:
        return None
    if b"\0" in data[:8000]:
        return None
    return data.decode("utf-8", "replace")


def scan_files(scanner: Scanner, paths: list[str], spec_for) -> list[str]:
    problems = []
    for path in paths:
        if not path:
            continue
        blocked = scanner.path_problem(path)
        if blocked:
            problems.append(f"{path}: {blocked}")
            continue
        text = spec_for(path)
        if text is not None:
            problems.extend(scanner.text_problems(path, text))
    return problems


def scan_added_lines(scanner: Scanner, log_args: list[str]) -> list[str]:
    """Lines added by the commits git log selects, with the commit and file they came from."""
    problems = []
    commit = path = ""
    out = _git("log", "-p", "--no-color", "--format=commit %h", *log_args)
    for line in out.splitlines():
        if line.startswith("commit "):
            commit = line.split()[1]
        elif line.startswith("+++ "):
            path = line[6:] if line.startswith("+++ b/") else ""
            blocked = scanner.path_problem(path) if path else None
            if blocked:
                problems.append(f"{commit} {path}: {blocked}")
        elif line.startswith("+") and path and path != SELF:
            for problem in scanner.line_problems(line[1:]):
                problems.append(f"{commit} {path}: {problem}")
    return list(dict.fromkeys(problems))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--staged", action="store_true", help="files staged for the next commit")
    mode.add_argument("--all", action="store_true", help="every tracked file")
    mode.add_argument("--push", metavar="RANGE", help="commits in a range such as origin/main..HEAD")
    mode.add_argument("--history", action="store_true", help="every line ever added on every branch")
    args = parser.parse_args(argv)
    scanner = Scanner()
    if args.staged:
        paths = _git("diff", "--cached", "--name-only", "--diff-filter=ACMR").splitlines()
        problems = scan_files(scanner, paths, lambda path: _read(f":{path}"))
    elif args.all:
        paths = _git("ls-files").splitlines()
        problems = scan_files(scanner, paths, lambda path: _read(f"HEAD:{path}") if not (ROOT / path).exists() else (ROOT / path).read_text("utf-8", "replace"))
    elif args.push:
        problems = scan_added_lines(scanner, args.push.split())
    else:
        problems = scan_added_lines(scanner, ["--all"])
    where = "staged files" if args.staged else "tracked files" if args.all else "commits"
    terms_note = f"{len(scanner.terms)} private terms" if scanner.terms else "no private terms list (see docs/KEEP_PRIVATE.md)"
    if problems:
        print(f"privacy check: {len(problems)} problem(s) in {where} ({terms_note}):", file=sys.stderr)
        for problem in problems:
            print(f"  {problem}", file=sys.stderr)
        print("Move personal details to ~/.jobbot3000/private/, use a placeholder, or, for a made-up value, "
              "add it to .privacy-allow. See docs/KEEP_PRIVATE.md.", file=sys.stderr)
        return 1
    print(f"privacy check: {where} clean ({terms_note}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
