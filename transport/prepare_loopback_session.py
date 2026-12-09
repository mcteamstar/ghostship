"""Provision the crew-local gateway session. The input and output are private."""

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib import error, parse, request

HOSTS = {"127.0.0.1": "127.0.0.1", "::1": "[::1]"}
PORT = 5476
COOKIE_NAME = f"mc_token_{PORT}"
COOKIE_RE = re.compile(r"[\x21\x23-\x2B\x2D-\x3A\x3C-\x5B\x5D-\x7E]{1,4096}")
STATE = Path("/home/kirocrew/.kiro/crew/.gateway_session.json")
HELPER = Path("/home/kirocrew/.agents/skills/ghostship-spawn/scripts/ghostship-spawn")


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def exchange(opener, req):
    try:
        return opener.open(req, timeout=3)
    except error.HTTPError as exc:
        return exc


def base_url(address):
    return f"http://{HOSTS[address]}:{PORT}"


def valid_session(opener, pair):
    if not isinstance(pair, dict) or pair.get("version") != 1:
        return False
    address, cookie = pair.get("address"), pair.get("cookie")
    if not isinstance(address, str) or address not in HOSTS:
        return False
    if not isinstance(cookie, str) or not COOKIE_RE.fullmatch(cookie):
        return False
    base = base_url(address)
    origin = os.environ.get("KIROCREW_CORS_ORIGINS", "").split(",", 1)[0].strip() or base
    req = request.Request(base + "/api/spawn", headers={
        "Cookie": f"{COOKIE_NAME}={cookie}", "Origin": origin,
    })
    try:
        with exchange(opener, req) as response:
            return response.status == 200
    except (OSError, error.URLError):
        return False


def mint(opener, address):
    base = base_url(address)
    try:
        with exchange(opener, base + "/") as probe:
            if probe.status >= 500:
                return None
        raw = subprocess.check_output(
            ["kirocrew", "token", "--ttl", "24h"], text=True,
            stderr=subprocess.DEVNULL, timeout=10,
        )
        token = re.search(r"token=([A-Za-z0-9._-]+)", raw)
        if token is None:
            return None
        with exchange(opener, base + "/?" + parse.urlencode({"token": token.group(1)})) as response:
            cookies = response.headers.get_all("Set-Cookie", [])
        for header in cookies:
            candidate = header.split(";", 1)[0]
            name, _, cookie = candidate.partition("=")
            pair = {"version": 1, "address": address, "cookie": cookie}
            if name.strip() == COOKIE_NAME and valid_session(opener, pair):
                return pair
    except (OSError, error.URLError, subprocess.SubprocessError):
        pass
    return None


def publish(path, payload, mode):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            os.fchmod(handle.fileno(), mode)
            handle.write(payload)
            handle.flush()
            handle.close()
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def prepare(data):
    if not HELPER.is_file():
        raise RuntimeError("Managed spawn helper is not installed")
    opener = request.build_opener(request.ProxyHandler({}), NoRedirect())
    pair = data.get("session")
    if not valid_session(opener, pair):
        pair = next((new for address in HOSTS if (new := mint(opener, address))), None)
    if pair is None:
        raise RuntimeError("No usable crew-local session")
    payload = data["helper"].encode("utf-8")
    if HELPER.read_bytes() != payload:
        publish(HELPER, payload, 0o755)
    encoded = json.dumps(pair).encode("utf-8")
    if not STATE.is_file() or STATE.read_bytes() != encoded:
        publish(STATE, encoded, 0o600)
    return pair


if __name__ == "__main__":
    try:
        print(json.dumps(prepare(json.load(sys.stdin))))
    except Exception:
        sys.exit("Could not provision a crew-local gateway session.")
