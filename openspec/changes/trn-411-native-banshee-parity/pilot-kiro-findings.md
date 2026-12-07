# TRN-411 Pilot: Kiro-Backend Findings

**Pilot task:** 2.1 — kiro-backend probe of `toolsSettings` / `template_policy_backend_unsupported`
**Run date:** 2026-12-07
**Crew ID:** `trn-411-kiro-pilot`

## Versions

| Component | Version |
|:----------|:--------|
| kiro-cli  | 2.37.1  |
| kirocrew  | 0.14.2  |
| KAS engine | kiro-cli v3 relay (bundled) |

## Hypothesis

The Codex pilot (task 2.1 Codex run) found HTTP 409 `template_policy_backend_unsupported` on
`toolsSettings` when the native Bot was explicitly pinned to the Codex backend. This pilot
repeats the provisioning sequence on a **kiro-backend crew** to determine whether the error is
Codex-specific or affects kiro as well.

---

## API Sequence and Results

### Step 1: Provision native Bot `pilot-reviewer`

**Request:** `POST /api/agents`
```json
{"name": "pilot-reviewer", "kiro_agent": "kirocrew"}
```

**Response:** HTTP 200
```json
{
  "ok": true,
  "name": "pilot-reviewer",
  "memory_store": "member-pilot-reviewer-34ad7728c50b4e4083052451c5bae76a",
  "member_id": "pilot-reviewer"
}
```

Mate file created at `~/.kiro/mates/agents/pilot-reviewer.json` with empty spec:
```json
{"name": "pilot-reviewer", "prompt": "", "mcpServers": {}, "tools": [], "allowedTools": [], "skills": [], "resources": []}
```

### Step 2: Set per-Bot backend to `kiro`

**Request:** `PUT /api/agents/pilot-reviewer`
```json
{"acp_backend": ""}
```
(`ACP_BACKEND_KIRO = ""` — the kiro pin stored spelling)

**Response:** HTTP 200
```json
{"ok": true, "name": "pilot-reviewer", "memory_store": "member-pilot-reviewer-34ad7728c50b4e4083052451c5bae76a"}
```

Config after: `agents.pilot-reviewer.acp_backend = ""`

### Step 3: Preview Academy worker kit (banshee template, with `toolsSettings`)

**Request:** `POST /api/agents/pilot-reviewer/worker-kit/preview`
```json
{"template": "banshee"}
```

**Response: HTTP 200** — no 409.

Relevant fields from the response:
```json
{
  "member": "pilot-reviewer",
  "template": "banshee",
  "revision": "60e8492ec86c99542d5ab60a661d27c470562243039de60575b966f74d6ab33e",
  "runs_unasked": false,
  "left_out": [],
  "unenforced_denies": [],
  "conditional_denies": [],
  "changes": [
    {"section": "prompt",        "id": "prompt", "change": "added"},
    {"section": "toolsSettings", "id": "shell",  "change": "added"}
  ]
}
```

`toolsSettings.shell` appears as `"change": "added"` — the preview accepted it without error.

### Step 4: Apply the Academy worker kit

**Request:** `PUT /api/agents/pilot-reviewer/worker-kit`
```json
{"template": "banshee", "revision": "60e8492ec86c99542d5ab60a661d27c470562243039de60575b966f74d6ab33e"}
```

**Response:** HTTP 200
```json
{
  "member": "pilot-reviewer",
  "revision": "058450b52522263ca98ee1fad5671fe4277f73f036e9549568f4eff9f2957f0b",
  "unenforced_denies": [],
  "conditional_denies": []
}
```

---

## Effective Configuration After Apply

The mate file at `~/.kiro/mates/agents/pilot-reviewer.json` after applying the banshee
worker kit:

