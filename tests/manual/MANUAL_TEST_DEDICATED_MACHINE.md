# Manual Test Procedure: Dedicated Podman Machine

This document describes how to verify the dedicated Podman machine feature
end-to-end on a real system. These tests cannot be fully automated because
they require an actual Podman runtime (machine on macOS, systemd on Linux).

## Prerequisites

- Podman >= 4.0 installed
- macOS: Podman Desktop or `brew install podman`
- Linux: systemd user session (`loginctl enable-linger` recommended)
- This repository cloned locally

## Test 1: Fresh Install with Dedicated Machine (macOS)

```bash
# 1. Create a config file enabling the dedicated machine
cat > /tmp/test-dedicated.yaml <<'EOF'
machine:
  dedicated: true
  name: ghost-academy
  resources:
    cpus: 2
    memory_mb: 4096
    disk_gb: 30
network:
  port: 64057
EOF

# 2. Run install
./install.sh --config /tmp/test-dedicated.yaml

# 3. Verify the dedicated machine exists
podman machine list
# Expected: two machines — "default" (or whatever existed before) AND "ghost-academy"

# 4. Verify crew containers are on the dedicated machine
podman machine ssh ghost-academy -- podman ps
# Expected: ga-transport is running

# 5. Verify the default machine is unaffected
podman ps
# Expected: no ga-transport (it's on the other machine)
```

**Pass criteria:** `podman machine list` shows `ghost-academy`, transport is
healthy on `http://127.0.0.1:64057/health`.

## Test 2: Fresh Install with Dedicated Machine (Linux)

```bash
# 1. Create config
cat > /tmp/test-dedicated.yaml <<'EOF'
machine:
  dedicated: true
  name: ghost-academy
network:
  port: 64057
EOF

# 2. Run install
./install.sh --config /tmp/test-dedicated.yaml

# 3. Verify systemd units
systemctl --user status podman-ghost-academy.socket
# Expected: active (listening)

# 4. Verify socket exists
ls -la ${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/ghost-academy/podman.sock
# Expected: socket file present

# 5. Verify containers on dedicated instance
podman --root=~/.local/share/ghost-academy/containers/storage \
  --runroot=$XDG_RUNTIME_DIR/ghost-academy-containers ps
# Expected: ga-transport running

# 6. Verify default instance is clean
podman ps
# Expected: no ga-transport
```

**Pass criteria:** Socket is active, transport is healthy, default `podman ps`
doesn't show GA containers.

## Test 3: Idempotency — Second Install Doesn't Re-init

```bash
# Run install again with the same config
./install.sh --config /tmp/test-dedicated.conf

# Verify:
# - No "Initialising dedicated podman machine" message (macOS)
# - No "writing unit files" message if already present (Linux)
# - Transport restarts cleanly
# - Health check passes
```

**Pass criteria:** No machine re-init, transport healthy after second run.

## Test 4: Fallback — Disabled Dedicated Machine

```bash
# 1. Config with dedicated machine disabled
cat > /tmp/test-default.conf <<EOF
GA_DEDICATED_MACHINE=false
PORT=64057
EOF

# 2. Run install
./install.sh --config /tmp/test-default.conf

# 3. Verify default behaviour
podman ps
# Expected: ga-transport running on the DEFAULT instance
# (macOS: default machine; Linux: default podman.socket)
```

**Pass criteria:** Behaviour identical to pre-feature install.

## Test 5: Uninstall Removes Dedicated Machine

```bash
# 1. First, ensure a dedicated install exists (run Test 1 or 2 first)

# 2. Uninstall
./uninstall.sh --yes

# 3. Verify cleanup (macOS)
podman machine list
# Expected: "ghost-academy" machine is gone

# 3. Verify cleanup (Linux)
systemctl --user status podman-ghost-academy.socket 2>&1
# Expected: "could not be found" or "inactive"
ls ~/.local/share/ghost-academy/containers/ 2>&1
# Expected: directory removed (containers/ is wiped)
ls ~/.local/share/ghost-academy/data/ 2>&1
# Expected: data/ still present. The legacy ga-kiro-auth file is kept; 0.17.x does not read it (removed only with --purge-auth)
```

