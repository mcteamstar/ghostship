# Tasks

## 1. Enable gateway stub for playwright on codex backend

- [x] 1.1 In `transport/lifecycle.py`, make the `mcp_gateway` config in `full_overrides` conditional on `acp_backend`. When `acp_backend == "codex"`, set `mcp_gateway.enabled: True` and `stub_overrides: {playwright: True}`. All other backends keep `mcp_gateway.enabled: False` and `stub_overrides: {playwright: False}`. Verify: `grep -A5 mcp_gateway transport/lifecycle.py` shows the conditional logic.

## 2. Rebuild and test on corsair

- [x] 2.1 Run `ghostship install` on corsair to pick up the lifecycle change. Verify: `ghostship status` is healthy.
- [x] 2.2 Launch a codex crew (`trn-419-codex`, profile `supply`) and dispatch the playwright smoke test. Verify: playwright tools appear in the agent's session and navigation succeeds.
- [x] 2.3 Launch a kiro crew (`trn-419-kiro`) and confirm kiro playwright still works (regression check).
- [x] 2.4 Check the gateway log inside the codex crew container for sandbox seal errors and gateway daemon events.
- [x] 2.5 Nuke both test crews.

## Findings — approach does not work

**Gateway daemon started successfully.** The mcp-gatewayd started, registered playwright's fingerprint, and spawned the playwright backend (`initialize_succeeded` within ~200ms). No sandbox seal errors. `PLAYWRIGHT_BROWSERS_PATH` was forwarded to the backend process correctly.

**But playwright tools still not in the codex session tool surface.** `browser_navigate` and `browser_snapshot` absent from the agent's callable tools.

**Root cause identified.** The KiroCrew MCP gateway stub is `type: stdio`, not HTTP. The stub replaces the original `npx playwright` command with a Python proxy (`-m kiro_crew.mcp_gateway.stub`) that relays over the gateway unix socket — but the mcpServers entry sent to codex-acp is still `"type": "stdio"`. codex-acp's HTTP transport (`mcpCapabilities: {"http": true}`) is never used. The gateway stub hits the exact same projection gap as the direct stdio command.

**Conclusion.** The gap is in codex-acp: stdio MCP servers passed via `session/new` are accepted and started, but their tools are not surfaced in the ACP `initialize` response — regardless of which stdio command is used. This requires an upstream fix in codex-acp, not a KiroCrew-side workaround. **Reverted lifecycle.py to the original uniform-off configuration.**

## Workflow follow-up

- File the upstream issue against codex-acp / KiroCrew with the full evidence chain (see TRN-418 for the evidence gathered: session trace, `codex mcp list` showing enabled, session tool surface showing absent).
- Reference #35753 (pi backend same class of bug) as prior art.
- Archive this change — the approach was tested and ruled out.
