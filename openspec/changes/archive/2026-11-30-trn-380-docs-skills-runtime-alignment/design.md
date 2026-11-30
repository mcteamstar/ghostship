# Design

## Context

See `proposal.md` for the drift found in the release/0.14.0 review. Runtime behavior is the source of truth for these edits. TRN-334, TRN-342, TRN-370, and TRN-377 are complete; this change handles only stale text that remains in docs and packaged skills.

## Goals / Non-Goals

**Goals:**
- Make operator documentation and packaged skill instructions agree with current routes, configuration, and available Captain orders.
- Preserve the current generated Compose environment allowlist and describe custom environment injection accurately.
- Keep the changes documentation-only.

**Non-Goals:**
- Add arbitrary environment passthrough or change any runtime config behavior.
- Reopen the completed Radar mailbox, privacy-order, Podman-guidance, or bind-guard work.
- Treat the ambiguous archived `example.ts.net` string as proof of a live infrastructure leak.

## Decisions

1. **Follow deployed routes and current response types.** Update `docs/radar.md` from the current `mail-history` client/server path and `transport/radar-ui` spec. Remove the contradictory old subjects-only endpoint description and keep message-body/attachment exclusion explicit.
2. **Treat generated skills as shipped interfaces.** Compare `ghostship-command` and `ghostship-capability` instructions with `academy/orders/`, `transport/tools.py`, and `transport/academy.py`. Remove unsupported privacy template aliases, list Sweepy, describe `backends.default` as scalar, and make the optional `mcpServers` behavior clear.
3. **Document the environment boundary honestly.** Catalogue `${VAR}` substitution reads the Transport process environment, but generated Compose only passes supported allowlisted values. State that the stock installer has no arbitrary environment passthrough and do not describe an unverified manual override as a supported feature. Document bearer-throttle overrides as process-level settings, not standard installer options.
4. **Correct installation and release pointers at their source.** Clarify that the README documents the apt command but not a dnf command; give accurate guidance for other distributions without inventing an unverified package command. Add the missing `security-scan` release check to `RELEASING.md`; retain its existing `release-gate` guidance and leave the already-correct `machine.images.agents_ref` references unchanged.
5. **Document the mailbox cap with its owning change.** State the 64 MiB per-mailbox stopped-archive ceiling and the unavailable result introduced by TRN-378; do not duplicate implementation details in multiple pages.

## Risks / Trade-offs

- **[A documentation-only correction reveals a missing feature]** → State the current limitation and custom deployment path plainly; do not silently expand generated Compose behavior under this ticket.
- **[Packaged skill and README content drift again]** → Keep examples tied to current order files and config parsing, and review them alongside their source definitions.

## Migration Plan

No runtime migration. Documentation and skill package contents update together in the next Ghostship release.