**Pass criteria:** No containers/storage traces remain; `data/ga-kiro-auth` is preserved and not used by 0.17.x.

## Test 6: Uninstall with --keep-machine

```bash
# 1. Ensure a dedicated install exists

# 2. Uninstall with --keep-machine
./uninstall.sh --yes --keep-machine

# 3. Verify machine/storage is preserved
# macOS:
podman machine list  # ghost-academy still present
# Linux:
ls ~/.local/share/ghost-academy/  # directory preserved
```

**Pass criteria:** Machine/storage preserved, all containers and GA
resources still removed.

## Test 7: Named Connection Verification (macOS)

```bash
# After install with dedicated machine:
podman system connection list
# Expect to see default + ghost-academy connections

# Query dedicated machine directly:
podman --connection ghost-academy ps
# Expected: shows ga-transport and crew containers
```

## Test 8: Kiro sign-in on KiroCrew 0.17.x through Identity Center

Covers the Identity Center sign-in scenario of TRN-440 task 8.3, the readiness guard, and the multi-crew token-refresh run. Builder ID, api-key, Claude and Codex stay in their own checks. A person must finish the Identity Center sign-in in a browser, so use a host with a configured Identity Center start URL and region. Steps 5 to 7 use disposable test crews only. Do not run them against a crew whose sign-in you need.

```bash
# 1. Sign in for a test profile. Open the URL it prints and enter the code.
ghostship auth login kiro --method identity-center --profile test-idc
ghostship auth status
# Expected: profile test-idc is signed in

# 2. Launch a kiro crew on that profile (MCP launch tool, profile="test-idc"),
#    then dispatch a short task to it.
# Expected: the task completes. The crew has no kiro-cli process; KAS runs the task.

# 3. Sign the profile out, then launch a kiro crew on it again.
ghostship auth logout kiro --profile test-idc
# Expected: launch returns not_authenticated with the login command, and no crew is created.

# 4. Sign in again, launch a crew, and dispatch a short task.
ghostship auth login kiro --method identity-center --profile test-idc
# Expected: the task completes.

# 5. Signed-out crew is blocked. Use a disposable crew that is running on test-idc.
#    Remove its KAS vault inside the crew, then dispatch a short task to it.
podman --connection ghost-academy exec <container> rm -rf /home/kirocrew/.kiro/crew/kas
# Expected: the task fails with a sign-in error such as "No profile selected".
#           pickup reports not_authenticated with the login command.
#           A new dispatch to that crew is refused with not_authenticated, and no task starts.

# 6. Unreachable gateway is inconclusive. Pause the crew's container, then dispatch a short task.
podman --connection ghost-academy pause <container>
# Expected: the readiness guard does not refuse the dispatch as signed out. The real dispatch decides.
podman --connection ghost-academy unpause <container>

# 7. Multi-crew token refresh. Start two kiro crews on test-idc.
#    Leave both idle for the access-token lifetime recorded in TRN-440 task 0.1, plus 10 minutes,
#    then dispatch a short task to each.
# Expected: both tasks complete.
```

**Pass criteria:** steps 1 to 4 and 7 complete as expected, and steps 5 and 6 match their expected results. Record the crew ids, the KiroCrew version, and each outcome in the TRN-440 change notes.

## Checklist Summary

| # | Test | macOS | Linux |
|:--|:-----|:-----:|:-----:|
| 1 | Fresh install with dedicated machine | ○ | — |
| 2 | Fresh install with dedicated instance | — | ○ |
| 3 | Idempotent re-install | ○ | ○ |
| 4 | Fallback (GA_DEDICATED_MACHINE=false) | ○ | ○ |
| 5 | Uninstall removes dedicated machine | ○ | ○ |
| 6 | Uninstall --keep-machine | ○ | ○ |
| 7 | Named connection (macOS only) | ○ | — |
| 8 | Kiro sign-in through Identity Center | ○ | ○ |

Mark each cell with ✓ (pass) or ✗ (fail) when running the procedure.
