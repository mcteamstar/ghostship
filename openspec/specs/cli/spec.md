# trn-cli Specification

## Purpose

The `ghostship` CLI provides a first-class command-line interface for installing, managing, and wiring up a ghostship transport — replacing manual shell-script invocations and JSON-file editing with discoverable, idempotent, scriptable subcommands.

## Requirements

### Requirement: CLI entry point
The system SHALL provide an executable `ghostship` script at the repository root that dispatches to subcommands. The script SHALL use only Python 3 stdlib (no third-party deps). Running `ghostship --help` or `ghostship` with no arguments SHALL print a usage summary listing all available subcommands.

#### Scenario: No arguments
- **WHEN** `ghostship` is invoked with no arguments
- **THEN** usage help is printed and the process exits 0

#### Scenario: Unknown subcommand
- **WHEN** `ghostship unknown-cmd` is invoked
- **THEN** an error message is printed and the process exits non-zero

#### Scenario: Version
- **WHEN** `ghostship version` is invoked
- **THEN** the version string from the `VERSION` file in the repo root is printed and the process exits 0

### Requirement: Transport lifecycle subcommands
CLI lifecycle subcommands SHALL delegate to scripts and forward unrecognized flags; client-only install SHALL forward all options. `stop` SHALL stop transport, portal, then the platform's Podman service while preserving crews and volumes; `start` restores service, and stopping an absent machine succeeds with a diagnostic. `upgrade --skills` SHALL run setup after a successful rebuild; without the flag behavior is unchanged.

#### Scenario: ghostship install
- **WHEN** `ghostship install [flags]` is invoked
- **THEN** `bin/install.sh [flags]` runs in the ghostship directory, inheriting stdio, and the exit code is forwarded

#### Scenario: ghostship start
- **WHEN** `ghostship start [flags]` is invoked
- **THEN** `bin/start.sh [flags]` runs in the ghostship directory and exit code is forwarded

#### Scenario: ghostship stop
- **WHEN** `ghostship stop` is invoked on macOS with a dedicated machine
- **THEN** `ga-transport` is stopped, `ga-portal` is stopped, and `podman machine stop <GA_MACHINE_NAME>` is called; the command exits 0

#### Scenario: ghostship stop on Linux with dedicated service
- **WHEN** `ghostship stop` is invoked on Linux with `GA_DEDICATED_MACHINE` not `false`
- **THEN** `ga-transport` is stopped, `ga-portal` is stopped, and `systemctl --user stop podman-<GA_MACHINE_NAME>.service` (or equivalent) is called; the command exits 0

#### Scenario: ghostship stop — machine already stopped
- **WHEN** `ghostship stop` is invoked and the Podman machine is already stopped
- **THEN** the command exits 0 with a message; it does not fail

#### Scenario: ghostship stop — no container found
- **WHEN** `ghostship stop` is invoked and neither `ga-transport` nor the Podman machine exists
- **THEN** the command exits 0 with a message

#### Scenario: ghostship start after stop restores crews
- **WHEN** `ghostship stop` is followed by `ghostship start`
- **THEN** the Podman machine or service restarts, the transport container restarts, and existing crew containers that were running before the stop are accessible again via `_ensure_crew_running` on next use

#### Scenario: ghostship uninstall
- **WHEN** `ghostship uninstall [flags]` is invoked
- **THEN** `bin/uninstall.sh [flags]` runs and exit code is forwarded

#### Scenario: ghostship upgrade without --skills
- **WHEN** `ghostship upgrade [flags]` is invoked without `--skills`
- **THEN** `bin/install.sh [flags]` runs (which unconditionally rebuilds images and recreates the transport container) and exit code is forwarded; no skill refresh is performed

#### Scenario: ghostship upgrade with --skills
- **WHEN** `ghostship upgrade --skills` is invoked and the transport rebuild succeeds
- **THEN** `bin/install.sh` runs, then `ghostship setup` runs for all detected agent clients, and the combined exit code is forwarded

#### Scenario: ghostship upgrade --skills — install fails
- **WHEN** `ghostship upgrade --skills` is invoked and `bin/install.sh` exits non-zero
- **THEN** `ghostship setup` is NOT run and the non-zero exit code is forwarded

#### Scenario: ghostship install --client-only forwarded
- **WHEN** `ghostship install --client-only --url https://remote.example.com/mcp --api-key secret` is invoked
- **THEN** `bin/install.sh --client-only --url https://remote.example.com/mcp --api-key secret` runs and the exit code is forwarded

