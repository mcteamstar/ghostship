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


def test_verified_slot_retains_the_gateway_suffix_in_its_session_alias():
    crew = {"member_bindings": {"ghost": {"slot_key": "member-ghost.memory-work"}}}
    assert lifecycle._verify_member_route(crew, "alpha", "ghost") == "dashboard:member-ghost.memory-work"
