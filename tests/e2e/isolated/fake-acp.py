#!/usr/bin/env python3
"""Small deterministic ACP stdio agent used only by isolated E2E tests."""
from __future__ import annotations

import json
import sys

FIXTURE_REPLY = "ghostship isolated E2E fixture reply"
_session_id = "ghostship-e2e-session"


def _read_message():
    headers: dict[str, str] = {}
    while True:
        line = sys.stdin.buffer.readline()
        if not line:
            return None
        if line in (b"\r\n", b"\n"):
            break
        name, separator, value = line.decode("ascii", errors="replace").partition(":")
        if separator:
            headers[name.strip().lower()] = value.strip()
    length = int(headers.get("content-length", "0"))
    if length <= 0:
        raise ValueError("ACP frame is missing Content-Length")
    payload = sys.stdin.buffer.read(length)
    if len(payload) != length:
        raise EOFError("truncated ACP frame")
    return json.loads(payload)


def _write_message(message: dict) -> None:
    body = json.dumps(message, separators=(",", ":")).encode("utf-8")
    sys.stdout.buffer.write(f"Content-Length: {len(body)}\r\n\r\n".encode("ascii"))
    sys.stdout.buffer.write(body)
    sys.stdout.buffer.flush()


def _response(message_id, result: dict) -> None:
    _write_message({"jsonrpc": "2.0", "id": message_id, "result": result})


def main() -> int:
    global _session_id
    while True:
        message = _read_message()
        if message is None:
            return 0
        method = message.get("method")
        message_id = message.get("id")
        if message_id is None:
            continue
        params = message.get("params") or {}

        if method == "initialize":
            _response(message_id, {
                "protocolVersion": 1,
                "agentInfo": {"name": "ghostship-e2e-fixture", "version": "1"},
                "agentCapabilities": {
                    "loadSession": False,
                    "promptCapabilities": {
                        "image": False,
                        "audio": False,
                        "embeddedContext": False,
                    },
                },
                "authMethods": [],
            })
        elif method == "session/new":
            _session_id = "ghostship-e2e-session"
            _response(message_id, {"sessionId": _session_id})
        elif method == "session/prompt":
            _session_id = str(params.get("sessionId") or _session_id)
            _write_message({
                "jsonrpc": "2.0",
                "method": "session/update",
                "params": {
                    "sessionId": _session_id,
                    "update": {
                        "sessionUpdate": "agent_message_chunk",
                        "content": {"type": "text", "text": FIXTURE_REPLY},
                    },
                },
            })
            _response(message_id, {"stopReason": "end_turn"})
        else:
            # The gateway can send cancellation and optional session settings;
            # the fixture has no mutable agent state, so acknowledge them.
            _response(message_id, {})


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (BrokenPipeError, EOFError):
        raise SystemExit(0)
