# Tasks

## 1. Documentation and cleanup *(already done on release/0.15.1)*

- [x] 1.1 Add "Kiro v3 (Powers) — preferred path" section to `.claude-plugin/PACKAGING.md` documenting `kiro-cli powers install <path>`, the named-instance pattern, and the localhost/stdio-only constraint for Powers. Verify: section is present and accurate.
- [x] 1.2 Remove the committed `.kiro/skills/` symlinks (`ghostship-admin`, `ghostship-capability`, `ghostship-command`) from the repo. Verify: `git ls-files .kiro/` shows nothing.

## 2. Verification

- [x] 2.1 Confirm the corsair Power at `~/.kiro/powers/installed/corsair/` serves the three skills correctly with the current plugin structure. Run `kiro-cli powers install /path/to/ghostship/.claude-plugin` and verify the installed `ghostship` power contains the correct `plugin.json`, `mcp.json`, and all three skill `SKILL.md` files. Uninstall after.
- [x] 2.2 Check for any remaining `.kiro/` and `.claude/` tracked files in the repo. Remove tracked symlinks (`git rm -r`) and untracked empty dirs (`rm -rf`). Verify: `git ls-files .kiro/ .claude/` shows nothing.

## Workflow follow-up

- Once verified, archive this change.
