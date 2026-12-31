# Design

## Context

The indy-0170 review asked five questions about the KAS login path, and the code and the TRN-440 artifacts answered them differently. This change records the owner's ruling on each. For each one the design gives the reason and the alternative that was not chosen.

## Goals / Non-Goals

**Goals:**
- One answer per question, written where the affected artifact says it.
- After the apply step, the code, the TRN-440 record and the CHANGELOG agree.

**Non-Goals:**
- No change to the KAS flow beyond the start URL check.
- No decision on the GovCloud host form here. Task 4.1 verifies it before the rule ships.

## Decisions

### D1. Refresh gate waived for 0.17.0 (M1, ruling 1a)

TRN-440 task 5.4 is closed as waived. The evidence is design A1: both refresh rounds passed (task 0.1 is checked). The single-refresher model is not adopted for 0.17.0. The alternative, writing that model into D7 now, needs code and a new test run before the release, so it is deferred. Direct observation of refresh rotation is a follow-up. It needs a fresh sign-in and a token expiry window.

### D2. Region stays required (M2, ruling 2b)

The `if not start_url or not region` check at `transport/login.py` lines 1827 to 1830 stays. TRN-440 task 4.1 and its design no longer say an empty region is allowed. The alternative, deriving the region from the start URL including the GovCloud default, is more code for a case the deployments do not need. Carrier and the local Podman machine both set a region. The v0.17.0 CHANGELOG line is corrected in the apply step.

### D3. A failed poll ends the sign-in (M3, ruling 3a)

Any poll result other than `pending` or `authorized` ends the sign-in, removes the login container, and reports the error. This matches TRN-440 design D4. Transport-level poll errors should take the same path. The apply step's regression test confirms it. The alternative, retrying transient poll errors, is deferred. The flow is interactive, so a failed attempt costs one new code.

### D4. Start URL must be https on awsapps.com (I1, ruling 4a)

The rule applies to the request start URL and to the configured `KIRO_IDENTITY_PROVIDER`. The alternatives were https only, which lets through any host and so a phishing portal, and leaving it unchanged with the risk documented. Both were rejected.

### D5. Stored sign-in records the start URL and requested region (L1, ruling 5b)

The stored credential records the start URL and the requested region. It does not record the profile's region or account. TRN-440 task 4.2 and design are corrected to say so. The alternative, recording the reported profile region and account, needs a code change and no current consumer.

## Risks / Trade-offs

- GovCloud Identity Center hosts may not use `awsapps.com`. Task 4.1 verifies the host form before the rule ships, and the rule is widened in the same change if needed.
- D4 rejects a custom Identity Center domain. That is intended for 0.17.0, and the error names the rule so an operator can see why.
- D1 carries residual risk if refresh rotation invalidates other copies. The risk is recorded in TRN-440 design D7, and the follow-up is tracked on this pylon.
