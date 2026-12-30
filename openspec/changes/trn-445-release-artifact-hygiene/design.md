# Design

## Context

TRN-440 is still in progress. Its artifacts are the record of the upgrade, so edits here change wording only and keep the decisions. The repo has no `<deploy-host>` placeholder convention (a search of `docs/` and `README.md` found none), so this change uses neutral wording instead of adding one.

## Goals / Non-Goals

**Goals:** no internal host names in the repo; every pin reference names 0.17.1; history stays history.

**Non-Goals:** no change to decisions, requirements or task status in TRN-440.

## Decisions

### D1. The host reference becomes "the local Podman machine"

Replace `corsair` with "the local Podman machine" in each place it appears. This keeps the meaning (the dev host that ran the verification) without an internal name.

### D2. Pin reference versus history

A mention is a pin reference when it describes the image the code or the verified state uses. It is history when it records what a release did, such as "KiroCrew 0.17.0 removes kiro-cli". Pin references change to 0.17.1, and history stays.

### D3. The superseded digest stays labelled

TRN-440 design D1 keeps the 0.17.0 index digest only as history, marked as superseded by `4036e274` (0.17.1).

## Risks / Trade-offs

- Classifying 17 mentions by hand can miss one. The verification task greps for the 0.17.0 pattern after the edit and reviews each remaining hit.
- Editing TRN-440 artifacts while TRN-440 is in progress can conflict with other edits. Keep the edits small, and commit them as one change.
