"""Black-box service flows against the disposable E2E stack."""
from __future__ import annotations

import email.utils
import io
import json
import os
import secrets
import subprocess
import sys
import tarfile
import tempfile
import time
from pathlib import Path
from urllib.parse import urljoin

# Running this file by path puts tests/e2e/isolated, not the repository root,
# at sys.path[0]. The mail fixture imports the local Transport Podman client.
REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import httpx2 as httpx
from transport.podman import PodmanClient
from tests.e2e import env

_REQUIRED_E2E_ENV = ("GHOSTSHIP_E2E_URL", "GHOSTSHIP_E2E_API_KEY")
_MISSING_E2E_ENV = [name for name in _REQUIRED_E2E_ENV if not os.environ.get(name)]
if _MISSING_E2E_ENV:
    import pytest

    pytest.skip(
        f"isolated E2E suite needs {', '.join(_MISSING_E2E_ENV)} (set them to run it)",
        allow_module_level=True,
    )
BASE_URL = os.environ["GHOSTSHIP_E2E_URL"].rstrip("/")
# Read directly rather than via env.E2E_API_KEY: this suite requires the key
# to be present, and env.py's "" default would mask a missing injection.
PORTAL_KEY = os.environ["GHOSTSHIP_E2E_API_KEY"]
BACKEND_KEY = os.environ.get("GHOSTSHIP_E2E_BACKEND_KEY", "")
CREW_ID = "e2e-fixture"
CONTAINER = f"gs-{CREW_ID}"
# TRN-391: the Captain lifecycle owns its own crew lifetime — launched,
# ordered, stopped, and nuked by the flow itself so its schedule state and
# mail never mix with the main fixture crew's assertions.
CAPTAIN_CREW_ID = "e2e-captain"
MAIL_SUBJECT = "Ghostship E2E synthetic subject"
MAIL_BODY = "SYNTHETIC_MAIL_BODY_SHOULD_NOT_RENDER"
MAIL_ATTACHMENT_NAME = "SYNTHETIC_ATTACHMENT_NAME_SHOULD_NOT_RENDER.txt"
MAIL_ATTACHMENT = "SYNTHETIC_ATTACHMENT_SHOULD_NOT_RENDER"
FIXTURE_REPLY = "ghostship isolated E2E fixture reply"


def _mcp_call(tool: str, **arguments) -> dict:
    response = httpx.post(
        f"{BASE_URL}/mcp",
        json={
            "jsonrpc": "2.0",
            "method": "tools/call",
            "params": {"name": tool, "arguments": arguments},
            "id": 1,
        },
        headers={"Authorization": f"Bearer {PORTAL_KEY}"},
        timeout=150,
    )
    response.raise_for_status()
    frame = next(
        (line[5:].strip() for line in response.text.splitlines() if line.startswith("data:")),
        None,
    )
    assert frame is not None, f"{tool} returned no MCP data frame"
    rpc = json.loads(frame)
    assert "error" not in rpc, f"{tool} MCP error: {rpc.get('error')}"
    result = rpc["result"]
    content = result.get("content", [])
    message = content[0]["text"] if content else "{}"
    assert not result.get("isError"), f"{tool} failed: {message}"
    return json.loads(message) if message else {}


def _login(client: httpx.Client) -> None:
    response = client.get(f"{BASE_URL}/dashboard/login?next=%2F", timeout=15)
    response.raise_for_status()
    csrf = client.cookies.get("gs_csrf")
    assert csrf, "Portal login did not issue a CSRF cookie"
    assert 'name="csrf_token"' in response.text
    response = client.post(
        f"{BASE_URL}/dashboard/login",
        data={"ga_api_key": PORTAL_KEY, "csrf_token": csrf, "next": "/"},
        timeout=15,
    )
    assert response.status_code == 200, f"Portal login returned {response.status_code}"
    assert response.json().get("ok") is True
    assert client.cookies.get("gs_session"), "Portal did not issue a session cookie"


