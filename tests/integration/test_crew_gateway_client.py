"""Exercise the gateway client with the installed HTTP library."""

import json
import threading
from concurrent.futures import Future

import httpx2 as httpx
import pytest

from transport import lifecycle
from transport.crew_gateway import (
    CrewGatewayClient,
    CrewUnresponsiveError,
    GatewayAcceptanceUnknown,
    GatewayRefusal,
    classify_gateway_refusal,
)


CREW = {"container": "gs-contract", "cookie": "test-cookie", "acp_backend": "codex"}


def test_gateway_wire_contract():
    seen = []

    def handle(request):
        seen.append(request)
        return httpx.Response(200, json={"id": "accepted"})

    with httpx.Client(transport=httpx.MockTransport(handle)) as http:
        client = CrewGatewayClient(http, refresh_cookie=None, restore_crew=None, removed_crew=object())
        result = client.request_with_recovery(CREW, "contract", "POST", "/api/spawn", json={"task": "hello"})
        with pytest.raises(ValueError, match="X-Internal-Secret"):
            client.request(CREW, "GET", "/api/spawn", headers={"X-Internal-Secret": "blocked"})

    assert result == {"id": "accepted"}
    assert len(seen) == 1
    request = seen[0]
    assert str(request.url) == "http://gs-contract:5476/api/spawn"
    assert request.headers["origin"] == "http://gs-contract:5476"
    assert request.headers["cookie"] == "mc_token_5476=test-cookie"
    assert json.loads(request.content) == {"task": "hello", "backend": "codex"}


def test_gateway_restoration_can_make_one_shot_request(monkeypatch):
    seen = []

    def handle(request):
        seen.append(request.url.path)
        if seen == ["/api/spawn/worker"]:
            return httpx.Response(403, headers={"X-Auth-Required": "true"},
                                  json={"code": "forbidden", "error": "token expired"})
        return httpx.Response(200, json={"done": True})

    def restore(crew, crew_id):
        assert client.recovery_lock(crew_id).locked()
        assert lifecycle._crew_api(crew, "GET", "/api/ready") == {"done": True}
        return crew

    with httpx.Client(transport=httpx.MockTransport(handle)) as http:
        client = CrewGatewayClient(
            http, refresh_cookie=lambda *_: False, restore_crew=restore, removed_crew=object()
        )
        monkeypatch.setattr(lifecycle, "_gateway_client", client)
        assert lifecycle._get_recovery_lock("contract") is client.recovery_lock("contract")
        result = Future()

        def request():
            try:
                result.set_result(
                    lifecycle._crew_api_with_recovery(CREW, "contract", "GET", "/api/spawn/worker")
                )
            except BaseException as exc:
                result.set_exception(exc)

        threading.Thread(target=request, daemon=True).start()
        assert result.result(timeout=2) == {"done": True}
    assert seen == ["/api/spawn/worker", "/api/ready", "/api/spawn/worker"]


def test_recovery_error_redacts_real_http_response():
    def handle(_request):
        return httpx.Response(502, text="cookie=test-cookie mc_token_5476=other-cookie")

    with httpx.Client(transport=httpx.MockTransport(handle)) as http:
        client = CrewGatewayClient(
            http, refresh_cookie=lambda *_: True, restore_crew=lambda crew, _: crew, removed_crew=object()
        )
        with pytest.raises(CrewUnresponsiveError) as rejected:
            client.request_with_recovery(CREW, "contract", "POST", "/api/spawn", json={"task": "hello"})
    assert "HTTP 502" in str(rejected.value)
    assert "test-cookie" not in str(rejected.value)
    assert "other-cookie" not in str(rejected.value)


@pytest.mark.parametrize("path", ["/api/spawn", "/api/spawn/prior/continue", "/api/spawn/prior/steer", "/api/crons"])
@pytest.mark.parametrize("failure", ["disconnect", "server-error", "misleading-memory-error", "bad-json"])
def test_ambiguous_write_is_never_replayed(path, failure):
    submitted = []

    def handle(request):
        submitted.append(request)
        if failure == "disconnect":
            raise httpx.ReadError("response lost", request=request)
        if failure == "server-error":
            return httpx.Response(503, text="temporarily unavailable")
        if failure == "misleading-memory-error":
            return httpx.Response(503, text="upstream response lost during memory pressure")
        return httpx.Response(200, text="malformed")

    def unexpected_recovery(*_):
        pytest.fail("ambiguous write must never trigger write replay or crew recovery")

    with httpx.Client(transport=httpx.MockTransport(handle)) as http:
        client = CrewGatewayClient(
            http, refresh_cookie=unexpected_recovery, restore_crew=unexpected_recovery,
            removed_crew=object(),
        )
        with pytest.raises(GatewayAcceptanceUnknown):
            client.request_with_recovery(CREW, "contract", "POST", path, json={"task": "one"})
    assert len(submitted) == 1


