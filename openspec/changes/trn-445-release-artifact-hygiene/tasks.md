# Tasks

## 1. Internal host name

- [x] 1.1 Replace `corsair` with "the local Podman machine" in `dependencies.yaml` lines 15, 18 and 26 (M14, D1).
- [x] 1.2 Replace `corsair` with "the local Podman machine" in `openspec/changes/trn-440-kirocrew-017-upgrade/tasks.md` line 107 (M14, D1).

## 2. Pin references

- [x] 2.1 Classify the 17 "KiroCrew 0.17.0" mentions under `openspec/changes/trn-440-kirocrew-017-upgrade/specs/` as pin or history (D2). Record each classification.
  Result: the specs hold 21 lines that contain `0.17.0`, not 17. The classification is below.
- [x] 2.2 Change the pin references to KiroCrew 0.17.1, and leave the history mentions unchanged (I4).

## 3. TRN-440 design D1

- [x] 3.1 Update the pin in `openspec/changes/trn-440-kirocrew-017-upgrade/design.md` D1 (line 122) to `sha256:4036e274…` (0.17.1), and label the 0.17.0 index `178cf666…` as superseded history (I3, D3).

## 4. Verify

- [ ] 4.1 Grep the repo, excluding `.git` and `node_modules`, for `corsair`. Expect no hits.
  Open: the check cannot pass as written. Its only remaining hits are the archived changes, which are history and are not edited, and this change's own instruction lines (tasks 1.1, 1.2 and 4.1, and design line 17). Decision needed: whether the check excludes `openspec/changes/archive` and this change's own text.
- [x] 4.2 Grep the TRN-440 change for `KiroCrew 0.17.0` and confirm each remaining hit is recorded as history.
  Result: the remaining hits outside specs are history. They are the waiver (tasks line 89), the verification records and research (design lines 17, 19, 66, 197, 345, 349, 376), the superseded index (design line 126), and the research notes file.
- [x] 4.3 Run the strict OpenSpec validation for `trn-440-kirocrew-017-upgrade` and confirm it passes.

## Notes

Classification of the 21 spec lines that contain `0.17.0`:

Pin, changed to 0.17.1 (15 lines):
- `crew-lifecycle/configuration/spec.md` lines 21, 26, 30, 35, 40 and 43 (base-image scenarios, the retired-key statement, and the documentation scenario title)
- `crew-lifecycle/backend/spec.md` lines 7 and 42
- `crew-lifecycle/governance/spec.md` line 21
- `auth/backend-login/spec.md` line 14
- `auth/crew-credentials/spec.md` line 23
- `installation/crew-images/spec.md` lines 7, 11, 34 and 35

History, left as written (6 lines). Each one records the 0.17.0 removal or retirement event:
- `crew-lifecycle/configuration/spec.md` line 7 (retirement of `subagent_max_turns`)
- `crew-lifecycle/governance/spec.md` line 7 (retirement of `subagent_max_turns`)
- `crew-lifecycle/memory-retrieval/spec.md` line 8 (kiro-cli removal)
- `auth/crew-login/spec.md` line 60 (kiro-cli removal)
- `auth/secret-delivery/spec.md` line 27 (kiro-cli removal, reason)
- `installation/crew-images/spec.md` line 98 (kiro-cli removal, reason)

Pin statements describe the image the build targets now. Event statements say what the 0.17.0 release changed, and that stays true for 0.17.1.

Checks after the edits:
- `openspec validate trn-440-kirocrew-017-upgrade --strict`: valid.
- `python3 scripts/dependency_check.py validate`: PASS (47 components, 36 inputs).
