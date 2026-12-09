## 1. Implementation and verification

- [x] 1.1 Split dependency sets and verify production image contents and local runner bootstrap.
- [x] 1.2 Replace mirrored or source-only installer tests with behavior checks for cache, wizard, port and Podman socket selection.
- [x] 1.3 Add representative transport flows to CI and require the Codex-enabled sandbox assertion.
- [x] 1.4 Fix the dedicated-machine YAML path and include installer libraries in coverage collection.

## Verification evidence

On PR #50 at `8e4ab266`, GitHub Actions passed [Podman integration](https://github.com/mcteamstar/ghostship/actions/runs/47737019392/job/146359332204), [installer smoke](https://github.com/mcteamstar/ghostship/actions/runs/47737019392/job/146359331864), and [isolated E2E](https://github.com/mcteamstar/ghostship/actions/runs/47737019392/job/146359332109).
