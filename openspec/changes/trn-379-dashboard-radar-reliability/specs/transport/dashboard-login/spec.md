# Spec Delta

## ADDED Requirements

### Requirement: Dashboard failed-key throttling uses trusted client identity
The dashboard failed-key throttle SHALL key failures by the validated client IP: the Portal-owned `X-Ghostship-Client-IP` after Transport secret validation, or otherwise a valid first `X-Forwarded-For` address from a configured trusted peer. Missing, malformed, or untrusted addresses SHALL fall back to the socket peer. This applies only to failed-key throttling; request-volume limits retain their existing identity rules.

#### Scenario: Distinct clients use the standard Portal proxy
- **WHEN** two login requests arrive through Portal with distinct client addresses injected by Portal and valid Transport tokens
- **THEN** each client receives an independent throttle bucket

#### Scenario: Custom trusted proxy supplies client identity
- **WHEN** a login request arrives from a peer in the configured trusted proxy CIDRs
- **THEN** the throttle uses the first forwarded address when it is a valid IPv4 or IPv6 address

#### Scenario: Untrusted client supplies a forged forwarding header
- **WHEN** a login request arrives from an untrusted peer with a forged forwarded address
- **THEN** the throttle uses the peer address and does not let the supplied header evade or poison the throttle

#### Scenario: Browser supplies a forged Portal identity
- **WHEN** a browser sends `X-Ghostship-Client-IP` through the standard Portal route
- **THEN** Portal overwrites it with the address observed by Portal before forwarding the request

#### Scenario: Portal or trusted proxy supplies a missing or malformed address
- **WHEN** a login request arrives with a missing or malformed Portal identity or trusted-proxy forwarded address
- **THEN** the throttle uses the proxy peer address as its identity

#### Scenario: Invalid Transport token cannot select a throttle identity
- **WHEN** a request presents a missing or invalid `X-Transport-Token` and a forged Portal identity
- **THEN** Transport rejects the request before the failed-key throttle observes or records the identity
