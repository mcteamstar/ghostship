# Tasks

## 1. Update architecture and configuration docs

- [x] 1.1 Update `docs/architecture.md`: replace KiroCrew version (`0.14.3` → `0.15.0`),
  index digest (`81581a6f...` → `61f623458...`), mail stack (`mailutils`/`msmtp-mta`
  → `s-nail`/`hostname`), Codex patch version note (`0.14.3` → `0.15.0`).
  Verify: `grep -n "0\.14\.3\|81581a6f\|mailutils\|msmtp" docs/architecture.md` returns nothing.

- [x] 1.2 Update `docs/configuration.md`: replace `KC_BASE_IMAGE` default digest
  and version note (×2 — the table row and the paragraph below), `images.agents_ref`
  description (`unset, uses 'main'` → `unset, uses 'v2.0.0'`), Containerfile apt-get
  example → dnf, Playwright MCP example (`/usr/bin/chromium` +
  `PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD` → `--browser chromium` + `PLAYWRIGHT_BROWSERS_PATH=/opt/playwright`),
  trailing description paragraph about Debian Chromium.
  Verify: `grep -n "0\.14\.3\|81581a6f\|apt-get\|PLAYWRIGHT_SKIP\|usr/bin/chromium\|tracks main" docs/configuration.md` returns nothing.

- [x] 1.3 Update `academy/mcp/README.md`: same Playwright example update as 1.2.
  Verify: `grep -n "usr/bin/chromium\|PLAYWRIGHT_SKIP" academy/mcp/README.md` returns nothing.

## 2. Fix dependency_check.py for AL2023

- [x] 2.1 Add `dnf install` parsing to `scripts/dependency_check.py` alongside the
  existing `apt-get install` regex (line 97). The dnf pattern covers
  `dnf install -y`, `dnf install --nodocs`, and `RUN dnf install` forms.
  Verify: add a test Containerfile snippet with a `dnf install` block to the
  existing test fixture and confirm `dependency_check.py check` reports it.

## 3. Refresh dependencies.yaml

- [x] 3.1 Update `dependencies.yaml` component entries: kirocrew-image to 0.15.0 /
  `sha256:61f623458...`, kiro-cli to 2.37.1 (unchanged but refresh review date),
  shared-agent-assets policy note (`tracks main` → `pinned v2.0.0`).
  Update `next_review` dates for all 32 overdue entries to today + 30 days.
  Verify: `python3 scripts/dependency_check.py validate` exits 0.

- [x] 3.2 Sync `docs/dependencies.md` with the updated inventory: shared-agent-assets
  note (`tracks main` -> pinned `v2.0.0`) and the package-group note (APT -> APT and DNF).
  Verify: `grep -n "tracks the maintainer-controlled\|^- APT package groups" docs/dependencies.md` returns nothing.

## Workflow follow-up

- Archive this change once all tasks are verified.
