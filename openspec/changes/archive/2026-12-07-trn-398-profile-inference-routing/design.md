# Design

## Context

Ghostship records the backend and credential profile on each crew, while Claude and Codex endpoint overrides are currently backend-wide. Endpoint environment variables are fixed when the container is created.

## Goals / Non-Goals

- Support local API keys and hosted credentials side by side for both Claude and Codex.
- Keep existing configuration and profile selection working.
- Leave operator-specific Supply setup and live validation to TRN-395.

## Decisions

- Use `backends.<backend>.profiles.<profile>` with optional `base_url` and `model.default`. An omitted endpoint inherits the backend setting. Explicit null selects the backend's native hosted route, even when a backend-wide override exists. Omitted model default preserves existing resolution. Preserve explicit dispatch model and backend model override precedence.
- Resolve one route from the selected backend, profile, and credential method before creating login probes or crew containers. Only API-key credentials may be paired with custom inference URLs in an explicitly routed profile. For a backend with explicit profiles, hosted login methods resolve to the native route or fail before credential use if the profile explicitly requests a custom endpoint. Preserve legacy behavior for backends without profile routing.
- Persist the effective route with the crew. Compare the current route against the recorded route before waking, refreshing credentials, dispatching, or retrying a crew. Report that recreation is required when the endpoint or default model changes. Legacy records should compare against their effective container configuration so an upgrade does not force unrelated recreation.

## Risks / Trade-offs

- Backend-wide custom URLs can be inherited deliberately by API-key profiles. Document explicit null for profiles whose API keys belong to the native provider.
- Route validation must cover login helper containers and background recovery as well as interactive launch to avoid credential disclosure.

## Corsair findings

Both Supply endpoints accepted basic Qwen4 requests. A fresh routed Codex ACP
session refused to start with only the injected API key env. Initialize the
Codex auth store with its CLI via stdin before ACP starts, using the same
custom-route API key already selected at launch or wake. Keep the OAuth path
separate and preserve static credential rotation rules.

Claude reached Supply with the selected route and alias, but a live tool smoke
reported that an upstream content item was not an array. Track gateway/model
compatibility in TRN-395 rather than changing profile routing semantics.

Codex ACP did not use `OPENAI_BASE_URL` alone. With its API key initialized,
it tried the native OpenAI endpoint. Write a dedicated Responses provider
with the resolved base URL, disable WebSockets for this custom route, and set
the profile model as Codex's own fallback in addition to KiroCrew's fallback.
The updated Corsair crew reached Supply with `qwen4`. Supply rejected
`reasoning.effort` because its Qwen4 model metadata does not declare reasoning
support. TRN-395 owns verification of the route with compatible metadata or
parameter filtering. Claude passed the live shell tool smoke on retry.

Final smoke checks on Corsair passed for a fresh hosted Codex `default` crew
and a fresh Claude `supply` crew, both running a shell command. Supply
streamed direct Messages and Responses requests to completion. Adding
`reasoning.effort` to the direct Responses request independently reproduced
the LiteLLM 400. The unit suite passed 2,232 tests with four skips.