### Requirement: Install and setup accept API keys without command-line disclosure
The install and setup commands SHALL provide stdin-based API-key input and SHALL NOT print the supplied secret in output or diagnostics. Client-only installation SHALL pass the key to setup through stdin, not child-process arguments. Existing literal `--api-key` forms SHALL remain available for compatibility.

#### Scenario: API key is supplied through standard input
- **WHEN** the install or setup command is invoked with `--api-key-stdin` and a key is supplied on standard input
- **THEN** the command uses the key without placing it in its process arguments or output

#### Scenario: Client-only installation forwards an API key
- **WHEN** client-only installation receives a key through stdin
- **THEN** setup receives the key through its stdin and the key does not appear in the setup process arguments

#### Scenario: Legacy literal API-key flag is used
- **WHEN** an existing script invokes install or setup with `--api-key <key>`
- **THEN** the command remains compatible and no output or diagnostic includes the key value

### Requirement: Interactive API-key entry is optional and non-echoing
The interactive installer SHALL offer a deliberate optional API-key entry using hidden input. Declining or entering an empty value SHALL leave the existing configuration and authentication policy unchanged.

#### Scenario: Operator chooses to enter an API key interactively
- **WHEN** an operator opts to set an API key in the interactive installer
- **THEN** the value is accepted without echoing it or placing it in process arguments

#### Scenario: Operator declines interactive API-key entry
- **WHEN** an operator declines or leaves the optional API-key entry empty
- **THEN** the installer preserves the existing configuration resolution and external-bind validation behavior

### Requirement: Skills subcommand
The system SHALL provide a `ghostship skills` subcommand that is a direct alias for `ghostship setup`. It SHALL accept the same flags (`--agent`, `--url`, `--api-key`) and behave identically. It exists to give a discoverable, intent-clear entry point for "refresh my skills" without implying a full reinstall.

#### Scenario: ghostship skills — no flags
- **WHEN** `ghostship skills` is invoked with no flags
- **THEN** it behaves identically to `ghostship setup` with no flags: auto-detects installed agent clients and refreshes skill symlinks and MCP registration for each

#### Scenario: ghostship skills --agent kiro
- **WHEN** `ghostship skills --agent kiro` is invoked
- **THEN** it behaves identically to `ghostship setup --agent kiro`

#### Scenario: ghostship skills --help
- **WHEN** `ghostship skills --help` is invoked
- **THEN** usage text is printed explaining it refreshes skill symlinks and is equivalent to `ghostship setup`

### Requirement: Transport status
The system SHALL provide `ghostship status` that reports transport health without requiring an MCP connection.

#### Scenario: Transport running
- **WHEN** `ghostship status` is invoked and the `ga-transport` container is running
- **THEN** the output includes `running` status and the port derived from the container's port bindings (via `podman inspect`)

#### Scenario: Transport stopped
- **WHEN** `ghostship status` is invoked and the `ga-transport` container is not running
- **THEN** the output indicates the transport is stopped and exits 0

#### Scenario: Transport not installed
- **WHEN** `ghostship status` is invoked and no `ga-transport` container exists
- **THEN** the output indicates ghostship is not installed and exits 0

### Requirement: Agent wiring via ghostship init
The system SHALL provide `ghostship init` that registers the ghostship MCP server and installs skills into one or more agent clients. The command SHALL be idempotent — safe to run repeatedly.

#### Scenario: Default target (all detected agents)
- **WHEN** `ghostship init` is invoked with no `--agent` flag
- **THEN** the command detects which of kiro-cli and Claude Code are installed on the system and wires each one found

#### Scenario: Targeted agent
- **WHEN** `ghostship init --agent kiro` is invoked
- **THEN** only kiro-cli is wired, regardless of whether Claude Code is present

#### Scenario: Targeted agent claude
- **WHEN** `ghostship init --agent claude` is invoked
- **THEN** only Claude Code is wired, regardless of whether kiro-cli is present

#### Scenario: --agent all
- **WHEN** `ghostship init --agent all` is invoked
- **THEN** both kiro-cli and Claude Code are wired unconditionally (errors for ones not installed are reported per-agent, not fatal)

#### Scenario: Custom URL
- **WHEN** `ghostship init --url http://academy.example.com/mcp` is invoked
- **THEN** the MCP server is registered with that URL instead of `http://localhost:64057/mcp`

