"""Request-local deadline for blocking pickup and its downstream calls."""

from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import contextmanager
from contextvars import ContextVar, copy_context
import threading
import time

_deadline: ContextVar[float | None] = ContextVar("pickup_deadline", default=None)
_MAX_IN_FLIGHT = 16
_io_slots = threading.BoundedSemaphore(_MAX_IN_FLIGHT)
_io_pool = ThreadPoolExecutor(max_workers=_MAX_IN_FLIGHT, thread_name_prefix="pickup-io")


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


def run_pickup_io(operation, *args, **kwargs):
    """Bound wall time even when a synchronous dependency cannot be interrupted.

    Native I/O timeouts still inherit the deadline. A timed-out operation keeps
    its slot until it unwinds and releases any wake or recovery ownership.
    """
    remaining = bounded_timeout()
    if remaining is None:
        return operation(*args, **kwargs)
    if not _io_slots.acquire(timeout=remaining):
        raise PickupTimeout()

    def invoke():
        bounded_timeout()
        return operation(*args, **kwargs)

    try:
        future = _io_pool.submit(copy_context().run, invoke)
    except BaseException:
        _io_slots.release()
        raise
    future.add_done_callback(lambda _: _io_slots.release())
    completed, _ = wait((future,), timeout=bounded_timeout())
    if not completed:
        raise PickupTimeout()
    return future.result()
