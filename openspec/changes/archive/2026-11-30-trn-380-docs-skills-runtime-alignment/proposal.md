# Proposal

## Why

Several shipped documents still describe older Radar mailbox routes, Captain templates, and configuration behavior even though the corresponding implementation work is complete. Operators and skill users need documentation that matches the release without changing runtime behavior.

## What Changes

- Correct Radar mailbox documentation to describe the current history endpoint, fields, and UI behavior.
- Refresh packaged skills to remove the retired standalone privacy order, include `repo-hygiene-sweep`/`sweepy`, describe scalar backend selection, and state that composition `mcpServers` is optional.
- Explain that arbitrary catalogue secret variables are not passed by the generated Compose allowlist. State that the stock installer has no arbitrary environment passthrough and avoid presenting an unverified custom Compose workaround as a supported feature.
- Verify the trusted-proxy configuration reference matches the setting passed through generated Compose.
- Explain that bearer-throttle overrides are process-level settings, not standard installer options.
- Document the bounded stopped-mailbox archive behavior and its unavailable result.
- Correct `docs/manual-install.md`'s claim that the README documents both apt and dnf commands; add the missing `security-scan` release check alongside the existing release-gate guidance.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None. This is documentation and packaged-skill maintenance only; `.openspec.yaml` sets `skip_specs: true`.

## Impact

Affected files include `docs/radar.md`, `docs/configuration.md`, `docs/manual-install.md`, `RELEASING.md`, and the packaged `ghostship-command` and `ghostship-capability` skills. Completed work in TRN-334, TRN-342, TRN-370, and TRN-377 will not be recreated.
