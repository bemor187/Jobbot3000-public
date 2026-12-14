"""Paid work uses the local model before free work (issue 26). Shared fixtures come from test_engine.py."""

from __future__ import annotations

import threading
import time

import pytest

from jobbot import generate
from test_engine import _job, jobs, profile  # noqa: F401  (pytest fixtures)


@pytest.fixture()
def fake_model(monkeypatch):
    """A model that is up and blocks until told to finish. It returns no draft, so the template is kept."""
    monkeypatch.setattr(generate, "ollama_url", lambda: "http://127.0.0.1:11434")
    monkeypatch.setattr(generate, "ollama_up", lambda: True)
    monkeypatch.setattr(generate, "MODEL_GATE", generate.ModelGate())
    state = {"order": [], "release": threading.Event(), "started": threading.Event()}

    def draft(profile, job, fallback_resume):
        state["order"].append(threading.current_thread().name)
        state["started"].set()
        state["release"].wait(5)
        return None

    monkeypatch.setattr(generate, "_ollama_draft", draft)
    return state


def _run(name, profile, job, tier, results):
    def target():
        results[name] = generate.build_packet(profile, job, use_ollama=True, tier=tier)

    thread = threading.Thread(target=target, name=name)
    thread.start()
    return thread


def _wait_for_waiters(count):
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        with generate.MODEL_GATE._cond:
            if generate.MODEL_GATE._paid_waiting >= count:
                return
        time.sleep(0.01)
    raise AssertionError("paid caller never started waiting")


def test_free_request_falls_back_to_template_while_paid_runs(fake_model, monkeypatch, profile, jobs):
    monkeypatch.setenv("JOBBOT_FREE_WAIT_SECONDS", "0.2")
    job = _job(jobs, "CNC Machinist")
    results = {}
    paid = _run("paid", profile, job, "premium", results)
    assert fake_model["started"].wait(2)
    started = time.monotonic()
    free = generate.build_packet(profile, job, use_ollama=True, tier="free")
    assert time.monotonic() - started < 2
    assert free["generator"] == "template"
    assert generate.FREE_WAITED_NOTE in free["documents"]["notes_markdown"]
    assert free["honesty"]["passed"] is True
    fake_model["release"].set()
    paid.join(5)
    assert generate.FREE_WAITED_NOTE not in results["paid"]["documents"]["notes_markdown"]
    assert fake_model["order"] == ["paid"]


def test_paid_waiter_goes_before_free_waiter(fake_model, monkeypatch, profile, jobs):
    monkeypatch.setenv("JOBBOT_FREE_WAIT_SECONDS", "5")
    job = _job(jobs, "CNC Machinist")
    results = {}
    first = _run("first-paid", profile, job, "self_serve", results)
    assert fake_model["started"].wait(2)
    free = _run("free", profile, job, "free", results)
    time.sleep(0.1)
    second = _run("second-paid", profile, job, "premium", results)
    _wait_for_waiters(1)
    fake_model["release"].set()
    for thread in (first, free, second):
        thread.join(10)
    assert fake_model["order"] == ["first-paid", "second-paid", "free"]
    assert generate.FREE_WAITED_NOTE not in results["free"]["documents"]["notes_markdown"]


def test_template_path_does_not_wait_when_model_is_down(monkeypatch, profile, jobs):
    monkeypatch.setattr(generate, "ollama_up", lambda: False)
    gate = generate.ModelGate()
    assert gate.acquire(paid=True, timeout=0)
    monkeypatch.setattr(generate, "MODEL_GATE", gate)
    monkeypatch.setenv("JOBBOT_FREE_WAIT_SECONDS", "5")
    started = time.monotonic()
    packet = generate.build_packet(profile, _job(jobs, "CNC Machinist"), use_ollama=True, tier="free")
    assert time.monotonic() - started < 1
    assert packet["generator"] == "template"
    assert generate.FREE_WAITED_NOTE not in packet["documents"]["notes_markdown"]
