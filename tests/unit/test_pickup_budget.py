from types import SimpleNamespace

import pytest

from transport import pickup_budget as budget


@pytest.mark.parametrize("arguments", [{"task_id": "one"}, {}, {"task_ids": ["one", "two"]}])
def test_initial_mail_consumes_the_pickup_budget(make_task_service, monkeypatch, arguments):
    now = [100.0]
    monkeypatch.setattr(budget, "time", SimpleNamespace(monotonic=lambda: now[0]))

    def read_mail(*_):
        assert budget.bounded_timeout() == 1
        now[0] += 1
        raise budget.PickupTimeout()

    def gateway(*_):
        budget.bounded_timeout()
        pytest.fail("gateway called after the deadline")

    service = make_task_service(gateway, read_mail_counts=read_mail)
    assert service.pickup(crew_id="alpha", timeout_secs=1, **arguments)["reason"] == "timeout"


def test_batch_keeps_results_collected_before_its_deadline(make_task_service, monkeypatch):
    now = [100.0]
    monkeypatch.setattr(budget, "time", SimpleNamespace(monotonic=lambda: now[0]))
    service = make_task_service(lambda *_: {"id": "one", "done": True})

    def read_subjects(*_):
        now[0] += 1
        return {}

    service.read_mail_subjects = read_subjects
    result = service.pickup(crew_id="alpha", task_ids=["one", "two"], timeout_secs=1)
    assert result["one"]["done"]
    assert "two" not in result
    assert result["completed_tasks"] == 1
    assert result["reason"] == "timeout"


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        ({"task_id": "one"}, {"task_id": "one", "done": False}),
        ({"task_ids": ["one", "two"]}, {"completed_tasks": 0, "total_tasks": 2}),
        ({}, {"tasks": []}),
    ],
)
def test_pickup_returns_on_deadline_while_wake_is_blocked(make_task_service, arguments, expected):
    from threading import Event
    from time import monotonic

    entered = Event()
    release = Event()
    finished = Event()

    def wake(*_):
        entered.set()
        try:
            release.wait(3)
        finally:
            finished.set()

    service = make_task_service(lambda *_: pytest.fail("should not reach gateway"), ensure_running=wake)
    try:
        started = monotonic()
        result = service.pickup(crew_id="alpha", timeout_secs=0.1, **arguments)
        assert monotonic() - started < 1
        assert entered.is_set()
        assert not finished.is_set()
        assert result["reason"] == "timeout"
        assert {key: result[key] for key in expected} == expected
    finally:
        release.set()
        assert finished.wait(1)


def test_batch_returns_completed_member_when_next_gateway_read_stalls(make_task_service):
    from threading import Event

    release = Event()
    stopped = Event()

    def gateway(_crew, _crew_id, _method, path):
        if path.endswith("/one"):
            return {"id": "one", "done": True, "result": "completed"}
        try:
            release.wait(3)
            return {"id": "two", "done": True, "result": "late"}
        finally:
            stopped.set()

    service = make_task_service(gateway)
    try:
        result = service.pickup(crew_id="alpha", task_ids=["one", "two"], timeout_secs=0.1)
        assert result["reason"] == "timeout"
        assert result["one"]["result"] == "completed"
        assert result["completed_tasks"] == 1
        assert not stopped.is_set()
    finally:
        release.set()
        assert stopped.wait(1)