#### Scenario: API key provided
- **WHEN** `ghostship init --api-key <key>` is invoked
- **THEN** the MCP server is registered with an `Authorization: Bearer <key>` header in the client config

#### Scenario: MCP server already registered
- **WHEN** `ghostship init` is invoked and a `ghostship` MCP server entry already exists in the client config
- **THEN** the existing entry is updated to match the current URL/key, no duplicate is created, and the command exits 0

#### Scenario: Skill symlinks created
- **WHEN** `ghostship init` successfully wires an agent client
- **THEN** symlinks for `ghostship-command`, `ghostship-admin`, and `ghostship-capability` exist in that client's skills directory pointing into the ghostship repo

#### Scenario: Skill symlinks already present
- **WHEN** `ghostship init` is invoked and skill symlinks already exist
- **THEN** existing symlinks are left in place and no error is raised

#### Scenario: No supported agent found
- **WHEN** `ghostship init` is invoked (no `--agent` flag) and neither kiro-cli nor Claude Code is detected
- **THEN** a clear message is printed and the command exits 0 (not an error)

### Requirement: Auth subcommand group

`ghostship auth` SHALL support `login`, `logout`, and `status` for `kiro`, `claude`, or `codex`, sharing credentials with launch. No verb prints help and exits 0; login/logout require a backend, and invalid verbs or backends fail with usage. Every verb SHALL accept `--url` and `--api-key` overrides.

#### Scenario: ghostship auth — no sub-subcommand
- **WHEN** `ghostship auth` is invoked with no verb
- **THEN** usage help for the `auth` group is printed and the process exits 0

#### Scenario: ghostship auth login — backend missing
- **WHEN** `ghostship auth login` is invoked with no backend
- **THEN** usage listing `kiro`, `claude` and `codex` is printed and the process exits non-zero

#### Scenario: ghostship auth login — unknown backend
- **WHEN** `ghostship auth login anthropic` is invoked
- **THEN** an error naming the valid backends is printed and the process exits non-zero, and no login flow is started

#### Scenario: ghostship auth login — success
- **WHEN** `ghostship auth login kiro` is invoked, a device-code method is chosen and the transport returns a device code response
- **THEN** the activation URL and user code are printed clearly, the CLI polls until auth completes, and "Authenticated successfully." is printed before exit 0

#### Scenario: ghostship auth login — already authenticated
- **WHEN** `ghostship auth login <backend>` is invoked and that backend already holds a credential
- **THEN** the current method is shown and the operator is asked to confirm replacing it before any method is run

#### Scenario: ghostship auth login — timeout
- **WHEN** `ghostship auth login <backend>` runs a device or authorisation-code flow and the user does not complete it within the polling window (default ~5 min)
- **THEN** a timeout message is printed that includes the activation URL again, and the process exits non-zero

#### Scenario: ghostship auth login — transport unreachable
- **WHEN** `ghostship auth login <backend>` is invoked and the transport URL is not reachable
- **THEN** a clear error message is printed (including the URL tried) and the process exits non-zero

#### Scenario: ghostship auth logout — success
- **WHEN** `ghostship auth logout claude` is invoked
- **THEN** claude's stored credential is cleared on the transport, "Logged out of claude." is printed, and the process exits 0

#### Scenario: ghostship auth logout — nothing stored
- **WHEN** `ghostship auth logout codex` is invoked and codex has no stored credential
- **THEN** the process exits 0

#### Scenario: ghostship auth logout — transport unreachable
- **WHEN** `ghostship auth logout <backend>` is invoked and the transport URL is not reachable
- **THEN** a clear error message is printed and the process exits non-zero

#### Scenario: ghostship auth login — custom URL
- **WHEN** `ghostship auth login kiro --url https://remote.example.com` is invoked
- **THEN** the auth flow targets that URL instead of the default

#### Scenario: ghostship auth login — GHOSTSHIP_URL env var
- **WHEN** `GHOSTSHIP_URL=http://my-host:64057` is set and `ghostship auth login kiro` is invoked without `--url`
- **THEN** the auth flow targets `http://my-host:64057`

### Requirement: PATH availability after install
The system SHALL ensure the `ghostship` command is accessible on `PATH` after a successful install run.

