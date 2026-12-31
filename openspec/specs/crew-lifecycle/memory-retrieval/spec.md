# kc090-memory-vector-similarity Specification

## Purpose

Historical record of the operator-visible behavior change introduced by KiroCrew 0.9.0 where memory retrieval switches from recency ordering to vector-similarity ranking, and the one-time re-embedding pass that may occur on crews with accumulated memory. Its requirements record 0.9.0 release-note obligations and are kept for traceability.

## Requirements

### Requirement: Operator documentation for vector-similarity retrieval upgrade

Release documentation SHALL explain that 0.9.0 ranks memories by vector similarity rather than recency, so accumulated crews may inject different memories. First startup with existing rows may re-embed and briefly delay large stores; fresh or ephemeral crews without prior memories are unaffected.

#### Scenario: Upgrade documentation present in 0.9.0 release notes

- **WHEN** an operator reads the ghostship 0.9.0 upgrade or release notes
- **THEN** the notes include a section covering the recency-to-vector-similarity retrieval change, the one-time re-embedding pass on existing memory rows, and the fact that ephemeral crews are unaffected

#### Scenario: Documentation describes task-quality impact for long-running crews

- **WHEN** an operator reviews the upgrade notes before upgrading a long-running crew
- **THEN** the notes explicitly state that post-upgrade task behavior may shift on crews with accumulated memory, because a different set of memories may be selected for injection

#### Scenario: Documentation describes startup latency risk

- **WHEN** an operator reviews the upgrade notes before upgrading a large-memory crew
- **THEN** the notes explicitly state that the first startup after upgrade may be briefly delayed by the one-time re-embedding pass on existing memory rows

#### Scenario: Documentation confirms ephemeral crew safety

- **WHEN** an operator reviews the upgrade notes for an ephemeral spec-ops crew
- **THEN** the notes confirm that crews starting fresh with no accumulated memory are unaffected by both the retrieval-ranking change and the re-embedding pass

