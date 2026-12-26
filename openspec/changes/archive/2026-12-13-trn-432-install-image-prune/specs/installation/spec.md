# installation Spec Delta

## ADDED Requirements

### Requirement: Post-build image prune (opt-in)

When `--prune` is passed, after all container images are built successfully,
`install.sh` SHALL remove dangling images on the active Podman instance that
carry the label `org.ghostship.image=true`.

The prune SHALL run only after a fully successful build — a build failure SHALL
leave the previous generation's images intact.

A prune failure SHALL log a warning but SHALL NOT cause the install to exit
non-zero; the images are already built and the transport is running.

#### Scenario: Prune runs after successful build

- **GIVEN** `install.sh` is invoked with `--prune` and all images build successfully
- **THEN** `podman image prune -f --filter label=org.ghostship.image=true` runs against the active Podman instance
- **AND** the install exits zero

#### Scenario: Prune skipped on build failure

- **GIVEN** `install.sh` is invoked with `--prune` and any image build fails
- **THEN** the prune step does not run
- **AND** the previous generation's images remain intact

#### Scenario: Prune failure does not abort install

- **GIVEN** `install.sh` is invoked with `--prune`, the build succeeds, but `podman image prune` exits non-zero
- **THEN** a warning is printed
- **AND** the install exits zero

### Requirement: Ghostship image label

Every container image built by `install.sh` SHALL carry the OCI label
`org.ghostship.image=true`. This label persists when an image becomes dangling
(untagged), making ghostship-owned images identifiable for scoped cleanup
without touching any other image on the Podman instance.

#### Scenario: Label present on built images

- **GIVEN** `install.sh` completes a successful build
- **THEN** `podman inspect <image> --format '{{ index .Labels "org.ghostship.image" }}'` returns `true` for every ghostship-built image (base-admission, gs-worker, spec-ops-mid, spec-ops, transport, ga-radar)
