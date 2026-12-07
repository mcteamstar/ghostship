from unittest.mock import Mock, patch

import pytest

from transport import lifecycle


def test_gateway_enrollment_rejects_malformed_and_duplicate_bindings():
    original = {"cookie": "fixture", "enrolled_agents": ["legacy"]}
    crews = {"alpha": original.copy()}
    replies = [
        {"member": "ghost", "slug": "ghost", "slot_key": "custom:ghost"},
        {"member": "raven", "slug": "raven", "slot_key": "custom:shared"},
        {"member": "wraith", "slug": "wraith", "slot_key": "custom:shared"},
        {"member": "wrong-role", "slug": "sweepy", "slot_key": "custom:other"},
    ]
    with (
        patch("transport.registry._load_registry", return_value={"crews": crews}),
        patch("transport.registry._save_registry"),
        patch.object(lifecycle, "_crew_api", side_effect=replies),
    ):
        bindings = lifecycle._enroll_crew_members(
            original, "alpha", ["ghost.json", "raven.json", "wraith.json", "sweepy.json"],
        )
    assert list(bindings) == ["ghost"]
    assert bindings["ghost"]["slot_key"] == "custom:ghost"
    assert crews["alpha"]["enrolled_agents"] == ["ghost"]
    assert crews["alpha"]["member_bindings"] == bindings


@pytest.mark.parametrize("arguments", [{"task": "first"}, {"tasks": ["first", "second"]}])
@pytest.mark.parametrize("headless", [False, True])
def test_dispatch_applies_verified_parent_key(make_task_service, arguments, headless):
    gateway = Mock(side_effect=[{"id": "one"}, {"id": "two"}])
    verify = Mock(return_value="custom:verified-ghost")
    service = make_task_service(gateway, verify_member_route=verify)
    slot = False if headless else None
    result = service.dispatch(crew_id="alpha", slot=slot, **arguments)
    assert result["slot"] == (None if headless else "ghost")
    for call in gateway.call_args_list:
        assert call.kwargs["json"].get("parent_session") == (None if headless else "custom:verified-ghost")
    assert verify.call_count == (0 if headless else 1)


def test_verified_slot_retains_the_gateway_suffix_in_its_session_alias(monkeypatch):
    crew = {"member_bindings": {"ghost": {"slot_key": "member-ghost.memory-work"}}}
    monkeypatch.setattr(lifecycle, "_get_crew", lambda _: crew)
    assert lifecycle._verify_member_route({}, "alpha", "ghost") == "dashboard:member-ghost.memory-work"


def test_failed_member_enrollment_can_recover_without_blocking_other_roles(monkeypatch):
    crew = {"cookie": "fixture", "container": "gs-alpha"}
    crews = {"alpha": crew}
    ghost = {"member": "ghost", "slug": "ghost", "slot_key": "member-ghost"}
    banshee = {"member": "banshee", "slug": "banshee", "slot_key": "member-banshee"}
    gateway = Mock(side_effect=[ghost, {}, ghost, banshee])
    monkeypatch.setattr("transport.registry._load_registry", lambda: {"crews": crews})
    monkeypatch.setattr("transport.registry._save_registry", Mock())
    monkeypatch.setattr(lifecycle, "_get_crew", lambda name: crews[name])
    monkeypatch.setattr(lifecycle, "_get_podman", Mock())
    monkeypatch.setattr(
        lifecycle, "_deployed_agent_names", Mock(return_value=["ghost.json", "banshee.json"])
    )
    monkeypatch.setattr(lifecycle, "_crew_api", gateway)

    with pytest.raises(RuntimeError, match="could not verify member thread for banshee"):
        lifecycle._verify_member_route(crew, "alpha", "banshee")
    assert crews["alpha"]["enrolled_agents"] == ["ghost"]
    assert lifecycle._verify_member_route(crew, "alpha", "ghost") == "dashboard:member-ghost"
    assert gateway.call_count == 2

    assert lifecycle._verify_member_route(crew, "alpha", "banshee") == "dashboard:member-banshee"
    assert crews["alpha"]["enrolled_agents"] == ["ghost", "banshee"]


