"""Transport route and authentication tests for fleet mail activity."""

from __future__ import annotations

import asyncio
import json
import unittest
from unittest.mock import patch

from starlette.requests import Request
from starlette.responses import JSONResponse

from transport import server
from transport.auth import BearerAuthMiddleware, TransportSecretMiddleware


_TEST_LOOP = asyncio.new_event_loop()
asyncio.set_event_loop(_TEST_LOOP)


def _run(awaitable):
    return _TEST_LOOP.run_until_complete(awaitable)


async def _receive():
    return {"type": "http.request", "body": b"", "more_body": False}


def _request_scope(path: str = "/internal/crews/mail-activity", headers=()) -> dict:
    return {
        "type": "http",
        "method": "GET",
        "path": path,
        "query_string": b"",
        "headers": list(headers),
    }


def _invoke_handler(handler, *, registry_crews, reader):
    scope = _request_scope()
    messages: list[dict] = []

    async def _send(message):
        messages.append(message)

    class _Registry:
        _reg = {"crews": registry_crews}

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    async def _invoke():
        request = Request(scope, _receive)
        response = await handler(request)
        await response(scope, _receive, _send)

    with (
        patch.object(server, "registry", _Registry()),
        patch("transport.podman._get_podman", return_value=object()),
        patch("transport.mail_activity.read_crew_mail_activity", side_effect=reader),
    ):
        _run(_invoke())

    status = next(message["status"] for message in messages if message["type"] == "http.response.start")
    body = b"".join(message.get("body", b"") for message in messages if message["type"] == "http.response.body")
    return status, json.loads(body)


class TestInternalMailActivityHandler(unittest.TestCase):
    def test_returns_complete_aggregate_summaries_without_message_metadata(self):
        buckets = [0] * 60
        buckets[10] = 2
        crews = {
            "alpha": {"container": "gs-alpha", "status": "stopped"},
            "beta": {"container": "gs-beta", "status": "running"},
        }

        def reader(_podman, container, *, window_end):
            self.assertTrue(window_end.tzinfo)
            if container == "gs-beta":
                raise RuntimeError("archive unavailable")
            return {"retained_total": 5, "buckets": buckets}

        status, body = _invoke_handler(
            server._handle_internal_crew_mail_activity_get,
            registry_crews=crews,
            reader=reader,
        )

        self.assertEqual(status, 200)
        self.assertEqual(set(body), {"window_start", "window_end", "bucket_seconds", "crews"})
        self.assertEqual(body["bucket_seconds"], 60)
        self.assertEqual(len(body["window_start"]), len(body["window_end"]))
        self.assertEqual(body["crews"], [
            {"crew_id": "alpha", "available": True, "retained_total": 5, "buckets": buckets},
            {"crew_id": "beta", "available": False},
        ])
        encoded = json.dumps(body)
        for secret in ("Message-ID", "From", "Subject", "private body"):
            self.assertNotIn(secret, encoded)

    def test_empty_registry_returns_an_empty_crew_list(self):
        status, body = _invoke_handler(
            server._handle_internal_crew_mail_activity_get,
            registry_crews={},
            reader=lambda *_args, **_kwargs: self.fail("no crew should be read"),
        )
        self.assertEqual(status, 200)
        self.assertEqual(body["crews"], [])


class TestInternalMailActivityAuth(unittest.TestCase):
    def _app(self):
        async def _handler(_request):
            return JSONResponse({"crews": []})

        async def _inner(_scope, _receive, _send):
            raise AssertionError("internal route must not fall through to the bearer app")

        bearer = BearerAuthMiddleware(
            _inner,
            api_key="operator-key",
            public_routes={("GET", "/internal/crews/mail-activity"): _handler},
        )
        return TransportSecretMiddleware(bearer, transport_secret="transport-secret")

    def _request(self, headers):
        messages: list[dict] = []

        async def _send(message):
            messages.append(message)

        _run(self._app()(_request_scope(headers=headers), _receive, _send))
        status = next(message["status"] for message in messages if message["type"] == "http.response.start")
        body = b"".join(message.get("body", b"") for message in messages if message["type"] == "http.response.body")
        return status, body

    def test_missing_or_invalid_transport_token_is_401(self):
        for headers in ((), ((b"x-transport-token", b"wrong"),)):
            with self.subTest(headers=headers):
                status, _body = self._request(headers)
                self.assertEqual(status, 401)

    def test_valid_transport_token_reaches_public_internal_route(self):
        status, body = self._request(((b"x-transport-token", b"transport-secret"),))
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"crews": []})


if __name__ == "__main__":
    unittest.main()