def _reject_invalid_portal_logins() -> None:
    url = f"{BASE_URL}/dashboard/login"
    for case, expected in [("wrong-key", 401), ("missing-csrf", 403), ("mismatched-csrf", 403)]:
        with httpx.Client() as client:
            client.get(url, timeout=15).raise_for_status()
            csrf = client.cookies.get("gs_csrf")
            assert csrf, "Portal did not issue a CSRF cookie"
            fields = {"ga_api_key": PORTAL_KEY, "next": "/"}
            if case == "wrong-key":
                fields.update(ga_api_key="invalid-fixture-key", csrf_token=csrf)
            elif case == "mismatched-csrf":
                fields["csrf_token"] = "invalid-fixture-csrf-token"
            response = client.post(url, data=fields, timeout=15)
            assert response.status_code == expected, (case, response.status_code)
            assert not client.cookies.get("gs_session"), case
            assert all("gs_session=" not in header for header in response.headers.get_list("set-cookie")), case


def _named_kiro_key_flow() -> None:
    headers = {"Authorization": f"Bearer {PORTAL_KEY}"}
    profile = "e2e-named-kiro"
    response = httpx.post(
        f"{BASE_URL}/login/kiro/api-key", headers=headers,
        json={"secret": "synthetic-kiro-key", "profile": profile}, timeout=15,
    )
    assert response.status_code == 200 and response.json().get("status") == "stored"
    profiles = httpx.get(f"{BASE_URL}/login/kiro/profiles", headers=headers, timeout=15)
    assert profiles.status_code == 200 and profiles.json().get("profiles") == [profile]


def _mail_tar() -> bytes:
    from datetime import datetime, timezone

    message = (
        f"From: ghost@localhost\r\n"
        f"To: ghost@localhost\r\n"
        f"Date: {email.utils.format_datetime(datetime.now(timezone.utc))}\r\n"
        f"Subject: {MAIL_SUBJECT}\r\n"
        "MIME-Version: 1.0\r\n"
        "Content-Type: multipart/mixed; boundary=ghostship-e2e-boundary\r\n"
        "\r\n"
        "--ghostship-e2e-boundary\r\n"
        "Content-Type: text/plain; charset=utf-8\r\n"
        "\r\n"
        f"{MAIL_BODY}\r\n"
        "--ghostship-e2e-boundary\r\n"
        "Content-Type: text/plain; charset=utf-8\r\n"
        f'Content-Disposition: attachment; filename="{MAIL_ATTACHMENT_NAME}"\r\n'
        "\r\n"
        f"{MAIL_ATTACHMENT}\r\n"
        "--ghostship-e2e-boundary--\r\n"
    ).encode()
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w") as tar:
        member = tarfile.TarInfo("1780000000.1.1.ghostship-e2e")
        member.size = len(message)
        member.mode = 0o600
        tar.addfile(member, io.BytesIO(message))
    return archive.getvalue()


def _seed_mail() -> None:
    socket_path = env.E2E_PODMAN_SOCKET
    podman = PodmanClient(socket_path)
    podman.container_archive_put(
        CONTAINER, "/var/mail/ghost/new", _mail_tar()
    )


def _fixture_repo(root: Path) -> bytes:
    repo = root / "repo"
    repo.mkdir()
    subprocess.run(["git", "init", "--initial-branch=main", str(repo)], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.name", "E2E fixture"], check=True)
    subprocess.run(["git", "-C", str(repo), "config", "user.email", "e2e@example.invalid"], check=True)
    (repo / "fixture.txt").write_text("base fixture line\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(repo), "add", "fixture.txt"], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-m", "fixture base"], check=True, capture_output=True)
    bundle_path = root / "fixture.bundle"
    subprocess.run(["git", "-C", str(repo), "bundle", "create", str(bundle_path), "--all"], check=True, capture_output=True)
    return bundle_path.read_bytes()


def _upload(url: str, body: bytes) -> None:
    response = httpx.post(urljoin(BASE_URL + "/", url.lstrip("/")), content=body, timeout=60)
    assert response.status_code in (200, 201, 204), (
        f"supply upload returned {response.status_code}: {response.text[:300]}"
    )


def _download(url: str) -> httpx.Response:
    response = httpx.get(urljoin(BASE_URL + "/", url.lstrip("/")), timeout=60)
    response.raise_for_status()
    return response


