"""Command line for the file handoff and the local server."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import uvicorn

from jobbot import generate, schema
from jobbot.honesty import check_documents
from jobbot.paths import FIXTURES
from jobbot.pdf import render_pdf


def _cmd_validate(args: argparse.Namespace) -> int:
    payload = json.loads(Path(args.profile).read_text(encoding="utf-8"))
    schema.validate_profile(payload)
    print("valid")
    return 0


def _cmd_parse(args: argparse.Namespace) -> int:
    path = Path(args.file)
    from jobbot import parse

    text = parse.extract_text(path.read_bytes(), path.name)
    draft = parse.draft_profile(text)
    print(json.dumps({"suggestions": parse.suggestion_lines(text), "draft_profile": draft}, indent=2))
    return 0


def _cmd_generate(args: argparse.Namespace) -> int:
    profile = schema.validate_profile(json.loads(Path(args.profile).read_text(encoding="utf-8")))
    job = schema.validate_job(json.loads(Path(args.job).read_text(encoding="utf-8")))
    packet = generate.build_packet(profile, job, use_ollama=not args.no_ollama)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    docs = packet["documents"]
    (out / "resume.md").write_text(docs["resume_markdown"], encoding="utf-8")
    (out / "cover_letter.md").write_text(docs["cover_letter_markdown"], encoding="utf-8")
    (out / "notes.md").write_text(docs["notes_markdown"], encoding="utf-8")
    (out / "result.json").write_text(json.dumps(packet, indent=2), encoding="utf-8")
    if docs["resume_markdown"].strip():
        render_pdf(docs["resume_markdown"], out / docs["resume_pdf_name"])
        render_pdf(docs["cover_letter_markdown"], out / docs["cover_letter_pdf_name"])
    print(f"{packet['decision']['status']} score={packet['decision']['score']} generator={packet['generator']}")
    print(out)
    return 0


LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}


def serve_warning(host: str) -> str | None:
    """A warning when the server listens beyond this machine with the operator routes open."""
    if host.strip().lower() in LOOPBACK_HOSTS or host.startswith("127."):
        return None
    if os.environ.get("JOBBOT_OPERATOR_TOKEN"):
        return None
    return (
        f"WARNING: listening on {host} without JOBBOT_OPERATOR_TOKEN. "
        "Anyone who can reach this port can use the operator routes, "
        "including confirming applications and turning on paid plans. "
        "Set JOBBOT_OPERATOR_TOKEN or listen on 127.0.0.1."
    )


# Whole-number settings and their smallest allowed value.
NUMBER_SETTINGS = {
    "JOBBOT_RATE_FREE": 0,
    "JOBBOT_RATE_SELF_SERVE": 0,
    "JOBBOT_RATE_PREMIUM": 0,
    "JOBBOT_PREMIUM_MONTHLY_CAPACITY": 0,
    "JOBBOT_MAX_BODY_BYTES": 1,
    "JOBBOT_MAX_DOCX_BYTES": 1,
    "JOBBOT_MODEL_TIMEOUT_SECONDS": 1,
    "JOBBOT_PORT": 1,
    "JOBBOT_MAX_NEW_PROFILES_PER_DAY": 1,
    "JOBBOT_SESSION_DAYS": 1,
    "JOBBOT_MONTHLY_FREE": 0,
    "JOBBOT_MONTHLY_SELF_SERVE": 0,
    "JOBBOT_MONTHLY_PREMIUM": 0,
    "JOBBOT_LAUNCH_DISCOUNT_PERCENT": 0,
    "JOBBOT_LAUNCH_MONTHS": 1,
    "JOBBOT_MAX_SIGNIN_FAILURES_PER_DAY": 1,
}


def setting_problems() -> list[str]:
    """One plain line for each number setting that is set but not usable."""
    problems = []
    for name, smallest in NUMBER_SETTINGS.items():
        raw = os.environ.get(name)
        if raw is None or raw.strip() == "":
            continue
        try:
            value = int(raw.strip())
        except ValueError:
            problems.append(f"{name} is {raw!r}. It must be a whole number, {smallest} or more.")
            continue
        if value < smallest:
            problems.append(f"{name} is {value}. It must be {smallest} or more.")
    raw_api = os.environ.get("JOBBOT_MODEL_API")
    if raw_api is not None and raw_api.strip() and generate.model_api() is None:
        problems.append(f"JOBBOT_MODEL_API is {raw_api!r}. It must be ollama or openai.")
    return problems


def serve_address(host: str | None, port: int | None) -> tuple[str, int]:
    """--host and --port win; then JOBBOT_HOST and JOBBOT_PORT; then 127.0.0.1:8765.

    Call setting_problems first: it refuses a JOBBOT_PORT that is not a whole number.
    """
    if host is None:
        host = os.environ.get("JOBBOT_HOST", "").strip() or "127.0.0.1"
    if port is None:
        raw = os.environ.get("JOBBOT_PORT", "").strip()
        port = int(raw) if raw else 8765
    return host, port


def _cmd_serve(args: argparse.Namespace) -> int:
    problems = setting_problems()
    if problems:
        for line in problems:
            print(f"Setting error: {line}", file=sys.stderr, flush=True)
        return 2
    host, port = serve_address(args.host, args.port)
    warning = serve_warning(host)
    if warning:
        print(warning, file=sys.stderr, flush=True)
    uvicorn.run("jobbot.api:app", host=host, port=port, reload=False)
    return 0


REPLY_SHOWN_CHARS = 6000


def model_check_lines(show_reply: bool = False) -> tuple[list[str], bool]:
    """Plain lines on the local model setup, and whether a test rewrite passed.

    show_reply adds the model's raw reply to the sample job, which holds only the sample profile.
    """
    import time

    lines: list[str] = []
    raw_api = os.environ.get("JOBBOT_MODEL_API", "ollama").strip() or "ollama"
    api = generate.model_api()
    if api is None:
        lines.append(f"Protocol: {raw_api!r} is not known. Set JOBBOT_MODEL_API to ollama or openai.")
        return lines, False
    lines.append(f"Protocol: {api}")
    base = generate.ollama_url()
    if base is None:
        asked = os.environ.get("JOBBOT_OLLAMA_URL", "").strip() or "(default)"
        lines.append(
            f"Server: {asked} is refused. It must be on this machine, or set JOBBOT_ALLOW_REMOTE_OLLAMA=1 "
            "for a machine you control. Paid model hosts are always refused."
        )
        return lines, False
    lines.append(f"Server: {base}")
    if os.environ.get("JOBBOT_MODEL_API_KEY", "").strip():
        lines.append("Token: set (sent as a bearer token, not shown)")
    if not generate.ollama_up():
        lines.append("Answering: no. Start the model server, or check the URL, the port and any token it needs.")
        return lines, False
    lines.append("Answering: yes")
    names = generate.list_models(base, api)
    if names is None:
        lines.append("Models: the list could not be read.")
    else:
        lines.append("Models: " + (", ".join(names[:10]) if names else "none listed"))
    chosen = os.environ.get("JOBBOT_OLLAMA_MODEL", "").strip()
    if chosen:
        lines.append(f"Using: {chosen} (from JOBBOT_OLLAMA_MODEL)")
    elif names:
        lines.append(f"Using: {names[0]} (first listed; set JOBBOT_OLLAMA_MODEL to pick another)")
    else:
        lines.append("Using: nothing. Pull a model, or set JOBBOT_OLLAMA_MODEL.")
        return lines, False
    profile = schema.example_profile()
    jobs = json.loads((FIXTURES / "sample-jobs.json").read_text(encoding="utf-8"))
    job = next(item for item in jobs if item.get("title") == "CNC Machinist")
    template = generate.build_packet(profile, job, use_ollama=False)["documents"]
    lines.append(f"Test rewrite: sample profile, sample job, limit {generate.model_timeout_seconds()}s")
    started = time.monotonic()
    notes: dict = {}
    drafted = generate._ollama_draft(profile, job, template["resume_markdown"], notes=notes)
    elapsed = time.monotonic() - started
    if show_reply:
        reply = notes.get("reply")
        if reply is None:
            lines.append("Reply from the model: none was received.")
        else:
            shown = reply if len(reply) <= REPLY_SHOWN_CHARS else reply[:REPLY_SHOWN_CHARS] + "\n[... cut]"
            lines.append(f"Reply from the model ({len(reply)} characters):")
            lines.append("----- reply start -----")
            lines.extend(shown.splitlines() or [""])
            lines.append("----- reply end -----")
    if not drafted:
        lines.append(f"Result: no usable draft after {elapsed:.1f}s.")
        lines.append(f"Why: {notes.get('problem') or 'unknown'}.")
        if not show_reply and notes.get("reply") is not None:
            lines.append("Run model-check --show-reply to see what the model sent.")
        return lines, False
    resume, letter, model = drafted
    violations = check_documents(resume, letter, template["notes_markdown"], profile, job)
    if violations:
        lines.append(f"Result: {model} answered in {elapsed:.1f}s but failed the honesty check, so packets would use the template:")
        lines.extend(f"  - {item}" for item in violations[:6])
        return lines, False
    lines.append(f"Result: {model} answered in {elapsed:.1f}s and passed the honesty check.")
    lines.append(ats_line(profile, job, (resume, letter), template))
    return lines, True


def ats_line(profile: dict, job: dict, drafted: tuple[str, str], template: dict) -> str:
    """How many of the posting's profile-backed terms the draft uses, next to the template."""
    from jobbot import ats

    model = ats.coverage(profile, job, *drafted)
    plain = ats.coverage(profile, job, template["resume_markdown"], template["cover_letter_markdown"])
    line = (
        f"ATS keywords: the draft uses {len(model['used'])} of {len(model['terms'])} posting terms "
        f"the profile backs (template: {len(plain['used'])})."
    )
    if model["missing"]:
        line += " Not used: " + ", ".join(model["missing"]) + "."
    return line


