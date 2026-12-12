#!/usr/bin/env bash
# End-to-end PR lane: a job-scoped Podman store, real Ghostship stack, and
# a deterministic ACP fixture. Every resource name carries this run's prefix.
set -Eeuo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
ROOT_BASE="${RUNNER_TEMP:-/tmp}"
RUN_ID="${GITHUB_RUN_ID:-local}"
RUN_ATTEMPT="${GITHUB_RUN_ATTEMPT:-1}"
PREFIX="ga-e2e-${RUN_ID}-${RUN_ATTEMPT}-$$"
E2E_ROOT="$(mktemp -d "$ROOT_BASE/ghostship-e2e.XXXXXXXX")"
cleanup_early() {
  local status=$?
  trap - EXIT
  if [[ -n "${SOCKET_DIR:-}" ]]; then
    rmdir -- "$SOCKET_DIR" 2>/dev/null || true
  fi
  rm -rf -- "$E2E_ROOT"
  exit "$status"
}
trap cleanup_early EXIT
E2E_HOME="$E2E_ROOT/home"
E2E_BIN="$E2E_ROOT/bin"
E2E_DATA="$E2E_ROOT/data"
E2E_ARTIFACTS="${GHOSTSHIP_E2E_ARTIFACTS:-$ROOT_BASE/ghostship-e2e-artifacts}"
MACHINE_NAME="$PREFIX"
RUNNER_UID="$(id -u)"
XDG_RUNTIME_DIR="/run/user/$RUNNER_UID"
SOCKET_DIR="$XDG_RUNTIME_DIR/$PREFIX"
PODMAN_SOCK="$SOCKET_DIR/podman.sock"
STORAGE_ROOT="$E2E_HOME/.local/share/$PREFIX/containers/storage"
RUNROOT="$XDG_RUNTIME_DIR/$PREFIX-containers"
CONTAINERS_CONF="$E2E_HOME/.config/$PREFIX/containers.conf"
CONFIG="$E2E_ROOT/ghostship.yaml"
PORTAL_KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
BACKEND_KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"
SERVICE_PID=""
DATA_DIR="$E2E_DATA/$PREFIX/data"

if [[ "$(uname -s)" != "Linux" ]]; then
  echo "The isolated E2E stack requires Linux and rootless Podman." >&2
  exit 2
fi

mkdir -p "$E2E_HOME" "$E2E_BIN" "$E2E_DATA" "$E2E_ARTIFACTS" \
  "$E2E_HOME/.config/$PREFIX" "$SOCKET_DIR"
chmod 700 "$SOCKET_DIR"
if [[ -e "$PODMAN_SOCK" ]]; then
  echo "Refusing to replace existing E2E Podman socket: $PODMAN_SOCK" >&2
  exit 1
fi

export HOME="$E2E_HOME"
export XDG_CONFIG_HOME="$HOME/.config"
export XDG_DATA_HOME="$E2E_DATA"
export XDG_RUNTIME_DIR
export GA_RESOURCE_PREFIX="$PREFIX"
export GA_COMPOSE_PROJECT_NAME="$PREFIX"
export GA_DEDICATED_MACHINE=true
export GA_MACHINE_NAME="$PREFIX"
export CONTAINERS_CONF
unset CONTAINER_HOST CONTAINER_CONNECTION CONTAINERS_STORAGE_CONF
export GHOSTSHIP_E2E_URL=""
export PLAYWRIGHT_OUTPUT_DIR="${PLAYWRIGHT_OUTPUT_DIR:-$E2E_ARTIFACTS/playwright}"
mkdir -p "$PLAYWRIGHT_OUTPUT_DIR"

if [[ ! -S "$XDG_RUNTIME_DIR/systemd/private" ]]; then
  echo "Runner user systemd manager is not ready at $XDG_RUNTIME_DIR." >&2
  exit 1
fi
systemd-run --user --scope --quiet /usr/bin/true

cat > "$CONTAINERS_CONF" <<'CONF'
[engine]
cgroup_manager = "cgroupfs"
[network]
default_rootless_network_cmd = "slirp4netns"
CONF
mkdir -p "$STORAGE_ROOT" "$RUNROOT"

# The installer provisions systemd units, but this job owns the actual API
# process and its storage root. These command stubs keep setup from managing
# the runner's user-level Podman service.
for command_name in systemctl loginctl; do
  cat > "$E2E_BIN/$command_name" <<'STUB'
#!/usr/bin/env bash
exit 0
STUB
  chmod 0755 "$E2E_BIN/$command_name"
