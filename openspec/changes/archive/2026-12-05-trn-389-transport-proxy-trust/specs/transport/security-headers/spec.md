# Spec Delta

## ADDED Requirements

### Requirement: Forwarded transport scheme requires a trusted proxy
Transport SHALL apply HTTPS response behavior to direct HTTPS requests and to requests with a valid HTTPS scheme supplied by verified Portal or a configured trusted proxy.

#### Scenario: Portal terminates HTTPS
- **WHEN** a request arrives over HTTPS through the standard Portal and the internal hop uses HTTP
- **THEN** Transport applies HTTPS response behavior without redirecting back to HTTPS

#### Scenario: Plaintext request supplies an untrusted forwarded scheme
- **WHEN** a direct plaintext peer supplies a forwarded HTTPS scheme without verified proxy provenance
- **THEN** Transport applies plaintext redirect and HSTS rules based on the actual connection
