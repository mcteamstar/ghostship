# Spec Delta — auth/secret-delivery

## ADDED Requirements

### Requirement: KAS vault injection payload is delivered through stdin
The KAS vault injection script SHALL read the base64-encoded KAS vault
credential bundle from `sys.stdin` and the credential bytes SHALL NOT appear
in any element of `argv` of that process. The same rule applies to the
extraction of the vault bundle from the login container.

#### Scenario: vault injection payload not in argv
- **WHEN** the transport calls the KAS vault injection script to deliver a kiro credential into a crew container
- **THEN** the base64 vault bundle is passed exclusively via the process's stdin, and no element of its `argv` contains any part of the credential

#### Scenario: vault injection payload delivered via stdin
- **WHEN** the transport runs the injection script through container exec with a stdin payload
- **THEN** the script installs the vault bundle into the crew's KiroCrew data home and prints only a non-secret summary line

#### Scenario: login container extraction keeps the payload out of argv
- **WHEN** the transport extracts the completed sign-in's vault bundle from the login container
- **THEN** the bundle is read from the container's standard output (or an archive transfer), never named on any process command line

## REMOVED Requirements

### Requirement: inject_auth.py uses stdin for kiro auth payload delivery

**Reason:** KiroCrew 0.17.0 removes kiro-cli from the base image; there is
no kiro-cli SQLite database to inject auth rows into, so `inject_auth.py`
(and its reader `read_auth.py`) has no remaining subject.

**Migration:** Replaced by the KAS vault injection/extraction scripts under
the "KAS vault injection payload is delivered through stdin" requirement
added above, which preserves the stdin-only delivery rule and the
no-credentials-in-argv hardening for the new payload format.
