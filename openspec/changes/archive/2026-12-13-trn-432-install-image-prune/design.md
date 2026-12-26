# Design

## Context

See proposal.md — Why.

All three entry points (`./install.sh`, `ghostship install`, `ghostship upgrade`) converge on `bin/lib/install_main.py`. `cmd_upgrade` already forwards unrecognised flags in `install_args`, so `--prune` reaches `install_main.py` without any change to the `ghostship` CLI script.

The build runs in `_build_images()`. Every image is built via a `subprocess.run([*podman_cmd, "build", ...])` call. The `podman_cmd` list already encodes the correct target (dedicated machine socket on macOS, native Podman on Linux).

## Goals / Non-Goals

**Goals:**
- Opt-in removal of ghostship's own dangling layers after a successful build
- Zero impact on any image not built by ghostship
- Works identically on dedicated machine (macOS) and native Podman (Linux)

**Non-Goals:**
- Automatic/silent prune — always requires explicit `--prune`
- Removing named (non-dangling) images — only dangling layers are pruned
- Any change to uninstall, start, or crew lifecycle flows

## Decisions

**Where the flag lives:** `install_main.py` only. `cmd_upgrade` and `cmd_install` in the `ghostship` CLI forward it naturally; no CLI changes needed beyond help text.

**How ghostship images are identified:** add `--label org.ghostship.image=true` to every `podman build` call in `_build_images`. OCI labels persist on dangling images (images retain their metadata after being untagged), so `--filter label=org.ghostship.image=true` on `image prune` is reliably scoped.

**Prune command:**
```python
subprocess.run(
    [*podman_cmd, "image", "prune", "-f",
     "--filter", "label=org.ghostship.image=true"],
    capture_output=True, text=True,
)
```
`check=False` — a prune failure is cosmetic and must not abort a successful install.

**When it runs:** end of `_build_images`, after the image loop, only when `--prune` was passed. Build failure raises before reaching it, satisfying the "only on success" requirement.

**Podman's own guard:** `image prune` refuses to remove any image referenced by a container (running or stopped), so there is no risk of pulling images out from under existing crews even if the operator passes `--prune` while crews are running.

## Risks / Trade-offs

- A user building their own images `FROM localhost/base-admission:latest` etc. would see those old intermediate images cleaned up. This is an advanced/unsupported use case, but worth noting in docs.
- On a first install with no previous ghostship images, the prune is a no-op.
