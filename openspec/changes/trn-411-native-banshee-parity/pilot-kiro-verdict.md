# TRN-411 Pilot: Kiro-Backend Verdict

**Run date:** 2026-12-07  
**Sessions:** `983d4f18806d26e3` (task 2.1 probe), `d13f508045350a20` (tasks 2.1 tail – 2.3)  
**Bot under test:** `pilot-reviewer` (native dashboard Bot, kiro backend, banshee worker kit)  
**Control:** `banshee` (Academy-enrolled persona)

---

## Parity Assessment

Does `pilot-reviewer` (kiro backend) match Academy `banshee` in behavior, routing, and workspace access?

**Short answer: Partial parity. Core behavior is equivalent; routing and capability surface differ in four concrete ways.**

### Capability comparison

| Feature | pilot-reviewer (kiro) | banshee (Academy) | Parity |
|:--------|:----------------------|:------------------|:-------|
| Dashboard chat turn via `/api/chat` | ✓ `{"agent": "pilot-reviewer"}` routes correctly | ✓ `{"agent": "banshee"}` routes correctly | ✓ |
| File read access | ✓ read /repo/academy/agents/banshee.json | ✓ read same file | ✓ |
| Prompt applied (via kit) | ✓ 3203-char banshee prompt present | ✓ banshee prompt | ✓ |
| `toolsSettings.shell.deniedCommands` (7 patterns) | ✓ applied via worker-kit | ✓ from Academy spec | ✓ |
| `autoAllowReadonly: true` | ✓ applied via worker-kit | ✓ from Academy spec | ✓ |
| Spawn via ghostship-spawn / `/api/spawn` | **✗ HTTP 400 `agent_not_found`** | ✓ task ID returned immediately | **✗** |
| Context window | **200K tokens** | **1M tokens** | **✗** |
| Welcome notice event | **✗ absent** | ✓ "Banshee ready. Show me what shipped…" | **✗** |
| `tools` / `allowedTools` grants | **✗ `[]` (not copied by kit-add)** | ✓ 8 built-in tools | **✗** |
| Dedicated workspace | ✓ `member-pilot-reviewer` | ✗ `default` | Different (not a gap) |
| Dedicated memory store | ✓ `member-pilot-reviewer-34ad7728…` | ✗ `default` | Different (not a gap) |
| Cold wake persistence | ✓ mate file + kit intact after restart | N/A | ✓ |
| Idempotent kit re-apply | ✓ same revision returned on repeat PUT | N/A | ✓ |
| Operator-owned fields preserved | ✓ description survives kit re-apply | N/A | ✓ |
| Task completes on nonexistent resource | ✓ reported finding, no hang | N/A | ✓ |

---

## Gaps

### Gap 1 — Spawn registry exclusion (critical for autonomous workflows)

`pilot-reviewer` is not registered in the KiroCrew spawn registry. `ghostship-spawn pilot-reviewer` returns HTTP 400 `agent_not_found`. The spawn API only resolves named agent personas from the Academy/registry (`banshee`, `ghost`, etc.). Native dashboard Bots are not on this list.

**Impact:** Any Raven-dispatched or crew-coordinated workflow that calls `ghostship-spawn <name>` cannot target a native Bot. Only the dashboard `/api/chat` path (`{"agent": "pilot-reviewer", ...}`) works, and that path is synchronous SSE, not an async retained task.

**Workaround:** None in this design. Native Bots must be interacted with through the dashboard. Autonomous crew dispatch is not available.

### Gap 2 — Context window: 200K vs 1M tokens

pilot-reviewer's sessions run in a 200K-token window. Academy banshee sessions run in a 1M-token window. This was observed on every dashboard turn to pilot-reviewer (slot `chat-10-*`, `chat-13-*`) and every banshee turn (slot `chat-11-*`).

**Impact:** Review tasks on large codebases — the primary Banshee use case — may exceed the 200K context limit. The Academy persona can hold roughly 5× more context in a single session.

**Root cause:** Not confirmed in this pilot. Likely driven by the acp_backend setting or the native-Bot session template, not the worker kit.

### Gap 3 — `tools` / `allowedTools` not carried by worker-kit add

This was established in Session 1 and confirmed here. Academy `banshee.json` defines `tools` and `allowedTools` with 8 built-in names. The kit-add pathway does not carry these; it copies only `prompt`, `toolsSettings`, `mcpServers`, `skills`, and `resources`. The pilot-reviewer mate file has `"tools": []` and `"allowedTools": []` after the kit is applied.

**Impact:** Whether this matters depends on how the kiro backend resolves tool grants at runtime. The pilot tasks — read file, check existence, confirm lists — all completed successfully, suggesting the backend grants some tools implicitly. However, any behavior that depends on the explicit grant list (e.g., fine-grained `allowedTools` enforcement or tool scope checks) will differ from the Academy-enrolled behavior.

