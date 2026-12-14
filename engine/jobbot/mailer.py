"""Send an outbox confirmation by SMTP. Standard library only.

Every setting comes from the environment. Nothing here is committed:

- JOBBOT_SMTP_HOST and JOBBOT_SMTP_FROM turn sending on. Without both, sending is off.
- JOBBOT_SMTP_PORT defaults to 587.
- JOBBOT_SMTP_USER and JOBBOT_SMTP_PASSWORD are used for login when set.
- JOBBOT_SMTP_SECURITY is starttls (default), ssl, or none. none is allowed only for localhost.
"""

from __future__ import annotations

import os
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path

DEFAULT_PORT = 587
SECURITY_MODES = ("starttls", "ssl", "none")
LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
TIMEOUT_SECONDS = 30
FALLBACK_SUBJECT = "Application confirmation"

_ADDRESS = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+$")


def address_problem(value: object) -> str | None:
    """Return why a value is not a usable address, or None when it looks real."""
    if not isinstance(value, str) or not value.strip():
        return "no email address on the profile"
    text = value.strip()
    if "{{" in text or "}}" in text:
        return "the profile email is a placeholder"
    if len(text) > 254 or not _ADDRESS.match(text) or ".." in text:
        return "the profile email is not a valid address"
    return None


def settings() -> tuple[dict | None, str | None]:
    """Read the SMTP settings. Returns (settings, None), (None, None) when off, or (None, error)."""
    host = os.environ.get("JOBBOT_SMTP_HOST", "").strip()
    sender = os.environ.get("JOBBOT_SMTP_FROM", "").strip()
    if not host or not sender:
        return None, None
    security = (os.environ.get("JOBBOT_SMTP_SECURITY", "starttls").strip() or "starttls").lower()
    if security not in SECURITY_MODES:
        return None, "JOBBOT_SMTP_SECURITY must be starttls, ssl, or none"
    if security == "none" and host.lower() not in LOCAL_HOSTS:
        return None, "JOBBOT_SMTP_SECURITY none is allowed only for localhost"
    raw_port = os.environ.get("JOBBOT_SMTP_PORT", "").strip()
    try:
        port = int(raw_port) if raw_port else DEFAULT_PORT
    except ValueError:
        return None, "JOBBOT_SMTP_PORT is not a number"
    if not 0 < port < 65536:
        return None, "JOBBOT_SMTP_PORT is out of range"
    if address_problem(sender):
        return None, "JOBBOT_SMTP_FROM is not a valid address"
    user = os.environ.get("JOBBOT_SMTP_USER", "")
    password = os.environ.get("JOBBOT_SMTP_PASSWORD", "")
    if user and not password:
        return None, "JOBBOT_SMTP_USER is set without JOBBOT_SMTP_PASSWORD"
    return {
        "host": host,
        "port": port,
        "security": security,
        "user": user,
        "password": password,
        "from": sender,
    }, None


def configured() -> bool:
    found, error = settings()
    return found is not None and error is None


def split_outbox(text: str) -> tuple[str, str]:
    """Subject from the first Subject: line. Body is the rest of the file."""
    lines = text.splitlines()
    if lines and lines[0].lower().startswith("subject:"):
        subject = lines[0].split(":", 1)[1].strip() or FALLBACK_SUBJECT
        rest = lines[1:]
        if rest and not rest[0].strip():
            rest = rest[1:]
        return subject, "\n".join(rest) + "\n"
    return FALLBACK_SUBJECT, text


def build_message(path: Path, recipient: str, sender: str) -> EmailMessage:
    subject, body = split_outbox(path.read_text(encoding="utf-8"))
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = sender
    message["To"] = recipient
    message["Date"] = formatdate(localtime=True)
    message["Message-ID"] = make_msgid(domain=sender.rsplit("@", 1)[-1])
    message.set_content(body, charset="utf-8")
    return message


def _scrub(detail: str, config: dict) -> str:
    for secret in (config.get("password"), config.get("user"), config.get("host")):
        if secret:
            detail = detail.replace(secret, "***")
    return detail[:300]


def _result(sent: bool, detail: str) -> dict:
    return {"sent": sent, "detail": detail}


def send_outbox(path: Path, recipient: object) -> dict:
    """Send one outbox file. Never raises. Returns {"sent": bool, "detail": str}."""
    config, error = settings()
    if error:
        return _result(False, f"not sent: {error}")
    if config is None:
        return _result(False, "not sent: email is off (JOBBOT_SMTP_HOST and JOBBOT_SMTP_FROM are not set)")
    problem = address_problem(recipient)
    if problem:
        return _result(False, f"not sent: {problem}")
    if not path.is_file():
        return _result(False, "not sent: the outbox file is missing")
    recipient = str(recipient).strip()
    try:
        message = build_message(path, recipient, config["from"])
        context = ssl.create_default_context()
        if config["security"] == "ssl":
            server = smtplib.SMTP_SSL(config["host"], config["port"], timeout=TIMEOUT_SECONDS, context=context)
        else:
            server = smtplib.SMTP(config["host"], config["port"], timeout=TIMEOUT_SECONDS)
        with server as smtp:
            if config["security"] == "starttls":
                smtp.starttls(context=context)
            if config["user"]:
                smtp.login(config["user"], config["password"])
            smtp.send_message(message, from_addr=config["from"], to_addrs=[recipient])
    except Exception as exc:  # noqa: BLE001 - every failure becomes a recorded result
        return _result(False, "not sent: " + _scrub(f"{type(exc).__name__}: {exc}", config))
    return _result(True, f"sent to {recipient}")
