# Spec Delta

## MODIFIED Requirements

### Requirement: KiroCrew 0.7.x crew config options

The crew config patch applied by the transport SHALL set `orchestrator.max_plan_duration_seconds` to a value above 7200 to accommodate long SDD runs. The Captain check-in cron SHALL include `minimal_context: true` to reduce token cost on low-overhead Raven patrols. The `crew-lifecycle/configuration` capability defines the sandbox configuration for each backend.

#### Scenario: sandbox_allow_unsandboxed_exec set in crew config

- **WHEN** the transport applies the crew config patch via `_patch_crew_config`
- **THEN** the effective `agent.sandbox` and `agent.sandbox_allow_unsandboxed_exec` values follow the rules for the crew's backend in `crew-lifecycle/configuration`

#### Scenario: orchestrator.max_plan_duration_seconds set above 7200

- **WHEN** the transport applies the crew config patch
- **THEN** `config.local.json` inside the crew contains `orchestrator.max_plan_duration_seconds >= 14400` so that multi-persona SDD orchestration sessions are not cut off by the 0.7.0 default 2h limit

#### Scenario: Raven patrol cron uses minimal_context

- **WHEN** the transport creates the Captain check-in (Raven patrol) cron via the `/api/crons` endpoint
- **THEN** the cron body includes `minimal_context: true`, reducing per-wake token cost from ~55k to ~200 tokens
