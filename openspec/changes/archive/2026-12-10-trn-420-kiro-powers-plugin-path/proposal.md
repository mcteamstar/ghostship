# Proposal

## Why

The ghostship repo committed `.kiro/skills/` symlinks (`ghostship-admin`, `ghostship-capability`, `ghostship-command`) pointing at `.claude-plugin/skills/` as a workspace-discovery approach for older Kiro. Kiro v3 is now the default and supports the Agent Plugins standard natively via Powers — `kiro-cli powers install <path>` installs the MCP connection and all three skills in one step without any in-repo symlinks or manual wiring.

The dual-format plugin package (`.claude-plugin/`) already carries a valid Agent Plugins `plugin.json`, so no new files are needed. The change is documentation and cleanup only.

## What Changes

- Document `kiro-cli powers install /path/to/ghostship/.claude-plugin` as the preferred Kiro onboarding path in `PACKAGING.md`. *(Already landed in commits on `release/0.15.1`.)*
- Note the Powers constraints (discovered through live testing):
  1. Powers can't provide auth headers — the Agent Plugins spec forbids secrets/env refs in `headers`/`env`
  2. Kiro rejects plain HTTP for any non-localhost address at its own layer, regardless of auth — `http://localhost` works, any other HTTP address doesn't, even if the server is reachable
  Together: Powers cover localhost and stdio only. Remote authenticated fleets (carrier, Bearer token over HTTPS) require manual `mcp.json` config.
- Remove the committed `.kiro/skills/` symlinks. *(Already done.)*
- Verify the corsair Power (`~/.kiro/powers/installed/corsair`) serves the skills correctly with the current plugin structure.
- Check whether `.kiro/agents/` (empty directory) or any other `.kiro/` remnants remain tracked and remove them.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None — `skip_specs: true`. Documentation and cleanup only.

## Impact

- `.claude-plugin/PACKAGING.md` — Kiro Powers section added
- `.kiro/skills/` symlinks removed from repo
- No runtime changes; ghostship install and crew launch are unaffected
