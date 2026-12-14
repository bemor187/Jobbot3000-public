"""Request body limits, applied before a route reads the body."""

from __future__ import annotations

import json
import os

UPLOAD_PATH = "/api/v1/parse"
# The parse route checks 8 MB of file itself. Leave room for multipart framing.
UPLOAD_LIMIT = 9_000_000


def max_body_bytes() -> int:
    return max(1, int(os.environ.get("JOBBOT_MAX_BODY_BYTES", str(1_000_000))))


def limit_for(path: str) -> int:
    return UPLOAD_LIMIT if path == UPLOAD_PATH else max_body_bytes()


async def _send_413(send) -> None:
    body = json.dumps({"detail": "Request body is too large."}).encode("utf-8")
    await send(
        {
            "type": "http.response.start",
            "status": 413,
            "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
        }
    )
    await send({"type": "http.response.body", "body": body})


class BodyLimit:
    """Pure ASGI middleware: 413 by Content-Length, or once a streamed body passes the limit."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        limit = limit_for(scope.get("path", ""))
        headers = dict(scope.get("headers") or [])
        declared = headers.get(b"content-length")
        if declared is not None:
            try:
                if int(declared) > limit:
                    await _send_413(send)
                    return
            except ValueError:
                pass
        seen = 0
        started = False
        rejected = False

        async def limited_receive():
            nonlocal seen, rejected
            if rejected:
                return {"type": "http.disconnect"}
            message = await receive()
            if message.get("type") == "http.request":
                seen += len(message.get("body", b""))
                if seen > limit:
                    # Answer now. The route sees a disconnect, and anything it sends is dropped.
                    rejected = True
                    if not started:
                        await _send_413(send)
                    return {"type": "http.disconnect"}
            return message

        async def tracked_send(message):
            nonlocal started
            if rejected:
                return
            if message.get("type") == "http.response.start":
                started = True
            await send(message)

        await self.app(scope, limited_receive, tracked_send)
