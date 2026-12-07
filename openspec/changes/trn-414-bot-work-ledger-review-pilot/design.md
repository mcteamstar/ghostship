# Design

## Context

Captain's Indy coordinates independent review tracks through retained runs and mail. KiroCrew's ledger is aimed at worker items, evidence and acceptance inside a conductor. TRN-383 observed a force-stop/resume gap.

## Goals / Non-Goals

Test whether a bounded native ledger improves reviewer visibility and recovery. Fleet orchestration, production Indy changes and replacing the retained-task API are outside the pilot.

## Decisions

1. Use a disposable parity-qualified Bot from TRN-411. Run a benign seeded review with two checks and explicit acceptance criteria. Compare with a normal retained Banshee review on the same revision and backend.
2. Verify the installed version's ledger support for the selected Bot and backend. Use one Ghostship retained task as the lifecycle owner. Associate each ledger item with its worker, status and evidence inside that one review. Keep each Indy assignment independent and let Raven consolidate its handoff through the existing workflow. A harness that requires a separate conductor session cannot meet this pilot's lifecycle contract. Exercise a successful check, missing evidence, and an interrupted worker.
3. Check restart and cold wake, retained task pickup, continuation and cancellation. Keep Captain as the sole outer orchestrator and the ledger out of crew scheduling and preserve existing OpenSpec state and review handoff semantics. Record native limitations and roll back to baseline review when parity fails.

## Risks / Trade-offs

Ledger support may depend on the conductor mode or harness. Do not broaden abilities or fabricate accepted work to make the trial pass. TRN-413 is independent after the relevant parity gate.
