"""CrewLauncher — owns the per-crew concurrency state and launch logic.

The CrewLauncher class centralises the state that was previously spread across
lifecycle.py module-level globals (_startup_events, _crew_restart_outcomes,
_startup_generation, _recovery_locks, _warm_markers). By moving this state into
a single class instance, it becomes possible to test the launch logic in
isolation and to inject different implementations.

TRN-240 task 6.1: skeleton only — instance attributes and helper methods with
no business logic yet. Logic migrates in tasks 6.2-6.4.

TRN-240 task 6.2: implement CrewLauncher.ensure_running, porting
lifecycle._ensure_crew_running with concurrency state moved to self.*.

Design notes (design.md):
- D3: module-level singleton ``_launcher`` is initialised at the bottom of this
  file so that lifecycle.py (which imports from launcher.py) sees a single
  shared instance.
- D4: ``_NUKED_DURING_RESTART`` sentinel is a module-level object imported from
  lifecycle.py to maintain identity with existing callers that compare
  ``is _NUKED_DURING_RESTART``.
"""

from __future__ import annotations

import json
import logging
import base64
import hmac
import io
import pathlib
import threading
import time
import tarfile
from dataclasses import dataclass
from typing import Any

try:
    from pickup_budget import bounded_timeout
except ModuleNotFoundError:
    from .pickup_budget import bounded_timeout

try:
    from .inference_routes import check_route
except ImportError:  # container entry point
    from inference_routes import check_route

logger = logging.getLogger(__name__)


@dataclass
class _StartupCycle:
    """One crew restart cycle, retained by callers that joined it."""

    generation: int
    event: threading.Event
    outcome: tuple[bool, Exception | None] | None = None


def _kiro_api_key_credential(profile: str | None) -> bool:
    """True when the stored Kiro credential for *profile* is an API key (TRN-440 section 5.3)."""
    try:
        from lifecycle import _cred_store  # container
    except ModuleNotFoundError:
        from transport.lifecycle import _cred_store  # local dev
    try:
        cred = _cred_store.get("kiro", profile or "default")
    except Exception:
        return False
    return bool(cred and cred.get("method") == "api-key")


def _oauth_archive(credential: dict) -> bytes:
    """Decode the profile-scoped archive without exposing payloads in errors."""
    try:
        payload = credential["payload"]
        if isinstance(payload, str):
            payload = payload.encode("ascii")
        # Existing envelopes can contain raw tar bytes or the older
        # base64-encoded tar representation.
        try:
            with tarfile.open(fileobj=io.BytesIO(payload), mode="r:*") as archive:
                if archive.getmembers():
                    return payload
        except tarfile.TarError:
            pass
        payload = base64.b64decode(payload, validate=True)
        with tarfile.open(fileobj=io.BytesIO(payload), mode="r:*") as archive:
            if not archive.getmembers():
                raise ValueError("empty archive")
    except (KeyError, TypeError, ValueError, UnicodeError, tarfile.TarError) as exc:
        raise ValueError("OAuth profile credential is not a valid archive") from exc
    return payload


# Static credential methods become container environment variables at creation
# and cannot change in place; every other method is a login flow whose
# credential is written into a running or waking crew.
_STATIC_CREDENTIAL_VARIABLES = {
    ("kiro", "api-key"): "KIRO_API_KEY",
    ("codex", "api-key"): "OPENAI_API_KEY",
    ("claude", "api-key"): "ANTHROPIC_API_KEY",
    ("claude", "setup-token"): "CLAUDE_CODE_OAUTH_TOKEN",
}
_BACKEND_STATIC_VARIABLES = {
    "kiro": ("KIRO_API_KEY",),
    "codex": ("OPENAI_API_KEY",),
    "claude": ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN"),
}


# ── TRN-448: curated codex model catalog ──────────────────────────────────────
# Codex resolves a model slug it does not know from its bundled catalog to
# synthetic fallback metadata and warns about it on every run. For slugs the
# transport curates (data/codex_model_catalog.json), seed a real catalog into
# the crew's CODEX_HOME and point the managed config at it. A missing or
# malformed asset disables injection rather than failing startup or launch.

_CODEX_CATALOG_ASSET = pathlib.Path(__file__).resolve().parent / "data" / "codex_model_catalog.json"
_CODEX_CATALOG_FILENAME = "ghostship-model-catalog.json"
_codex_catalog_cache: dict[str, Any] | None = None
_codex_catalog_lock = threading.Lock()


def _codex_model_catalog() -> dict[str, Any]:
    """Return ``{"text": str | None, "slugs": set[str]}`` for the curated catalog.

    ``text`` is the full ``ModelsResponse`` document to install into a crew;
    ``slugs`` are the model slugs it covers. Both are empty/None when the asset
    is missing, unreadable, or holds no usable entries.
    """
    global _codex_catalog_cache
    with _codex_catalog_lock:
        if _codex_catalog_cache is not None:
            return _codex_catalog_cache
        result: dict[str, Any] = {"text": None, "slugs": set()}
        try:
            text = _CODEX_CATALOG_ASSET.read_text(encoding="utf-8")
            doc = json.loads(text)
            models = doc.get("models") if isinstance(doc, dict) else None
            slugs = {
                model["slug"]
                for model in (models or [])
                if isinstance(model, dict) and isinstance(model.get("slug"), str)
            }
            if isinstance(models, list) and models and slugs:
                result = {"text": text, "slugs": slugs}
            else:
                logger.warning(
                    "codex model catalog asset %s has no usable entries; "
                    "catalog injection disabled", _CODEX_CATALOG_ASSET,
                )
        except (OSError, ValueError) as exc:
            logger.warning(
                "could not load codex model catalog asset %s (%s); "
                "catalog injection disabled", _CODEX_CATALOG_ASSET, exc,
            )
        _codex_catalog_cache = result
        return result