#### Scenario: install.sh symlinks ghostship
- **WHEN** `bin/install.sh` completes successfully and `~/.local/bin` is on `PATH`
- **THEN** a symlink at `~/.local/bin/ghostship` points to the `ghostship` script in the repo

#### Scenario: ~/.local/bin not on PATH
- **WHEN** `bin/install.sh` completes and `~/.local/bin` is not on `PATH`
- **THEN** a one-line message is printed explaining how to add it to `PATH`

### Requirement: Auth login offers per-backend methods interactively
`ghostship auth login <backend>` SHALL present a numbered menu of that backend's methods and act on the operator's choice. kiro: paste API key, device code with Builder ID (social login), device code with IAM Identity Center (enterprise). claude: authorisation code, paste API key, paste setup-token. codex: ChatGPT subscription (device code), paste API key. `--method <name>` SHALL select a method without the menu.

#### Scenario: Kiro menu
- **WHEN** `ghostship auth login kiro` is invoked on a terminal with no `--method`
- **THEN** the three kiro methods are listed and the operator is asked to choose one

#### Scenario: Codex menu
- **WHEN** `ghostship auth login codex` is invoked on a terminal with no `--method`
- **THEN** ChatGPT subscription and API key are listed and the operator is asked to choose one

#### Scenario: Method chosen by flag
- **WHEN** `ghostship auth login claude --method setup-token` is invoked
- **THEN** no menu is shown and the operator is prompted for the setup-token

#### Scenario: No terminal and no method
- **WHEN** `ghostship auth login kiro` is invoked with stdin not a terminal and no `--method`
- **THEN** an error asking for `--method` is printed and the process exits non-zero

### Requirement: Pasted secrets never taken from argv
For paste methods, the CLI SHALL read the secret from a hidden (no-echo) prompt when stdin is a terminal, or from stdin otherwise. The CLI SHALL NOT accept a credential value as a command-line argument, and SHALL NOT print it. On success it SHALL print the backend and method stored.

#### Scenario: Hidden prompt
- **WHEN** `ghostship auth login codex --method api-key` is run on a terminal
- **THEN** the key is read without echo, sent to the transport, and "Stored codex credential (api-key)." is printed

#### Scenario: Piped secret
- **WHEN** `printf '%s' "$TOKEN" | ghostship auth login claude --method setup-token` is run
- **THEN** the token is read from stdin and stored, with no prompt

#### Scenario: Empty secret
- **WHEN** an empty value is entered or piped
- **THEN** nothing is sent to the transport and the process exits non-zero

### Requirement: Auth login runs interactive flows to completion
For device-code and authorisation-code methods, the CLI SHALL start the transport flow, print the URL (and code, if any), and poll until completion. It SHALL print "Authenticated successfully." and exit 0 on completion. During an interactive device-code flow with a login URL, it SHALL show that Enter opens the URL in the default browser; pressing Enter SHALL open it while polling continues. A browser-launch failure SHALL NOT stop polling.

#### Scenario: Kiro Builder ID login
- **WHEN** the operator picks device code with Builder ID
- **THEN** the device URL and code are printed, and on completion "Authenticated successfully." is printed and the process exits 0

#### Scenario: Codex ChatGPT login
- **WHEN** the operator picks ChatGPT subscription for codex
- **THEN** the device URL and one-time code are printed with a note that device code login must be enabled in the ChatGPT account or workspace security settings, and on completion "Authenticated successfully." is printed and the process exits 0

#### Scenario: Enter opens the device login URL
- **WHEN** the operator presses Enter during an interactive device-code login that has a login URL
- **THEN** the CLI opens that URL in the default browser and continues polling for authentication completion

#### Scenario: Enter retries opening the device login URL
- **WHEN** the operator presses Enter again during the same device-code login
- **THEN** the CLI attempts to open the same login URL again and continues polling

#### Scenario: Browser launch fails
- **WHEN** the operator presses Enter during device-code login and the default browser cannot be opened
- **THEN** the CLI reports the launch failure, keeps the printed URL available for manual use, and continues polling

#### Scenario: Non-interactive device-code login
- **WHEN** device-code login runs with stdin that is not a terminal
- **THEN** the CLI does not wait for keyboard input and continues polling as before

#### Scenario: Authorisation-code login retains its code prompt
- **WHEN** the operator chooses an authorisation-code login method
- **THEN** the CLI retains its existing URL display and code-submission behavior without the device-code Enter hint