**Workaround:** Operator must set `tools` and `allowedTools` on the native Bot via `PUT /api/agents/pilot-reviewer` after kit apply, or use a separate API call.

### Gap 4 — Welcome notice absent

The Academy banshee shows a `welcomeMessage` on every new session ("Banshee ready. Show me what shipped — I'll tell you if it screams."). This notice does not appear for pilot-reviewer. The `welcomeMessage` field is not part of the kit-add payload.

**Impact:** UX difference. Not operationally significant for autonomous use, but may confuse users who expect banshee's characteristic opening.

---

## Identity behavior

pilot-reviewer correctly identified itself as "pilot-reviewer (a Bot)" rather than as "banshee", even after the banshee prompt was applied. The banshee prompt says "You are a Banshee", but the system context carries the Bot's registered name and the model uses that name. This is **expected and correct** — it means the kit prompt provides the persona's behavioral instructions without replacing the Bot's registered identity.

---

## Adoption constraints

A production operator provisioning a native Bot to replicate Academy banshee behavior must do the following differently:

1. **Apply tool grants manually.** After `PUT /api/agents/<bot>/worker-kit`, call `PUT /api/agents/<bot>` with `tools` and `allowedTools` matching the Academy persona's list.

2. **Accept spawn routing restriction.** The Bot cannot be targeted by `ghostship-spawn`. All task dispatch must go through the dashboard `/api/chat` with `{"agent": "<bot>"}` or through any future API that exposes native Bot dispatch.

3. **Plan for 200K context budget.** Large-codebase review tasks that fit in banshee's 1M window may need chunking or will fail to complete in a single session on a native Bot. Investigate whether a backend setting can raise this limit before production use.

4. **Handle kit rollback via mate file.** The worker-kit endpoint supports GET and PUT only — no DELETE. Stripping a kit requires directly editing `~/.kiro/mates/agents/<bot>.json` (remove `prompt`, remove `toolsSettings`). Verify rollback with `GET /api/agents/<bot>/worker-kit` and confirm the revision changes.

5. **No uniqueness guard on `kiro_agent` or `slug`.** The API accepted setting pilot-reviewer's `kiro_agent` to `"banshee"` and its `slug` to `"banshee"` without rejection. Operators must manually avoid these collisions; no server-side constraint enforces them.

6. **Set `welcomeMessage` manually.** The kit-add path does not carry `welcomeMessage`. If the welcome notice matters, set it via `PUT /api/agents/<bot>`.

---

## Rollback: Verified

Rollback was tested in Step 14:

| Step | Result |
|:-----|:-------|
| Saved mate file | ✓ `/subagent_d13f508045350a20/pilot-reviewer-config-backup.json` |
| Stripped kit (edit mate file: `prompt=""`, removed `toolsSettings`) | ✓ Gateway detected change; new revision returned from worker-kit endpoint |
| Verified revert | ✓ `prompt: 0 chars`, `toolsSettings: NOT PRESENT` |
| Re-applied kit via `PUT worker-kit` with banshee template | ✓ HTTP 200, same applied revision `058450b525…` |
| Verified restore | ✓ `prompt: 3203 chars`, `toolsSettings` present, 7 deniedCommands |
| Thread/session history accessible after restore | ✓ crew-log 9 entries intact |

---

## Go/No-Go Recommendation

**Conditional Go.**

Native Bot provisioning with the kiro backend is viable for dashboard-interactive Banshee-equivalent workflows. The core behavioral kit — banshee prompt, shell deny list, file access — applies correctly, persists across gateway restarts, and survives rollback/restore cycles.

The recommendation is **not** unconditional because:

1. **Spawn routing gap blocks autonomous workflows.** If the intended use is crew-dispatched reviews (Raven → ghostship-spawn → banshee-equivalent), native Bots cannot participate in that path today. This is a blocking constraint for the primary production Banshee use case.

2. **Context window is 5× smaller.** For review tasks on real codebases, 200K tokens is limiting. This needs root-cause investigation before production commitment.

Adoption is recommended for **dashboard-interactive** use cases where a human operator dispatches review turns through the dashboard UI, and where the codebase under review fits within a 200K context window. For **autonomous crew dispatch** (Raven-managed, ghostship-spawn-based), the Academy-enrolled `banshee` persona remains the only viable path with current capabilities.

---

## Evidence index

| Item | Location |
|:-----|:---------|
| Session 1 findings (409 investigation, kit apply) | `pilot-kiro-findings.md` §§ 1–4 |
| Session 2 findings (dashboard turns, spawn routing, identity, lifecycle, rollback) | `pilot-kiro-findings.md` § Session 2 |
| pilot-reviewer mate file (at verdict time) | `~/.kiro/mates/agents/pilot-reviewer.json` |
| Config backup | `subagent_d13f508045350a20/pilot-reviewer-config-backup.json` |
| Academy banshee definition | `/repo/academy/agents/banshee.json` |