def mail_check_lines(recipient: str | None) -> tuple[list[str], bool]:
    """Report the email settings, and send one test message when a recipient is given. Never prints the password."""
    import tempfile
    from pathlib import Path

    from jobbot import mailer

    config, error = mailer.settings()
    if error:
        return [f"Email settings problem: {error}"], False
    if config is None:
        return ["Email is off. Set JOBBOT_SMTP_HOST and JOBBOT_SMTP_FROM to turn it on."], False
    lines = [
        f"Server: {config['host']} port {config['port']} ({config['security']})",
        f"From: {config['from']}",
        f"Login: {config['user'] or '(none)'}{' with a password' if config['password'] else ''}",
    ]
    if not recipient:
        lines.append("Settings look usable. Add --to ADDRESS to send one test message.")
        return lines, True
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "test.md"
        path.write_text(
            "Subject: Jobbot3000 test message\n\nThis is a test from python -m jobbot mail-check. No application was sent.\n",
            encoding="utf-8",
        )
        result = mailer.send_outbox(path, recipient)
    lines.append(f"Test message: {result['detail']}")
    return lines, bool(result["sent"])


def _cmd_mail_check(args: argparse.Namespace) -> int:
    lines, ok = mail_check_lines(args.to)
    for line in lines:
        print(line)
    return 0 if ok else 1


