# Spec Delta

## ADDED Requirements

### Requirement: Dashboard login throttling respects trusted proxy identity
Dashboard login throttling SHALL use Portal's client address only after validation of the internal transport token. For custom proxies, it SHALL use the first X-Forwarded-For address only when the immediate peer belongs to configured trusted proxy CIDRs. A selected address must parse as IPv4 or IPv6; otherwise use the peer. Ignore forwarding metadata from all other peers.

#### Scenario: Distinct clients use the standard Portal proxy
- **WHEN** two login requests arrive through Portal with distinct client addresses injected by Portal
- **THEN** each client receives an independent throttle bucket

#### Scenario: Custom trusted proxy supplies client identity
- **WHEN** a login request arrives from a peer in the configured trusted proxy CIDRs
- **THEN** the throttle uses the forwarded client address supplied by that trusted peer

#### Scenario: Untrusted client supplies a forged forwarding header
- **WHEN** a login request arrives from an untrusted peer with a forged forwarded address
- **THEN** the throttle uses the peer address and does not let the supplied header evade or poison the throttle

#### Scenario: Portal or trusted proxy supplies a malformed address
- **WHEN** a login request arrives with a missing or malformed Portal identity or trusted-proxy forwarded address
- **THEN** the throttle uses the proxy peer address as its identity