done
export PATH="$E2E_BIN:$PATH"

podman_local() {
  CONTAINERS_CONF="$CONTAINERS_CONF" podman --remote=false \
    --root="$STORAGE_ROOT" --runroot="$RUNROOT" "$@"
}

collect_failure_logs() {
  local name
  mkdir -p "$E2E_ARTIFACTS"
  for name in "$PREFIX-transport" "$PREFIX-radar" "$PREFIX-portal"; do
    podman_local logs --tail 500 "$name" > "$E2E_ARTIFACTS/$name.log" 2>&1 || true
  done
  podman_local ps -a > "$E2E_ARTIFACTS/podman-containers.txt" 2>&1 || true
  [[ ! -f "$E2E_ROOT/podman-service.log" ]] || \
    cp "$E2E_ROOT/podman-service.log" "$E2E_ARTIFACTS/podman-service.log"
}

cleanup_resources() {
  set +e
  export CONTAINER_HOST="unix://$PODMAN_SOCK"
  if [[ -f "$DATA_DIR/compose.yml" ]]; then
    PODMAN_COMPOSE_PROVIDER=podman-compose podman-compose \
      --project-name "$PREFIX" -f "$DATA_DIR/compose.yml" \
      down --volumes --remove-orphans >/dev/null 2>&1
  fi
  podman_local rm -f gs-e2e-fixture gs-e2e-captain >/dev/null 2>&1
  podman_local volume rm -f gs-vol-e2e-fixture gs-home-e2e-fixture \
    gs-vol-e2e-captain gs-home-e2e-captain >/dev/null 2>&1
  podman_local secret rm admiral-pubkey-e2e-fixture >/dev/null 2>&1
  podman_local secret rm "$PREFIX-api-key" "$PREFIX-transport-secret" >/dev/null 2>&1
  podman_local network rm "$PREFIX-portside" "$PREFIX-starboard" >/dev/null 2>&1
  unset CONTAINER_HOST
}

assert_resources_clean() {
  local name
  for name in "$PREFIX-transport" "$PREFIX-radar" "$PREFIX-portal" gs-e2e-fixture gs-e2e-captain; do
    if podman_local container exists "$name" >/dev/null 2>&1; then
      echo "E2E container remains after cleanup: $name" >&2
      return 1
    fi
  done
  for name in "$PREFIX-portside" "$PREFIX-starboard"; do
    if podman_local network exists "$name" >/dev/null 2>&1; then
      echo "E2E network remains after cleanup: $name" >&2
      return 1
    fi
  done
  for name in "$PREFIX-api-key" "$PREFIX-transport-secret" admiral-pubkey-e2e-fixture; do
    if podman_local secret inspect "$name" >/dev/null 2>&1; then
      echo "E2E secret remains after cleanup: $name" >&2
      return 1
    fi
  done
  for name in gs-vol-e2e-fixture gs-home-e2e-fixture gs-vol-e2e-captain gs-home-e2e-captain; do
    if podman_local volume inspect "$name" >/dev/null 2>&1; then
      echo "E2E crew volume remains after cleanup: $name" >&2
      return 1
    fi
  done
}

cleanup_job() {
  local status=$?
  trap - EXIT
  if [[ "$status" -ne 0 ]]; then
    collect_failure_logs
  fi
  cleanup_resources
  if [[ -n "$SERVICE_PID" ]]; then
    kill "$SERVICE_PID" 2>/dev/null || true
    wait "$SERVICE_PID" 2>/dev/null || true
    SERVICE_PID=""
  fi
  rm -f -- "$PODMAN_SOCK"
  rmdir -- "$SOCKET_DIR" 2>/dev/null || true
  CONTAINERS_CONF="$CONTAINERS_CONF" podman --remote=false \
    --root="$STORAGE_ROOT" --runroot="$RUNROOT" unshare \
    rm -rf -- "$E2E_ROOT" 2>/dev/null || rm -rf -- "$E2E_ROOT"
  exit "$status"
}
trap cleanup_job EXIT

CONTAINERS_CONF="$CONTAINERS_CONF" podman --remote=false \
  --root="$STORAGE_ROOT" --runroot="$RUNROOT" system service --time=0 \
  "unix://$PODMAN_SOCK" > "$E2E_ROOT/podman-service.log" 2>&1 &
SERVICE_PID=$!
for attempt in {1..30}; do
  [[ ! -S "$PODMAN_SOCK" ]] || break
  sleep 1