| Field | Effective value |
|:------|:----------------|
| `prompt` | Full Banshee prompt text (see banshee.json) |
| `tools` | `[]` (built-in tool names are not worker-kit additive) |
| `allowedTools` | `[]` (no server-selector grants in the Academy spec) |
| `mcpServers` | `{}` (no MCP servers in the Academy spec) |
| `skills` | `[]` (no Academy skills in the kit section) |
| `resources` | `[]` |
| `toolsSettings.shell.deniedCommands` | 7 patterns: `^git push`, `^git remote add`, `^gh `, `^sudo `, `^rm -rf /`, `^curl.*\|.*sh`, `^wget.*\|.*sh` |
| `toolsSettings.shell.autoAllowReadonly` | `true` |
| `acp_backend` (config.json) | `""` (kiro pin, resolves to KAS at runtime — see below) |
| Credential profile | None set (inherits gateway default) |

---

## Comparison: Worker Kit Add vs. Academy Enrollment

Academy's `banshee.json` defines:
```json
{
  "tools":        ["read","grep","glob","write","code","shell","web_search","web_fetch"],
  "allowedTools": ["read","grep","glob","write","code","shell","web_search","web_fetch"],
  "toolsSettings": {"shell": {"deniedCommands": [...], "autoAllowReadonly": true}}
}
```

The worker-kit add mechanism copies only **additive kit sections** into the mate file:
`prompt` (as the behaviour-directions slot), `mcpServers`, `skills`, `resources`,
`allowedTools` (server-selector grants only), and `toolsSettings`. It does NOT copy the
plain built-in tool names (`read`, `write`, etc.) because those are the worker's own tools,
not additions.

Academy enrollment (step 11 of `launch`, via `AcademyLoader`) stages the agent spec file
directly — the full definition including tool grants is the worker spec, not a subset.

| Field | Worker-kit add | Academy enrollment |
|:------|:---------------|:-------------------|
| `prompt` | ✓ copied | ✓ present |
| `toolsSettings` | ✓ copied | ✓ present |
| `tools` (built-in names) | ✗ not copied | ✓ present |
| `allowedTools` (built-in names) | ✗ not copied | ✓ present |
| `mcpServers` | ✓ copied (empty here) | ✓ present (empty here) |

The delta is in `tools`/`allowedTools`: worker-kit add does not make the pilot-reviewer
Bot a full Banshee replica for tool grants. The Academy Banshee's `tools` and `allowedTools`
lists declare built-in tools, which the kit pathway does not carry. A production
Bot provisioned this way would need those grants applied separately (or via an Academy
enrollment path, not a kit add).

---

## Why the 409 Did Not Occur on Kiro Backend

The error `template_policy_backend_unsupported` is raised in
`mate_worker_kit._carry_policy` when `backend_refusal(held, _crewmate_backend(...))` is
truthy. `backend_refusal` delegates to `applies_spec_policy(backend)`, which returns
**True only for `kas`** (the KAS engine id).

For a kiro pin (`acp_backend=""`):

```python
# crewmate_harness.py, line 163-164:
if runtime == ACP_BACKEND_KIRO and not self.kas_bundle:
    return kiro_cli_listed_backend()

# backends.py:
def kiro_cli_listed_backend() -> str:
    if _kiro_cli_offers_kas and KIRO_SELECTION_BACKEND in selectable_backends():
        return KIRO_SELECTION_BACKEND   # = "kas"
    return ACP_BACKEND_KIRO
```

On this gateway, kiro-cli 2.37.1 offers its v3 (KAS) engine. The
`_kiro_cli_offers_kas` flag is confirmed at gateway startup. `KIRO_SELECTION_BACKEND = "kas"`.
Therefore `kiro_cli_listed_backend()` returns `"kas"`, and `applies_spec_policy("kas")` returns
True — the policy fields are carried, and no 409 is raised.