def _poll_until(probe, satisfied, timeout_secs: int, what: str):
    """Bounded polling for an externally visible state. Returns the last
    probe result so the caller can fold it into an assertion failure."""
    deadline = time.monotonic() + timeout_secs
    last = None
    while True:
        last = probe()
        if satisfied(last):
            return last
        assert time.monotonic() < deadline, f"{what} did not converge: {last}"
        time.sleep(2)


def _captain_flow() -> None:
    """TRN-391 2.1: order and stop a Captain through Transport against a
    disposable crew; the status entry point reports activation, then paused
    scheduling. Cleanup is unconditional."""
    try:
        launched = _mcp_call(
            "launch", crew_id=CAPTAIN_CREW_ID, backend="codex", dashboard=False
        )
        assert launched.get("status") == "ready", f"captain crew failed to launch: {launched}"
        ordered = _mcp_call(
            "captain",
            crew_id=CAPTAIN_CREW_ID,
            action="order",
            message="E2E standing order: acknowledge this order and stand down.",
            # Long interval + no immediate fire keeps the flow deterministic —
            # the monitor must not steer a check-in mid-test.
            interval=3600,
            fire_immediately=False,
        )
        assert ordered.get("status") == "ordered", f"captain order failed: {ordered}"

        activated = _poll_until(
            lambda: _mcp_call("captain", crew_id=CAPTAIN_CREW_ID, action="status"),
            lambda s: s.get("status") == "enabled" and s.get("enabled") is True,
            60,
            "captain activation",
        )
        assert activated.get("mailbox") == "captain@localhost", activated

        stopped = _mcp_call("captain", crew_id=CAPTAIN_CREW_ID, action="stop")
        assert stopped.get("status") == "stopped", f"captain stop failed: {stopped}"

        paused = _poll_until(
            lambda: _mcp_call("captain", crew_id=CAPTAIN_CREW_ID, action="status"),
            lambda s: s.get("status") == "paused" and s.get("enabled") is False,
            60,
            "captain paused scheduling",
        )
        assert paused.get("enabled") is False, paused
    finally:
        # Unconditional cleanup: the captain crew's lifetime ends with this
        # flow whether the launch assertion passed, failed, or returned
        # not-ready. Best-effort here — a cleanup error must not mask the
        # flow's own failure, and run.sh's cleanup_resources plus
        # assert_resources_clean remain the hard second safety net.
        try:
            nuked = _mcp_call("nuke", crew_id=CAPTAIN_CREW_ID, confirm=True)
            assert nuked.get("status") == "nuked", f"captain crew cleanup failed: {nuked}"
        except Exception as exc:
            print(f"captain crew cleanup deferred to run.sh: {exc}", flush=True)


def _seed_file_flow() -> None:
    """TRN-391 2.2: supply a disposable file with per-run contents and
    dispatch a task that reads it. Pickup must return data derived from the
    actual workspace bytes — a missing or wrong file fails the assertions."""
    token = secrets.token_hex(8)
    file_name = f"e2e-seed-{token}.txt"
    file_contents = f"E2E SEED {token} derived from supplied bytes"

    supplied = _mcp_call("supply", crew_id=CREW_ID, path=file_name)
    assert supplied.get("delivery_url"), supplied
    _upload(supplied["delivery_url"], file_contents.encode("utf-8"))

    dispatched = _mcp_call(
        "dispatch",
        crew_id=CREW_ID,
        agent="ghost",
        slot=False,
        task=(
            f"Read the file {file_name} in your workspace and reply with "
            "its exact contents."
        ),
    )
    assert dispatched.get("status") == "dispatched", dispatched
    task_id = dispatched["task_id"]

    picked_up = _poll_until(
        lambda: _mcp_call("pickup", crew_id=CREW_ID, task_ids=[task_id], timeout_secs=20),
        lambda p: p.get("done") is True,
        150,
        "seeded-file task",
    )
    task = picked_up.get(task_id, {})
    assert task.get("done") is True, task
    blob = json.dumps(task)
    # The reply must carry the per-run contents the fixture read from the
    # supplied file — a hardcoded answer or a missing file cannot pass.
    assert file_contents in blob, f"pickup did not return the supplied bytes: {task}"
    assert "E2E SEED FILE MISSING" not in blob, task


