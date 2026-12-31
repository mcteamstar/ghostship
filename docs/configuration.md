# Configuration

## Environment variables

These variables are written into the transport container's environment by `install.sh`, through the `compose.yml` it generates. Operators do **not** set them by exporting shell variables — `install.sh` resolves each through its default → config file → CLI flag hierarchy and passes the resolved value to the container.

| Variable | Default | Description |
|:---------|:--------|:------------|
| `HOST` | `127.0.0.1` | Address Caddy (`ga-portal`) publishes on, for `PORT` and the dashboard port range — the only thing it controls (`network.host`). The default keeps ghostship reachable from this machine only; use `0.0.0.0` (all interfaces) or a specific interface address for remote access, which requires an API key or the explicit opt-out (see `GA_API_KEY`). The transport always listens on `0.0.0.0` inside its own container and publishes no host port. With a specific address, `ghostship setup` still registers `http://localhost:<PORT>/mcp` by default; pass `ghostship setup --url http://<HOST>:<PORT>/mcp`. On macOS (Podman machine), prefer `127.0.0.1` or `0.0.0.0`. |
| `PORT` | `64057` | Main Caddy listener and published host port for MCP, Radar, login and file routes. The transport itself always listens on `64057` inside its container (not configurable). Set via `install.sh --port <port>`. |
| `KC_IMAGE` | `localhost/spec-ops:latest` | Crew container image. |
| `GA_MAX_CREWS` | `100` | Maximum registered crews (running + stopped). Stopped crews cost no memory; this is a housekeeping limit. |
| `GA_MAX_ACTIVE_CREWS` | `3` | Maximum simultaneously running crews. Enforced on restart — if the running count equals this limit, restart is refused until another crew idles out. Values ≤ 0 all disable the limit. At ~2–3 GB per running crew, the default of 3 fits an 8 GB host. |
| `GA_IDLE_TIMEOUT_SECS` | `300` | Seconds idle before the container is stopped. |
| `KC_MODEL_DEFAULT` | _(unset)_ | Global model fallback written as `agent.model` in `config.local.json` — the **lowest**-precedence level, used only when no per-agent and no per-backend model is set. Set via `--model-default`. There is no global override; use the per-backend `KC_MODEL_<B>_OVERRIDE` vars instead. See [Model precedence](#model-precedence). |
| `KC_MODEL_<B>_OVERRIDE` | _(unset)_ | Per-backend model lock for backend `<B>` ∈ {`KIRO`, `CLAUDE`, `CODEX`}, from `backends.<b>.model.override`. Forces every agent on that backend to the named model, overriding per-agent config. Beaten only by a dispatch-time `model=`. |
| `KC_MODEL_<B>_DEFAULT` | _(unset)_ | Per-backend fallback model for backend `<B>`, from `backends.<b>.model.default`. Used when an agent on that backend has no per-agent model; more specific than `KC_MODEL_DEFAULT`. |
| Podman socket | _(derived by the installer)_ | The selected Podman instance determines the socket mounted in Transport. See [Manual installation](manual-install.md#troubleshooting). |
| `GA_HOST_URL` | derived from `HOST` | Public base URL baked into presigned `evac`/`supply` links and crew CORS origins (`network.host_url`, `--public-url`). When unset: `http://localhost:<PORT>` for a loopback or wildcard `HOST`, `http://<HOST>:<PORT>` for a specific address. Set it explicitly for a DNS name or TLS. |
| `GA_FILE_SECRET` | unset (generated once, stored in `DATA_DIR/ga-file-secret`) | HMAC secret signing presigned file URLs. The stored secret survives transport restarts. `install.sh` does not pass an override. |
| `GA_MAX_UPLOAD_BYTES` | `268435456` (256 MiB) | Positive integer byte ceiling for every `supply` request body, including plain files, archives, and bundles. Oversized declared lengths are rejected before reading; actual bytes are counted while streaming. Configure as `transfer.max_upload_bytes`. |
| `GA_MAX_ARCHIVE_BYTES` | `1073741824` (1 GiB) | Positive integer ceiling for the combined expanded regular-file bytes extracted from one archive. Configure as `transfer.max_archive_bytes`. |
| `GA_MAX_ARCHIVE_MEMBERS` | `100000` | Positive integer ceiling for archive members parsed during staging. Configure as `transfer.max_archive_members`. |
| `GA_MAX_BUNDLE_STORAGE_BYTES` | `2147483648` (2 GiB) | Positive integer ceiling for one bundle checkout’s Git objects, temporary Git files, and checkout tree. Each bundle uses a disposable worker with a size-limited tmpfs; uploads fail safely before Git starts if the bound cannot be confirmed. Configure as `transfer.max_bundle_storage_bytes`. |
| `TRANSPORT_DATA_DIR` | `/data` (pinned) | Container-side data directory the transport reads/writes. Effectively pinned to `/data` in the standard install: `DATA_DIR` is always bind-mounted as `/data`. Changing it would require a custom compose override. |
| `GA_API_KEY` | _(unset)_ | API key delivered via Podman secret (`--secret ga-api-key`), from `network.api_key`, the interactive wizard's hidden entry, or `install.sh --api-key-stdin` / `--api-key`. Resolution order: `--api-key[-stdin]` / wizard entry > `network.api_key` > the key saved by an earlier `--api-key[-stdin]` (`--api-key ""` clears the saved key). `network.api_key` has three states: a string enables auth; unset is fine on a loopback `HOST`, but on any other `HOST` the install warns and aborts and the transport refuses to start; `false` is the explicit opt-out that allows unauthenticated non-loopback access (for deployments behind their own auth layer — Tailscale, VPN, reverse proxy) with a warning. **Never log, print, or embed this value.** See [auth.md](auth.md). |
| `KIRO_IDENTITY_PROVIDER` | unset (Builder ID fallback) | IAM Identity Center start URL for Kiro logins. Identity Center sign-in needs both a start URL and a region (`KIRO_REGION`). The URL must be `https` on `awsapps.com`, or on a GovCloud (US) access portal. See [auth.md](auth.md). |
| `KIRO_REGION` | unset | AWS region for the identity provider. |
| `GA_MIN_FREE_MEM_GB` | `2.0` | Minimum available memory (GB) before starting a crew container. On Linux, checked against `MemAvailable` from `/proc/meminfo`; if unavailable or malformed, the start fails closed. On non-Linux hosts, uses Podman info (`memAvailable`, falling back to `memFree`). The gate takes one reading and rejects a start immediately when available memory is below the threshold; it does not wait or poll. Set to `0` to disable. |
| `GA_START_MEM_ESTIMATE_GB` | `1.0` | Memory (GB) assumed for each crew start still in flight. Subtracted from the live reading when admitting another start, so concurrent wakes cannot pass the `GA_MIN_FREE_MEM_GB` gate on the same free memory. Raise it for heavy crew comps. |
| `GA_DEDICATED_MACHINE` | `true` | Provisions a dedicated Podman machine (macOS) or systemd socket-activated instance (Linux) for Ghost Academy. Set to `false` to use the default socket. |
| `GA_MACHINE_CPUS` | `8` | vCPUs for the dedicated Podman machine VM (macOS only; a cap, not a reservation). Ignored on Linux. |
| `GA_MACHINE_MEMORY` | `8192` | Memory in MB for the dedicated Podman machine VM (macOS only). A ceiling backed on demand by Apple's Virtualization.framework; idle usage stays well below this. 8 GB is sufficient for 3 concurrent crew containers. Ignored on Linux. |
| `GA_MACHINE_DISK` | `100` | Disk in GB for the dedicated Podman machine VM (macOS only). Backed by a sparse file. Ignored on Linux. |
| `GA_SPAWN_MIN_MEMORY_GB` | `1.5` | Patched into each crew's `spawn_min_memory_gb` (KiroCrew subagent admission gate). Set lower than `GA_MIN_FREE_MEM_GB` so the transport's outer gate fires first. |
| `GA_RESOURCE_PRESSURE_GB` | `2.0` | Patched into each crew's `resource_pressure_gb` — KiroCrew throttles subagent spawning below this threshold. |
| `GA_RESOURCE_CRITICAL_GB` | `1.0` | Patched into each crew's `resource_critical_gb` — KiroCrew refuses subagent spawning below this hard floor. Also used by the transport as the pre-dispatch probe threshold for captain check-ins. |
| `GA_SPAWN_PRESSURE_ESCALATE_CYCLES` | `3` | Consecutive captain check-in cycles skipped or refused for host memory pressure (available memory below `GA_RESOURCE_CRITICAL_GB`) before the transport mails `admiral@localhost` once. Edge-triggered: one mail per threshold crossing; the counter resets on the next successful dispatch. |
| `GA_SUBAGENT_TIMEOUT_SECS` | `3600` | Patched into each crew's `subagent_timeout_secs` — maximum wall-clock seconds per subagent task. |
| `GA_BATCH_MAX_TASKS` | `20` | Maximum tasks in a single batch dispatch call (`tasks=[...]`). Requests exceeding this are rejected before any task is spawned. |
| `GA_TASK_TIMESTAMP_TTL_SECS` | `3600` | TTL (seconds) for completed-task timestamp entries kept in process memory. Entries older than this are evicted; no floor — reduce on high-throughput transports to limit memory growth. |
| `GA_CREW_AGENT` | `kiro` | Derived internal backend set. YAML uses scalar `backends.default` for the implicit runtime backend; Kiro is always enabled, while Claude and Codex are enabled by the presence of `backends.claude` / `backends.codex`. Any enabled backend can be chosen per crew with `launch(crew_id, backend="claude")`; the crew keeps it for its whole life, including restarts. Re-run `ghostship install` after changing backend sections. |
| Backend credentials | _(not config)_ | Backend credentials are managed via `ghostship auth login\|logout\|status` and stored in `DATA_DIR/credentials/<backend>/<profile>.json` (default profile: `default`). Multiple named profiles per backend are supported — see [auth.md](auth.md). `ANTHROPIC_API_KEY`, `CLAUDE_CODE_OAUTH_TOKEN`, `OPENAI_API_KEY`, and `KIRO_API_KEY` are not config file variables — the installer ignores them. See [auth.md](auth.md). |
| `ANTHROPIC_BASE_URL` | _(unset)_ | Claude backend. Optional Anthropic-compatible endpoint URL injected as `ANTHROPIC_BASE_URL` into crew containers when `GA_CREW_AGENT=claude`. When set, allows operators to redirect Claude-backend crew traffic to a local LLM proxy (litellm, OpenRouter, LM Studio, etc.) without image changes. Has no effect when `GA_CREW_AGENT` does not include `claude`. |
| `OPENAI_BASE_URL` | _(unset)_ | Codex backend. Optional OpenAI-compatible endpoint URL injected as `OPENAI_BASE_URL` into crew containers when `GA_CREW_AGENT=codex`. When set, redirects Codex-backend crew traffic to an OpenAI-compatible endpoint without image changes, and the `launch()` network WARNING names this endpoint instead of `api.openai.com`. Has no effect when `GA_CREW_AGENT` does not include `codex`. |
| `GA_TLS_CERTFILE` | _(unset)_ | Path to a TLS certificate file on the **host**. Setting both this and `GA_TLS_KEYFILE` enables direct TLS termination. The cert file's parent directory is bind-mounted read-only at `/mnt/tls` inside the container; the container sees the path as `/mnt/tls/<basename>`. Both vars must be set together or both left unset; both must share the same parent directory (error otherwise). |
| `GA_TLS_KEYFILE` | _(unset)_ | Path to the TLS private key on the **host**, paired with `GA_TLS_CERTFILE`. Same volume-mount behaviour as `GA_TLS_CERTFILE`. |
| `GA_RATE_LIMIT_ENABLED` | `true` | Master switch for HTTP rate limiting. Set to `false` to disable `RateLimitMiddleware` entirely. See [Rate limiting](#rate-limiting). |
| `GA_RATE_LIMIT_LOGIN_GET` | `30:60` | `GET /login` limit (`<count>:<window_secs>`). On parse failure the default is used and a `WARNING` is logged. |
| `GA_RATE_LIMIT_LOGIN_POST` | `5:300` | `POST /login` limit (`<count>:<window_secs>`). |
| `GA_RATE_LIMIT_MCP` | `300:60` | `/mcp` (and sub-paths) limit (`<count>:<window_secs>`). |
| `GA_RATE_LIMIT_FILES` | `60:60` | `/files/*` limit (`<count>:<window_secs>`). |
| `GA_RATE_LIMIT_CREW_API` | `120:60` | `/crews/*/api/*` limit (`<count>:<window_secs>`). |
| `GA_RATE_LIMIT_DASHBOARD_AUTH` | `600:60` | `/dashboard/auth` limit — the Caddy `forward_auth` endpoint polled on every dashboard request. |
| `GA_GIT_AUTHOR_NAME` | _(unset)_ | Injected as `GIT_AUTHOR_NAME` and `GIT_COMMITTER_NAME` into every crew container at setup. When set with `GA_GIT_AUTHOR_EMAIL`, all agent commits carry the operator's identity. Config-file-only. |
| `GA_GIT_AUTHOR_EMAIL` | _(unset)_ | Injected as `GIT_AUTHOR_EMAIL` and `GIT_COMMITTER_EMAIL`. Both this and `GA_GIT_AUTHOR_NAME` must be set for injection to occur. Config-file-only. |
| `GA_DASHBOARD_PORT_RANGE_START` | `64058` | First host port in the dashboard proxy port range. Config-file-only. |
| `GA_DASHBOARD_PORT_RANGE_SIZE` | `64` | Number of host ports in the dashboard proxy port range. Config-file-only. |
| `GA_PICKUP_MAX_POLL_SECS` | `30` | Cap, in seconds, on one polling round of `pickup(..., timeout_secs=N)`. A capped round returns `"reason": "timeout"`; call again to keep waiting. |
| `KC_BASE_IMAGE` | _(Containerfile default, currently `ghcr.io/kirodotdev/kirocrew@sha256:4036e27429a43685f096e509e44a0adf1bed8a2c7ddb34cd73e582c62ed2bce8` — the pinned KiroCrew v0.17.1 multi-arch index digest)_ | KiroCrew base image for the crew build. `install.sh` passes it as a build arg only when set; otherwise the admission Containerfile's `ARG` default applies. |
| `GA_DASHBOARD_DEFAULT` | `false` | When `true`, every `launch()` call allocates a dashboard by default. Equivalent to always passing `dashboard=True`. Explicit `dashboard=False` on a `launch()` call overrides this. |
| `GA_ORDERS_DIR` | _(unset)_ | Path on the **host** to an operator-managed directory of additional standing-order template `.md` files. Must be an absolute path (error otherwise). When set and the path exists, it is bind-mounted read-only at `/mnt/orders` inside the container; the container receives `GA_ORDERS_DIR=/mnt/orders`. A warning is logged if the path is set but missing. Config-file-only. |
| `GA_PORTAL_TLS_MODE` | `off` | TLS mode for Caddy-owned listeners. See [portal.md](portal.md) for mode descriptions. Unrecognised values fall back to `off` with a WARNING. |
| `GA_PORTAL_DOMAIN` | _(unset)_ | Domain name for ACME certificate requests. Required when `GA_PORTAL_TLS_MODE=acme`. |
| `PORT` | `64057` | Port Caddy listens on. Set via `install.sh --port <port>`. |
| `GA_PORTAL_SESSION_TTL_SECS` | `86400` | TTL (seconds) for `gs_session` cookies issued by `/dashboard/login`. Sessions are in-memory and reset on transport restart. |
| `GA_TRANSPORT_SECRET` | _(auto-generated by `install.sh`)_ | **Not user-settable directly.** Shared secret between `ga-portal` (Caddy) and `ga-transport`. Generated with `openssl rand -hex 32`, stored as Podman secret `ga-transport-secret`. Caddy injects it as `X-Transport-Token` on every upstream request; the transport rejects requests with a missing or wrong token with HTTP 401. Preserved across reinstalls. To rotate: delete the `ga-transport-secret` Podman secret and re-run `install.sh`. |
| `GA_TRUSTED_PROXY_CIDR` | _(unset)_ | Comma-separated CIDR ranges for trusted immediate proxy peers (e.g. `10.0.0.0/8,172.16.0.0/12`). The stock installer configures both Caddy Portal and Transport with these ranges. Caddy uses `X-Forwarded-For` only when the direct peer matches a range, parses the chain right-to-left, and forwards the resulting client IP to Transport; it accepts `X-Forwarded-Proto` for scheme metadata only from those same peers. Direct requests to Transport use the first address in `X-Forwarded-For` for rate-limit and failed-login attribution only when the ASGI peer is trusted. When unset or empty, or when the peer is outside the ranges, each service uses its direct peer address and connection scheme. Leave unset when no upstream proxy is in front of Portal or Transport. Configure only proxies that sanitize/append `X-Forwarded-For` and set `X-Forwarded-Proto`, since trusted peers can influence identity and scheme. |
| `GA_REQUIRE_SECRET_ON_EXTERNAL_BIND` | `false` | Set to `true` to make the transport refuse to start when `GA_TRANSPORT_SECRET` is missing and `GA_TRANSPORT_BIND` is a wildcard or specific non-loopback address. When unset or `false` (the default), the guard logs a `CRITICAL` warning and continues in pass-through mode. This guard checks the transport's internal secret and bind; the separate API-key check uses `GA_API_KEY` against Caddy's published address (`HOST`). |

**Sub-agent bounds on KiroCrew 0.17.x.** `agent.subagent_max_turns` is retired upstream and Ghostship no longer writes it. A sub-agent run is bounded by its spawn `max_turns`, the credit budget `agent.subagent_max_credits` (default 5000; 0 disables it), and `subagent_timeout_secs`. `GA_SUBAGENT_MAX_TURNS` has no effect.

**Deprecated aliases.** `GA_AGENT_BACKENDS` and `GA_CREW_ACP_BACKEND` fold into `GA_CREW_AGENT` with a deprecation warning. `GA_CREW_ANTHROPIC_BASE_URL` and `GA_CREW_OPENAI_BASE_URL` map to `ANTHROPIC_BASE_URL` and `OPENAI_BASE_URL` with a warning, and the standard name wins when both are set. The retired `GA_INCLUDE_*` flags stop the transport at startup, and `install.sh` refuses them.

Archive parsing also limits extended metadata to 64 KiB per parser read, 4 MiB total, and 16 nested headers. Transfers that exceed these limits return HTTP 413.

**Git identity and Claude attribution are separate.** `GA_GIT_AUTHOR_NAME` and `GA_GIT_AUTHOR_EMAIL` (or `crew.git.author.name` and `crew.git.author.email` in `config/ghostship.yaml`) set the author and committer identity of crew commits. They do not control attribution text. Claude crews add no `Co-Authored-By` trailer to commits and no "Generated with Claude Code" text to PR descriptions. The claude toolchain bakes that setting into the crew image as a Claude Code managed setting, so no config is needed. Existing claude crews keep the image they launched with, so relaunch them after `ghostship upgrade`.

KiroCrew's MCP backend sharing is explicitly disabled in each crew's
generated configuration. Playwright is also kept direct in the native harness
configuration, outside the gateway's separately sandboxed backend path. This
avoids nested sandbox remount failures under rootless Podman; the crew container
remains the isolation boundary. Academy still selects the MCP servers declared
for each agent.

Codex crews use `INITIAL_AGENT_MODE=agent-full-access` to stop Codex CLI from
creating a nested bubblewrap sandbox inside rootless Podman. They set
KiroCrew's `agent.sandbox=off` and
`sandbox_allow_unsandboxed_exec=true`, so the crew's rootless Podman container
is the OS execution boundary. The TRN-396 compatibility patch sets Codex's
KiroCrew ACP `mode` to `agent-full-access` and bypasses the sandbox-floor
refusal only for Codex with this explicit `off` setting; other harnesses and
sandbox modes retain KiroCrew's guard. This also means a Codex agent can read
credentials and other files present in its crew home. Podman's rootless
identity, mounts, seccomp policy and capabilities remain in force.
KiroCrew's per-command approval and policy route does not constrain Codex in
this mode, so governance templates do not restrict its actions inside the
container.

## Advanced / expert-only configuration

The following variables are functional but not listed in `config/ghostship.yaml.example` — they are only needed for unusual deployments. Set them under the matching YAML section (e.g. `machine.images.kc_image`, `machine.name`) in a config file.

| Variable | Default | Description |
|:---------|:--------|:------------|
| `KC_IMAGE` | `localhost/spec-ops:latest` | Crew container image. Set when building or tagging the image under a different name. |
| `GA_MACHINE_NAME` | `ghost-academy` | Dedicated machine/service name. Only needed when running two ghostship instances side-by-side on the same host. |
| `images.agents_ref` | _(unset, uses `v2.0.0`)_ | Branch, tag or full commit SHA of `mcteamstar/.agents` baked into the crew image (`machine.images.agents_ref`). Academy content is staged via `.agents/setup <backend>` at crew launch. Set a tag or SHA for reproducible builds. The baked commit is recorded in `/home/kirocrew/.agents-commit`. A changed value forces a crew image rebuild. |

> **Network topology:** Two static Podman networks; `ga-transport` joins both.

| Container | Network(s) |
|---|---|
| `ga-portal` | `ga-portside` only |
| `ga-radar` | `ga-portside` only |
| `ga-transport` | `ga-portside` + `ga-starboard` |
| `gs-{crew_id}` (crew) | `ga-starboard` only |
| `ga-login-*` (Kiro), `ga-claude-login-*`, `ga-codex-login-*` (ephemeral) | `ga-starboard` only |
| `gs-worker-{token}` (disposable) | none (`netns: none`) |

Crew and login containers on `ga-starboard` can dial `ga-transport` at the TCP layer but are blocked at the application layer by `GA_TRANSPORT_SECRET`. `ga-portal` and `ga-radar` cannot reach crew containers by hostname. See `docs/architecture.md` for the full security model.

Caddy's admin API is outside the network topology: it listens on a Unix socket in the dedicated `ga-portal-admin` volume, mounted read-write by `ga-portal` and read-only by `ga-transport`. `ga-radar` and crews do not mount the socket volume, and TCP port 2019 is neither listened on nor published.

The disposable worker keeps stopped-crew reads on a read-only workspace mount. Upload processing uses the same image with the workspace volume writable as uid 1000; bundle Git work runs in a per-operation, size-limited tmpfs. To exercise rootless tmpfs enforcement after install on Linux and macOS, run `tests/manual/test_rootless_tmpfs_limit.sh` against the same Podman engine.

> **Internal constant — not user-settable:**
> `CREW_GATEWAY_PORT` (`5476`) is the port the transport uses to reach each crew container's gateway over `ga-starboard`. It is defined in `transport/constants.py:21` and imported everywhere else.

## Model precedence

Which model a crew agent runs is resolved per **backend** (kiro, claude, codex),
highest to lowest:

```
dispatch(model=…)            # 1. per-call, always wins
  └─ backends.<b>.model.override   # 2. per-backend lock
       └─ per-agent model          # 3. the agent persona's own model field
            └─ backends.<b>.model.default   # 4. per-backend fallback
                 └─ model.default            # 5. global fallback
                      └─ built-in default    # 6. harness-selected default
```

Each level, and when to reach for it:

1. **`dispatch(model=...)`** — a model passed on a single spawn/dispatch call.
   One-off, always wins, affects only that call.
2. **`backends.<b>.model.override`** (`KC_MODEL_<B>_OVERRIDE`) — a per-backend
   **lock**. Every agent that runs on backend `<b>` is forced to this model,
   ignoring its persona's own model field. Use it when a backend only supports a
   specific model set — e.g. pin all kiro crews to a model the Kiro backend actually
   offers — without touching the other backends.
3. **Per-agent model field** — the `model` field in the agent's JSON under
   `academy/agents/`. The persona's own choice; wins over both fallbacks below.
4. **`backends.<b>.model.default`** (`KC_MODEL_<B>_DEFAULT`) — a per-backend
   **fallback**, applied only when the agent has no model field of its own. Use
   it to give one backend a different baseline than the rest.
5. **`model.default`** (`KC_MODEL_DEFAULT`, also `--model-default`) — the global
   fallback, applied when neither a per-backend default nor a per-agent field is
   set. The one knob that spans every backend.
6. **Harness-selected default** — KiroCrew delegates to the harness when nothing above pins a model. This does not promise task-sensitive automatic routing.

Within the transport, levels 2 and 4–6 are what the installer/transport resolve
from config: the override (level 2) is hard-patched into every agent file, and
the fallback (levels 4→5→6) is written as `agent.model` in the generated crew
configuration. Empty backend/global defaults write the KiroCrew `auto` sentinel,
so clearing a previous fallback restores inheritance. Reapplying configuration
also removes the obsolete generated `agent.default_model` field. Levels 1 and 3
are applied by the gateway at dispatch time.

The shipped backend defaults are `claude-haiku-5.5` for Kiro, `claude-haiku-5-5`
for Claude, and `gpt-6-luna` for Codex. The six shipped personas omit their
`model` field so they inherit the selected backend's configured fallback rather
than falling through to expensive automatic routing. Operator backend overrides
also apply to unpinned personas. `backends.default` chooses the
**agent harness**, whereas `backends.<b>.model.default` chooses that harness’s
configured **model fallback**. A model default does not override a persona pin;
use `backends.<b>.model.override` for an operator-level model lock.

Model availability is a later decision. KiroCrew applies namespace and
advertised-model checks; if a selected pin is unavailable, it can leave the
session on the harness-selected default. That does not restart Ghostship’s
precedence ladder or guarantee the configured fallback will be retried. Inspect
the session’s actual model when verifying execution, rather than inferring it
from the requested persona model. Existing running sessions may retain their
selection until a new session or process starts after configuration is reapplied.

> **No global override.**
> no one model is reachable across backends with different model namespaces
> (kiro, claude and codex name models differently), so a global lock breaks the
> moment a crew runs on another backend. Per-backend overrides give the same
> "force a model" capability without that cross-backend footgun.

### Common patterns

- **Lock one backend to a model** (e.g. the Kiro backend's available set):
  ```yaml
  backends:
    kiro:
      model:
        override: "claude-sonnet-4-5"
  ```
- **A different baseline for one backend**, personas still able to opt out:
  ```yaml
  backends:
    kiro:
      model:
        default: "qwen-dense"   # kiro agents with no model field use this
  model:
    default: "gemma"            # every other backend falls back to this
  ```
- **Opt into an additional backend with built-in defaults**:
  ```yaml
  backends:
    claude: {}
    codex: {}
  ```


## Interactive setup

On a first install — when no config is found (neither `config/ghostship.yaml`
nor an XDG override) and stdin is a tty — `install.sh` runs an **interactive
guided setup** automatically. Pass `--wizard` to force it even when a config
exists; when a config is present and `--wizard` is not passed, the install runs
non-interactively with no prompts.

The wizard:

1. Prompts for a default agent backend (`kiro`/`claude`/`codex`, default `kiro`) and optional comma-separated additional backends.
2. Collects **non-secret** config only: identity provider / region for kiro, base URL for codex (claude needs none). Secrets are deferred to `ghostship auth login <backend>`.
3. Writes `config/ghostship.yaml` (mode `600`) from an internal template, with the operator's choices uncommented and other keys commented at their defaults. If a `config/ghostship.yaml` already exists it prompts before overwriting. Then builds and starts the transport.
4. After the transport is ready, offers `ghostship auth login <backend>` for each enabled backend that `ghostship auth status` reports as unconfigured (using the installed URL and key), then offers to run `ghostship setup` for harness registration.

Multiple backends can be enabled at once. `backends.default` selects the
implicit runtime backend. Kiro is always enabled; the presence of `claude` or
`codex` sections enables those optional backends:

```yaml
backends:
  default: kiro
  claude: {}
  codex: {}
```

## Config file

Configuration is a **YAML** file. `install.sh` resolves it by deep-merging up
to three layers, and bakes the resolved values into `compose.yml` as the env
vars the transport reads via `Config.from_env()`. Every config file is an
**override file** — you only specify the keys you want to change from the
built-in defaults.

> `ghostship.conf` (the old flat shell format) is **no longer read**. An existing `config/ghostship.conf` is auto-migrated on the next install.

### Resolution order

Each setting is resolved by deep-merging these layers in order; a later layer
overrides an earlier one **at the individual key level**, so an override file
only needs the keys it changes:

1. **Built-in defaults** (the `Config` dataclass field defaults)
2. **Repo config** — `config/ghostship.yaml` in the ghostship directory (if present)
3. **XDG override** — a per-user file (if present), see below

When `--config <path>` is passed, it **replaces layers 2 and 3 entirely**: the
named file merges on top of built-in defaults only, and neither the repo config
nor the XDG override is read. Use it for CI, remote deploys, and scripted
installs where you want full control.

CLI flags (`--port`, `--public-url`, `--identity-provider`, …) take precedence
over **all** config-file layers.

Podman is provisioned only after this configuration has been resolved. Its
machine selection and resources (`machine.dedicated`, `machine.name`, and
`machine.resources.*`) use the same precedence described above.

> **⚠️ No ambient-environment-variable tier.** Exporting a shell variable has
> no effect on `install.sh` — the built-in default applies when no config file
> or flag provides a value. Use a config file instead.

### XDG override file location

The optional per-user override file lets you keep machine-specific or personal
settings out of the repo config:

On Linux, `XDG_CONFIG_HOME` selects the location of this YAML file, while
`XDG_DATA_HOME` selects Ghostship's host data directory and `XDG_RUNTIME_DIR`
selects the runtime directory used for the Podman socket. These variables select
paths; they do not themselves set the machine name, dedicated-machine choice,
or resource limits. Values in the XDG YAML file still override repository YAML
according to the resolution order above. macOS uses the paths shown in the table
and the Podman machine's guest socket.

| OS | Path |
|:---|:-----|
| Linux | `${XDG_CONFIG_HOME:-$HOME/.config}/ghost-academy/ghostship.yaml` |
| macOS | `~/Library/Application Support/ghost-academy/ghostship.yaml` |

### Format and supported keys

The YAML is organised into logical sections. Every configurable field, with its
default, is documented in **`config/ghostship.yaml.example`** — copy it to
`config/ghostship.yaml` and uncomment what you need. The sections are:

| Section | Example keys | Maps to |
|:--------|:-------------|:--------|
| `network` | `port`, `host`, `host_url`, `api_key`, `tls.certfile`, `tls.keyfile` | `PORT`, `HOST`, `GA_HOST_URL`, `GA_API_KEY`, … |
| `crew` | `max_crews`, `max_active`, `idle_timeout_secs`, `subagent_timeout_secs`, `orders_dir`, `git.author.name`/`git.author.email` | `GA_MAX_CREWS`, `GA_MAX_ACTIVE_CREWS`, … |
| `crew.memory` | `min_free_mem_gb`, `start_mem_estimate_gb`, `spawn_min_memory_gb`, `resource_pressure_gb`, `resource_critical_gb` | `GA_MIN_FREE_MEM_GB`, … |
| `model` | `default` | `KC_MODEL_DEFAULT` |
| `backends` | `default` (scalar); optional `claude`/`codex` sections enable those backends; `<b>.model.override`/`<b>.model.default`; `kiro.identity_center.url`/`.region`; `claude.base_url`; `codex.base_url` | `GA_CREW_AGENT`, `KC_MODEL_<B>_OVERRIDE`/`_DEFAULT`, `KIRO_IDENTITY_PROVIDER`, … |
| `portal` | `tls_mode`, `domain`, `session_ttl_secs`, `dashboard.default`, `dashboard.port_range.start`/`.size`, `rate_limit.*` | `GA_PORTAL_TLS_MODE`, `GA_PORTAL_DOMAIN`, … |
| `machine` | `dedicated`, `name`, `resources.cpus`/`resources.memory_mb`/`resources.disk_gb` | `GA_DEDICATED_MACHINE`, `GA_MACHINE_NAME`, … |
| `machine.images` | `kc_image`, `kc_base_image`, `agents_ref` | `KC_IMAGE`, `KC_BASE_IMAGE`, _(pin; forces image rebuild on change)_ |

An unrecognised key produces a warning and is ignored (the install continues).
A YAML syntax error aborts the install with a parse error.

### Error handling

If `--config <path>` is passed and the file does not exist or is unreadable,
`install.sh` aborts immediately. Omitting `--config` resolves the repo + XDG
layers (both optional; absence is not an error).

### Example config file

```yaml
# config/ghostship.yaml — site-specific install defaults (override file)
network:
  port: 9000
  host_url: "https://academy.example.com"
backends:
  kiro:
    model:
      override: "claude-sonnet-4-5"   # force all kiro crews to this model
    identity_center:
      url: "https://identitycenter.amazonaws.com/ssoins-abc123"
      region: "us-east-1"
model:
  default: "anthropic/claude-sonnet-4-20250514"   # global fallback
```

CLI flags override any config-file value:

```bash
./install.sh --config ./my-config.yaml --port 8080
# port 8080 (flag wins), all other values from the config file
```

### Migration from ghostship.conf

`install.sh` auto-migrates an existing `config/ghostship.conf` to `config/ghostship.yaml` on first run — reads the old conf, maps keys to their YAML equivalents, writes a new file, and renames the old one to `.bak`.

## Pruning old image layers

Each install or upgrade rebuilds 5–6 container images. The previous generation of those images becomes dangling (untagged) and accumulates on the Podman instance over time. Pass `--prune` to remove them after a successful build:

```bash
./install.sh --prune
ghostship install --prune
ghostship upgrade --prune
```

The flag is opt-in and **only removes images that ghostship built** — specifically, dangling images carrying the OCI label `org.ghostship.image=true`. Nothing else on the Podman instance is touched. Podman's own safety check still refuses to remove any image that a container (running or stopped) is using.

A prune failure is logged as a warning and does not cause the install to exit non-zero — the images are already built and the transport is running.

## Client-only install

`bin/install.sh --client-only` wires the `ghostship` CLI and agent harnesses (kiro-cli, Claude Code, opencode) to an already-running transport — typically a shared remote academy — without any container infrastructure. In this mode `install.sh` skips Podman prerequisites, machine/network setup, image builds, and `compose up`; it installs the `~/.local/bin/ghostship` symlink and calls `ghostship setup` to register MCP entries and skill symlinks for every detected agent client.

```bash
./install.sh --client-only --url https://academy.example.com/mcp
```

Flags accepted in `--client-only` mode:

- `--url <transport-url>` — MCP endpoint the client connects to. Default: `http://localhost:64057/mcp`.
- `--api-key <key>` — optional bearer token. **Visible in the process list — prefer `--api-key-stdin`.** When supplied, `ghostship setup` registers the MCP entry with an `Authorization: Bearer` header.
- `--api-key-stdin` — same token, passed to `ghostship setup` over stdin (not visible in the process list).

`--client-only` is idempotent. These flags are one-shot wiring options and are not config-file variables.

## Git repository transfer

See [Repository transfer](architecture.md#repository-transfer) in architecture.md for bundle instructions (supply, evac, incremental bundles).

## Deployment security boundary

`install.sh` publishes Caddy (`ga-portal`) on `127.0.0.1` at `PORT` by default. With `GA_API_KEY` unset, MCP requests are not authenticated, so anyone who can reach the host can use every tool. Set `GA_API_KEY` on any machine reachable from another host, restrict the port with a host firewall, and terminate TLS at a trusted reverse proxy or encrypted VPN.

File-transfer routes use HMAC presigned-URL authorization and do **not** require the API key. A valid presigned URL is a bearer capability until its TTL expires, regardless of `GA_API_KEY`. See [auth.md](auth.md).

The Podman socket and unsandboxed crew runtime are additional deployment risks not addressed by API-key authentication.

## Rate limiting

The transport applies per-endpoint HTTP rate limiting via a `RateLimitMiddleware` ASGI layer that sits **outside** bearer-auth middleware, so every caller — including unauthenticated `/login` requests — is subject to limits.

Each limiter is a sliding window keyed on caller identity: source IP alone unless exactly one well-formed bearer token matches the configured API key, in which case the key is `SHA-256(token)[:8]:<ip>` (the raw token is never stored). Missing, malformed, duplicated, and incorrect credentials share the source-IP bucket. The source IP is the immediate ASGI peer address unless that peer falls within a CIDR in `GA_TRUSTED_PROXY_CIDR`. Only for a trusted peer does the middleware consult `X-Forwarded-For`, using its first address; when the header is absent, it falls back to the ASGI peer address. An unset or empty CIDR list means forwarded headers are ignored. Configure only proxies that sanitize or overwrite `X-Forwarded-For`, because the middleware trusts its first address from a peer in the configured ranges.

The stock installer passes `network.trusted_proxy_cidr` to both Caddy Portal and Transport as `GA_TRUSTED_PROXY_CIDR`. Configured CIDRs affect source resolution for every request-volume endpoint, including the shared `/dashboard/login` and `/dashboard/auth` 600/60 bucket. That request-volume limiter remains separate from the dashboard failed-key throttle. Caddy parses forwarded chains from right to left; direct requests to Transport use the first forwarded address. Trusted proxies must append/sanitize `X-Forwarded-For` and set `X-Forwarded-Proto` before forwarding requests.

When a caller exceeds a limit:

```
HTTP/1.1 429 Too Many Requests
Content-Type: text/plain; charset=utf-8
Retry-After: <window_secs>

Rate limit exceeded. Retry after <window_secs> seconds.
```

`Retry-After` is the full window duration. `/health` and `/version` are unconditionally exempt. Paths not matched by any registered limiter pass through without a rate check.

Each endpoint limiter tracks at most 10,000 caller buckets. Expired buckets are swept across callers during admissions. At capacity, a new caller receives the existing 429 response while active caller buckets remain in place; the caller can retry after an active bucket expires.

Per-endpoint limits are configured via the `GA_RATE_LIMIT_*` env vars. See the env var table above.

**State is in-memory only.** Restarting the transport resets all counters.

### Bearer-throttle overrides (process-level)

`BearerAuthMiddleware` applies a per-IP failure throttle on top of bearer auth: after too
many failed bearer attempts from one source IP, further attempts are refused with HTTP
`429` until the window passes. The defaults are 10 failures in a 300-second window, and
they are overridable via two **process-level** settings — `GA_BEARER_THROTTLE_MAX_FAILURES`
(default `10`) and `GA_BEARER_THROTTLE_WINDOW_SECS` (default `300`). These are read from the
transport's process environment by `transport/auth.py` at middleware construction; they are
**not** installer options — the stock installer does not define, parse or forward them, and
there is no YAML key or `install.sh` flag for them. The transport process must receive them
in its environment to tune them, but the stock generated `compose.yml` does not pass them
through. Supplying them requires operator-managed environment configuration outside the
stock installer path. An invalid value is ignored with a warning and the default is used.

## Extending the crew image

The crew image is built in three stages at install time:

1. **`base-admission`** — extends the upstream KiroCrew image; adds the mail stack, auth scripts, and Maildir structure.
2. **`spec-ops` (mid-stage)** — extends `base-admission`; adds Node.js 24 LTS, the `openspec` CLI, and any optional backend toolchains (`claude`, `codex`).
3. **`base-graduation`** — extends the mid-stage image; restores `USER kirocrew`. The kiro-cli DB seed was retired with KiroCrew 0.17.x.

To add packages, edit `crews/spec-ops/Containerfile` (which extends `localhost/base-admission:latest`) and re-run `./install.sh`:

```dockerfile
FROM localhost/base-admission:latest

USER root
RUN dnf install -y \
    your-package \
    && dnf clean all
```

The new image is built at install time. Existing crews use the old image until nuked and re-called-down.

Ghostship does not bundle or provision KiroCrew apps. KiroCrew 0.13.1 restores an app-backend flow that can mint a local owner token through `/api/token/local` ([upstream change](https://github.com/kirodotdev/KiroCrew/pull/40367)); operators who choose to install KiroCrew apps should treat those apps as trusted code.

## Updating academy/ and crews/

`install.sh` snapshots `academy/` (agents, skills, steering, policies, orders, mcp) and `crews/` from the repo into the data volume at install time. The transport container mounts these from the data volume — it has no runtime dependency on the repo checkout path.

- **Edits under `academy/` or `crews/` take effect only after re-running `./install.sh`.** The transport reads the data-volume snapshot, not the live repo.
- **Moving or deleting the repo after install is safe** — content is fully self-contained in the data volume.
- **Reinstalling is safe** — `install.sh` keeps the snapshot an exact mirror of the repo, removing stale files.

## MCP server catalogue

Crew agents can be given MCP servers (external tools) that vary by comp. Server definitions live in a catalogue at `academy/mcp/`; comps opt in via their `manifest.json`.

### Catalogue format (`academy/mcp/`)

Each file in `academy/mcp/` is a named MCP server definition in JSON. The filename stem is the server name referenced from a manifest. `install.sh` snapshots `academy/mcp/` into the data volume, mounted read-only at `/mcp`.

Each JSON object is a KiroCrew agent-spec `mcpServers` entry, checked against the 0.17.1 image's agent schema. It needs a `command` field (stdio) or a `url` field (HTTP/SSE). The `args`, `env` and `disabled` fields are optional. A `type` field is not required. The shipped example sets `"type": "stdio"`, and the gateway does not receive that field.

**Stdio server** (`academy/mcp/playwright.json`, shipped as an example):

```json
{
  "type": "stdio",
  "command": "npx",
  "args": [
    "--yes",
    "@playwright/mcp@0.0.88",
    "--browser",
    "chromium",
    "--headless",
    "--no-sandbox"
  ],
  "env": {
    "PLAYWRIGHT_BROWSERS_PATH": "/opt/playwright"
  }
}
```

The `spec-ops` image pre-installs Playwright's own arch-specific Chromium build
into `/opt/playwright` (Amazon Linux 2023 has no system Chromium package), exposed
to every process via `PLAYWRIGHT_BROWSERS_PATH=/opt/playwright`, so the Playwright
MCP discovers it automatically and does not download a browser on first use.
`--no-sandbox`
disables Chromium's nested browser sandbox, which cannot start inside the
existing crew/Codex sandbox; the outer crew container restrictions remain in
place.

**HTTP server:**

```json
{
  "type": "streamable-http",
  "url": "http://armory.example.com/mcp"
}
```

**HTTP server with auth header:**

```json
{
  "type": "streamable-http",
  "url": "http://nexus.example.com/mcp",
  "headers": {
    "Authorization": "Bearer ${NEXUS_API_KEY}"
  }
}
```

An empty catalogue is valid — no `mcp.json` is written into crew containers and agents run with only their built-in tools.

### Declaring servers in a comp (`manifest.json → mcpServers`)

A comp's `crews/<name>/manifest.json` gains an optional `mcpServers` array of catalogue server names:

```json
{
  "agents": "*",
  "skills": "*",
  "steering": "*",
  "mcpServers": ["armory", "nexus"]
}
```

At crew setup, Academy resolves each name against `/mcp/<name>.json`, substitutes `${VAR}` references, and stages the entries in `.agents/mcp/servers.json`. `.agents/setup` wires that catalogue into the selected harness's native configuration. Academy also copies a selected server into each persona's `mcpServers` map only when that persona's `tools` list references `@<name>` (or grants all tools with `"*"`). This per-persona entry lets KiroCrew include the server in ACP session MCP arrays, including Codex sessions.

Behaviour:

- **No `mcpServers` key (or empty array)** → no `.agents/mcp/servers.json` is staged and no composition entries are added to personas.
- **Name with no matching catalogue file** → warning logged, entry skipped; remaining servers still written, crew setup continues.
- **Entry with a `headers` field** → `poolable: false` added automatically (auth-bearing HTTP servers must not be pooled).
- **Persona already defines the same server** → its own entry takes precedence over the composition entry.

### Secret substitution (`${VAR}`)

Any `${VAR}` reference in a catalogue entry's string values is substituted from the **transport container's environment** when Academy stages the server entry. This keeps secrets out of committed files.

- **Variable set**: value is substituted.
- **Variable unset**: a warning is logged, the literal `${VAR}` string is written, and crew setup continues (the server will auth-fail at call time).

Catalogue substitution reads only what the transport container has in its environment. The generated `compose.yml` passes a fixed allowlist of values (the config-file `GA_*`/`KIRO_*`/`KC_*` settings, plus a few internal constants) — the stock installer has **no arbitrary environment passthrough**: shell exports do not reach the container, and unrecognised YAML keys are warned about and ignored, never forwarded. There is no `install.sh` flag or YAML key for injecting an arbitrary secret into the transport environment. Editing the generated `compose.yml` to add one is an unverified, unsupported path — document the limitation rather than rely on it.

### Per-agent servers

Individual agent JSON files in `academy/agents/` may declare their own `mcpServers` map for servers specific to that agent. Academy preserves these entries, and they take precedence over a same-named comp catalogue entry. Kiro CLI also resolves agent-level entries before its shared MCP settings.

For Playwright, update the catalogue command and `crews/spec-ops/Containerfile` together if the executable path changes. `tests/integration/test_playwright_mcp.py` starts the configured MCP, opens a local data page, and verifies the page snapshot with browser downloads disabled. The Podman integration job runs this check against the built crew image under its normal user and container restrictions. Rebuild the local image and refresh Academy with `./install.sh` after changing the image or catalogue.

## Fixed headless overrides

Every crew launched by the transport receives fixed headless-optimised values written into `config.local.json` at startup by `_patch_crew_config`. These are not operator-tunable.

| Config path | Value | Rationale |
|:------------|:------|:----------|
| `stt.enabled` | `false` | No microphone in a headless crew. Disables Whisper STT (~148 MB base model). |
| `session.eager_spawn` | `false` | Stops pre-forking the Kiro chat process at container startup (~340 MB); spawned on first dispatch instead (adds 2–5 s first-dispatch latency). |
| `session.timeout_secs` | `300` | Reclaim session memory 5 minutes after task completion (vs. 1-hour default). |
| `session.watchdog_rss_max_mb` | `2000` | Hard RSS ceiling per session process (KiroCrew 0.5.0+). Set above the ~1.9 GB active-task peak to avoid recycling healthy sessions; catches runaway RSS accumulation. |
| `telemetry.beacon_enabled` | `false` | Suppress outbound telemetry beacon pings. |
| `auto_update` | `false` | Prevents KiroCrew from self-updating inside a pinned container image. |

### Knowledge auto-ingest

Ghostship does not write `knowledge.*` settings into crew configuration. The
historical KiroCrew 0.9.0 check (PR #2448) found that its artifact watcher,
"auto-add documents" path, and folder ingestion were opt-in. That check used
`ghcr.io/kirodotdev/kirocrew:0.9.0` (`kiro_crew` 0.9.0), not the current pinned
base image, so it does not establish the defaults in the shipped KiroCrew 0.17.1 image.

The 0.9.0 check also found no single `knowledge.auto_ingest` boolean; the
separate `knowledge.auto_ingest_artifacts` and `knowledge.auto_add_documents`
fields defaulted to `false`. Pinning `knowledge.auto_ingest` would therefore
have been an inert setting at that time (see archived OpenSpec change
`trn-223-kc090-knowledge-autoingest-optin`, decision D1 = Option B).

**Open item:** re-check these field names and defaults against the current
pinned image before relying on the historical disabled-default behavior. No
current-image regression test is present.

An operator who *wants* knowledge built from the mounted worktree must opt in
explicitly by setting the relevant `knowledge.*` toggle in the crew's config.

### Memory profile

| State | RSS |
|:------|:----|
| Idle (no active task) | ~160 MB (gateway process only) |
| Active task, headless (`slot=False`, or `slot=None` for a persona that isn't enrolled) | ~400–600 MB (subagents only, no session attached) |
| Active task, with a session slot (`slot=None` for an enrolled persona, the default) | ~1.5–1.9 GB (session + subagents) |
| Idle, session reaped (after `session.timeout_secs`) | ~160 MB |

Without these overrides, idle RSS is ~470 MB due to an eagerly pre-spawned Kiro chat process. With `session.eager_spawn=false` (the ghostship default), the session process is created only when needed. Headless dispatch (`slot=False`, or `slot=None` for an unenrolled persona) creates no persistent session. Legacy `slot=True` logs a warning and uses the `slot=None` default; it does not create a per-task session. String-valued slots are invalid tool inputs. Batch dispatch resolves the slot once and shares it across every task. Dashboard port allocation does not affect slot resolution.

### `session.watchdog_rss_max_mb` guidance

The 2000 MB ceiling is a safety net for accumulation, not a tight budget. If session processes are recycled on legitimate large tasks (e.g. intensive reviews of very large codebases), raise the limit by editing `_patch_crew_config` in `transport/lifecycle.py`.

---

## Remote deployment

Run the transport on a remote Linux host and connect MCP clients from your local machine.

### Prerequisites

- Linux host with Podman >= 4.4 and podman-compose (Ubuntu 22.04+ verified)
- **API key** — required for any non-loopback deployment

### Install

```bash
./install.sh --api-key-stdin --public-url https://mcp.your-domain.com <<< "$API_KEY"
```

| Flag | Purpose |
|:-----|:--------|
| `--api-key-stdin` | Require bearer auth on all MCP requests (pass the key via stdin; `--api-key` also works but is visible in the process list) |
| `--public-url <url>` | Base URL for all externally-visible links (presigned URLs and MCP endpoint) |
| `--port <port>` | Override the transport listen port |

For IAM Identity Center logins, add `--identity-provider` and `--region` — see [auth.md](auth.md#identity-provider-config).

### TLS

`ga-portal` (Caddy) handles TLS via `GA_PORTAL_TLS_MODE` — see [portal.md](portal.md). To front ghostship with your own existing reverse proxy, proxy to port `64057`:

```nginx
server {
    listen 443 ssl http2;
    server_name mcp.your-domain.com;

    location / {
        proxy_pass http://127.0.0.1:64057;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_buffering off;
        chunked_transfer_encoding on;
    }
}
```

Or use `GA_PORTAL_TLS_MODE=acme` to let Caddy manage certificates directly:

```bash
GA_PORTAL_TLS_MODE=acme
GA_PORTAL_DOMAIN=mcp.your-domain.com
GA_HOST_URL=https://mcp.your-domain.com
```

### MCP client registration

**kiro-cli:**
```bash
kiro-cli mcp add --name ghostship \
  --url https://mcp.your-domain.com/mcp \
  --headers '{"Authorization": "Bearer ${GHOSTSHIP_API_KEY}"}' \
  --scope global
```

**Claude Code** (`~/.claude.json`):
```json
"ghostship": {
  "type": "http",
  "url": "https://mcp.your-domain.com/mcp",
  "headers": { "Authorization": "Bearer ${GHOSTSHIP_API_KEY}" }
}
```

### Linger (headless servers)

`install.sh` enables `loginctl enable-linger` automatically. Without linger, all user services stop when your last SSH session disconnects.

### Known limitations

- **Single-host only** — no HA. Running two transports against the same data directory corrupts the registry.
- **File transfer** — presigned URLs travel in plaintext when `GA_PORTAL_TLS_MODE=off`; use a non-`off` TLS mode or an external reverse proxy for remote deployments.
- **Podman socket security** — restrict access to `DATA_DIR` and the Podman socket to the service account running the transport on shared hosts.

For a KiroCrew base image rollback, restore the previous image digest together
with its graduation layer (the kiro-cli DB seed, in git history before TRN-440),
then rebuild Ghostship. Existing crews
keep their original image. Verify authentication on a fresh crew.

### Inference routing by credential profile

Claude and Codex can each use different inference routes on the same
transport. Configure the route under the backend and credential profile name:

```yaml
backends:
  claude:
    profiles:
      local:
        base_url: http://inference.example
        model:
          default: local-model
      default:
        base_url: null
  codex:
    profiles:
      local:
        base_url: http://inference.example/v1
        model:
          default: local-model
      default:
        base_url: null
```

Store the gateway keys separately with
`ghostship auth login claude --method api-key --profile local` and
`ghostship auth login codex --method api-key --profile local`. Apply the
configuration with `ghostship install`, then launch a new crew with the
corresponding backend and `profile="local"`. Verify the gateway serves
Anthropic Messages for Claude and OpenAI Responses for Codex.

An omitted profile URL inherits the backend URL for API-key login. An
explicit YAML null selects the backend's native endpoint. With profile routing
enabled, hosted login methods use the native endpoint and an explicit custom
URL requires API-key login. Put keys in the credential store rather than in
the URL or YAML. Backends without profile routing retain the previous behavior.

The profile model is a fallback, ahead of the backend and transport model
defaults. Persona model pins, an explicit dispatch model, and backend model
overrides keep their existing precedence. A changed profile route requires
crew recreation because the endpoint and static credentials are injected at
creation. If route drift prevents access, restore the launch-time route and
apply the configuration so you can evacuate the workspace. Then apply the new
route, recreate the crew, and supply the saved workspace.

### Free Podman disk

Launch and fleet responses expose `podman_disk_available_bytes`. Radar shows
the same reading as **Free disk**, or **Unavailable** if Podman cannot report
it. The value estimates headroom from the configured Podman server's graph
root counters. On macOS it measures the Podman VM, and on Linux it measures the
Podman server's backing filesystem. Reserved blocks, quotas, or separately
mounted image and volume stores can change the capacity available to a
specific write. The reading is informational and does not gate launch.


### Crew resource ceilings

Set any of the following in YAML to opt into per-container limits. Omitted
values preserve Podman's default behavior.

```yaml
crew:
  limits:
    cpu_millicores: 500
    memory_mb: 512
    pids: 128
```

CPU is in thousandths of a core, memory in MiB and PIDs include threads. These
settings apply when creating a crew. Launch requires cgroup v2 with the
configured controllers available and reports an error when a required
controller is missing.
