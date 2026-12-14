"""jobbot serve checks number settings before it starts (issue 63)."""

from __future__ import annotations

from jobbot import cli


def _clear(monkeypatch):
    for name in cli.NUMBER_SETTINGS:
        monkeypatch.delenv(name, raising=False)


def test_all_unset_is_fine(monkeypatch):
    _clear(monkeypatch)
    assert cli.setting_problems() == []


def test_bad_and_negative_values_are_named(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("JOBBOT_PREMIUM_MONTHLY_CAPACITY", "20a")
    monkeypatch.setenv("JOBBOT_RATE_FREE", "-1")
    monkeypatch.setenv("JOBBOT_MAX_BODY_BYTES", "0")
    problems = cli.setting_problems()
    assert len(problems) == 3
    joined = "\n".join(problems)
    assert "JOBBOT_PREMIUM_MONTHLY_CAPACITY" in joined and "'20a'" in joined
    assert "JOBBOT_RATE_FREE is -1" in joined
    assert "JOBBOT_MAX_BODY_BYTES is 0" in joined


def test_serve_exits_before_starting_on_a_bad_value(monkeypatch, capsys):
    _clear(monkeypatch)
    monkeypatch.setenv("JOBBOT_RATE_PREMIUM", "lots")

    def never(*args, **kwargs):
        raise AssertionError("server should not start")

    monkeypatch.setattr(cli.uvicorn, "run", never)
    assert cli.main(["serve"]) == 2
    assert "JOBBOT_RATE_PREMIUM" in capsys.readouterr().err


def test_good_values_start_the_server(monkeypatch):
    _clear(monkeypatch)
    monkeypatch.setenv("JOBBOT_RATE_PREMIUM", " 50 ")
    started = {}
    monkeypatch.setattr(cli.uvicorn, "run", lambda *a, **k: started.update(k))
    assert cli.main(["serve"]) == 0
    assert started["host"] == "127.0.0.1"
