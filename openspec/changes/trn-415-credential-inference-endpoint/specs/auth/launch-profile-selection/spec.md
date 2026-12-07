# Spec Delta

## MODIFIED Requirements

### Requirement: Ghostship resolves the inference endpoint and default model from the same backend and profile used to select credentials, preserving backend defaults for omitted settings and existing higher priority model overrides.

Ghostship SHALL resolve the inference endpoint for a crew by checking, in order:
(1) the `base_url` stored in the credential envelope for that backend and profile,
(2) the `base_url` configured for that profile in the config file,
(3) the backend-wide default URL.
The credential-stored URL takes precedence over config when both are present.
All other route-resolution behavior — model defaults, immutability after launch,
hosted-login/custom-endpoint guards — is unchanged.

#### Scenario: Credential-stored URL is used when present

- **GIVEN** Claude or Codex has a supply API-key profile with a `base_url` stored in its credential envelope
- **WHEN** a crew is launched with that backend and profile
- **THEN** the crew receives the credential-stored URL as its inference endpoint

#### Scenario: Config URL is used when credential carries no URL

- **GIVEN** a backend profile has `base_url` in config but not in its credential envelope
- **WHEN** a crew is launched with that backend and profile
- **THEN** the crew receives the config URL, as before

#### Scenario: Backend default is used when neither credential nor config has a URL

- **GIVEN** no `base_url` is stored in the credential and no config profile entry exists
- **WHEN** a crew is launched with that backend and profile
- **THEN** the existing endpoint and credential selection behavior is preserved

#### Scenario: Crew recreation is required when stored URL changes

- **WHEN** a crew operation would apply an endpoint or default model different from the one recorded at creation
- **THEN** Ghostship rejects the operation and requires crew recreation before the new routing takes effect
