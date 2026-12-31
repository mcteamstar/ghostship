# Spec Delta — crew-lifecycle/memory-retrieval

## REMOVED Requirements

### Requirement: DB seed schema unaffected by vector-similarity upgrade

**Reason:** The requirement mandates the behavior of `seed_kiro_db.py`, which
this change deletes. KiroCrew 0.17.0 removes kiro-cli from the base image, so
there is no kiro-cli SQLite database to seed. The requirement has no subject
after the seed retirement.

**Migration:** Delete with `crews/_base/graduation/seed_kiro_db.py` (task 6.1).
The memory and embedding tables are owned by KiroCrew's own gateway migrations,
as before. Nothing in Ghostship needs to pre-create them.
