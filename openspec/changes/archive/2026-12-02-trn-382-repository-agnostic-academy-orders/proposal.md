# Proposal

## Why

The built-in Indy order partitions test coverage using Ghostship-specific directories and limits its privacy review to a fixed set of folders. The SDD reconciliation phase also assumes Ghostship's test runner. These assumptions make the shipped workflows incomplete or unusable when pointed at another repository.

## What Changes

- Make Indy inspect the target repository's own test layout and divide discovered tests into three non-overlapping coverage scopes that collectively cover the discovered test set.
- Make Indy derive its privacy-review scope and examples from the target repository rather than fixed folders or Ghostship-specific identifiers.
- Make SDD reconciliation identify and run the target repository's documented verification command instead of assuming a particular script; report when no reliable command can be identified.
- Audit the remaining built-in orders for target-repository layout assumptions, preserving intentional references to shipped personas and Ghostship runtime tools.
- Add prompt-contract coverage for repository-derived scopes and verification commands.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `captain/independent-review`: Derive coverage and privacy review scopes from the target repository instead of fixed Ghostship paths.
- `captain/spec-driven-development`: Discover the target repository's verification command during multi-change reconciliation.

## Impact

Changes are limited to `academy/orders/`, the related Captain OpenSpec specifications, and prompt-contract tests. No transport API, shipped persona, or runtime dispatch behavior changes.
