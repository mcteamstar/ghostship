# Spec Delta

## ADDED Requirements

### Requirement: Radar reads native review data within the grant

The review preview SHALL use an explicitly approved Bot read grant for the selected crew and verified native identity and SHALL keep the credential in Transport bound to the exact crew instance and native Bot ID. Radar SHALL receive only audience-appropriate report metadata and the existing dashboard link.

#### Scenario: Bot is within grant

- **WHEN** the operator requests native review data on a supported gateway
- **THEN** the service returns only metadata for that Bot and excludes goal text and report bodies from the Radar response

#### Scenario: Bot is outside grant

- **WHEN** the gateway denies the request or the selected identity is not bound to that crew
- **THEN** the service returns no Bot data and never falls back to an owner credential
