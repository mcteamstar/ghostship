
## ADDED Requirements

### Requirement: Transport runtime excludes test runner dependencies

Ghostship SHALL keep pytest and test-only plugins out of the production Transport image. The supported test workflow SHALL install a maintained test dependency set separately.

#### Scenario: Build the production Transport image and provision CI
- **WHEN** the image build installs dependencies and CI provisions its test runner
- **THEN** the production image excludes pytest and test-only plugins, while CI can run the suites using the test dependency set
