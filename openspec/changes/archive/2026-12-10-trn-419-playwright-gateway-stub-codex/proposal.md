# Proposal

## Why

Playwright MCP tools do not surface in codex ACP sessions on KiroCrew 0.15.0-rc.6. The chain is confirmed:

1. KiroCrew builds the `mcpServers` array correctly — playwright is present with `type: stdio`
2. `drop_unadvertised_transports` passes it through — `stdio` is the ACP baseline, never filtered
3. codex-acp receives the array and marks playwright `enabled` (`codex mcp list` confirms)
4. But playwright tools are absent from the agent's callable surface — not deferred, not direct, just not there

The root cause is in codex-acp: stdio MCP servers passed via `session/new` are accepted and started, but their tools are not projected into the ACP session's tool surface. The same agent spec works on kiro because kiro-cli reads it directly via `--agent ghost` (a different channel altogether).

codex-acp advertises `mcpCapabilities: {"http": true, "acp": true, "sse": false}`. HTTP transport is explicitly supported. The hypothesis is that routing playwright through the KiroCrew MCP gateway broker (HTTP) rather than passing it as a raw stdio command will cause codex-acp to surface its tools correctly, since HTTP is the transport codex-acp actively claims support for.

Currently `lifecycle.py` sets `mcp_gateway.enabled: false` and `stub_overrides: {playwright: false}` for all backends to keep MCP processes direct inside the crew container and avoid KiroCrew's gateway sandbox seal issues under rootless Podman. The gateway is required for stubs to function (`_mcp_gateway_overlay is not None` gates all stub paths). The change makes the gateway conditional: enabled for codex, off for kiro and claude.

## What Changes

- In `transport/lifecycle.py`, make `mcp_gateway` config conditional on `acp_backend`: enable the gateway and playwright stub only when launching a codex crew
- Kiro and claude crews keep `mcp_gateway.enabled: false` and `stub_overrides: {playwright: false}` unchanged
- Verify on corsair: playwright tools (`browser_navigate`, `browser_snapshot`, etc.) appear in a codex ACP session's callable tool surface
- If the gateway sandbox seal concern (rootless Podman SELinux) manifests, evaluate whether AL2023 / the outer Podman container boundary makes it acceptable

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None — `skip_specs: true`. This is a runtime configuration change; no spec-level behavior is being added.

## Impact

- `transport/lifecycle.py` in `mcteamstar/ghostship`
- Codex crew containers: `mcp_gateway.enabled: true`, playwright stub active
- Kiro and claude crew containers: unchanged
- If successful, playwright tools become available in codex ACP sessions (closes the gap identified in TRN-418 testing)
- If the gateway sandbox causes issues on AL2023, needs investigation and may require additional configuration
