# Spec Delta

## ADDED Requirements

### Requirement: Bearer failure throttling and audits use a verified client source
Transport SHALL use one verified source for bearer failure throttling and denied-request audit attribution. It SHALL prefer validated, Portal-owned client identity or a valid first forwarded address from a configured trusted proxy. It SHALL otherwise use the socket peer when available.

#### Scenario: Standard Portal separates clients
- **WHEN** different clients' failed bearer requests reach Transport through the standard Portal with no custom trusted CIDRs
- **THEN** their failed bearer requests are attributed to distinct client IPs and use distinct throttle buckets

#### Scenario: Configured custom proxy forwards a client address
- **WHEN** a trusted socket peer supplies a valid first forwarded address
- **THEN** bearer throttling and the denial audit attribute the request to that address

#### Scenario: Forwarded identity is unavailable or unverified
- **WHEN** a request reaches bearer middleware with malformed, missing, or unverified forwarding identity
- **THEN** the throttle and denial audit fall back to the socket peer and do not derive identity from the supplied headers