def _run() -> None:
    _reject_invalid_portal_logins()
    _named_kiro_key_flow()
    response = httpx.post(
        f"{BASE_URL}/login/codex/api-key",
        json={"secret": BACKEND_KEY},
        headers={"Authorization": f"Bearer {PORTAL_KEY}"},
        timeout=15,
    )
    assert response.status_code == 200, f"Codex credential registration failed: {response.status_code} {response.text}"
    assert response.json().get("status") == "stored"

    launched = _mcp_call(
        "launch", crew_id=CREW_ID, backend="codex", dashboard=False
    )
    assert launched.get("status") == "ready", f"fixture crew failed to launch: {launched}"

    dispatched = _mcp_call(
        "dispatch",
        crew_id=CREW_ID,
        agent="ghost",
        slot=False,
        tasks=["Return the deterministic fixture response.", "Return it again."],
    )
    task_ids = dispatched.get("task_ids", [])
    assert dispatched.get("status") == "dispatched" and len(task_ids) == 2, dispatched

    deadline = time.monotonic() + 150
    while True:
        picked_up = _mcp_call(
            "pickup", crew_id=CREW_ID, task_ids=task_ids, timeout_secs=20
        )
        if picked_up.get("done"):
            break
        assert time.monotonic() < deadline, f"batch did not finish: {picked_up}"
    assert picked_up.get("completed_tasks") == 2, picked_up
    for task_id in task_ids:
        task = picked_up.get(task_id, {})
        assert task.get("done") is True, task
        assert FIXTURE_REPLY in json.dumps(task), task

    with tempfile.TemporaryDirectory(prefix="ghostship-e2e-files-") as tmp:
        bundle = _fixture_repo(Path(tmp))
        supplied = _mcp_call("supply", crew_id=CREW_ID, path="repo", bundle=True)
        assert supplied.get("bundle") is True and supplied.get("delivery_url"), supplied
        _upload(supplied["delivery_url"], bundle)

        changed = _mcp_call("supply", crew_id=CREW_ID, path="repo/fixture.txt")
        assert changed.get("delivery_url"), changed
        _upload(changed["delivery_url"], b"changed fixture line\n")

        diff = _mcp_call("evac", crew_id=CREW_ID, path="repo", ref="HEAD")
        diff_response = _download(diff["url"])
        assert "changed fixture line" in diff_response.text
        assert "base fixture line" in diff_response.text

        evacuated = _mcp_call("evac", crew_id=CREW_ID, path="repo", bundle=True)
        bundle_response = _download(evacuated["url"])
        downloaded_bundle = Path(tmp) / "evacuated.bundle"
        downloaded_bundle.write_bytes(bundle_response.content)
        verified = subprocess.run(
            ["git", "bundle", "verify", str(downloaded_bundle)],
            check=True,
            capture_output=True,
            text=True,
        )
        assert "main" in verified.stdout or "main" in verified.stderr

    _seed_mail()
    with httpx.Client(timeout=20, follow_redirects=False) as client:
        _login(client)
        history = client.get(f"{BASE_URL}/api/crews/{CREW_ID}/mail-history")
    assert history.status_code == 200, f"mail history returned {history.status_code}"
    payload = history.json()
    assert any(
        row.get("subject") == MAIL_SUBJECT
        for row in payload["mailboxes"]["ghost"]
    ), payload
    for private_content in (MAIL_BODY, MAIL_ATTACHMENT_NAME, MAIL_ATTACHMENT):
        assert private_content not in history.text, (
            f"mail history exposed synthetic body or attachment data: {private_content}"
        )

    # TRN-391 additions. The seeded-file flow reuses the main fixture crew;
    # the Captain lifecycle owns its own crew and runs last so neither flow
    # can disturb the established dispatch/mail assertions above.
    _seed_file_flow()
    _captain_flow()

    print(f"isolated service E2E passed for {CREW_ID}", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--failure-probe":
        flow = sys.argv[2]
        if flow not in {"portal", "batch", "transfer", "captain", "seed"}:
            raise SystemExit(f"unknown required-flow failure probe: {flow}")
        raise AssertionError(f"deliberate required-flow failure: {flow}")
    _run()