def _seed_codex_api_key(podman, container: str, payload: str | bytes, route) -> None:

    """Configure a custom Responses provider and initialize its ACP auth."""
    key = payload.encode("utf-8") if isinstance(payload, str) else payload
    # codex-acp can drop OPENAI_BASE_URL when spawning app-server. Use the
    # provider configuration it reads from the same home as its auth store.
    model = f'model = {json.dumps(route.model_default, ensure_ascii=False)}\n' if route.model_default else ""
    catalog = _codex_model_catalog()
    catalog_text: str | None = None
    catalog_line = ""
    if route.model_default and route.model_default in catalog["slugs"]:
        catalog_text = catalog["text"]
        # Bare filename: codex resolves model_catalog_json against CODEX_HOME.
        catalog_line = f'model_catalog_json = {json.dumps(_CODEX_CATALOG_FILENAME)}\n'
    config = (
        '# Managed by Ghostship for the crew inference route.\n'
        f'{model}'
        f'{catalog_line}'
        'model_provider = "ghostship_profile"\n'
        'forced_login_method = "api"\n\n'
        '[model_providers.ghostship_profile]\n'
        'name = "Ghostship profile"\n'
        f'base_url = {json.dumps(route.base_url, ensure_ascii=False)}\n'
        'wire_api = "responses"\n'
        'requires_openai_auth = true\n'
        'supports_websockets = false\n'
    )
    write_config = """
import json
import os
import pathlib
import sys
import tomllib

root = pathlib.Path(os.environ.get("CODEX_HOME") or pathlib.Path.home() / ".codex")
path = root / "config.toml"
path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
payload = json.loads(sys.stdin.read())
config_text = payload["config"]
expected = tomllib.loads(config_text)
catalog_text = payload.get("catalog")
catalog_path = root / payload["catalog_name"]
MANAGED = ("model_provider", "forced_login_method", "model", "model_catalog_json")
if not path.exists():
    if catalog_text is not None and not catalog_path.exists():
        catalog_path.write_text(catalog_text)
    path.write_text(config_text)
else:
    actual = tomllib.loads(path.read_text())
    for key in MANAGED:
        if key in expected and key in actual and actual[key] != expected[key]:
            sys.exit("Managed Codex route configuration changed")
    if actual.get("model_providers", {}).get("ghostship_profile") != expected["model_providers"]["ghostship_profile"]:
        sys.exit("Managed Codex provider configuration changed")
    if catalog_text is not None and catalog_path.exists() and catalog_path.read_text() != catalog_text:
        sys.exit("Managed Codex model catalog changed")
    missing = {k: expected[k] for k in MANAGED if k in expected and k not in actual}
    if catalog_text is not None and not catalog_path.exists():
        catalog_path.write_text(catalog_text)
    if missing:
        # Merge-add: keep every existing key and insert the missing top-level
        # scalars before the first table header (TOML keys may not follow tables).
        lines = path.read_text().splitlines(keepends=True)
        at = next((i for i, line in enumerate(lines) if line.lstrip().startswith("[")), len(lines))
        addition = "".join(f"{k} = {json.dumps(v)}\\n" for k, v in missing.items())
        path.write_text("".join(lines[:at]) + addition + "".join(lines[at:]))
"""
    stdin_payload = json.dumps({
        "config": config,
        "catalog": catalog_text,
        "catalog_name": _CODEX_CATALOG_FILENAME,
    }).encode("utf-8")
    try:
        podman.container_exec_stdin(
            container, ["python3", "-c", write_config], stdin_payload,
        )
        podman.container_exec_stdin(
            container, ["codex", "login", "--with-api-key"], key + b"\n",
        )
    except Exception:
        raise RuntimeError("Could not configure the Codex inference provider and API-key authentication.") from None


def is_static_credential(backend: str, method: str | None) -> bool:
    """True when *method* is injected as a container environment variable."""
    return (backend, method) in _STATIC_CREDENTIAL_VARIABLES


def static_credential_mismatch(podman, container: str, backend: str, credential: dict) -> str | None:
    """Compare a stored credential with a container's launch-time environment.

    Returns ``None`` when the container's static environment is consistent with
    the stored credential, ``"method"`` when the stored credential is a login
    flow but the container still carries a static value for the backend, and
    ``"value"`` when the stored credential is static but the container's value
    is missing or differs. Values are compared in constant time and are never
    returned, logged or put into an exception message here. Raises whatever
    ``container_inspect`` raises; callers that log must not include the
    exception text, which may echo inspect output.
    """
    variable = _STATIC_CREDENTIAL_VARIABLES.get((backend, credential.get("method")))
    env = podman.container_inspect(container).get("Config", {}).get("Env", []) or []
    if not variable:
        if any(item.startswith(name + "=") and item.split("=", 1)[1]
               for name in _BACKEND_STATIC_VARIABLES.get(backend, ()) for item in env):
            return "method"
        return None
    values = [item.split("=", 1)[1] for item in env if item.startswith(variable + "=")]
    expected = credential["payload"]
    if isinstance(expected, str):
        expected = expected.encode("utf-8")
    if len(values) != 1 or not hmac.compare_digest(values[0].encode("utf-8"), expected):
        return "value"
    return None


def _validate_static_credential(podman, container: str, backend: str, credential: dict) -> None:
    """Refuse to start an existing container with a rotated static credential."""
    mismatch = static_credential_mismatch(podman, container, backend, credential)
    if mismatch == "method":
        raise RuntimeError("Selected credential method changed; the crew container must be recreated with its workspace preserved")
    if mismatch == "value":
        raise RuntimeError("Selected static credential changed; the crew container must be recreated with its workspace preserved")

try:
    from config import Config  # container: flat /app/
except ImportError:
    from transport.config import Config  # local dev

try:
    from registry import CrewRegistry, registry, _get_crew_lifecycle_lock  # container: flat /app/
except ModuleNotFoundError:
    from transport.registry import CrewRegistry, registry, _get_crew_lifecycle_lock  # local dev

