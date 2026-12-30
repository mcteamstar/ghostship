# Spec Delta

## ADDED Requirements

### Requirement: KAS vault installer sets owner-only file modes

The KAS vault installer SHALL set every regular file under `kas/` to mode 0600 and every directory under `kas/` to mode 0700 after extraction, regardless of the modes recorded in the archive. If the installer cannot set these modes, it SHALL remove the partly installed `kas/` directory and refuse the install.

#### Scenario: Archive mode is overridden

- **WHEN** a vault archive records a regular file under `kas/` with mode 0644
- **THEN** the installed file has mode 0600

#### Scenario: Mode enforcement failure removes the vault

- **WHEN** setting a mode on an extracted file fails
- **THEN** the installer removes the partly installed `kas/` directory, exits with status 2, and writes a refusal to stderr

### Requirement: KAS vault installer requires the tarfile data filter

The KAS vault installer SHALL refuse to run on a Python interpreter older than 3.11.4 before it opens the archive or writes any file, because it extracts with the `data` filter.

#### Scenario: Old interpreter refuses before writing

- **WHEN** the installer runs on a Python interpreter older than 3.11.4
- **THEN** it exits with status 2 and writes no files under the data home

#### Scenario: Supported interpreter installs

- **WHEN** the installer runs on Python 3.11.4 or newer with a valid bundle
- **THEN** the bundle is installed and the summary line is printed
