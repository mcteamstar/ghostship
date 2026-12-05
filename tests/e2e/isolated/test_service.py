"""Black-box service flows against the disposable E2E stack."""
from __future__ import annotations

import email.utils
import io
import json
import os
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

BASE_URL = os.environ["GHOSTSHIP_E2E_URL"].rstrip("/")
PORTAL_KEY = os.environ["GHOSTSHIP_API_KEY"]
BACKEND_KEY = os.environ["GHOSTSHIP_E2E_BACKEND_KEY"]
CREW_ID = "e2e-fixture"
CONTAINER = f"gs-{CREW_ID}"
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
    socket_path = os.environ["PODMAN_SOCK"]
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


def _run() -> None:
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

    print(f"isolated service E2E passed for {CREW_ID}", flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--failure-probe":
        flow = sys.argv[2]
        if flow not in {"portal", "batch", "transfer"}:
            raise SystemExit(f"unknown required-flow failure probe: {flow}")
        raise AssertionError(f"deliberate required-flow failure: {flow}")
    _run()
