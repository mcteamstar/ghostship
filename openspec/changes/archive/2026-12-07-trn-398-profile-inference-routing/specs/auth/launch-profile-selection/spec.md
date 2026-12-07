## ADDED Requirements

### Requirement: Named Claude and Codex profiles select inference routing

Ghostship SHALL resolve the inference endpoint and default model from the same backend and profile used to select credentials, preserving backend defaults for omitted settings and existing higher priority model overrides.

#### Scenario: Local and hosted profiles coexist
- **GIVEN** Claude or Codex has a Supply API-key profile with a custom endpoint and model, and a hosted profile with an explicit native endpoint
- **WHEN** fresh crews launch with those profiles
- **THEN** each crew receives its selected credential and endpoint and uses its resolved model default

#### Scenario: Legacy configuration works unchanged
- **WHEN** a crew launches on a backend with no profile routing configuration
- **THEN** the existing endpoint, credential and model selection behavior is preserved

### Requirement: Profile routes constrain credential delivery

Ghostship SHALL apply the selected route consistently during login, launch, wake, credential refresh and retries. Ghostship SHALL reject explicitly routed custom endpoints for hosted login methods before use and SHALL require crew recreation before applying changed routing to an existing crew.

#### Scenario: Hosted login is paired with a custom endpoint
- **WHEN** an explicitly configured Claude or Codex profile requests a custom URL with a hosted login method
- **THEN** Ghostship reports the configuration conflict before sending or injecting the credential

#### Scenario: Existing crew route changes
- **WHEN** a crew operation would apply an endpoint or default model different from the one recorded at creation
- **THEN** Ghostship reports that recreation is required before using the changed route

#### Scenario: Codex ACP uses a custom Responses profile
- **GIVEN** a Codex profile selects a custom endpoint and API-key credential
- **WHEN** Ghostship prepares the crew for ACP startup
- **THEN** it initializes Codex API-key authentication without passing the key as an argument
- **AND** configures Codex's Responses provider with the selected endpoint and its profile model fallback
