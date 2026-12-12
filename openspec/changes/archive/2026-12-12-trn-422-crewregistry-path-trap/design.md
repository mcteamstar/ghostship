# Design

## Context

`CrewRegistry.__enter__` calls `_load_registry()` (uses global `REGISTRY_PATH`).
`CrewRegistry.__exit__` calls `_save_registry()` (also global). The instance
methods `_load()` / `_save()` use `self._path` correctly and have identical
durability semantics. The lock is the shared module-level `_registry_lock` —
unchanged by this fix.

## Decision

Replace `_load_registry()` with `self._load()` in `__enter__` and
`_save_registry(self._reg)` with `self._save(self._reg)` in `__exit__`. No
other callers or lock changes are needed.
