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
