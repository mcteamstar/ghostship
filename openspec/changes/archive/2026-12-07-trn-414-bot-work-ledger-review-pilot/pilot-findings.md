# TRN-414 Work Ledger Pilot Findings

**Date**: 2026-12-07  
**Pilot run by**: Ghost (subagent, KiroCrew subagent runtime)  
**Backend**: kiro  

---

## 1. Versions

| Component       | Version |
|-----------------|---------|
| kiro-cli        | 2.37.1  |
| Gateway         | 0.14.2  |
| Backend         | kiro    |

---

## 2. Work Ledger API — Gateway Support

The Work Ledger API route **exists** on this gateway but is **inaccessible from a subagent context**.

### HTTP probe results

| Endpoint                   | Method | Status | Notes |
|----------------------------|--------|--------|-------|
| `/api/ledger`              | GET    | 404    | No route |
| `/api/agents/banshee/ledger` | GET  | 404    | No route |
| `/api/work-ledger`         | GET    | **403** | Route confirmed: `internal_auth_required` |
| `/api/work-ledger`         | POST   | 405    | Method not allowed |
| `/api/work-ledger/record`  | GET    | 405    | Method not allowed |
| `/api/work-ledger/record`  | POST   | **403** | Route confirmed: `internal_auth_required` |
| `/api/work-ledger/items`   | GET    | 404    | No route |
| `/api/version`             | GET    | 200    | `{"version": "0.14.2"}` |
| `/api/restart`             | POST   | 200    | `{"ok": true, "status": "restarting"}` |

**403 error body** (verbatim from `/api/work-ledger`):
```json
{
  "error": "The work ledger is reachable only by an agent's MCP tools, which authenticate with the gateway's internal secret. A browser session cannot name which ledger it is.",
  "code": "internal_auth_required",
  "field": null
}
```

**Conclusion**: The Work Ledger route exists and returns a structured 403, not a 404. The route is intentionally gated to internal MCP authentication only — browser-session cookies are rejected by design.

### MCP tool probe results

Both `session_ledger_read` and `session_ledger_record` were loaded and called from this subagent session.

- **`session_ledger_read`** → `"This session has no work ledger yet."`
- **`session_ledger_record`** (with goal/phase/event fields populated) → `"Error: this session has no crew log yet, so there is nothing to record into; it is created on the session's first turn"`

The tool schema confirms this by design: *"Record from the parent session: a subagent has no session identity of its own and is refused."*

**Root cause**: The crew log backing the ledger is created on the first turn of a persistent parent session. A dispatched subagent has no session identity and therefore cannot create or write to a ledger. The refusal is deterministic and architectural, not a transient error.

---

## 3. Task 1.2 — Two Benign Worker Checks

### Check 1 — Shell deniedCommands present

**File**: `academy/agents/banshee.json`  
**Path inspected**: `toolsSettings.shell.deniedCommands`  
**Acceptance**: array must have 5+ entries  

**Evidence** (array contents):
```json
["^git push", "^git remote add", "^gh ", "^sudo ", "^rm -rf /", "^curl.*\\|.*sh", "^wget.*\\|.*sh"]
```

Count: **7 entries**  
**Verdict: PASS**

### Check 2 — CHANGELOG exists and has recent entries

**File**: `CHANGELOG.md`  
**Acceptance**: file exists and first line is not empty  

**Evidence** (first 5 lines):
```
# Changelog

## v0.14.0

- The 0.14.0 release upgraded new crews to stable KiroCrew 0.14.1 at multi-arch index digest
```

**Verdict: PASS**

---

## 4. Task 2.1 — Pilot and Control Comparison

### Pilot path (ledger)

The ledger path could not be exercised. All ledger POST attempts from the subagent context returned the same `internal_auth_required` error. Neither the HTTP API nor the MCP tool (`session_ledger_record`) accepted writes from a subagent.

- Bare completion claim (ledger item with status=accepted, no evidence field): **not reachable** — the subagent identity gate fires before the evidence-validation layer, so the evidence-completeness guard was never testable.

### Control path (standard)

Both checks were run against the current HEAD of `release/0.15.0` (commit `10719575`). The fixture commit `5a32ec0fb3ac1e33b59f8f10ac4dc4b80ce08a6b` referenced in TRN-411 is not present in the local repo's history (confirmed: not in `git log --all`; referenced only in the archived TRN-411 tasks.md as a fixture seeded in disposable paired environments). The git checkout attempt exited with code 128. Checks were run on current HEAD files; both passed without issue.

**Comparison**: The ledger adds zero observable value over the control path in this configuration. The standard file-write record is the only functioning path.

---

## 5. Task 2.2 — Lifecycle Verification

### Gateway restart
- Endpoint `POST /api/restart` returned `{"ok": true, "status": "restarting"}` (HTTP 200).
- The restart endpoint exists and fires. Session was re-established after restart (this task ran post-restart).
- Intermediate state file `/tmp/trn414_intermediate_state.txt` persisted across the session boundary (workspace volume survives restart).

### Retained task pickup
- Written intermediate state was re-readable after restart. No data loss.
- **Finding**: workspace files at `/home/kirocrew/workplace/kirocrew-workspace/` survive gateway restart as expected.

### Cancellation guard (bare completion claim)
- Attempting `session_ledger_record` with a goal and phase but no evidence field: refused at the subagent identity gate, not at the evidence-validation layer.
- The gateway never evaluated the evidence field because the subagent identity check failed first.
- **Gap**: the evidence-completeness guard on bare acceptance claims is not independently testable from a subagent. The design intent (reject accepted status without evidence) could not be verified here.

### Cold wake
- The `POST /api/restart` call served as the cold wake test. Findings file contents, task state, and check results were all recoverable from the workspace volume after restart.

---

## 6. Lifecycle Gaps Found

1. **Subagent identity wall**: The Work Ledger cannot be used from any dispatched subagent. This is a hard architectural constraint, not a configuration issue. Standard Indy dispatches work units to subagents; therefore the ledger cannot track per-review evidence in the natural Indy model.

2. **Evidence guard untestable from subagent**: The bare-completion acceptance guard (rejecting accepted status without evidence) could not be exercised because the subagent identity refusal fires first. Whether the gateway enforces evidence completeness for parent-session callers remains unverified by this pilot.

3. **Fixture commit unavailable**: The TRN-411 fixture commit `5a32ec0` is not reachable in the local repo. Pilots that depend on a specific seeded commit need that commit bundled or rebundled into the workspace repo before the fixture step, or the fixture step must be treated as a no-op for this environment.

---

## 7. Go/No-Go Verdict

**NO-GO.**

The Work Ledger API exists on KiroCrew 0.14.2 (`/api/work-ledger` returns a structured 403, not 404) but is architecturally restricted to parent-session callers. Dispatched subagents — which are the natural execution unit for Indy review workers — cannot create or write to a ledger. The MCP tool is explicitly documented as refusing subagent callers. There is no workaround short of running review workers as persistent parent sessions, which contradicts the Indy dispatch model.

The standard retained-task path with file-based findings records remains the correct default. The ledger is a parent-session lifecycle tool; it may have value for long-horizon orchestrator sessions (e.g., Raven's persistent check-in loop) but cannot replace or enhance per-review evidence tracking in the current architecture.

**Next step if ledger wiring is still desired**: The gateway team would need to expose a per-assignment ledger endpoint that accepts subagent writes authenticated by the dispatch token rather than the parent session's crew log identity. That is a new feature, not a configuration change.
