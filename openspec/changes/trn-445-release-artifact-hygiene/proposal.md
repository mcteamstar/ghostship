# Proposal

## Why

The indy-0170 privacy reviewer found an internal host name in the TRN-440 artifacts (M14). The spec reviewer found that the TRN-440 deltas name KiroCrew 0.17.0 where the verified pin is 0.17.1 (I4), and that TRN-440 design D1 still cites the 0.17.0 index digest as the pin (I3).

## What Changes

- Replace the internal host name in `dependencies.yaml` (lines 15, 18 and 26) and in `openspec/changes/trn-440-kirocrew-017-upgrade/tasks.md` (line 107) with neutral wording.
- Classify each "KiroCrew 0.17.0" mention in the TRN-440 deltas as a pin reference (change to 0.17.1) or as release history (keep).
- Correct TRN-440 design D1 so the pin is `sha256:4036e274…` (0.17.1), and record the 0.17.0 index as superseded history.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. The changes are wording in planning artifacts and inventory text. This change sets `skip_specs: true`.

## Impact

- `dependencies.yaml`
- `openspec/changes/trn-440-kirocrew-017-upgrade/design.md` (line 122), `tasks.md` (line 107), and `specs/**` (17 mentions)
