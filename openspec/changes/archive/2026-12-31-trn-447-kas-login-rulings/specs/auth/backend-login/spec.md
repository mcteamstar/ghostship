# Spec Delta

## ADDED Requirements

### Requirement: Identity Center start URL must be an https portal URL

`POST /login/kiro/identity-center` and `POST /login` SHALL accept an Identity Center start URL only over `https` on an `awsapps.com` host (or a subdomain), or on a GovCloud (US) access portal host. The configured `KIRO_IDENTITY_PROVIDER` SHALL meet the same rule. Any other start URL SHALL be refused with HTTP 400 before any login container starts, and the response SHALL name the rule.

#### Scenario: Valid portal URL starts the flow

- **WHEN** the request start URL is `https://d-1234567890.awsapps.com/start`
- **THEN** the device sign-in starts with that start URL

#### Scenario: GovCloud access portal starts the flow

- **WHEN** the request start URL is `https://d-1234567890.portal.us-gov-west-1.app.aws/start`
- **THEN** the device sign-in starts with that start URL

#### Scenario: Plain HTTP is rejected

- **WHEN** the start URL uses the `http` scheme
- **THEN** the transport returns HTTP 400 and starts no container

#### Scenario: Other host is rejected

- **WHEN** the start URL host is not `awsapps.com` or a subdomain of it, is not a GovCloud access portal host, or contains `awsapps.com` only as part of its name
- **THEN** the transport returns HTTP 400 and starts no container

#### Scenario: Configured start URL is checked too

- **WHEN** the request has no start URL and the configured `KIRO_IDENTITY_PROVIDER` fails the rule
- **THEN** the transport returns HTTP 400 and starts no container

#### Scenario: Refusal does not echo credentials

- **WHEN** a refused start URL carries credentials, such as `https://user:secret@example.com/start`
- **THEN** the response names the rule and does not repeat the URL or its credentials
