"""Send a real confirmation email over SMTP to a small server on 127.0.0.1.

The other email tests swap out smtplib. These go over a real socket, so the
message on the wire, the envelope and the error paths are checked without a
mailbox or any secret.
"""

from __future__ import annotations

import email
import email.policy
import socketserver
import threading

import pytest
from jobbot import mailer


class _SMTPHandler(socketserver.StreamRequestHandler):
    def _say(self, line: str) -> None:
        self.wfile.write((line + "\r\n").encode("ascii"))

    def handle(self) -> None:
        box = self.server.box
        if box["mode"] == "hang_up":
            return
        self._say("220 test ESMTP")
        while True:
            raw = self.rfile.readline()
            if not raw:
                return
            command = raw.decode("utf-8", "replace").strip()
            upper = command.upper()
            if upper.startswith("EHLO") or upper.startswith("HELO"):
                self.wfile.write(b"250-test\r\n250-8BITMIME\r\n250 SMTPUTF8\r\n")
            elif upper.startswith("MAIL FROM:"):
                box["mail_from"] = command[10:].strip()
                self._say("250 ok")
            elif upper.startswith("RCPT TO:"):
                if box["mode"] == "refuse_rcpt":
                    self._say("550 no such user")
                else:
                    box["rcpt_to"].append(command[8:].strip())
                    self._say("250 ok")
            elif upper == "DATA":
                self._say("354 end with .")
                lines = []
                while True:
                    line = self.rfile.readline()
                    if line in (b".\r\n", b".\n", b""):
                        break
                    if line.startswith(b".."):
                        line = line[1:]
                    lines.append(line)
                box["data"] = b"".join(lines)
                self._say("250 queued")
            elif upper == "QUIT":
                self._say("221 bye")
                return
            else:
                self._say("250 ok")


@pytest.fixture()
def smtp_server(monkeypatch):
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), _SMTPHandler)
    server.daemon_threads = True
    server.box = {"mode": "accept", "mail_from": None, "rcpt_to": [], "data": b""}
    threading.Thread(target=server.serve_forever, daemon=True).start()
    for name in ("JOBBOT_SMTP_USER", "JOBBOT_SMTP_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("JOBBOT_SMTP_HOST", "127.0.0.1")
    monkeypatch.setenv("JOBBOT_SMTP_PORT", str(server.server_address[1]))
    monkeypatch.setenv("JOBBOT_SMTP_FROM", "jobbot@example.com")
    monkeypatch.setenv("JOBBOT_SMTP_SECURITY", "none")
    yield server.box
    server.shutdown()
    server.server_close()


def _outbox(tmp_path, text):
    path = tmp_path / "outbox.txt"
    path.write_text(text, encoding="utf-8")
    return path


def test_message_arrives_with_subject_body_and_envelope(smtp_server, tmp_path):
    path = _outbox(
        tmp_path,
        "Subject: Applied: CNC Machinist at Example Co\n\n"
        "Job link: https://jobs.example.com/123\n"
        "Résumé: resume.pdf\n"
        ".a line that starts with a dot\n",
    )
    result = mailer.send_outbox(path, "person@example.com")
    assert result == {"sent": True, "detail": "sent to person@example.com"}
    assert smtp_server["mail_from"].startswith("<jobbot@example.com>")
    assert smtp_server["rcpt_to"] == ["<person@example.com>"]
    message = email.message_from_bytes(smtp_server["data"], policy=email.policy.default)
    assert message["Subject"] == "Applied: CNC Machinist at Example Co"
    assert message["From"] == "jobbot@example.com"
    assert message["To"] == "person@example.com"
    assert message["Message-ID"].endswith("@example.com>")
    body = message.get_content()
    assert "https://jobs.example.com/123" in body
    assert "Résumé: resume.pdf" in body
    assert ".a line that starts with a dot" in body


def test_refused_recipient_is_reported_not_raised(smtp_server, tmp_path):
    smtp_server["mode"] = "refuse_rcpt"
    result = mailer.send_outbox(_outbox(tmp_path, "Subject: Hi\n\nBody\n"), "person@example.com")
    assert result["sent"] is False
    assert result["detail"].startswith("not sent: SMTPRecipientsRefused")
    assert smtp_server["data"] == b""


def test_server_that_hangs_up_is_reported_not_raised(smtp_server, tmp_path):
    smtp_server["mode"] = "hang_up"
    result = mailer.send_outbox(_outbox(tmp_path, "Subject: Hi\n\nBody\n"), "person@example.com")
    assert result["sent"] is False
    assert result["detail"].startswith("not sent: ")
    assert "127.0.0.1" not in result["detail"]


def test_nothing_listening_is_reported_not_raised(monkeypatch, tmp_path):
    import socket

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    for name in ("JOBBOT_SMTP_USER", "JOBBOT_SMTP_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("JOBBOT_SMTP_HOST", "127.0.0.1")
    monkeypatch.setenv("JOBBOT_SMTP_PORT", str(port))
    monkeypatch.setenv("JOBBOT_SMTP_FROM", "jobbot@example.com")
    monkeypatch.setenv("JOBBOT_SMTP_SECURITY", "none")
    result = mailer.send_outbox(_outbox(tmp_path, "Subject: Hi\n\nBody\n"), "person@example.com")
    assert result["sent"] is False
    assert "ConnectionRefusedError" in result["detail"]
