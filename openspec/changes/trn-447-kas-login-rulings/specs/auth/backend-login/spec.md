# Spec Delta

## ADDED Requirements

### Requirement: Identity Center start URL must be an https awsapps.com URL

`POST /login/kiro/identity-center` SHALL accept a start URL only when it uses the `https` scheme and its host is `awsapps.com` or a subdomain of it. Any other start URL SHALL be rejected with HTTP 400 before any login container is started. The response SHALL name the rule and SHALL NOT echo the URL's credentials, if any.

#### Scenario: Valid portal URL starts the flow

- **WHEN** the request start URL is `https://d-1234567890.awsapps.com/start`
- **THEN** the device sign-in starts with that start URL

#### Scenario: Plain HTTP is rejected

- **WHEN** the start URL uses the `http` scheme
- **THEN** the transport returns HTTP 400 and starts no container

#### Scenario: Other host is rejected

- **WHEN** the start URL host is not `awsapps.com` or a subdomain of it, including a host that only contains `awsapps.com` as part of its name
- **THEN** the transport returns HTTP 400 and starts no container

#### Scenario: Configured start URL is checked too

- **WHEN** the request has no start URL and the configured `KIRO_IDENTITY_PROVIDER` fails the rule
- **THEN** the transport returns HTTP 400 and starts no container
