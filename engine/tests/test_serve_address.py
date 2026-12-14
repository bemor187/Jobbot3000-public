"""jobbot serve listens where JOBBOT_HOST and JOBBOT_PORT say (issue 135)."""

from __future__ import annotations

from jobbot import cli


def test_flags_then_settings_then_defaults(monkeypatch):
    monkeypatch.delenv("JOBBOT_HOST", raising=False)
    monkeypatch.delenv("JOBBOT_PORT", raising=False)
    assert cli.serve_address(None, None) == ("127.0.0.1", 8765)
    monkeypatch.setenv("JOBBOT_HOST", "100.64.0.7")
    monkeypatch.setenv("JOBBOT_PORT", "8799")
    assert cli.serve_address(None, None) == ("100.64.0.7", 8799)
    assert cli.serve_address("127.0.0.1", 9000) == ("127.0.0.1", 9000)


def test_bad_port_is_a_setting_error(monkeypatch):
    for bad in ("http", "0", "-1"):
        monkeypatch.setenv("JOBBOT_PORT", bad)
        assert any("JOBBOT_PORT" in line for line in cli.setting_problems())


def test_serve_uses_the_settings(monkeypatch):
    seen = {}
    monkeypatch.setenv("JOBBOT_PORT", "8799")
    monkeypatch.delenv("JOBBOT_HOST", raising=False)
    monkeypatch.setattr(cli.uvicorn, "run", lambda app, host, port, reload: seen.update(host=host, port=port))
    assert cli.main(["serve"]) == 0
    assert seen == {"host": "127.0.0.1", "port": 8799}


def test_shell_model_settings_do_not_reach_tests():
    """Issue 137: conftest clears them, so the fake-server tests behave the same everywhere."""
    import os

    from conftest import MODEL_SETTINGS

    assert not [name for name in MODEL_SETTINGS if name in os.environ]
