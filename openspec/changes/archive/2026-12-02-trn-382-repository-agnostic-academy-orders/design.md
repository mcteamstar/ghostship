# Design

## Context

See `proposal.md` for motivation. The changed orders are prompt templates consumed by Raven and its dispatched reviewers. The current independent-review order defines test shards using this repository's directories, while SDD reconciliation embeds a checkout path and test command. Shipped persona names and Ghostship dispatch/mailbox conventions are runtime interfaces and remain valid.

## Goals / Non-Goals

**Goals:**

- Make repository-relative paths, test inventory, and verification commands come from the active checkout and its own guidance.
- Keep three independently attributable test-coverage reports while assigning them from the discovered test inventory.
- Keep dispatch and reconciliation behavior predictable when a repository has incomplete or ambiguous metadata.
- Add prompt-contract coverage that rejects the current repository-specific assumptions.

**Non-Goals:**

- Changing persona composition, dispatch coordination, mailbox protocols, or Ghostship transport behavior.
- Requiring a new test-discovery dependency or imposing one repository layout or test framework on target projects.
- Changing the number or names of review roles.

## Decisions

### Resolve repository locations from the active checkout

Use the task's current checkout or worktree as the source of truth. Resolve the repository root and change/worktree locations from that execution context and the repository's Git/OpenSpec metadata. Build sibling worktree names from the actual checkout location when needed. Do not embed this repository's path, a `repo` directory name, or a fixed container path in an order.

**Alternative considered:** Keep a conventional Ghostship checkout path and ask other projects to mirror it. This would preserve the current prompt but contradict the requirement to work in arbitrary repositories.

### Discover test coverage from repository evidence, then partition deterministically

Before dispatching the three coverage roles, inspect the target repository's own guidance, manifests, CI configuration, and tracked plus in-scope untracked file inventory. Use any repository-native test listing or suite metadata that is documented there. Assign independent suites first; when there are fewer than three, split the discovered test files deterministically into balanced, non-overlapping shards. Keep shard labels A/B/C for stable reporting. When no tests can be identified, report that fact instead of fabricating paths.

**Alternative considered:** Add language-specific path conventions to a shared fixed list. That grows into another repository-specific allowlist and still misses unfamiliar layouts.

### Derive privacy review scope from maintained repository files

Build privacy review scope from the target repository's maintained-file inventory, including relevant untracked files, and the identifiers/configuration it actually contains. Use repository metadata to omit generated or vendored content where appropriate; do not restrict the review to a fixed set of directory names or Ghostship-specific examples. Reviewers should state uncertainty when repository contents do not support a confident scope.

**Alternative considered:** Scan only `source`, `docs`, and `openspec` directories. This repeats the layout coupling the change is intended to remove.

### Discover and reuse the target repository's verification command

For SDD reconciliation, inspect repository instructions, manifests, and CI configuration to determine the documented verification command. Run the same command after the merge and after any conflict resolution. If the checkout or command is ambiguous, stop and report the missing information to the Admiral; never substitute a Ghostship command or claim a green result without running the repository's command.

**Alternative considered:** Use a generic guessed command such as `make test` or keep `bash scripts/run.sh --unit`. Neither is reliable across repositories.

### Keep platform interfaces explicit and separate from repository assumptions

Retain shipped persona references and Ghostship runtime paths, tools, mailbox instructions, and dispatch protocol. Audit order text for project-specific repository layouts, project identifiers, checkout paths, and commands, while preserving those platform interfaces.

**Alternative considered:** Remove every Ghostship-specific name from the orders. That would remove the means by which these templates address shipped agents and operate inside Ghostship, without improving repository portability.

## Risks / Trade-offs

- [A repository exposes tests only through opaque custom tooling] → Report the discovered evidence and uncertainty; do not invent test paths or declare unverified coverage.
- [Broad maintained-file discovery can include generated or vendored files] → Use repository metadata and tracked-file status to identify exclusions, and state the resulting scope in review output.
- [Multiple verification commands exist for different scopes] → Prefer the repository's documented command for the affected project/change; if the scope cannot be resolved from repository guidance, stop for an Admiral decision.
- [Prompt-contract tests can overfit to exact wording] → Assert the absence of known fixed paths/commands and the presence of discovery behavior, rather than matching one prescribed prose string.

## Migration Plan

No data migration is required. Update the Academy order templates and their prompt-contract tests together. Existing in-flight tasks continue under the order version they already received; newly dispatched tasks use the repository-discovery behavior. Roll back by reverting the template and contract-test changes if they cause dispatch failures.

## Open Questions

None. The required behavior and fallback for ambiguous repository metadata are defined by the specs.
