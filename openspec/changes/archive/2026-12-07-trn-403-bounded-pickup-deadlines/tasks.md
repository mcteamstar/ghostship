## 1. Implementation and verification

- [x] 1.1 Thread the remaining budget through single, batch and list pickup and their downstream reads.
- [x] 1.2 Exercise slow initial and mid-round I/O, partial results, early mail, and zero-timeout snapshots.
- [x] 1.3 Verify concurrent failing reads share recovery and enrollment while respecting separate deadlines.

## Verification evidence

Regression tests hold wake past the caller's deadline for single, batch, and list pickup and verify that the request returns while wake still owns its work. The batch regression preserves a completed task while a later gateway read stalls. Downstream native timeouts share the caller's deadline, and at most 16 positive-timeout pickup I/O operations can be in flight per Transport process.