@pytest.mark.parametrize("headers,body,retry", [
    ({"X-Auth-Required": "true"}, {"code": "forbidden", "error": "token expired"}, True),
    ({}, {"code": "forbidden", "error": "token expired"}, False),
    ({"X-Auth-Required": "true"}, {"code": "forbidden", "error": "origin mismatch"}, False),
])
def test_write_retries_only_after_explicit_refreshable_auth_refusal(headers, body, retry):
    calls = []
    refreshes = []

    def handle(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(403, headers=headers, json=body)
        return httpx.Response(200, json={"id": "accepted"})

    def refresh(crew, _crew_id):
        refreshes.append(True)
        crew["cookie"] = "fresh-cookie"
        return True

    with httpx.Client(transport=httpx.MockTransport(handle)) as http:
        client = CrewGatewayClient(http, refresh_cookie=refresh, restore_crew=None, removed_crew=object())
        if retry:
            assert client.request_with_recovery(
                dict(CREW), "contract", "POST", "/api/spawn", json={"task": "one"}
            ) == {"id": "accepted"}
            assert calls[1].headers["cookie"] == "mc_token_5476=fresh-cookie"
        else:
            with pytest.raises(httpx.HTTPStatusError):
                client.request_with_recovery(CREW, "contract", "POST", "/api/spawn", json={"task": "one"})
    assert len(calls) == 1 + retry
    assert len(refreshes) == retry


# ── TRN-391 1.1: read recovery branches ───────────────────────────────────────


def test_transient_get_503_is_retried_without_restore(monkeypatch):
    """Phase 0: a read that receives a transient 503 retries once and returns
    the successful response without starting an unnecessary restore."""
    calls = []
    restores = []
    sleeps = []

    def handle(request):
        calls.append(request.url.path)
        if len(calls) == 1:
            return httpx.Response(503, text="temporarily unavailable")
        return httpx.Response(200, json={"status": "ok"})

    def restore(crew, crew_id):
        restores.append(crew_id)
        return crew

    monkeypatch.setattr("transport.crew_gateway.time.sleep", sleeps.append)

    with httpx.Client(transport=httpx.MockTransport(handle)) as http:
        client = CrewGatewayClient(
            http, refresh_cookie=None, restore_crew=restore, removed_crew=object()
        )
        result = client.request_with_recovery(CREW, "contract", "GET", "/api/status")

    assert result == {"status": "ok"}
    assert calls == ["/api/status", "/api/status"]
    assert restores == []
    # Exactly one bounded backoff between the two attempts.
    assert len(sleeps) == 1


def test_network_error_with_healthy_probe_retries_without_restore():
    """Gateway already recovered: a read that fails to connect retries after
    a successful liveness probe, without restoring the crew."""
    calls = []
    restores = []

    def handle(request):
        path = request.url.path
        calls.append(path)
        if path == "/":
            # The liveness probe finds a healthy gateway.
            return httpx.Response(200, text="healthy")
        status_calls = [p for p in calls if p == "/api/status"]
        if len(status_calls) == 1:
            raise httpx.ConnectError("connection refused", request=request)
        return httpx.Response(200, json={"status": "ok"})

    def restore(crew, crew_id):
        restores.append(crew_id)
        return crew

    with httpx.Client(transport=httpx.MockTransport(handle)) as http:
        client = CrewGatewayClient(
            http, refresh_cookie=None, restore_crew=restore, removed_crew=object()
        )
        result = client.request_with_recovery(CREW, "contract", "GET", "/api/status")

    assert result == {"status": "ok"}
    assert calls == ["/api/status", "/", "/api/status"]
    assert restores == []


def test_unreachable_gateway_is_restored_before_retry():
    """Phase 2: when the gateway stays unreachable after a read failure, the
    recovery restores the crew before the single permitted retry."""
    calls = []
    restores = []

    def handle(request):
        path = request.url.path
        calls.append(path)
        if path == "/":
            raise httpx.ConnectError("connection refused", request=request)
        status_calls = [p for p in calls if p == "/api/status"]
        if len(status_calls) == 1:
            raise httpx.ConnectError("connection refused", request=request)
        return httpx.Response(200, json={"status": "restored"})

    def restore(crew, crew_id):
        restores.append(crew_id)
        return {**crew, "cookie": "post-restore-cookie"}

    with httpx.Client(transport=httpx.MockTransport(handle)) as http:
        client = CrewGatewayClient(
            http, refresh_cookie=None, restore_crew=restore, removed_crew=object()
        )
        result = client.request_with_recovery(CREW, "contract", "GET", "/api/status")

    assert result == {"status": "restored"}
    assert restores == ["contract"]
    assert calls == ["/api/status", "/", "/api/status"]


def test_failed_restoration_reports_unresponsive_error():
    """Phase 2 failure: a restore that raises is reported as a failed
    restoration, not silently retried."""

    def handle(request):
        if request.url.path == "/":
            raise httpx.ConnectError("connection refused", request=request)
        raise httpx.ConnectError("connection refused", request=request)

    def restore(crew, crew_id):
        raise RuntimeError("container restart failed")

    with httpx.Client(transport=httpx.MockTransport(handle)) as http:
        client = CrewGatewayClient(
            http, refresh_cookie=None, restore_crew=restore, removed_crew=object()
        )
        with pytest.raises(CrewUnresponsiveError, match="gateway restoration failed"):
            client.request_with_recovery(CREW, "contract", "GET", "/api/status")


def test_explicit_unsupported_steer_remains_available_to_follow_up_adapter():
    with httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(
        502, json={"code": "steer_failed", "error": "steer_unsupported: queue a follow-up"},
    ))) as http:
        client = CrewGatewayClient(http, refresh_cookie=None, restore_crew=None, removed_crew=object())
        with pytest.raises(httpx.HTTPStatusError) as rejected:
            client.request_with_recovery(
                CREW, "contract", "POST", "/api/spawn/task/steer", json={"message": "one"}
            )
    assert rejected.value.response.status_code == 502


