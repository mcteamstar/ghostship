# Proposal

## Why

The indy-0170 review left five KAS login questions open: whether the vault refresh gate (M1) is closed, whether an empty Identity Center region is allowed (M2), what a failed poll does (M3), whether the start URL is checked (I1), and what the stored sign-in records (L1). The cross-check also found that the v0.17.0 CHANGELOG says an empty region is derived, which the code does not do (N1). The owner has ruled on each question. This change records the rulings, applies the planning corrections, and lists the code and documentation work the rulings require.

## What Changes

- **M1, refresh gate waived for 0.17.0.** TRN-440 task 5.4 is waived on the design A1 evidence, and TRN-440 design D7 records the waiver. Direct observation of refresh rotation is a follow-up.
- **M2, region required.** Identity Center sign-in needs both a start URL and a region, and the 400 check stays. TRN-440 tasks 4.1 and the design no longer describe an empty region as allowed. Pylons TRN-442 and TRN-443 assert and document the rule.
- **M3, failed poll ends the sign-in.** The behavior in TRN-440 design D4 stays, and a regression test pins it.
- **I1, start URL checks.** The Identity Center start URL must use https and an `awsapps.com` host. Any other URL gets HTTP 400 before a container starts.
- **L1, stored metadata.** The stored sign-in records the start URL and the requested region. TRN-440 task 4.2 and its design now say so.
- **N1, changelog.** The v0.17.0 CHANGELOG line that says an empty region is derived is corrected in the apply step.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `auth/backend-login`: adds the start URL requirement for Identity Center sign-in.

## Impact

- `transport/login.py`: `_handle_login_kiro_identity_center_post` (around lines 1812 to 1845) and the poll handler (`_handle_kas_login_get`)
- `transport/kas_login_api.py`, only if it accepts a start URL on its own route
- `tests/unit/test_kas_login_api.py` and a poll-failure regression test
- `CHANGELOG.md`, v0.17.0 section (line 12)
- Planning corrections already applied in TRN-440 (tasks 4.1, 4.2, 4.5 and 5.4; design D7 and the region text; proposal), TRN-442 (task 2.4 and design), and TRN-443 (design and task 3.1)