def _cmd_backup(args: argparse.Namespace) -> int:
    from jobbot import backup

    try:
        _, lines = backup.backup(Path(args.to), include_key=args.include_key)
        if args.keep:
            removed = backup.prune(Path(args.to), args.keep)
            lines.append(f"Kept the newest {args.keep} backups; removed {len(removed)} older.")
    except backup.BackupError as exc:
        print(f"Backup failed: {exc}")
        return 1
    for line in lines:
        print(line)
    return 0


def _cmd_restore(args: argparse.Namespace) -> int:
    from jobbot import backup

    try:
        lines = backup.restore(Path(args.source))
    except backup.BackupError as exc:
        print(f"Restore refused: {exc}")
        return 1
    for line in lines:
        print(line)
    return 0


def _cmd_model_check(args: argparse.Namespace) -> int:
    lines, ok = model_check_lines(show_reply=args.show_reply)
    for line in lines:
        print(line)
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="jobbot")
    sub = parser.add_subparsers(dest="cmd", required=True)
    validate = sub.add_parser("validate")
    validate.add_argument("--profile", required=True)
    validate.set_defaults(func=_cmd_validate)
    parse = sub.add_parser("parse")
    parse.add_argument("--file", required=True)
    parse.set_defaults(func=_cmd_parse)
    gen = sub.add_parser("generate")
    gen.add_argument("--profile", required=True)
    gen.add_argument("--job", required=True)
    gen.add_argument("--out", required=True)
    gen.add_argument("--no-ollama", action="store_true")
    gen.set_defaults(func=_cmd_generate)
    check = sub.add_parser("model-check", help="check the local model setup with one test rewrite")
    check.add_argument("--show-reply", action="store_true", help="print the model's raw reply to the sample job")
    check.set_defaults(func=_cmd_model_check)
    mail = sub.add_parser("mail-check", help="check the email settings and optionally send one test message")
    mail.add_argument("--to", default=None, help="address for one test message")
    mail.set_defaults(func=_cmd_mail_check)
    saved = sub.add_parser("backup", help="copy the database and outbox into a dated folder")
    saved.add_argument("--to", required=True, help="folder to hold the dated backup folders")
    saved.add_argument("--include-key", action="store_true", help="also copy data/.key (store that backup safely)")
    saved.add_argument("--keep", type=int, default=None, help="then remove all but the newest N backup folders")
    saved.set_defaults(func=_cmd_backup)
    restored = sub.add_parser("restore", help="restore one backup folder into an empty data folder")
    restored.add_argument("--from", dest="source", required=True, help="one jobbot-backup-... folder")
    restored.set_defaults(func=_cmd_restore)
    serve = sub.add_parser("serve")
    # Defaults come from JOBBOT_HOST and JOBBOT_PORT, as in ~/.jobbot3000/jobbot.env (issue 135).
    serve.add_argument("--host", default=None, help="default: JOBBOT_HOST, else 127.0.0.1")
    serve.add_argument("--port", type=int, default=None, help="default: JOBBOT_PORT, else 8765")
    serve.set_defaults(func=_cmd_serve)
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except schema.ContractError as exc:
        print(f"contract error: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
