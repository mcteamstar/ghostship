# Spec Delta

## ADDED Requirements

### Requirement: Generated Transport Compose passes trusted proxy CIDRs
When `network.trusted_proxy_cidr` is configured, the standard installer SHALL pass its value to the Transport process as `GA_TRUSTED_PROXY_CIDR` in generated Compose. This activates the existing trusted-forwarded-address behavior for all request-volume limiters. When unset or empty, the Transport SHALL retain the empty default.

#### Scenario: Trusted proxy CIDRs are configured
- **WHEN** an operator sets `network.trusted_proxy_cidr` in the install configuration
- **THEN** generated Transport Compose contains the same value in `GA_TRUSTED_PROXY_CIDR`
- **AND** request-volume limiters use their existing trusted-peer source resolution

#### Scenario: Trusted proxy CIDRs are unset
- **WHEN** an operator leaves `network.trusted_proxy_cidr` unset or empty
- **THEN** generated Transport Compose passes an empty `GA_TRUSTED_PROXY_CIDR` value and forwarded addresses remain untrusted by default