# ── TRN-391 1.2: refusal classification and method-specific recovery ──────────


def _status_error(status: int, body) -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "http://gs-contract:5476/api/spawn")
    if isinstance(body, dict):
        response = httpx.Response(status, json=body, request=request)
    else:
        response = httpx.Response(status, text=body, request=request)
    return httpx.HTTPStatusError("gateway refusal", request=request, response=response)


@pytest.mark.parametrize("status,body,expected", [
    # busy — the gateway is alive but holds the conversation
    (409, {"code": "conversation_busy"}, GatewayRefusal.BUSY),
    # session-gone — the conversation no longer exists (both documented codes)
    (400, {"code": "conversation_gone"}, GatewayRefusal.SESSION_GONE),
    (404, {"code": "conversation_gone"}, GatewayRefusal.SESSION_GONE),
    # session-starting — the session is still coming up
    (503, {"code": "session_starting"}, GatewayRefusal.SESSION_STARTING),
    # restore-failed — resume failures in each documented shape
    (400, {"code": "resume_failed"}, GatewayRefusal.RESTORE_FAILED),
    (500, {"code": "spawn_rejected", "error": "resume_failed: boom"}, GatewayRefusal.RESTORE_FAILED),
    (500, {"code": "spawn_rejected", "error": "RuntimeError: resume_failed: boom"}, GatewayRefusal.RESTORE_FAILED),
    # everything else is a plain rejection
    (500, {"code": "spawn_rejected", "error": "sandbox unavailable"}, GatewayRefusal.REJECTED),
    (418, {"unexpected": "shape"}, GatewayRefusal.REJECTED),
])
def test_refusal_classification(status, body, expected):
    """Classification is verified independently of the request recovery path."""
    assert classify_gateway_refusal(_status_error(status, body)) is expected


def test_non_dict_body_classifies_as_rejected():
    assert classify_gateway_refusal(_status_error(500, "plain text")) is GatewayRefusal.REJECTED


def _no_recovery(*_args):
    pytest.fail("the request must not trigger credential refresh or crew restoration")


@pytest.mark.parametrize("status,body", [
    (409, {"code": "conversation_busy"}),
    (404, {"code": "conversation_gone"}),
    (400, {"code": "resume_failed"}),
])
def test_read_refusals_surface_without_recovery(status, body):
    """A read that receives a recognized refusal surfaces the gateway's
    HTTPStatusError directly — no refresh, no restore, one call."""
    calls = []

    def handle(request):
        calls.append(request.url.path)
        return httpx.Response(status, json=body)

    with httpx.Client(transport=httpx.MockTransport(handle)) as http:
        client = CrewGatewayClient(
            http, refresh_cookie=_no_recovery, restore_crew=_no_recovery, removed_crew=object()
        )
        with pytest.raises(httpx.HTTPStatusError):
            client.request_with_recovery(CREW, "contract", "GET", "/api/status")
    assert calls == ["/api/status"]


