## ADDED Requirements

### Requirement: Crew resource ownership survives concurrent lifecycle operations

Ghostship SHALL ensure only the owning launch generation can publish or roll back a crew. It SHALL retain a non-runnable cleanup record until resource removal succeeds and allow nuke to retry residual cleanup.

#### Scenario: Launch and nuke overlap
- **WHEN** A launch and a confirmed nuke target the same crew ID
- **THEN** The operations resolve in order without publishing missing resources or deleting another launch’s state

#### Scenario: Cleanup partially fails
- **WHEN** A confirmed nuke removes some resources but cannot remove others
- **THEN** The crew shows cleanup failure and a later nuke retries the remaining resources without affecting another crew

## MODIFIED Requirements

### Requirement: Crew teardown via nuke
`nuke` SHALL require confirmation, attempt to remove the container and both volumes, and remove the registry entry only after teardown succeeds. For an assigned dashboard, it SHALL remove the Portal registration and release the port. Documentation SHALL describe it as destructive permanent teardown, not routine cleanup. Resource failures SHALL be identified and return a cleanup-failure status.

#### Scenario: Nuke without confirmation
- **WHEN** `nuke` is called for an existing `crew_id` without `confirm=True`
- **THEN** the system returns the container name, both volume names, and the count of currently active (non-done) tasks, and removes nothing

#### Scenario: Nuke with confirmation
- **WHEN** `nuke` is called for an existing `crew_id` with `confirm=True` and all Podman resource cleanup succeeds
- **THEN** the system attempts to stop and remove the crew's container, remove its workspace and home volumes, and remove the crew from the registry
- **THEN** the response reports successful teardown

#### Scenario: Nuke reports incomplete Podman cleanup
- **WHEN** `nuke` is called with `confirm=True` and one or more container or volume removal operations fail
- **THEN** the system continues attempting cleanup of the remaining resources and retains a non-runnable registry entry for retry
- **THEN** the response reports cleanup failure and identifies every resource whose cleanup failed
- **THEN** the response does not claim an unqualified successful teardown

#### Scenario: Stop failure followed by successful removal is complete
- **WHEN** stopping the container fails but force-removal of the container and removal of both volumes succeed
- **THEN** `nuke` reports successful teardown because no Podman resource remains

#### Scenario: Nuke an unknown crew
- **WHEN** `nuke` is called with a `crew_id` that has no registry entry
- **THEN** the system returns an error and takes no action

#### Scenario: Nuke tool docstring excludes cleanup alias
- **WHEN** a user or agent reads the `nuke` tool's docstring or alias list
- **THEN** "clean up" SHALL NOT appear as an alias, and the docstring SHALL note that idle crews stop and restart automatically — `nuke` is for when the operator wants to discard the workspace entirely

#### Scenario: Nuke is not depicted as the lifecycle endpoint
- **WHEN** a user reads the README's SDD lifecycle diagram
- **THEN** the diagram SHALL NOT show `nuke` as the final step; the diagram SHALL end at `evac` or an equivalent non-destructive operation, and a note below SHALL explain that `nuke` is for intentional workspace destruction, not routine cleanup
