# crew-lifecycle/backend — Spec Delta (trn-448-codex-model-catalog)

## ADDED Requirements

### Requirement: Codex crews with curated model slugs receive a model catalog

When a codex crew's effective model slug matches an entry in the transport's
curated model catalog, the transport SHALL install that catalog in the crew's
Codex home at launch and set `model_catalog_json` in the managed Codex
configuration to it, so the model resolves from configured metadata instead of
codex's synthetic fallback. An entry's context window SHALL reflect the
serving configuration advertised through the crew's inference route.

#### Scenario: Curated slug receives the catalog
- **WHEN** a codex crew launches whose effective model slug has a curated
  catalog entry
- **THEN** the crew's Codex home contains the catalog file
- **AND** the managed `config.toml` sets `model_catalog_json` to it
- **AND** the model resolves without codex's "missing model metadata" synthetic
  fallback

#### Scenario: Catalog context window matches serving configuration
- **WHEN** the curated catalog entry for a slug is installed into a crew
- **THEN** its context window equals the input-token limit the crew's inference
  route advertises for that model, so codex compaction budgeting matches what
  the endpoint actually accepts

### Requirement: Catalog injection is gated on the effective model slug

The curated catalog ships with the transport and is keyed by model slug. A
codex crew whose effective model slug has no curated entry SHALL receive
exactly the configuration it receives today, with no catalog file and no
`model_catalog_json` key. Non-codex crews SHALL never receive a codex catalog.

#### Scenario: Uncurated slug is unaffected
- **WHEN** a codex crew launches whose effective model slug has no curated
  catalog entry
- **THEN** no catalog file is installed
- **AND** the managed configuration contains no `model_catalog_json` key
- **AND** launch behavior is identical to before this requirement

#### Scenario: Non-codex crews are unaffected
- **WHEN** a kiro- or claude-backend crew launches on a transport carrying the
  curated catalog
- **THEN** no codex catalog file or `model_catalog_json` key is written into
  that crew

### Requirement: Model catalog configuration is drift-protected

The transport's managed Codex configuration check SHALL treat the
`model_catalog_json` key and the installed catalog file as managed state: when
the effective managed configuration for a crew would change the catalog
pointer or the catalog content differs from what the transport would install,
the check SHALL refuse with the same class of error it already returns for a
changed provider block, and SHALL NOT silently overwrite divergent crew state.

#### Scenario: Drifted catalog pointer is refused
- **WHEN** a codex crew's existing managed configuration carries a
  `model_catalog_json` value that differs from the transport's current managed
  value
- **THEN** the drift check fails with a managed-configuration error
- **AND** the crew is not left with a half-updated Codex home

#### Scenario: Matching configuration passes
- **WHEN** a restarted or woken codex crew's managed configuration and catalog
  file match what the transport would install
- **THEN** the drift check passes and the crew continues normally
