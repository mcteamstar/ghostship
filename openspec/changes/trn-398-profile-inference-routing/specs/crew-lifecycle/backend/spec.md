## MODIFIED Requirements

### Requirement: Claude backend external network requirement

Claude crews SHALL use their resolved credential profile's inference endpoint, following the precedence in `auth/launch-profile-selection`. The transport SHALL inject the effective custom URL as `ANTHROPIC_BASE_URL` and log the effective destination at launch. When the route resolves to the native endpoint, the transport SHALL omit the custom URL and Claude Code SHALL use its default Anthropic endpoint.

#### Scenario: Base URL set — custom endpoint injected
- **WHEN** a Claude API-key profile sets a custom inference URL
- **THEN** the crew receives the profile URL and its launch warning identifies that destination

#### Scenario: Base URL unset — default Anthropic endpoint used
- **WHEN** the selected Claude profile resolves to the native route
- **THEN** the crew receives no custom Claude URL and the launch warning names `api.anthropic.com`

#### Scenario: Claude profile selects the native endpoint explicitly
- **WHEN** Claude has a backend-wide URL and the selected profile specifies a native endpoint
- **THEN** the crew uses the native Anthropic endpoint with no custom URL injected

#### Scenario: Base URL has no effect on kiro-backend crews
- **WHEN** a non-Claude crew launches on a transport with Claude routing configured
- **THEN** the transport does not inject the Claude URL into that crew

### Requirement: Codex backend external network requirement

Codex crews SHALL use their resolved credential profile's inference endpoint, following the precedence in `auth/launch-profile-selection`. The transport SHALL inject the effective custom URL as `OPENAI_BASE_URL` and log the effective destination at launch. For a custom API-key route, the transport SHALL also configure the Codex Responses provider with that URL. When the route resolves to the native endpoint, the transport SHALL omit the custom URL and leave Codex's native provider in use.

#### Scenario: Base URL set — custom endpoint injected
- **WHEN** a Codex API-key profile sets a custom inference URL
- **THEN** the crew receives the profile URL and uses it for Responses requests
- **AND** its launch warning identifies that destination

#### Scenario: Base URL unset — default OpenAI endpoint used
- **WHEN** the selected Codex profile resolves to the native route
- **THEN** the crew receives no custom Codex URL and the launch warning names `api.openai.com`

#### Scenario: Codex profile selects the native endpoint explicitly
- **WHEN** Codex has a backend-wide URL and the selected profile specifies a native endpoint
- **THEN** the crew uses the native Codex provider with no custom URL injected

#### Scenario: Base URL has no effect on non-codex crews
- **WHEN** a non-Codex crew launches on a transport with Codex routing configured
- **THEN** the transport does not inject the Codex URL into that crew
