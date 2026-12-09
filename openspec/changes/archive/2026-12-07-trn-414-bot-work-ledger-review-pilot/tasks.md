# Tasks

## 1. Prepare the bounded review

- [x] 1.1 Use the parity-qualified TRN-411 Bot to verify ledger support, record gateway/backend versions and seed the same revision as a retained-review control.
- [x] 1.2 Define two benign worker checks with explicit acceptance criteria, evidence and a way to exercise missing evidence or interruption.

## 2. Compare review execution and recovery

- [x] 2.1 Run the pilot and control. Verify one retained task owns the lifecycle, worker evidence stays within the assignment, and Raven remains responsible for the existing review handoff. Verify the dashboard exposes each worker's status, evidence and acceptance outcome without treating a mere completion claim as acceptance.
- [x] 2.2 Exercise retained pickup, continuation, cancellation, gateway restart and cold wake without changing standard Captain or OpenSpec behavior.
- [x] 2.3 Record the operator-visible result, lifecycle gaps and go/no-go criteria. Return the pilot to baseline review if native ledger support or continuity is insufficient.
