# Proposal

## Why

The 0.15.1 release migrated the crew base image from Debian/KiroCrew 0.14.3 to
Amazon Linux 2023/KiroCrew 0.15.0, pinned `.agents` to v2.0.0, and switched the
Playwright MCP configuration. The docs were not updated at the time and now contain
ten stale references that will mislead operators building custom images or configuring
crews. `dependency_check.py` only parses `apt-get install` lines and silently
under-reports OS packages post-migration. `dependencies.yaml` still records the
pre-migration component versions.

## What Changes

- **`docs/architecture.md`** — update KiroCrew version (`0.14.3` → `0.15.0`),
  index digest (`81581a6f...` → `61f623458...`), mail stack (`mailutils`/`msmtp-mta`
  → `s-nail`/`hostname`), Codex patch version note
- **`docs/configuration.md`** — update `KC_BASE_IMAGE` default digest and version
  note (×2), `images.agents_ref` default (`main` → `v2.0.0`), Containerfile example
  (`apt-get` → `dnf`), Playwright MCP example (`/usr/bin/chromium` +
  `PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD` → `--browser chromium` +
  `PLAYWRIGHT_BROWSERS_PATH=/opt/playwright`)
- **`academy/mcp/README.md`** — same Playwright example update
- **`scripts/dependency_check.py`** — add `dnf install` parsing alongside the
  existing `apt-get install` parser so OS-package inventory is complete on AL2023
- **`docs/dependencies.md`** / **`dependencies.yaml`** — update kirocrew-image and
  kiro-cli component entries to 0.15.0/2.37.1; update shared-agent-assets policy
  note (`tracks main` → pinned `v2.0.0`); clear the 32 overdue component reviews

## Capabilities

### New Capabilities
_None — documentation and tooling update only. `skip_specs: true`._

### Modified Capabilities
_None._

## Impact

- `docs/architecture.md`, `docs/configuration.md`, `academy/mcp/README.md` — text updates only
- `scripts/dependency_check.py` — extend OS-package parser to cover dnf
- `docs/dependencies.md`, `dependencies.yaml` — version and review-date updates
