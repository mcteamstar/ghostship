## ADDED Requirements

### Requirement: Installer verification exercises real installation decisions

CI SHALL exercise the production installer paths for image cache invalidation, client registration, effective port selection and dedicated Podman socket wiring.

#### Scenario: Installer inputs change
- **WHEN** The test invokes the actual installer or production helper with controlled inputs
- **THEN** The assertion observes the effective image build, registration, listener port or client socket behavior
