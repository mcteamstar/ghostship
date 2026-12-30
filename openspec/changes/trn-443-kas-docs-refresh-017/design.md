# Design

## Context

The 0.17.x behavior lives in `transport/login.py`, `transport/kiro_signin.py` and `transport/launcher.py`. The shipped pin is KiroCrew 0.17.1 at `sha256:4036e274…`. The seed was retired with 0.17.x (TRN-440 task 6.1). Several docs still describe the earlier state. The KAS login rulings are decided. The docs state the decided rules: region required, a start URL on an https awsapps.com host, and a failed poll ends the sign-in.

## Goals / Non-Goals

**Goals:**
- Every stated fact about 0.17.x sign-in, the readiness guard and the pinned image matches the code.
- The one-time re-sign-in can be found from the auth docs.

**Non-Goals:**
- No behavior change. No doc adds numbers that were not measured.
- No change to the TRN-440 artifacts. TRN-445 handles those.

## Decisions

### D1. Describe the decided behavior only

Describe the decided rules. Identity Center sign-in requires both a start URL and a region.

### D2. One-time re-sign-in lives in `docs/auth.md`

Add `### Upgrading from KiroCrew 0.16.x` under `## Kiro auth`. It says that stored 0.16.x sign-ins are not used on 0.17.x, that the legacy `ga-kiro-auth` file is ignored and kept, and that the fix is `ghostship auth login kiro --method identity-center`. The troubleshooting entry links to it.

### D3. Readiness guard in `docs/auth.md`, with a troubleshooting entry

Add `### Dispatch readiness` under `## Kiro auth`. It describes the checks in `transport/kiro_signin.py`: a signed-out crew blocks dispatch, an expired-but-usable sign-in does not, and an unreachable gateway is inconclusive and does not block. The troubleshooting entry gives the symptom (`not_authenticated` at dispatch), the cause, and the login command.

### D4. Correct the `_inject_auth` claim

Replace the sentence "both were removed" with: `_read_auth_from_crew` and the SQLite writer were removed in 0.17.x. `_inject_auth` is still defined in `transport/lifecycle.py` and installs the KAS vault bundle on sign-in.

### D5. Generic memory and model wording

For the `kiro-cli-chat` memory figures (`docs/configuration.md` lines 572 and 608) and the model-set wording, use generic terms. Do not add new measurements in this change.

### D6. Verify the mcpServers format before rewording

Change the `kiro-cli mcpServers entry format` wording (line 474) only after the format is checked against the 0.17.1 gateway. If it cannot be checked, use "the KiroCrew mcpServers entry format" and mark it unverified.

## Risks / Trade-offs

- Docs can drift again. This change adds no automated check.
- The region rule is fixed (both required). The `KIRO_IDENTITY_PROVIDER` and `KIRO_REGION` text must say so.
