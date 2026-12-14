"""Shared test setup.

Every test runs with the local model settings cleared, so a shell that exports the Mac's
LM Studio settings (ops/MODEL_ON_MAC.md) neither breaks the fake-server tests nor sends
them to the real model (issue 137). Tests marked live_model keep the shell's settings.
"""

from __future__ import annotations

import pytest

MODEL_SETTINGS = (
    "JOBBOT_MODEL_API",
    "JOBBOT_MODEL_API_KEY",
    "JOBBOT_MODEL_TIMEOUT_SECONDS",
    "JOBBOT_OLLAMA_URL",
    "JOBBOT_OLLAMA_MODEL",
    "JOBBOT_ALLOW_REMOTE_OLLAMA",
)


def pytest_configure(config):
    config.addinivalue_line("markers", "live_model: runs against the real local model with the shell's settings")


@pytest.fixture(autouse=True)
def _no_model_settings_from_the_shell(request, monkeypatch):
    if request.node.get_closest_marker("live_model"):
        return
    for name in MODEL_SETTINGS:
        monkeypatch.delenv(name, raising=False)
