# Spec Delta — auth/backend-credentials

## MODIFIED Requirements

### Requirement: Interactive credential flows store into the same slot

Each interactive flow SHALL, on completion, store its result as the selected backend and profile's stored credential, tagged `builder-id`, `identity-center`, `oauth` or `chatgpt`, under the same replacement rule as static credentials. A kiro device-flow credential SHALL be the completed KAS sign-in's vault credential bundle. An Identity Center credential SHALL record the start URL and requested region, and SHALL NOT record the profile's region or account.

#### Scenario: Identity Center login records provider settings
- **WHEN** a kiro `identity-center` flow is started with a start URL and region and the user completes it
- **THEN** the selected Kiro profile's credential is the completed sign-in's KAS vault credential bundle, tagged `identity-center`, together with that start URL and region
- **AND** the credential metadata records the start URL and requested region, and neither the profile's region nor its account

#### Scenario: Identity Center settings fall back to configuration
- **WHEN** a kiro `identity-center` flow is started with no start URL or region in the request
- **THEN** the flow uses the configured `KIRO_IDENTITY_PROVIDER` and `KIRO_REGION`, and records them with the credential

#### Scenario: Builder ID login needs no provider settings
- **WHEN** a kiro `builder-id` flow is started with no start URL or region and the user completes it
- **THEN** the selected Kiro profile's credential is the KAS vault credential bundle, tagged `builder-id`

#### Scenario: Completed authorisation-code flow replaces an API key
- **WHEN** a Claude profile holds an `api-key` credential and an authorisation-code flow completes for that profile
- **THEN** the selected Claude profile's credential is the login archive, tagged `oauth`, and the API key is gone
