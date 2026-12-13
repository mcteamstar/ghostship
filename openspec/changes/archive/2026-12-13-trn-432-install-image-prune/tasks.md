# Tasks

## 1. Label all ghostship image builds

- [x] 1.1 In `bin/lib/install_main.py`, add `"--label", "org.ghostship.image=true"` to every `podman build` command in `_build_images` (base-admission, gs-worker, spec-ops-mid, spec-ops, transport, ga-radar). The label must be on every build call, including the `--no-cache` variants.

## 2. Add `--prune` flag and post-build cleanup

- [x] 2.1 In `install_main.py`, parse `--prune` from `sys.argv` alongside the existing flag parsing.
- [x] 2.2 At the end of `_build_images` (after the image loop, before returning), when `--prune` is set, run:
  ```python
  print("Pruning previous ghostship image layers ...")
  result = subprocess.run(
      [*podman_cmd, "image", "prune", "-f",
       "--filter", "label=org.ghostship.image=true"],
      capture_output=True, text=True,
  )
  if result.returncode != 0:
      print(f"  Warning: image prune exited {result.returncode} — {result.stderr.strip()}")
  else:
      print("✓ previous ghostship layers pruned")
  ```

## 3. Update help text

- [x] 3.1 In `bin/install.sh`, add `[--prune]` to the usage comment and a line explaining it removes the previous generation of ghostship images.
- [x] 3.2 In the `ghostship` CLI, add `--prune` to the help text for `upgrade` and `install` subcommands (do not consume the flag — let it fall through to `install_main.py`).

## 4. Update specs and docs

- [x] 4.1 Sync the two delta specs (`installation`, `cli`) to `openspec/specs/`.
- [x] 4.2 In `docs/configuration.md`, document `--prune` under the install/upgrade flags section.

## 5. Smoke test

- [x] 5.1 Run `./install.sh --prune` on corsair. Confirm:
  - All 5–6 images are built and labelled (`podman inspect <image> --format '{{ index .Labels "org.ghostship.image" }}'` returns `true`)
  - The prune step appears in output
  - `podman image prune --filter label=org.ghostship.image=true --dry-run` (or `podman images --filter dangling=true --filter label=org.ghostship.image=true`) shows 0 reclaimable ghostship layers after the run
  - No unrelated images were removed

## Workflow follow-up

- Assimilate once smoke test passes and the PR is merged.