### Requirement: Identity Center login collects provider settings
For kiro `identity-center`, the CLI SHALL prompt for the IAM Identity Center start URL and region before starting the flow, defaulting to the transport's configured values, or take them from `--identity-provider` and `--region`. A missing value with stdin not a terminal SHALL exit non-zero before contacting the transport.

#### Scenario: Kiro Identity Center login
- **WHEN** the operator picks IAM Identity Center and enters a start URL and region
- **THEN** the flow is started with those values, the device URL and code are printed, and on completion the process exits 0

### Requirement: Claude authorisation code submitted by the CLI
For claude `oauth`, the CLI SHALL print the login URL, prompt for the code shown after approval without echoing it, submit it to the transport, and poll to completion.

#### Scenario: Claude authorisation code
- **WHEN** the operator picks authorisation code for claude
- **THEN** the login URL is printed, the operator is prompted for the code, the code is submitted without being echoed, and the CLI polls to completion

### Requirement: Login replaces an existing credential only after confirmation
When the backend already holds a credential, `ghostship auth login <backend>` SHALL show the current method and ask for confirmation before replacing it. `--yes` SHALL skip the confirmation. With stdin not a terminal and no `--yes`, it SHALL exit non-zero without changes.

#### Scenario: Replace confirmed
- **WHEN** claude holds an `api-key` and the operator runs `ghostship auth login claude`, picks setup-token and confirms
- **THEN** the setup-token replaces the API key

#### Scenario: Replace declined
- **WHEN** the operator declines the confirmation
- **THEN** nothing is sent to the transport and the process exits 0 with the old credential intact

### Requirement: Auth status
`ghostship auth status` SHALL print, for kiro, claude and codex, whether the backend is enabled, whether a credential is stored, its method, and when it was stored. It SHALL never print credential values. `--json` SHALL print the three per-backend status responses as one JSON object keyed by backend.

#### Scenario: Status table
- **WHEN** `ghostship auth status` is invoked and only claude holds a credential
- **THEN** three rows are printed, with claude showing its method and stored time and kiro and codex showing "not configured"

### Requirement: Transport URL and bearer key resolved consistently
Every CLI subcommand that calls the transport SHALL resolve its URL as `--url`, then `GHOSTSHIP_URL`, then the installed transport's configured host port, then `http://localhost:64057`. It SHALL resolve its bearer key as `--api-key`, then `GHOSTSHIP_API_KEY`, then the installed transport's `ga-api-key` file, if readable. An absent key SHALL send no `Authorization` header.

#### Scenario: Keyed local install needs no flags
- **WHEN** the transport was installed with a bearer key and `ghostship auth login kiro` is run with no `--api-key`
- **THEN** the CLI sends the installed key and the transport accepts the request

#### Scenario: Non-default port picked up
- **WHEN** the transport was installed with a non-default port and no `--url` or `GHOSTSHIP_URL` is given
- **THEN** the CLI targets the installed port

### Requirement: Secrets only sent over a protected connection
The CLI SHALL refuse to send a pasted secret or an authorisation code to a transport URL that is neither `https://` nor a loopback host (`localhost`, `127.0.0.0/8`, `::1`), unless `--insecure` is given. The refusal SHALL happen before the secret is read.

#### Scenario: Plain HTTP to a remote host
- **WHEN** `ghostship auth login claude --method api-key --url http://10.0.0.5:64057` is run without `--insecure`
- **THEN** the CLI exits non-zero with an error naming `https://` or `--insecure`, and does not prompt for the key

#### Scenario: Local plain HTTP allowed
- **WHEN** the resolved URL is `http://localhost:64057`
- **THEN** the secret is sent normally

### Requirement: --prune flag on install and upgrade

`ghostship install` and `ghostship upgrade` SHALL accept `--prune` and forward
it to `bin/install.sh` unchanged. The flag SHALL appear in the help text for
both subcommands. `cmd_upgrade` SHALL NOT consume it — it falls through in
`install_args` and reaches `install_main.py` naturally.

#### Scenario: Flag forwarded by upgrade

- **GIVEN** the operator runs `ghostship upgrade --prune`
- **THEN** `--prune` is included in the args forwarded to `bin/install.sh`
- **AND** `cmd_upgrade` does not consume or strip it

#### Scenario: Flag documented in help

- **GIVEN** the operator runs `ghostship upgrade --help` or `ghostship install --help`
- **THEN** `--prune` appears in the output with a description of its effect
