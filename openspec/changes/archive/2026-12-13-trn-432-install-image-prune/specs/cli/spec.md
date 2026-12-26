# cli Spec Delta

## ADDED Requirements

### Requirement: --prune flag on install and upgrade

`ghostship install` and `ghostship upgrade` SHALL accept `--prune` and forward
it to `bin/install.sh` unchanged. The flag SHALL appear in the help text for
both subcommands. `cmd_upgrade` SHALL NOT consume it — it falls through in
`install_args` and reaches `install_main.py` naturally.

#### Scenario: Flag forwarded by upgrade

- **GIVEN** the operator runs `ghostship upgrade --prune`
- **THEN** `--prune` is included in the args forwarded to `bin/install.sh`
- **AND** `cmd_upgrade` does not consume or strip it

#### Scenario: Flag documented in help

- **GIVEN** the operator runs `ghostship upgrade --help` or `ghostship install --help`
- **THEN** `--prune` appears in the output with a description of its effect
