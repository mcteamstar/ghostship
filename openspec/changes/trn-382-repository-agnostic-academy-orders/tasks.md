# Tasks

## 1. Generalize independent review discovery

- [x] 1.1 Update the independent-review order to discover test suites/files from the target checkout and partition them deterministically into three disjoint, complete coverage shards; verify prompt-contract coverage rejects fixed test-directory assumptions and covers empty and differently laid out repositories.
- [x] 1.2 Update the independent-review privacy instructions to derive scope from maintained files and repository evidence; verify prompt-contract coverage includes relevant files outside conventional directory names and removes project-specific path examples.

## 2. Make SDD reconciliation repository-aware

- [x] 2.1 Update the SDD order to resolve checkout/worktree paths from execution context and target-repository metadata; verify prompt-contract coverage rejects fixed checkout and worktree paths.
- [x] 2.2 Replace the hardcoded reconciliation test command with discovery from the target repository's guidance, manifests, or CI configuration; verify prompt-contract coverage checks alternate runners, uses the discovered command after merges and conflict resolution, and halts when no reliable command is documented.

## 3. Audit built-in Academy orders

- [x] 3.1 Review every shipped Academy order for assumptions about repository layouts, project identifiers, checkout paths, or test commands; generalize any repository-specific assumptions found and verify prompt-contract coverage while retaining shipped persona references and Ghostship runtime interfaces.

## 4. Integration verification

- [x] 4.1 Run the prompt-contract test suite and the verification command documented by this Ghostship repository; verify all order contracts pass and the OpenSpec change validates successfully.
