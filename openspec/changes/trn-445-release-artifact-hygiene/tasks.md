# Tasks

## 1. Internal host name

- [ ] 1.1 Replace `corsair` with "the local Podman machine" in `dependencies.yaml` lines 15, 18 and 26 (M14, D1).
- [ ] 1.2 Replace `corsair` with "the local Podman machine" in `openspec/changes/trn-440-kirocrew-017-upgrade/tasks.md` line 107 (M14, D1).

## 2. Pin references

- [ ] 2.1 Classify the 17 "KiroCrew 0.17.0" mentions under `openspec/changes/trn-440-kirocrew-017-upgrade/specs/` as pin or history (D2). Record each classification.
- [ ] 2.2 Change the pin references to KiroCrew 0.17.1, and leave the history mentions unchanged (I4).

## 3. TRN-440 design D1

- [ ] 3.1 Update the pin in `openspec/changes/trn-440-kirocrew-017-upgrade/design.md` D1 (line 122) to `sha256:4036e274…` (0.17.1), and label the 0.17.0 index `178cf666…` as superseded history (I3, D3).

## 4. Verify

- [ ] 4.1 Grep the repo, excluding `.git` and `node_modules`, for `corsair`. Expect no hits.
- [ ] 4.2 Grep the TRN-440 change for `KiroCrew 0.17.0` and confirm each remaining hit is recorded as history.
- [ ] 4.3 Run the strict OpenSpec validation for `trn-440-kirocrew-017-upgrade` and confirm it passes.