def test_enrollment_rejects_response_from_superseded_cookie(monkeypatch):
    crew = {"cookie": "old", "container": "gs-alpha"}
    record = {**crew, "member_bindings": {"ghost": {"slot_key": "replacement"}}}
    monkeypatch.setattr("transport.registry._load_registry", lambda: {"crews": {"alpha": record}})
    monkeypatch.setattr("transport.registry._save_registry", Mock())

    def enroll(target, *_):
        assert target["cookie"] == "old"
        record["cookie"] = "new"
        return {"member": "ghost", "slug": "ghost", "slot_key": "stale"}

    monkeypatch.setattr(lifecycle, "_crew_api", enroll)
    with pytest.raises(lifecycle.CrewUnresponsiveError, match="gateway changed.*Retry"):
        lifecycle._enroll_crew_members(crew, "alpha", ["ghost.json"])
    assert "member_bindings" not in crew
    assert record["member_bindings"]["ghost"]["slot_key"] == "replacement"


def test_cached_route_is_read_after_recovery_releases_lock(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    cached = {"member_bindings": {"ghost": {"slot_key": "old"}}}
    current = {"member_bindings": {"ghost": {"slot_key": "new"}}}
    queued = Event()
    recovery_lock = lifecycle._get_recovery_lock("binding-test")

    def get_recovery_lock(_):
        queued.set()
        return recovery_lock

    monkeypatch.setattr(lifecycle, "_get_recovery_lock", get_recovery_lock)
    monkeypatch.setattr(lifecycle, "_get_crew", lambda _: current)
    with ThreadPoolExecutor() as executor:
        with recovery_lock:
            result = executor.submit(lifecycle._verify_member_route, cached, "binding-test", "ghost")
            assert queued.wait(1)
            assert not result.done()
        assert result.result(timeout=1) == "dashboard:new"


@pytest.mark.parametrize("role", ["ghost", "raven"])
def test_admission_reloads_binding_with_gateway_cookie(role):
    from threading import Lock

    from transport.crew_gateway import CrewGatewayClient

    old = {"cookie": "old", "container": "gs-alpha"}
    current = {**old, "cookie": "new", "member_bindings": {role: {"slot_key": "new-slot"}}}
    gate = CrewGatewayClient(
        Mock(), refresh_cookie=Mock(), restore_crew=Mock(), removed_crew=object(),
        current_crew=lambda _: current, member_lifecycle_lock=lambda _: Lock(),
    )
    gate.request = Mock(return_value={"id": "accepted"})
    assert gate.request_with_recovery(
        old, "alpha", "POST", "/api/spawn",
        json={"agent": role, "parent_session": "dashboard:old"},
    ) == {"id": "accepted"}
    args, kwargs = gate.request.call_args
    assert args[0]["cookie"] == "new"
    assert kwargs["json"]["parent_session"] == "dashboard:new-slot"


def test_batch_keeps_accepted_task_if_next_binding_is_unverified(make_task_service):
    from threading import Lock

    from transport.crew_gateway import CrewGatewayClient

    crew = {"cookie": "old", "container": "gs-test-crew",
            "member_bindings": {"ghost": {"slot_key": "verified"}}}
    gate = CrewGatewayClient(
        Mock(), refresh_cookie=Mock(), restore_crew=Mock(), removed_crew=object(),
        current_crew=lambda _: crew, member_lifecycle_lock=lambda _: Lock(),
    )

    def first_spawn(*_, **_kw):
        crew["cookie"] = "new"
        crew["member_bindings"] = {}
        return {"id": "accepted"}

    gate.request = Mock(side_effect=first_spawn)
    service = make_task_service(
        gate.request_with_recovery, crew=crew,
        verify_member_route=lambda *_: "dashboard:verified",
    )
    result = service.dispatch(tasks=["first", "second"], crew_id="alpha")
    assert result["status"] == "partial"
    assert result["task_ids"] == ["accepted"]
    assert "Retry after recovery" in result["error"]
    gate.request.assert_called_once()