try:
    from podman import PodmanClient, _get_podman  # container: flat /app/
except ModuleNotFoundError:
    from transport.podman import PodmanClient, _get_podman  # local dev

try:
    from podman import MemoryInfoUnavailable  # container: flat /app/
except ModuleNotFoundError:
    from transport.podman import MemoryInfoUnavailable  # local dev

# _NUKED_DURING_RESTART is defined in lifecycle.py and is the sentinel returned
# by _ensure_crew_running when a concurrent nuke() removes the crew between
# container_start and post-start setup.  We import it here to maintain identity
# (existing callers compare ``is _NUKED_DURING_RESTART``, not equality).  This
# is a deliberate circular-safe import — launcher.py is not imported by
# lifecycle.py at module level; lifecycle.py imports launcher lazily or not at
# all until tasks 6.2-6.4 complete the migration.
try:
    from lifecycle import _NUKED_DURING_RESTART  # container: flat /app/
except ModuleNotFoundError:
    from transport.lifecycle import _NUKED_DURING_RESTART  # local dev


_MEMORY_WAIT_SECS = 60
_MEMORY_POLL_SECS = 5


class _InsufficientMemory(RuntimeError):
    """Admission refused for lack of memory headroom (retryable)."""


def _wait_agent_files(
    podman, container: str, agents_dir: str, scripts_dir: str, timeout: float,
) -> bool:
    """Poll until the gateway has seeded its built-in agent files, or timeout.

    Runs ``check_gateway_ready.py`` in the crew container. Returns True as soon
    as it reports ``ready``, and False if the budget runs out first.
    """
    deadline = time.monotonic() + timeout
    while True:
        check = podman.container_exec(container, [
            "python3", f"{scripts_dir}/check_gateway_ready.py", agents_dir,
        ])
        if "ready" in check:
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.5)


