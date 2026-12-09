# Design

## Context

A legacy migration can overwrite a fresh default credential. A login failure after container creation can strand the container.

## Goals / Non-Goals

Resolve the verified TRN-402 findings within the scope of protect credential migration and clean up failed login containers. Keep unrelated Indy findings in their own tickets.

## Decisions

Enforce no-clobber in CredentialStore across read-triggered migration and writes. Preserve corrupt-file recovery and named-profile isolation. Track container ownership from creation rather than only after successful start. Keep named Kiro and signature work in regression coverage.

## Risks / Trade-offs

Verify the existing behavior at the affected boundary and keep unrelated callers compatible.
