"""Request-local deadline for blocking pickup and its downstream calls."""

from contextlib import contextmanager
from contextvars import ContextVar
import time

_deadline: ContextVar[float | None] = ContextVar("pickup_deadline", default=None)


class PickupTimeout(TimeoutError):
    """The blocking pickup deadline elapsed."""


@contextmanager
def pickup_budget(seconds: float):
    if seconds <= 0 or _deadline.get() is not None:
        yield
        return
    token = _deadline.set(time.monotonic() + seconds)
    try:
        yield
    finally:
        _deadline.reset(token)


def bounded_timeout(default: float | None = None) -> float | None:
    deadline = _deadline.get()
    if deadline is None:
        return default
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise PickupTimeout()
    return remaining if default is None else min(default, remaining)


def pickup_deadline() -> float | None:
    return _deadline.get()