class CrewLauncher:
    """Owns the per-crew concurrency state and crew launch logic.

    Instance attributes mirror the lifecycle.py module-level globals that will
    migrate here across tasks 6.2-6.4:

    ``_startup_cycles``         — active restart cycle per crew
    ``_startup_events_lock``    — guards startup cycles and generation counters
    ``_startup_generation``     — restart cycle generation counter per crew
    ``_recovery_locks``         — per-crew non-reentrant recovery lock
    ``_recovery_locks_lock``    — guards _recovery_locks
    ``_warm_markers``           — per-crew ACP prewarm marker (monotonic ts)
    ``_warm_markers_lock``      — guards _warm_markers
    """

    def __init__(
        self,
        registry: CrewRegistry,
        podman: PodmanClient,
        cfg: Config,
    ) -> None:
        self._registry = registry
        self._podman = podman
        self._cfg = cfg

        # ── Per-crew startup serialisation ────────────────────────────────────
        self._startup_cycles: dict[str, _StartupCycle] = {}
        self._startup_events_lock = threading.Lock()
        self._startup_generation: dict[str, int] = {}

        # ── Per-crew recovery lock ─────────────────────────────────────────────
        self._recovery_locks: dict[str, threading.Lock] = {}
        self._recovery_locks_lock = threading.Lock()

        # ── ACP warm markers ──────────────────────────────────────────────────
        self._warm_markers: dict[str, float] = {}
        self._warm_markers_lock = threading.Lock()

        # Cross-crew start admission. The capacity lock serialises the resource
        # checks through the first Podman start, then the reservation remains
        # until the full restart succeeds or fails. It is deliberately separate
        # from the registry lock: Podman and gateway operations never run while
        # holding the registry lock.
        self._capacity_lock = threading.Lock()
        self._start_reservations: dict[str, str] = {}

    def get_ensure_running_lock(self, crew_id: str) -> threading.Lock:
        """Return or create a per-crew lock for serialising recovery attempts.

        Mirrors the module-level ``_get_recovery_lock(crew_id)`` helper in
        lifecycle.py. Returns a plain (non-reentrant) threading.Lock — callers
        must not call ``ensure_running`` while holding it (D1).
        """
        with self._recovery_locks_lock:
            return self._recovery_locks.setdefault(crew_id, threading.Lock())

    def get_startup_event(self, crew_id: str) -> threading.Event | None:
        """Return the in-progress startup Event for *crew_id*, or None."""
        cycle = self._startup_cycles.get(crew_id)
        return cycle.event if cycle is not None else None

    # ── Active-limit and memory-gate helpers ─────────────────────────────────

    def _check_active_limit(self, podman: "PodmanClient", crew_id: str) -> None:
        """Check active crew capacity, accounting for starts in flight."""
        with self._capacity_lock:
            self._check_active_limit_locked(podman, crew_id)

    def _check_active_limit_locked(self, podman: "PodmanClient", crew_id: str) -> None:
        """Raise RuntimeError if the active-crew limit is reached.

        Counts only crews whose container is actually running in Podman (not
        merely those the registry marks "running"). A stale "running" entry
        (container stopped externally) does not count toward the limit.

        No-op when GA_MAX_ACTIVE_CREWS == 0 (disabled).
        """
        try:
            from lifecycle import GA_MAX_ACTIVE_CREWS  # container
        except ModuleNotFoundError:
            from transport.lifecycle import GA_MAX_ACTIVE_CREWS  # local dev

        if GA_MAX_ACTIVE_CREWS <= 0:
            return

        with self._startup_events_lock:
            startup_in_progress = set(self._startup_cycles)
            with registry:
                crew_snapshot = [
                    (cid, entry.get("container"), entry.get("status"))
                    for cid, entry in registry._reg["crews"].items()
                ]
                generation_snapshot = {
                    cid: self._startup_generation.get(cid, 0)
                    for cid, _container, _status in crew_snapshot
                }

        active_ids: set[str] = set()
        corrections: list[str] = []
        containers_by_id = {cid: container for cid, container, _ in crew_snapshot}
        for cid, container, status in crew_snapshot:
            if not container:
                if status == "running":
                    corrections.append(cid)
                continue
            try:
                if podman.container_is_running(container):
                    active_ids.add(cid)
                else:
                    if status == "running":
                        corrections.append(cid)
            except Exception as e:
                # Transient Podman error — do NOT mark as stopped; the
                # container state is unknown and we must not remove it from
                # the running count or mark it stopped on an ambiguous error.
                logger.warning(
                    "Active-limit check: transient Podman error for crew %s "
                    "— skipping correction: %s", cid, e,
                )
                active_ids.add(cid)  # assume still running to avoid under-counting

        if corrections:
            with self._startup_events_lock:
                with registry:
                    for cid in corrections:
                        entry = registry._reg["crews"].get(cid)
                        if (
                            cid not in startup_in_progress
                            and cid not in self._startup_cycles
                            and self._startup_generation.get(cid, 0)
                            == generation_snapshot.get(cid, 0)
                            and entry is not None
                            and entry.get("container") == containers_by_id.get(cid)
                            and entry.get("status") == "running"
                        ):
                            entry["status"] = "stopped"
            logger.info(
                "Active-limit check corrected %d stale running entr%s to stopped: %s",
                len(corrections),
                "y" if len(corrections) == 1 else "ies",
                ", ".join(corrections),
            )

        reserved_ids = {
            cid for cid, container in self._start_reservations.items()
            if cid not in active_ids and container
        }
        active_ids.update(reserved_ids)
        projected = len(active_ids) if crew_id in active_ids else len(active_ids) + 1
        if projected > GA_MAX_ACTIVE_CREWS:
            raise RuntimeError(
                f"Active crew limit ({GA_MAX_ACTIVE_CREWS}) reached — "
                "wait for a running crew to idle out or nuke one first"
            )

    def _reserve_start_capacity(
        self, podman: "PodmanClient", crew_id: str, container: str
    ) -> None:
        """Atomically admit a start and hold the memory gate through Podman start.

        The active slot reservation remains in ``_start_reservations`` until
        ensure_running completes. Serialising only the checks and initial
        ``container_start`` lets the next start see the first container's real
        memory use; the lock is released before config patching or any gateway
        readiness wait.
        """
        try:
            from lifecycle import GA_MIN_FREE_MEM_GB  # container
        except ModuleNotFoundError:
            from transport.lifecycle import GA_MIN_FREE_MEM_GB  # local dev

        deadline = time.monotonic() + _MEMORY_WAIT_SECS
        while True:
            # The capacity lock is held only for one check; it is released
            # between memory polls so other crews' admission is not blocked.
            self._capacity_lock.acquire()
            reservation_added = False
            try:
                if crew_id in self._start_reservations:
                    raise RuntimeError(f"Crew {crew_id} already has a start reservation")
                self._check_active_limit_locked(podman, crew_id)
                try:
                    self._check_memory_gate(podman, crew_id)
                except _InsufficientMemory:
                    if GA_MIN_FREE_MEM_GB <= 0 or time.monotonic() >= deadline:
                        raise
                    wait_more = True
                else:
                    wait_more = False
                    self._start_reservations[crew_id] = container
                    reservation_added = True
            except BaseException:
                if reservation_added:
                    self._start_reservations.pop(crew_id, None)
                self._capacity_lock.release()
                raise
            if not wait_more:
                return  # capacity lock stays held for the caller
            self._capacity_lock.release()
            time.sleep(_MEMORY_POLL_SECS)

    def _release_start_reservation(self, crew_id: str) -> None:
        """Release a start reservation after success, failure, or cancellation."""
        with self._capacity_lock:
            self._start_reservations.pop(crew_id, None)

    def _check_memory_gate(self, podman: "PodmanClient", crew_id: str) -> None:
        """Raise _InsufficientMemory if admission headroom is below the minimum.

        Takes one live reading (no waiting) and subtracts the configured
        estimate for every start already in flight, since those containers
        have not yet used their memory. Callers must hold the capacity lock.
        No-op when GA_MIN_FREE_MEM_GB == 0 (disabled).
        """
        try:
            from lifecycle import (  # container
                GA_MIN_FREE_MEM_GB, GA_START_MEM_ESTIMATE_GB, _wait_for_memory,
            )
        except ModuleNotFoundError:
            from transport.lifecycle import (  # local dev
                GA_MIN_FREE_MEM_GB, GA_START_MEM_ESTIMATE_GB, _wait_for_memory,
            )

        if GA_MIN_FREE_MEM_GB <= 0:
            return

        try:
            live_gb = _wait_for_memory(podman, GA_MIN_FREE_MEM_GB, 0)
        except MemoryInfoUnavailable as exc:
            raise RuntimeError(
                f"Unable to determine available memory to start crew {crew_id}: {exc}"
            ) from exc
        in_flight = len(self._start_reservations)
        free_gb = live_gb - GA_START_MEM_ESTIMATE_GB * in_flight
        if free_gb < GA_MIN_FREE_MEM_GB:
            raise _InsufficientMemory(
                f"Insufficient available memory to start crew {crew_id}: "
                f"{free_gb:g}GB free ({in_flight} start(s) in flight), "
                f"{GA_MIN_FREE_MEM_GB}GB required. Retry in a moment."
            )

    def _cleanup_failed_wake(self, podman: "PodmanClient", crew_id: str, container: str) -> None:
        """Best-effort: stop the container and mark the registry stopped."""
        try:
            podman.container_stop(container)
        except Exception as stop_exc:
            logger.error(
                "Crew %s: container_stop during failed-wake cleanup failed: %s",
                crew_id, stop_exc,
            )
        try:
            with registry:
                if crew_id in registry._reg["crews"]:
                    registry._reg["crews"][crew_id]["status"] = "stopped"
        except Exception as reg_exc:
            logger.error(
                "Crew %s: registry update during failed-wake cleanup failed: %s",
                crew_id, reg_exc,
            )

    # ── ensure_running ────────────────────────────────────────────────────────

    def ensure_running(
        self,
        crew,
        crew_id: str,
        *,
        touch: bool = True,
    ):
        """Ensure a crew container is running, starting it if stopped.

        Uses a per-crew Event to serialise concurrent restart attempts — the
        first caller does the work, subsequent callers wait for it to finish
        then read the refreshed crew dict from the registry.

        The ``touch`` flag controls whether a successful call refreshes the
        crew activity timestamp.

        Returns an updated crew dict (cookie may be refreshed), or the
        ``_NUKED_DURING_RESTART`` sentinel if the crew was concurrently nuked.
        """
        try:
            from lifecycle import (  # container
                _get_podman,
                _to_crew,
                _resolve_comp,
                _probe_gateway,
                _get_crew,
                _wait_gateway,
                _mint_cookie,
                _patch_crew_config,
                _deployed_agent_names,
                _enroll_crew_members,
                _prepare_internal_session,
                _reseed_crew_schedules,
                _cred_store,
                _inject_auth,
                _inject_claude_auth,
                _inject_codex_auth,
            )
            from registry import _touch_crew  # container
        except ModuleNotFoundError:
            from transport.lifecycle import (  # local dev
                _get_podman,
                _to_crew,
                _resolve_comp,
                _probe_gateway,
                _get_crew,
                _wait_gateway,
                _mint_cookie,
                _patch_crew_config,
                _deployed_agent_names,
                _enroll_crew_members,
                _prepare_internal_session,
                _reseed_crew_schedules,
                _cred_store,
                _inject_auth,
                _inject_claude_auth,
                _inject_codex_auth,
            )
            from transport.registry import _touch_crew  # local dev

        try:
            podman = _get_podman()
        except Exception as e:
            raise RuntimeError(str(e))

        c = _to_crew(crew_id, crew)
        if c.status in ("cleanup_pending", "cleanup_failed"):
            raise RuntimeError(f"Crew {crew_id} is pending cleanup. Retry nuke before relaunching.")

        # Running crews keep their launch-time credential; static credential
        # validation happens only on the path that starts a stopped container.
        profile = c.acp_profile or "default"
        backend = c.acp_backend or "kiro"
        credential = _cred_store.get(backend, profile)
        try:
            from .lifecycle import cfg
        except ImportError:  # container entry point
            from lifecycle import cfg
        try:
            route = check_route(cfg, podman, crew, credential.get("method") if credential else None,
                                credential=credential)
        except ValueError as exc:
            raise RuntimeError(str(exc)) from exc

        # H-3 fix (D3): Consolidate the early in-progress check and the leader
        # election under a single lock acquisition. The previous two-step
        # pattern (lock → read _early_in_progress → release, then later
        # lock → election → release) had a race window: a concurrent caller
        # could register as leader between the first release and the second
        # acquisition. With a single lock acquisition the check-and-elect is
        # atomic.
        #
        # If another restart is already in progress, become a waiter immediately
        # without probing the container (probing or stopping mid-restart is wrong,
        # per D5). If no restart is in progress, register as leader, release the
        # lock, then probe the container — if it is alive with a live gateway,
        # de-register and return early; otherwise proceed with the restart work.
        with self._startup_events_lock:
            cycle = self._startup_cycles.get(crew_id)
            if cycle is not None:
                is_leader = False
            else:
                generation = self._startup_generation.get(crew_id, 0) + 1
                self._startup_generation[crew_id] = generation
                cycle = _StartupCycle(generation, threading.Event())
                self._startup_cycles[crew_id] = cycle
                is_leader = True

        if not is_leader:
            # Another caller is already restarting — wait for it then return
            # the refreshed crew dict
            logger.info("Crew %s restart already in progress — waiting", crew_id)
            if not cycle.event.wait(timeout=bounded_timeout(150)):
                bounded_timeout()
            # Read the outcome the leader recorded before firing the Event.
            with self._startup_events_lock:
                outcome = cycle.outcome
            if outcome is None:
                raise RuntimeError(
                    f"Crew {crew_id} restart (concurrent) failed -- leader did "
                    f"not record an outcome for generation {cycle.generation} "
                    f"within the wait window"
                )
            success, exc = outcome
            if not success:
                raise exc if exc is not None else RuntimeError(
                    f"Crew {crew_id} restart (concurrent) failed"
                )
            # TRN-238 QA-2 (waiter path): the leader may have returned
            # _NUKED_DURING_RESTART — a concurrent nuke() removed the crew
            # between container_start and post-start setup.
            try:
                crew_after = _get_crew(crew_id)
            except KeyError:
                logger.info(
                    "Crew %s was nuked during restart (registry entry gone "
                    "after waiter woke) — returning _NUKED_DURING_RESTART "
                    "sentinel", crew_id,
                )
                return _NUKED_DURING_RESTART
            crew_after_obj = _to_crew(crew_id, crew_after)
            if crew_after_obj.status in ("stopped", "launching", None):
                raise RuntimeError(
                    f"Crew {crew_id} restart (concurrent) failed -- status is "
                    f"still {crew_after_obj.status!r}"
                )
            return crew_after

        # We are the leader — do the restart
        _outcome: tuple[bool, Exception | None] = (
            False,
            RuntimeError(f"Crew {crew_id} restart (leader) failed"),
        )
        reservation_active = False
        capacity_lock_held = False
        post_start = False
        lifecycle_lock = None
        lifecycle_lock_held = False
        try:
            lifecycle_lock = _get_crew_lifecycle_lock(crew_id)
            # Hold the shared lifecycle gate across the probe and any restart so
            # an idle stop cannot land after this wake succeeds.
            remaining = bounded_timeout()
            if remaining is None:
                lifecycle_lock.acquire()
            elif not lifecycle_lock.acquire(timeout=remaining):
                bounded_timeout()
                raise RuntimeError(f"Crew {crew_id} lifecycle transition is busy")
            lifecycle_lock_held = True
            with registry:
                live_entry = registry._reg["crews"].get(crew_id)
                if live_entry is not None and live_entry.get("status") in ("cleanup_pending", "cleanup_failed"):
                    raise RuntimeError(f"Crew {crew_id} is pending cleanup. Retry nuke before relaunching.")


            # A running container with a live gateway needs no restart. This
            # probe is inside the same finalizer as restart work so any probe
            # failure is recorded and its waiters are released.
            if podman.container_is_running(c.container):
                if _probe_gateway(c.gateway_url()):
                    with registry:
                        live_entry = registry._reg["crews"].get(crew_id)
                        if (
                            live_entry is not None
                            and live_entry.get("container") == c.container
                        ):
                            live_entry["status"] = "running"
                    if isinstance(crew, dict):
                        crew["status"] = "running"
                    else:
                        c.status = "running"
                    if touch:
                        _touch_crew(crew_id)
                    _outcome = (True, None)
                    return crew

                # Gateway is dead inside a running container — stop it before
                # entering the regular restart sequence.
                logger.info(
                    "Crew %s container running but gateway probe failed — "
                    "restarting", crew_id,
                )
                podman.container_stop(c.container)

            logger.info("Crew %s is stopped — restarting", crew_id)

            if credential is None:
                raise RuntimeError(f"No usable credential for {backend} profile {profile!r}")

            try:
                _validate_static_credential(podman, c.container, backend, credential)
            except RuntimeError as exc:
                raise RuntimeError(
                    f"Cannot wake crew {crew_id} (profile {profile!r}): {exc}"
                ) from exc

            self._reserve_start_capacity(podman, crew_id, c.container)
            reservation_active = True
            capacity_lock_held = True
            try:
                podman.container_start(c.container)
            finally:
                # Resource checks and the first container start are serialized;
                # readiness, config patching, and other gateway work are not.
                self._capacity_lock.release()
                capacity_lock_held = False
            crew_url = c.gateway_url()

            # TRN-238 QA-2: a concurrent nuke() can remove this crew's registry
            # entry between the container_start above and the post-start setup
            # below.
            with registry:
                crew_still_registered = crew_id in registry._reg["crews"]
            if not crew_still_registered:
                logger.info(
                    "Crew %s was nuked during restart (registry entry gone "
                    "after container_start) — aborting post-start setup",
                    crew_id,
                )
                _outcome = (True, None)
                return _NUKED_DURING_RESTART
            post_start = True

            # A stopped crew may have missed a credential rotation. Refresh its
            # own profile before the gateway starts serving again.
            try:
                if credential:
                    method = credential.get("method")
                    if backend == "codex" and method == "chatgpt":
                        _inject_codex_auth(podman, c.container, _oauth_archive(credential))
                    elif backend == "codex" and method == "api-key" and route and route.base_url:
                        _seed_codex_api_key(podman, c.container, credential["payload"], route)
                    elif backend == "claude" and method == "oauth":
                        _inject_claude_auth(podman, c.container, _oauth_archive(credential))
                    elif backend == "kiro" and method in ("builder-id", "identity-center"):
                        _inject_auth(podman, c.container, credential["payload"].decode("utf-8"))
            except Exception:
                podman.container_stop(c.container)
                raise
            # TRN-259: re-patch from the crew's recorded backend, not the
            # current transport default. Pass the crew's own comp so its
            # manifest (not the spec-ops default) drives config.agents.
            _patch_crew_config(
                podman,
                c.container,
                _resolve_comp(c.comp),
                backend=c.acp_backend or "kiro",
                kas_api_key_first=(
                    (c.acp_backend or "kiro") == "kiro"
                    and _kiro_api_key_credential(c.acp_profile)
                ),
                **({"model_default": route.model_default} if route and route.model_default else {}),
            )
            podman.container_stop(c.container)
            podman.container_start(c.container)
            if not _wait_gateway(crew_url, timeout=60):
                raise RuntimeError(
                    f"Gateway did not recover after config re-patch for crew "
                    f"{crew_id}"
                )

            if backend == "kiro":
                # KiroCrew latches prerequisite status at gateway startup. The
                # first process started above predates credential injection;
                # re-patch restarts it after injection, so only probe after that
                # final process is ready or a signed-out result can be cached
                # for freshly authenticated crews.
                try:
                    try:
                        import kiro_signin as _kiro_signin  # container: flat /app/
                    except ModuleNotFoundError:
                        from transport import kiro_signin as _kiro_signin  # local dev
                    _kiro_signin.clear(crew_id)
                    _kiro_signin.check_in_background(crew_id)
                except Exception:
                    logger.debug("kiro sign-in re-check not scheduled for %s", crew_id, exc_info=True)

            # Refresh cookie (old one may have expired)
            new_cookie = _mint_cookie(podman, c.container, crew_url)
            if new_cookie:
                try:
                    with registry:
                        if crew_id in registry._reg["crews"]:
                            registry._reg["crews"][crew_id]["cookie"] = new_cookie
                            registry._reg["crews"][crew_id]["member_bindings"] = {}
                            registry._reg["crews"][crew_id]["enrolled_agents"] = []
                            registry._reg["crews"][crew_id]["status"] = "running"
                            registry._reg["crews"][crew_id]["last_used"] = time.time()
                except Exception as reg_exc:
                    # D7b: the container is running but we could not persist the
                    # "running" status. Stop the container so its real state
                    # matches the stale registry entry, then re-raise.
                    logger.error(
                        "Crew %s: registry write failed after restart (%s) — "
                        "stopping container to match registry state",
                        crew_id, reg_exc,
                    )
                    try:
                        podman.container_stop(c.container)
                    except Exception as stop_exc:
                        logger.error(
                            "Crew %s: container_stop during registry-failure "
                            "cleanup also failed: %s", crew_id, stop_exc,
                        )
                    raise
                c.cookie = new_cookie
                crew = (
                    {**crew, "cookie": new_cookie}
                    if isinstance(crew, dict)
                    else c
                )
                logger.info("Crew %s restarted and cookie refreshed", crew_id)
                _prepare_internal_session(c.container, crew_id, podman=podman)
            else:
                raise RuntimeError(
                    f"Cookie refresh failed after restarting crew {crew_id}"
                )
            deployed = _deployed_agent_names(podman, c.container)
            enrollment_crew = crew if isinstance(crew, dict) else crew.to_dict()
            _enroll_crew_members(enrollment_crew, crew_id, deployed)
            crew = enrollment_crew
            # On-demand recovery is also the point at which gateway state can
            # be inspected again. This reconciles tracked schedules and
            # re-seeds missing gateway jobs after a container restart.
            try:
                _reseed_crew_schedules(crew, crew_id, crew)
            except Exception as schedule_exc:
                logger.warning(
                    "Schedule reconciliation failed after waking crew %s: %s",
                    crew_id, schedule_exc,
                )
            _touch_crew(crew_id)
            _outcome = (True, None)
            return crew
        except Exception as exc:
            _outcome = (False, exc)
            if post_start:
                self._cleanup_failed_wake(podman, crew_id, c.container)
            raise
        finally:
            cleanup_error = None
            try:
                if capacity_lock_held:
                    self._capacity_lock.release()
                if reservation_active:
                    self._release_start_reservation(crew_id)
            except Exception as exc:
                cleanup_error = exc

            try:
                # Always publish an outcome and signal waiters, even if
                # capacity cleanup itself fails. Publish before setting Event
                # so a waiter that wakes immediately sees the final outcome.
                if cleanup_error is not None:
                    _outcome = (False, cleanup_error)
                try:
                    with self._startup_events_lock:
                        cycle.outcome = _outcome
                        if self._startup_cycles.get(crew_id) is cycle:
                            self._startup_cycles.pop(crew_id, None)
                finally:
                    cycle.event.set()
                if cleanup_error is not None:
                    raise cleanup_error
            finally:
                if lifecycle_lock_held and lifecycle_lock is not None:
                    lifecycle_lock.release()

    # ── finish_setup ──────────────────────────────────────────────────────────

    def finish_setup(
        self,
        podman,
        crew_id: str,
        container: str,
        volume: str,
        home_volume: str,
        auth_b64: str,
        comp: str = "spec-ops",
        comp_entry: dict | None = None,
        *,
        admiral_secret: str,
        dashboard: bool = False,
        backend: str,
        acp_profile: str = "default",
        credential: dict | None = None,
        inference_route=None,
    ) -> dict:
        """Complete crew setup after auth is confirmed.

        ``backend`` is the crew's resolved backend (TRN-259); it drives auth
        injection, the config/model patches and the registry ``acp_backend``.

        Ports ``lifecycle._finish_crew_setup``: copy agents/skills/steering,
        patch config, mint cookie, write registry entry, enroll members, prewarm.

        Returns a result dict on success; ``{"error": ...}`` on failure.
        """
        try:
            from lifecycle import (  # container
                CREW_GATEWAY_PORT,
                ANTHROPIC_BASE_URL,
                OPENAI_BASE_URL,
                KIRO_AGENTS_DIR,
                SCRIPTS_DIR,
                _wait_gateway,
                _inject_auth,
                _cleanup_crew,
                _inject_claude_auth,
                _inject_codex_auth,
                _patch_crew_config,
                _seed_openspec_store,
                _inject_policy,
                _patch_models,
                _mint_cookie,
                _prepare_internal_session,
                _enroll_crew_members,
                _prewarm_crew,
                _secret_identifier,
                _cred_store,
            )
            from academy import AcademyLoader  # container
        except ModuleNotFoundError:
            from transport.lifecycle import (  # local dev
                CREW_GATEWAY_PORT,
                ANTHROPIC_BASE_URL,
                OPENAI_BASE_URL,
                KIRO_AGENTS_DIR,
                SCRIPTS_DIR,
                _wait_gateway,
                _inject_auth,
                _cleanup_crew,
                _inject_claude_auth,
                _inject_codex_auth,
                _patch_crew_config,
                _seed_openspec_store,
                _inject_policy,
                _patch_models,
                _mint_cookie,
                _prepare_internal_session,
                _enroll_crew_members,
                _prewarm_crew,
                _secret_identifier,
                _cred_store,
            )
            from transport.academy import AcademyLoader  # local dev

        try:
            from crew import Crew  # container
            from datetime import datetime, timezone  # always available
        except ModuleNotFoundError:
            from transport.crew import Crew
            from datetime import datetime, timezone

        crew_url = f"http://{container}:{CREW_GATEWAY_PORT}"

        # depends on: container running (pre-restart)
        if not _wait_gateway(crew_url, timeout=10):
            podman.container_stop(container)
            podman.container_start(container)
            if not _wait_gateway(crew_url, timeout=60):
                return {"error": f"Gateway did not recover for crew {crew_id}"}

        # Auth injection (backend-specific) — resolved per-launch from the
        # credential store (TRN-233 task 2.1).
        _cred = credential if credential is not None else _cred_store.get(backend, acp_profile)
        if _cred is None and backend in ("claude", "codex"):
            raise RuntimeError(f"No usable credential for {backend} profile {acp_profile!r}")
        if backend == "claude":
            _effective_endpoint = (inference_route.base_url if inference_route else ANTHROPIC_BASE_URL) or "api.anthropic.com"
            logger.warning(
                "Claude backend: crew %s requires outbound access to "
                "%s to function", crew_id, _effective_endpoint,
            )
            # oauth method: inject ~/.claude/ archive; api-key and setup-token
            # were already injected as env vars at container_create time.
            if _cred and _cred["method"] == "oauth":
                payload = _oauth_archive(_cred)
                _inject_claude_auth(podman, container, payload)
        elif backend == "codex":
            _effective_endpoint = (inference_route.base_url if inference_route else OPENAI_BASE_URL) or "api.openai.com"
            logger.warning(
                "Codex backend: crew %s requires outbound access to "
                "%s to function", crew_id, _effective_endpoint,
            )
            # chatgpt method: inject ~/.codex/ archive; api-key was already
            # injected as env var at container_create time.
            if _cred and _cred["method"] == "chatgpt":
                payload = _oauth_archive(_cred)
                _inject_codex_auth(podman, container, payload)
            elif _cred and _cred["method"] == "api-key" and inference_route and inference_route.base_url:
                _seed_codex_api_key(podman, container, _cred["payload"], inference_route)
        else:
            # kiro path: api-key credential was already injected as KIRO_API_KEY
            # env var at container_create time. For device sign-ins
            # (builder-id, identity-center), install the KAS vault bundle.
            if not (_cred and _cred["method"] == "api-key"):
                _inject_auth(podman, container, auth_b64)

        policy_signing_key = __import__("secrets").token_hex(32)

        _patch_crew_config(
            podman, container, comp_entry, backend=backend,
            kas_api_key_first=bool(backend == "kiro" and _cred and _cred.get("method") == "api-key"),
            **({"model_default": inference_route.model_default}
               if inference_route and inference_route.model_default else {}),
        )

        podman.container_stop(container)
        podman.container_start(container)
        if not _wait_gateway(crew_url, timeout=60):
            return {
                "error": f"Gateway did not recover after auth restart for crew {crew_id}"
            }

        # Copy agents/skills/steering via AcademyLoader
        _loader = AcademyLoader(podman, container, comp_entry, acp_backend=backend)
        _loader_result = _loader.copy_all()
        copied_agents = _loader_result["agents"]

        _seed_openspec_store(podman, container)

        policy_version = None
        policy_warning: str | None = None
        try:
            policy_version = _inject_policy(
                podman, container, comp, policy_signing_key
            )
        except Exception as e:
            policy_warning = str(e)
            logger.error(
                "Policy injection failed for %s: %s — continuing without policy",
                container, e,
            )

        if not _wait_agent_files(
            podman, container, KIRO_AGENTS_DIR, SCRIPTS_DIR, timeout=60,
        ):
            _cleanup_crew(podman, container, volume, home_volume)
            return {"error": f"Built-in agents did not appear for crew {crew_id}"}

        _patch_models(podman, container, backend=backend)

        cookie = _mint_cookie(podman, container, crew_url)
        if not cookie:
            return {"error": f"Failed to mint session cookie for crew {crew_id}"}

        crew_image_version = "unknown"
        try:
            inspect_data = podman.container_inspect(container)
            labels = inspect_data.get("Config", {}).get("Labels", {})
            crew_image_version = labels.get("org.ghostship.version", "unknown")
        except Exception as e:
            logger.warning("Could not read version label from %s: %s", container, e)

        # Build the Crew object and write it to the registry
        crew_obj = Crew(
            crew_id=crew_id,
            container=container,
            volume=volume,
            home_volume=home_volume,
            port=5476,
            cookie=cookie,
            status="running",
            comp=comp,
            acp_backend=backend,
            acp_profile=acp_profile,
            inference_route=inference_route.record() if inference_route else None,
            created_at=datetime.now(timezone.utc).isoformat(),
            last_used=time.time(),
            admiral_secret_id=_secret_identifier(admiral_secret),
            crew_image_version=crew_image_version,
        )
        if policy_version is not None:
            crew_obj.policy_version = policy_version
            crew_obj.policy_signing_key_id = _secret_identifier(policy_signing_key)

        with _get_crew_lifecycle_lock(crew_id):
            with registry:
                registry.put(crew_obj)

            # Also build the crew_entry dict for callers that expect it
            crew_entry = crew_obj.to_dict()
            _prepare_internal_session(container, crew_id, podman=podman)
            if policy_version is not None:
                crew_entry["policy_version"] = policy_version
                crew_entry["policy_signing_key_id"] = _secret_identifier(policy_signing_key)

            _enroll_crew_members(crew_entry, crew_id, copied_agents)
        logger.info("Crew %s ready", crew_id)
        result = {
            "crew_id": crew_id,
            "container": container,
            "gateway_url": crew_url,
            "status": "ready",
            "acp_profile": acp_profile,
        }
        if policy_version is not None:
            result["policy_version"] = policy_version
        if policy_warning is not None:
            result["policy_warning"] = (
                f"Policy injection failed — crew is ungoverned: {policy_warning}"
            )

        # ACP prewarm — fire-and-report, non-fatal
        try:
            pw = _prewarm_crew(crew_entry, crew_id)
            if pw.get("pre_warm_task_id"):
                result["pre_warm_task_id"] = pw["pre_warm_task_id"]
            result["pre_warm_status"] = pw.get("status", "unknown")
        except Exception as exc:
            logger.warning("Crew %s prewarm failed (non-fatal): %s", crew_id, exc)
            result["pre_warm_status"] = "error"

        return result


# ── Module-level singleton ────────────────────────────────────────────────────
# Initialised after the class definition so that it is available to lifecycle.py
# and server.py at import time once those modules migrate to use it (tasks 6.2-6.4).
# The singleton uses the module-level ``registry`` singleton and the global
# ``_get_podman()`` / ``Config.from_env()`` so it is fully configured at startup.
cfg = Config.from_env()
try:
    _podman_client = _get_podman()
except Exception:
    # Podman may not be available at import time (e.g. in unit tests without the
    # Podman socket). The singleton is still created with a dummy client; the
    # real client is resolved lazily at the call sites in ensure_running / finish_setup.
    _podman_client = None  # type: ignore[assignment]

_launcher = CrewLauncher(registry=registry, podman=_podman_client, cfg=cfg)
