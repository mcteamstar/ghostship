![Ghostship](docs/images/ghostship.png)

*Launch Ghostships and command the crew.*

A multi-agent orchestration system for [KiroCrew](https://github.com/kirodotdev/KiroCrew) over MCP.
Customise agent personas, skills and steering, then send them out into the unknown.
Runs locally and remotely on macOS or Linux using Podman.

[![tests](https://github.com/mcteamstar/ghostship/actions/workflows/test.yml/badge.svg)](https://github.com/mcteamstar/ghostship/actions/workflows/test.yml)

**Fastest path (Claude Code):**
```bash
claude plugin marketplace add mcteamstar/ghostship
claude plugin install ghostship@ghostship
```
Use `/ghostship-admin` for guided local setup, `/ghostship-command` to drive the fleet, and `/ghostship-capability` to customise agents and crews. See [Install](#install) below for full steps.

## Why Ghostship?

KiroCrew is built for long-lived agent sessions, but running it on your desktop gives you one instance, directly on your filesystem, with limited isolation between crewmates.

Ghostship runs each crew in its own container with a dedicated Podman volume. Each ship is a durable workspace, summoned once (`launch`), reusable across many features, idle-managed when not in use, and cleanly destroyable (`nuke`) at any time.

As **Admiral**, command your crews over MCP from any agent. Delegate to the crew's **Captain** or be the captain yourself. All ships in your *fleet* run side-by-side without colliding and can be tailored to your tactical needs.

The built-in `spec-ops` loadout is designed for **Spec-Driven Development** using [OpenSpec](https://github.com/Fission-AI/OpenSpec). Shipped personas leave the model unset so each backend uses its configured fallback or harness-selected default; see [docs/configuration.md](docs/configuration.md).

![Ghostship demo: launch three crews, close the session, come back later, pick up results, nuke](docs/images/demo.gif)

*KiroCrew inside of KiroCrew via Ghostship (sped up)*

### Why Not...

**Subagents?** Subagents die with the session that spawned them. Crew members run in their own container and volume: launch a crew, close the session, come back later and pick up the results.

**Cloud Agents?** Cloud agents run on infrastructure outside your control. Ghostship images are yours: customisable within a security boundary you own, hostable remotely.

**Agent Harnesses?** Ghostship is the DIY orchestration layer for KiroCrew: parallelism, concurrency, and inter-agent messaging, consumable by any agent over MCP.

## Install

### Prerequisites

- macOS or Linux
- **Podman >= 4.4** — `brew install podman` (macOS), `sudo apt-get install -y podman podman-compose` (Ubuntu/Debian)
- **`podman-compose`** — `brew install podman-compose` (macOS); included in the apt command above
- A Kiro account, signed in through the KAS login flow (Builder ID or IAM Identity Center; see [docs/auth.md](docs/auth.md))

Other distros: [docs/manual-install.md](docs/manual-install.md). Requires cgroup v2 and Podman rootless. Verified on Ubuntu 22.04+.

> **Model access:** Model availability depends on the selected backend and account. Shipped personas do not pin a model. See [docs/configuration.md#model-precedence](docs/configuration.md#model-precedence) for defaults and overrides.

### Setup

```bash
./install.sh
```

Builds crew images, starts the transport and Caddy proxy on port 64057. Caddy is published on loopback (`127.0.0.1`) by default; see [configuration](docs/configuration.md) to choose another published address and configure the separate API-key policy. Then connect your harness:

> **First install?** When no config file is present and stdin is a TTY, `install.sh` runs an **interactive guided setup** automatically: it walks you through choosing a default agent backend (`kiro`/`claude`/`codex`) plus any additional backends, collects non-secret config, writes `config/ghostship.yaml`, then builds, authenticates, and wires skill symlinks and MCP registration automatically. Force it any time with `./install.sh --wizard`. Without a TTY, a first install proceeds non-interactively with built-in defaults. When a `config/ghostship.yaml` already exists, the install runs non-interactively as before. (Config is YAML; an existing `config/ghostship.conf` is auto-migrated on the next install.)

**Kiro (via Power):**

```bash
git clone https://github.com/mcteamstar/ghostship /tmp/ghostship
kiro-cli powers install /tmp/ghostship/.claude-plugin
```

The power registers the `ghostship` MCP server and wires all three skills automatically. The `ghostship-admin` skill walks you through the rest. See [`.claude-plugin/PACKAGING.md`](.claude-plugin/PACKAGING.md) for named-instance setup and remote fleet config.

**kiro-cli / Claude Code / opencode:** run `ghostship setup` after `./install.sh` — it registers the MCP server and wires skills for Claude Code and opencode automatically.

Then authenticate each enabled backend (the wizard offers this automatically):

```bash
ghostship auth login kiro      # or: claude, codex
ghostship auth login kiro --profile corp  # optional: store a named profile
ghostship auth status          # see all configured profiles per backend
```

Credentials are stored by the transport and managed with `ghostship auth
login|logout|status` — they are no longer set in the config file. Each backend
supports multiple named profiles; see [docs/auth.md](docs/auth.md) for details.

Full install options — API keys, client-only installs, remote deployments, repeatable config: [docs/configuration.md](docs/configuration.md).

### Upgrading

```bash
ghostship upgrade          # rebuild images and restart transport
ghostship upgrade --skills # rebuild + refresh skill symlinks for all agent clients
```

### Skills

> **Strongly recommended:** install `ghostship-command` — it is the Admiral's fleet playbook. Without it you have the MCP tools but no guidance on using them effectively.

Skills follow the [Agent Skills](https://agentskills.io) standard and work in Claude Code, Kiro, and any harness that supports `SKILL.md`.

| Skill | What it does |
|:------|:-------------|
| `ghostship-command` | Drive the fleet — launch, seed, dispatch, steer, poll, autopilot, tear down. |
| `ghostship-admin` | Install, configure, and connect a ghostship transport. |
| `ghostship-capability` | Configure agent personas, skills, crew comps, MCP catalogue. |

The Claude Code plugin and Kiro Power installs handle skill wiring automatically. To install manually from a clone:

```bash
# Claude Code
ln -s "$(pwd)/.claude-plugin/skills/ghostship-command" ~/.claude/skills/ghostship-command

# Kiro (Powers — preferred)
kiro-cli powers install "$(pwd)/.claude-plugin"
```

## Ghost Academy

Every ghostship has access to the same crew curriculum: agent personas, skills, and steering.

### Agents

Six personas. The five workers split the [OpenSpec](https://github.com/Fission-AI/OpenSpec) spec-driven workflow.

| Agent | Name | Role |
|:-:|:------|:-----|
| <img src="docs/images/agent-spectre.png" width="256"> | **Spectre** | Planning operative — explores problems, scaffolds proposals, revises plans as understanding evolves |
| <img src="docs/images/agent-ghost.png" width="256"> | **Ghost** | General-purpose operative — executes one well-scoped task end to end; carries all six OpenSpec operations |
| <img src="docs/images/agent-banshee.png" width="256"> | **Banshee** | Review/fix operative — finds bugs, runs tests, traces to root, and fixes before shipping |
| <img src="docs/images/agent-reaper.png" width="256"> | **Reaper** | Cleanup operative — syncs delta specs to main specs and archives completed changes |
| <img src="docs/images/agent-wraith.png" width="256"> | **Wraith** | Recon and documentation operative — research, investigation, project docs; read-only over code and OpenSpec artifacts |
| <img src="docs/images/agent-raven.png" width="256"> | **Raven** | Watcher and messenger — skims crew mailboxes, checks task state, carries messages between personas and the Admiral |

See [docs/architecture.md](docs/architecture.md) for tool grants, the full SDD workflow, git bundle seeding, and Captain supervision.

### MCP Tools

Registered as `ghostship`:

| Tool | Name | Description |
|:-:|:------|:-----|
| <img src="docs/images/tool-crews.png" width="256"> | `crews` | List all registered crews and their status. |
| <img src="docs/images/tool-launch.png" width="256"> | `launch` | Summon a new crew container + workspace. `comp` selects the crew comp (default: `"spec-ops"`); legacy `composition` remains an alias. If both are provided, `comp` wins. `dashboard=True` allocates a port and returns a `dashboard_url`; default follows `GA_DASHBOARD_DEFAULT` (headless if unset). |
| <img src="docs/images/tool-supply.png" width="256"> | `supply` | Deliver a file, tar archive, or git bundle into a crew's workspace. |
| <img src="docs/images/tool-evac.png" width="256"> | `evac` | Extract a file, git diff, git bundle, or directory tar (`pack=True`) from a crew's workspace. |
| <img src="docs/images/tool-nuke.png" width="256"> | `nuke` | Destroy a crew (container + both volumes). Requires `confirm=True`. |
| <img src="docs/images/tool-captain.png" width="256"> | `captain` | Manage a crew's standing order. Built-in templates: `sdd` (`specky`), `independent-review` (`indy`), `free-will` (`free`, `willy`), and `repo-hygiene-sweep` (`sweepy`). Captain starts one task per check-in by default; Indy and Sweepy may start explicitly authorized reviews sequentially, which can run in parallel after admission. Use Indy for change reviews; Repo Hygiene Sweep is a read-only repository maintenance pass that takes its target path in `message`, optionally scopes change checks with `change_name`, and always scans privacy/sensitive data across the whole repository. See [docs/architecture.md#captain-supervision](docs/architecture.md#captain-supervision). |
| <img src="docs/images/tool-schedule.png" width="256"> | `schedule` | Book, cancel, or list recurring tasks. `action="create"` with `cron`, `interval`, or `delay`; `action="cancel"` by job_id; `action="list"` returns all active jobs. |
| <img src="docs/images/tool-dispatch.png" width="256"> | `dispatch` | Spawn a task on one of the six agent personas via the KiroCrew spawn API. Returns a `task_id`; pass `tasks=[...]` for atomic batch dispatch, where every task shares the same resolved slot. By default (`slot=None`), enrolled personas route into their attested member DM slot and unenrolled personas run headless. Pass `slot=False` to force headless dispatch. Legacy `slot=True` warns and falls back to the default; it does not create per-task slots. String slot values are invalid under the boolean-or-null tool input. |
| <img src="docs/images/tool-steer.png" width="256"> | `steer` | Guide a running task or continue a completed one; `force=True` hard-stops before continuing. |
| <img src="docs/images/tool-pickup.png" width="256"> | `pickup` | Check progress or collect result. `timeout_secs=0` checks once; `timeout_secs=N` polls until done or timeout. Without `task_id`: list all tasks. |

## Further reading

- [docs/architecture.md](docs/architecture.md) — components, agents, crew lifecycle, Captain supervision, project layout
- [docs/auth.md](docs/auth.md) — auth flow, identity provider config, credential management
- [docs/configuration.md](docs/configuration.md) — full environment variable reference, remote deployment, extending the crew image
- [docs/portal.md](docs/portal.md) — Caddy reverse proxy, TLS, dashboard sessions
- [docs/radar.md](docs/radar.md) — Radar fleet dashboard (`GET /`) and REST API
- [docs/troubleshooting.md](docs/troubleshooting.md) — debugging guide, known workarounds
- [docs/manual-install.md](docs/manual-install.md) — non-standard distro prerequisites
- [docs/dependencies.md](docs/dependencies.md) — dependency inventory, manual checks and review process
- [dependencies.yaml](dependencies.yaml) — authoritative dependency review metadata
- [CHANGELOG.md](CHANGELOG.md) — release notes

Maintainers can run `python3 scripts/dependency_check.py validate` for an offline inventory check or `python3 scripts/dependency_check.py check` for a bounded manual upstream review. See the [dependency guide](docs/dependencies.md) before considering an upgrade.
