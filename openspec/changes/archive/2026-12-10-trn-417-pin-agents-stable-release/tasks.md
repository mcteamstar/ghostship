# Tasks

## 1. Pin AGENTS_REF in ghostship spec-ops Containerfile

- [x] 1.1 Change `ARG AGENTS_REF="main"` to `ARG AGENTS_REF="v2.0.0"` in `crews/spec-ops/Containerfile` in the ghostship repo. Verify: `grep AGENTS_REF crews/spec-ops/Containerfile` shows `v2.0.0`.
- [x] 1.2 Commit and push. Verify via `git log --oneline -1`.

## Workflow follow-up

- After merging, rebuild the spec-ops image (`ghostship install` on carrier) and confirm the baked executor ref: `podman run --rm localhost/spec-ops cat /home/kirocrew/.agents-commit` should show the commit for `v2.0.0`.
- Archive this change after deployment is verified.