def test_get_session_starting_is_retried_once(monkeypatch):
    """GET 503 session_starting follows the documented GET-503 retry: one
    bounded retry, then the refusal surfaces."""
    monkeypatch.setattr("transport.crew_gateway.time.sleep", lambda _secs: None)
    calls = []

    def handle(request):
        calls.append(request.url.path)
        return httpx.Response(503, json={"code": "session_starting"})

    with httpx.Client(transport=httpx.MockTransport(handle)) as http:
        client = CrewGatewayClient(
            http, refresh_cookie=_no_recovery, restore_crew=_no_recovery, removed_crew=object()
        )
        with pytest.raises(httpx.HTTPStatusError):
            client.request_with_recovery(CREW, "contract", "GET", "/api/status")
    assert calls == ["/api/status", "/api/status"]


def test_steer_session_starting_stays_on_the_follow_up_path():
    """The steer follow-up path: session_starting on /steer is a recognized
    refusal the adapter handles — never an uncertain-acceptance error."""
    calls = []

    def handle(request):
        calls.append(request.url.path)
        return httpx.Response(503, json={"code": "session_starting"})

    with httpx.Client(transport=httpx.MockTransport(handle)) as http:
        client = CrewGatewayClient(
            http, refresh_cookie=_no_recovery, restore_crew=_no_recovery, removed_crew=object()
        )
        with pytest.raises(httpx.HTTPStatusError):
            client.request_with_recovery(
                CREW, "contract", "POST", "/api/spawn/task/steer", json={"message": "one"}
            )
    assert len(calls) == 1


@pytest.mark.parametrize("path", ["/api/spawn", "/api/spawn/prior/continue"])
def test_write_session_starting_is_uncertain_acceptance(path):
    """An unacknowledged write whose refusal cannot be safely replayed
    (session_starting on a non-steer write) reports unknown acceptance."""
    calls = []

    def handle(request):
        calls.append(request.url.path)
        return httpx.Response(503, json={"code": "session_starting"})

    with httpx.Client(transport=httpx.MockTransport(handle)) as http:
        client = CrewGatewayClient(
            http, refresh_cookie=_no_recovery, restore_crew=_no_recovery, removed_crew=object()
        )
        with pytest.raises(GatewayAcceptanceUnknown):
            client.request_with_recovery(CREW, "contract", "POST", path, json={"task": "one"})
    assert len(calls) == 1


def test_write_busy_refusal_surfaces_as_status_error():
    """A 4xx busy refusal on a write is a definite rejection, not an
    uncertain acceptance — the HTTPStatusError passes through unchanged."""
    calls = []

    def handle(request):
        calls.append(request.url.path)
        return httpx.Response(409, json={"code": "conversation_busy"})

    with httpx.Client(transport=httpx.MockTransport(handle)) as http:
        client = CrewGatewayClient(
            http, refresh_cookie=_no_recovery, restore_crew=_no_recovery, removed_crew=object()
        )
        with pytest.raises(httpx.HTTPStatusError) as rejected:
            client.request_with_recovery(CREW, "contract", "POST", "/api/spawn", json={"task": "one"})
    assert rejected.value.response.status_code == 409
    assert len(calls) == 1


def test_parallel_pickup_can_expire_while_one_reader_recovers():
    from transport.pickup_budget import PickupTimeout, pickup_budget

    recovering = threading.Event()
    release_recovery = threading.Event()
    recovered = Future()
    recovery_calls = []

    def restore(crew, crew_id):
        recovery_calls.append(crew_id)
        recovering.set()
        assert release_recovery.wait(2)
        return {**crew, "cookie": "recovered"}

    def request_handler(request):
        if request.url.path == "/":
            return httpx.Response(503)
        if "recovered" not in request.headers["cookie"]:
            raise httpx.ConnectError("fixture disconnect", request=request)
        return httpx.Response(200, json={"done": True})

    with httpx.Client(transport=httpx.MockTransport(request_handler)) as http:
        client = CrewGatewayClient(http, refresh_cookie=None, restore_crew=restore, removed_crew=object())

        def leader():
            try:
                with pickup_budget(2):
                    recovered.set_result(client.request_with_recovery(CREW, "contract", "GET", "/api/spawn"))
            except Exception as error:
                recovered.set_exception(error)

        thread = threading.Thread(target=leader)
        thread.start()
        try:
            assert recovering.wait(1)
            with pickup_budget(0.02), pytest.raises(PickupTimeout):
                client.request_with_recovery(CREW, "contract", "GET", "/api/spawn")
        finally:
            release_recovery.set()
            thread.join(timeout=2)
        assert recovered.result(timeout=1) == {"done": True}
        assert recovery_calls == ["contract"]
