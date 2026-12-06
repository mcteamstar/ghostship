# Spec Delta

## ADDED Requirements

### Requirement: Bearer failure throttle configuration has focused coverage
Tests SHALL verify defaults, valid overrides, and invalid fallback for bearer failure throttle configuration.

#### Scenario: Invalid environment value
- **WHEN** a bearer throttle environment setting cannot be parsed as a supported value
- **THEN** it follows the current fallback and warning behavior

### Requirement: Security helper contracts have focused coverage
Tests SHALL verify credential source precedence and read errors, logging redaction installation, and safe audit event emission with disposable data.

#### Scenario: Managed secret and environment both configured
- **WHEN** the managed file and environment variable both supply a secret
- **THEN** resolution uses the managed file

#### Scenario: Managed secret is unavailable
- **WHEN** the managed secret file is missing or unreadable
- **THEN** resolution uses the configured environment value with its deprecation warning, or the supplied default when the environment has no value

#### Scenario: Redaction installed for active handlers
- **WHEN** redaction is installed on a logger and its current handlers
- **THEN** subsequently emitted log records redact registered secret values

#### Scenario: Authentication decision audited
- **WHEN** a synthetic authentication event is recorded
- **THEN** the audit entry has the expected outcome, source and timestamp fields without credentials

#### Scenario: Registered credentials are omitted from audit output
- **WHEN** a registered secret is supplied as an audit event field
- **THEN** neither the emitted audit line nor the returned event dictionary contains the secret
