"""Browser click-through of the web app (issue 159).

Runs when Playwright and its Chromium are installed (requirements-dev.txt, then
`.venv/bin/python -m playwright install chromium`); skipped otherwise, as in CI today.
No model is used: the model address points at a closed port, so packets come from the template.
"""

from __future__ import annotations

import json
import socket
import threading
import time
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")
uvicorn = pytest.importorskip("uvicorn")

SAMPLE_JOBS = Path(__file__).resolve().parents[1] / "fixtures" / "sample-jobs.json"
PASSWORD = "browser test password"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture()
def browser():
    with sync_api.sync_playwright() as playwright:
        try:
            launched = playwright.chromium.launch()
        except Exception as exc:  # browser not downloaded
            pytest.skip(f"Chromium for Playwright is not installed: {exc}")
        yield launched
        launched.close()


def _serve(monkeypatch, tmp_path, **settings):
    monkeypatch.setenv("JOBBOT_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("JOBBOT_OLLAMA_URL", f"http://127.0.0.1:{_free_port()}")
    monkeypatch.delenv("JOBBOT_OPERATOR_TOKEN", raising=False)
    for name, value in settings.items():
        monkeypatch.setenv(name, value)
    from jobbot.api import app

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    return server, thread, f"http://127.0.0.1:{port}"


@pytest.fixture()
def self_hosted(monkeypatch, tmp_path):
    server, thread, url = _serve(monkeypatch, tmp_path)
    yield url
    server.should_exit = True
    thread.join(timeout=10)


@pytest.fixture()
def hosted(monkeypatch, tmp_path):
    server, thread, url = _serve(
        monkeypatch, tmp_path, JOBBOT_ACCOUNTS="1", JOBBOT_COOKIE_SECURE="0", JOBBOT_OPERATOR_TOKEN="op-browser-123"
    )
    yield url
    server.should_exit = True
    thread.join(timeout=10)


def _cnc_job() -> dict:
    return next(job for job in json.loads(SAMPLE_JOBS.read_text(encoding="utf-8")) if job["title"] == "CNC Machinist")


def _write_packet(page) -> None:
    """From a saved profile: fill in a job, write the packet, and check what comes back."""
    job = _cnc_job()
    page.click("nav button[data-panel=jobs]")
    page.fill("#job-title", job["title"])
    page.fill("#job-company", job["company"])
    page.fill("#job-location", job["location"])
    page.fill("#job-description", job["description"])
    page.click("#generate")
    sync_api.expect(page.locator("#packet")).to_be_visible(timeout=60_000)
    sync_api.expect(page.locator("#resume-view")).to_contain_text("Jordan Rivera")
    sync_api.expect(page.locator("#letter-view")).not_to_be_empty()
    sync_api.expect(page.locator("#notes-box")).to_be_visible()
    page.click("#notes-box summary")
    sync_api.expect(page.locator("#notes-view")).to_contain_text("keyword", ignore_case=True)


def test_first_visit_to_packet_and_downloads(browser, self_hosted):
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(self_hosted)
    sync_api.expect(page.locator("#welcome")).to_be_visible()
    page.click("#welcome-sample")
    sync_api.expect(page.locator("#welcome")).to_be_hidden()
    sync_api.expect(page.locator("#access")).to_be_visible()

    _write_packet(page)
    with page.expect_download() as notes:
        page.click("#download-notes")
    assert notes.value.suggested_filename == "notes.md"
    with page.expect_download() as resume:
        page.click("#download-pdf")
    assert resume.value.suggested_filename.endswith(".pdf")

    page.reload()
    sync_api.expect(page.locator("#welcome")).to_be_hidden()
    sync_api.expect(page.locator("#setup-status")).to_contain_text("Loaded the profile")
    assert errors == []


def test_hosted_sign_up_packet_and_delete_account(browser, hosted):
    page = browser.new_page()
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(hosted)
    sync_api.expect(page.locator("#signin")).to_be_visible()
    sync_api.expect(page.locator("#setup")).to_be_hidden()

    page.fill("#signin-email", "browser@example.com")
    page.fill("#signin-password", PASSWORD)
    page.click("#signup-button")
    sync_api.expect(page.locator("#signin-status")).to_contain_text("18 or older")
    page.check("#signup-agree")
    page.click("#signup-button")
    sync_api.expect(page.locator("#account-email")).to_have_text("browser@example.com")
    sync_api.expect(page.locator("#have-code")).to_be_hidden()

    page.click("#welcome-sample")
    sync_api.expect(page.locator("#setup-status")).not_to_be_empty()
    _write_packet(page)

    page.click("#signout")
    sync_api.expect(page.locator("#signin")).to_be_visible()
    page.fill("#signin-email", "browser@example.com")
    page.fill("#signin-password", PASSWORD)
    page.click("#signin-button")
    sync_api.expect(page.locator("#account-email")).to_have_text("browser@example.com")
    sync_api.expect(page.locator("#setup-status")).to_contain_text("Loaded the profile")

    page.click("nav button[data-panel=plan]")
    page.once("dialog", lambda dialog: dialog.accept(PASSWORD))
    page.click("#delete-account")
    sync_api.expect(page.locator("#signin")).to_be_visible()
    page.fill("#signin-email", "browser@example.com")
    page.fill("#signin-password", PASSWORD)
    page.click("#signin-button")
    sync_api.expect(page.locator("#signin-status")).to_contain_text("wrong")
    assert errors == []
