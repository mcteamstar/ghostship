# Spec Delta — crew-lifecycle/configuration

## MODIFIED Requirements

### Requirement: Crew configuration supports operator-tunable task timeout

At launch, transport SHALL write the task timeout from `GA_SUBAGENT_TIMEOUT_SECS` (default 3600). `docs/configuration.md` SHALL document the setting and state that `agent.subagent_max_turns` is retired in KiroCrew 0.17.0 and is no longer written.

#### Scenario: Operator sets custom timeout

- **WHEN** the transport is started with `GA_SUBAGENT_TIMEOUT_SECS=7200`
- **THEN** every new crew's `config.local.json` contains `subagent_timeout_secs: 7200`

#### Scenario: Default timeout applied when env var absent

- **WHEN** the transport is started without `GA_SUBAGENT_TIMEOUT_SECS` set
- **THEN** every new crew's `config.local.json` contains `subagent_timeout_secs: 3600`

#### Scenario: Operator sets custom turn limit

- **WHEN** the transport is started with `GA_SUBAGENT_MAX_TURNS=300` on a KiroCrew 0.17.1 base image
- **THEN** the crew config contains no `subagent_max_turns` key, because the key is retired upstream and the transport no longer writes it.

### Requirement: subagent_max_turns ceiling documentation

The transport SHALL NOT write `subagent_max_turns` against KiroCrew 0.17.1, where the key is retired from the schema and ignored at load. Documentation SHALL identify the key as retired and state that a sub-agent run is bounded by its spawn `max_turns`, the credit budget (`agent.subagent_max_credits`, default 5000, 0 disables), and the optional deadline (`subagent_timeout_secs`).

#### Scenario: Default subagent_max_turns is within 0.6.0 ceiling

- **WHEN** `GA_SUBAGENT_MAX_TURNS` is unset and a new crew config is generated on a KiroCrew 0.17.1 base image
- **THEN** the crew config contains no `subagent_max_turns` entry; the 0.6.0-era ceiling no longer applies.

#### Scenario: GA_SUBAGENT_MAX_TURNS up to 1000 is accepted

- **WHEN** the transport is started with `GA_SUBAGENT_MAX_TURNS=1000` on a KiroCrew 0.17.1 base image
- **THEN** the transport starts without error, and the crew config contains no `subagent_max_turns` entry. The variable has no reader after this change, so its value is ignored.

#### Scenario: GA_SUBAGENT_MAX_TURNS above 1000 behaviour

- **WHEN** the transport is started with `GA_SUBAGENT_MAX_TURNS=2000` on a KiroCrew 0.17.1 base image
- **THEN** the transport starts without error, and the crew config contains no `subagent_max_turns` entry; the retired key is never written regardless of value.

#### Scenario: Documentation describes the 0.17.1 bounding model

- **WHEN** an operator reads `docs/configuration.md` after this change
- **THEN** it states that `subagent_max_turns` is retired and lists the credit budget and deadline as the effective bounds on a sub-agent run.
