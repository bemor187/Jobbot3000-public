"""jobbot serve warns when it listens beyond this machine without a token (issue 59)."""

from __future__ import annotations

import pytest

from jobbot.cli import serve_warning


@pytest.mark.parametrize("host", ["0.0.0.0", "100.64.0.7", "::"])
def test_warns_on_open_host_without_token(host, monkeypatch):
    monkeypatch.delenv("JOBBOT_OPERATOR_TOKEN", raising=False)
    warning = serve_warning(host)
    assert warning and "JOBBOT_OPERATOR_TOKEN" in warning and host in warning


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "::1", "127.0.0.2"])
def test_no_warning_on_loopback(host, monkeypatch):
    monkeypatch.delenv("JOBBOT_OPERATOR_TOKEN", raising=False)
    assert serve_warning(host) is None


def test_no_warning_with_token(monkeypatch):
    monkeypatch.setenv("JOBBOT_OPERATOR_TOKEN", "op-token")
    assert serve_warning("0.0.0.0") is None