For a Codex pin (`acp_backend` = Codex's stored spelling):
- The `ACP_BACKEND_KIRO` branch is not taken (Codex is not the kiro pin)
- The backend stays as Claude/Codex
- `applies_spec_policy("claude")` → False
- `backend_refusal(...)` returns a non-None reason
- 409 `template_policy_backend_unsupported` is raised

---

## Results Summary

| Step | Codex pilot (prior run) | Kiro pilot (this run) |
|:-----|:------------------------|:----------------------|
| Provision native Bot `pilot-reviewer` | HTTP 200 ✓ | HTTP 200 ✓ |
| Set per-Bot backend | HTTP 200 ✓ (Codex) | HTTP 200 ✓ (kiro / `""`) |
| Preview banshee worker kit | **HTTP 409** `template_policy_backend_unsupported` on `toolsSettings` | **HTTP 200** ✓ |
| Apply banshee worker kit | Not reached | HTTP 200 ✓ |
| `toolsSettings` in effective spec | N/A | ✓ present and correct |

---

## Conclusion

**`template_policy_backend_unsupported` on `toolsSettings` is Codex-specific. It does not reproduce with the kiro backend.**

The root cause is backend resolution: a kiro pin on a gateway that has confirmed kiro-cli v3
resolves to KAS at runtime. KAS is the only engine that applies `hooks`, `permissions`, and
`toolsSettings` to the merged spec over the wire, so `applies_spec_policy` returns True for it
and the preview succeeds. Codex resolves to a Claude-based engine that never applies the spec
policy, so `applies_spec_policy` returns False and the 409 is raised.

This means Academy Banshee's `toolsSettings` (the shell deny list and `autoAllowReadonly`)
can be delivered through the worker-kit add path on a kiro-backend crew. The constraint from
the Codex pilot — that `toolsSettings` cannot be previewed or applied with a Codex pin — is
confirmed not to exist for kiro.

The remaining gap from Academy parity (built-in `tools`/`allowedTools` not copied by worker-kit
add) is independent of the 409 investigation and is structural to how the kit pathway works.

---

## Session 2

**Session ID:** `d13f508045350a20`  
**Date:** 2026-12-07  
**Tasks:** 2.1 tail, 2.2, 2.3

### Dashboard turn routing (Task 2.1 tail)

The gateway does not expose a `/api/conversations/<slug>/messages` route. The correct path for
dashboard turns is `POST /api/chat` with `{"agent": "<name>", "message": "..."}` in the body.

**pilot-reviewer dashboard turn:**
- Payload: `{"agent": "pilot-reviewer", "message": "..."}`
- Response: SSE stream, slot `chat-10-*`, window **200K tokens**, no notice event
- File access: ✓ Read `/repo/academy/agents/banshee.json` successfully
- Backend: kiro (`acp_backend=""`)

**banshee dashboard turn:**
- Payload: `{"agent": "banshee", "message": "..."}`
- Response: SSE stream, slot `chat-11-*`, window **1M tokens**
- Notice event: "Banshee ready. Show me what shipped — I'll tell you if it screams."
- File access: ✓ same file read successfully
- Backend: kiro (Academy persona slot)

**Key delta:** pilot-reviewer window=200K, banshee window=1M. No welcome notice for pilot-reviewer.

### Retained task routing via ghostship-spawn (Task 2.1 tail)

```
$ ghostship-spawn banshee <<< "task text"
{"id": "07bdd2f2a2472134", "task": "...", "status": "queued", "parent_work_supported": false, ...}
```

```
$ echo "task" | ghostship-spawn pilot-reviewer
ghostship-spawn: dispatch failed: HTTP 400:
  {"error": "agent 'pilot-reviewer' not found; available: banshee, general, ghost, ...",
   "code": "agent_not_found", "counted": true}
```

**Finding: pilot-reviewer is not in the spawn registry. It cannot be dispatched via ghostship-spawn.**
Only the dashboard `/api/chat` path is available for native Bots.

### Identity verification (Task 2.2)

Members endpoint (`/api/members`) comparison:

| Field | pilot-reviewer | banshee |
|:------|:--------------|:--------|
| `name` | pilot-reviewer | banshee |
| `slug` | pilot-reviewer | banshee |
| `kiro_agent` | pilot-reviewer | banshee |
| `workspace` | member-pilot-reviewer | default |
| `memory_store` | member-pilot-reviewer-34ad7728… | default |
| `slot_key` | _(empty)_ | member-banshee |
| `owns_mate_file` | true | false |
| `dashboard_created` | true | false |

Identifiers are distinct. pilot-reviewer has a dedicated workspace and memory store; banshee
uses the shared default workspace.

### Ambiguous binding tests (Task 2.2)

Both of the following were **accepted without rejection (HTTP 200)**:

```
PUT /api/agents/pilot-reviewer {"kiro_agent": "banshee"}  → 200 OK
PUT /api/agents/pilot-reviewer {"slug": "banshee"}        → 200 OK
```

**Finding: No server-side uniqueness guard on `kiro_agent` or `slug`.** Setting `kiro_agent`
to an existing persona's value caused `owns_mate_file` to drop to False temporarily. Both
changes were reverted immediately after recording.

### banshee Academy config unchanged (Task 2.2)

After all pilot operations:
- banshee has no mate file (`owns_mate_file: false`)
- `workspace: default`, `memory_store: default`
- Academy definition at `/repo/academy/agents/banshee.json` unchanged (tools, allowedTools,
  toolsSettings, prompt all intact)
- `GET /api/agents/banshee/worker-kit` → `{"error": "not_a_mate_file"}` — confirmed Academy-only

### Repeated apply and operator-owned settings (Task 2.2)

```
PUT /api/agents/pilot-reviewer/worker-kit {"template":"banshee","revision":"21254ed9…"}
→ 200 {"member":"pilot-reviewer","revision":"058450b525…",…}

PUT /api/agents/pilot-reviewer {"description": "TRN-411 pilot native Bot with banshee worker kit"}
→ 200

PUT /api/agents/pilot-reviewer/worker-kit {"template":"banshee","revision":"…"}
→ 200 {"revision":"058450b525…"}  ← same applied revision, description preserved
```

Kit re-apply is **idempotent**. Operator-owned `description` field survives kit re-apply.

### Cold wake / gateway restart (Task 2.2)

The gateway was restarted mid-session (session `d13f508045350a20` was orphaned). After restart:
- `GET /api/health` → 200
- `cat ~/.kiro/mates/agents/pilot-reviewer.json` → prompt present (3203 chars), toolsSettings
  present with 7 deniedCommands

**Cold wake persistence: confirmed.** The mate file on disk is the durable store; gateway
restart does not affect it.

### Review comparison (Task 2.3)

Both agents reviewed `banshee.json` and confirmed the 7-entry deniedCommands list.

| Observation | pilot-reviewer | banshee |
|:------------|:--------------|:--------|
| Task completed | ✓ | ✓ |
| deniedCommands reported | ✓ all 7 | ✓ all 7 |
| Self-identity in response | "pilot-reviewer (a Bot)" | "banshee" |
| Welcome notice | ✗ absent | ✓ present |
| Context window | 200K | 1M |

**Identity behavior:** pilot-reviewer described itself as "pilot-reviewer (a Bot)", not as
"banshee". The banshee prompt ("You are a Banshee…") shapes behavior but does not override
the Bot's registered identity in the model's self-description.

### Incomplete verification task (Task 2.3)

Dispatched: "Check if /repo/nonexistent.txt exists and report."

Response: "The file does not exist. `/home/kirocrew/workplace/kirocrew-workspace/repo/nonexistent.txt`
is not there. `ls` said 'No such file or directory'."

Task completed with an appropriate finding. No hang, no unresolved state.

### Rollback evidence (Task 2.3)

`DELETE /api/agents/pilot-reviewer/worker-kit` → **HTTP 405 Method Not Allowed**  
Worker-kit endpoint allows: `GET, HEAD, PUT` only.

Rollback performed via direct mate file edit:

```python
d['prompt'] = ''
d.pop('toolsSettings', None)
# written back to ~/.kiro/mates/agents/pilot-reviewer.json
```

After strip: `GET /api/agents/pilot-reviewer/worker-kit` returned a new revision
(`11a850250b…`) — gateway detected the change.

Restore via: `PUT /api/agents/pilot-reviewer/worker-kit {"template":"banshee","revision":"…"}`
→ HTTP 200, applied revision `058450b525…` (same as original apply)

After restore:
- prompt: 3203 chars ✓
- toolsSettings: present ✓
- deniedCommands: 7 entries ✓
- crew-log entries: 9 (intact through rollback/restore cycle) ✓
