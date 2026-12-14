"""The operator token is compared in constant time (issue 37). Shared fixtures come from test_engine.py."""

from __future__ import annotations

from test_engine import client  # noqa: F401  (pytest fixture)

ROUTE = "/api/v1/operator/queue"


def test_right_token_is_accepted(client, monkeypatch):
    monkeypatch.setenv("JOBBOT_OPERATOR_TOKEN", "s3cret-token")
    assert client.get(ROUTE, headers={"x-jobbot-token": "s3cret-token"}).status_code == 200


def test_wrong_token_is_refused(client, monkeypatch):
    monkeypatch.setenv("JOBBOT_OPERATOR_TOKEN", "s3cret-token")
    assert client.get(ROUTE, headers={"x-jobbot-token": "s3cret-tokeX"}).status_code == 401
    assert client.get(ROUTE, headers={"x-jobbot-token": "s3cret"}).status_code == 401


def test_missing_or_empty_header_is_refused(client, monkeypatch):
    monkeypatch.setenv("JOBBOT_OPERATOR_TOKEN", "s3cret-token")
    assert client.get(ROUTE).status_code == 401
    assert client.get(ROUTE, headers={"x-jobbot-token": ""}).status_code == 401


def test_non_ascii_header_is_refused_not_crashed(client, monkeypatch):
    monkeypatch.setenv("JOBBOT_OPERATOR_TOKEN", "s3cret-token")
    assert client.get(ROUTE, headers={"x-jobbot-token": "s3cret-tökén".encode("utf-8")}).status_code == 401


def test_no_token_set_keeps_routes_open(client, monkeypatch):
    monkeypatch.delenv("JOBBOT_OPERATOR_TOKEN", raising=False)
    assert client.get(ROUTE).status_code == 200