done
if [[ ! -S "$PODMAN_SOCK" ]]; then
  cat "$E2E_ROOT/podman-service.log"
  echo "Isolated Podman API socket did not become ready: $PODMAN_SOCK" >&2
  exit 1
fi
podman_local info >/dev/null

read -r PORT DASHBOARD_PORT < <(python3 - <<'PY'
import socket
ports = []
reservations = []
for _ in range(2):
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    ports.append(sock.getsockname()[1])
    reservations.append(sock)
print(*ports)
for sock in reservations:
    sock.close()
PY
)
BASE_URL="http://127.0.0.1:$PORT"
export GHOSTSHIP_E2E_URL="$BASE_URL"
export GHOSTSHIP_E2E_API_KEY="$PORTAL_KEY"
# Per-run prefixed instance name — tests/e2e/env.py derives this run's socket
# path (/run/user/<uid>/<instance>/podman.sock) from it on Linux.
export GHOSTSHIP_E2E_PODMAN_INSTANCE="$MACHINE_NAME"
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$ROOT_BASE/ms-playwright}"

cat > "$CONFIG" <<EOF
network:
  host: 127.0.0.1
  port: "$PORT"
  api_key: "$PORTAL_KEY"
machine:
  dedicated: true
  name: "$PREFIX"
  images:
    kc_image: localhost/ghostship-e2e-crew:latest
portal:
  tls_mode: "off"
  dashboard:
    port_range:
      start: "$DASHBOARD_PORT"
      size: "1"
backends:
  default: codex
  codex: {}
EOF

echo "Installing isolated Ghostship E2E stack ($PREFIX)"
cd "$REPO_DIR"
PYTHONUNBUFFERED=1 ./install.sh --config "$CONFIG"

echo "Building deterministic ACP crew image"
podman_local build \
  -t localhost/ghostship-e2e-crew:latest \
  -f tests/e2e/isolated/Containerfile tests/e2e/isolated

for attempt in {1..60}; do
  if curl --fail --silent --show-error --max-time 5 "$BASE_URL/health" >/dev/null 2>&1; then
    break
  fi
  sleep 2
done
curl --fail --silent --show-error --max-time 15 "$BASE_URL/health" >/dev/null

GHOSTSHIP_E2E_BACKEND_KEY="$BACKEND_KEY" \
  python3 tests/e2e/isolated/test_service.py

echo "Installing Radar browser dependencies"
cd "$REPO_DIR/radar/web"
if [[ ! -x node_modules/.bin/playwright ]]; then
  npm ci --no-audit --no-fund
fi
npm run typecheck
npm run build
npm run e2e

# MCP transport-layer coverage against the same disposable stack (TRN-426).
# GHOSTSHIP_E2E_URL, GHOSTSHIP_E2E_API_KEY, and GHOSTSHIP_E2E_PODMAN_INSTANCE
# are already exported above. Tests that need real AI backend behaviour
# (steer, backend reauth) are excluded explicitly.
cd "$REPO_DIR"
python3 -m pytest tests/e2e \
  --ignore=tests/e2e/isolated \
  -p no:xdist \
  -k "not steer and not reauth" \
  -q

# Ensure assertion failures in each required service flow remain non-zero at
# the command boundary, so the PR job cannot silently accept them. TRN-391
# adds the Captain lifecycle and seeded-file flows to the required set.
for flow in portal batch transfer captain seed; do
  probe_log="$E2E_ARTIFACTS/assertion-probe-$flow.log"
  if python3 "$REPO_DIR/tests/e2e/isolated/test_service.py" \
    --failure-probe "$flow" > "$probe_log" 2>&1; then
    echo "Deliberate $flow assertion unexpectedly passed" >&2
    exit 1
  fi
  if ! grep -Fq "AssertionError: deliberate required-flow failure: $flow" "$probe_log"; then
    echo "Deliberate $flow assertion did not reach the E2E command boundary" >&2
    cat "$probe_log" >&2
    exit 1
  fi
done
echo "Required-flow assertion failures propagate for Portal, batch, transfer, captain, and seed checks"

# Exercise the same resource finalizer under a deliberately non-zero child
# exit. The parent verifies that cleanup is idempotent and prefix-scoped.
failure_status=0
(
  trap 'status=$?; cleanup_resources; exit "$status"' EXIT
  exit 73
) || failure_status=$?
if [[ "$failure_status" -ne 73 ]]; then
  echo "Forced cleanup probe returned $failure_status, expected 73" >&2
  exit 1
fi
assert_resources_clean
echo "Forced-failure cleanup removed only this run's stack resources"
