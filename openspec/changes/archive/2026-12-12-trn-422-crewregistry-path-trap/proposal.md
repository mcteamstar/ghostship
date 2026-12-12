# Proposal

## Why

`CrewRegistry.__enter__` calls the global `_load_registry()` and `__exit__` calls
the global `_save_registry()` — both using the module-level `REGISTRY_PATH` —
silently ignoring the `path` argument passed to the constructor. The instance methods
`_load()` and `_save()` exist and use `self._path` correctly, but the context manager
never calls them. Any caller that constructs `CrewRegistry(path=some_path)` and uses
it as a context manager silently reads and writes the global registry instead of the
intended path. This is a live bug in the test isolation layer (which creates
`CrewRegistry` with a tmp-path) and would affect any future operator who tries to
use the class for per-instance isolation.

## What Changes

- Fix `CrewRegistry.__enter__` to call `self._load()` instead of `_load_registry()`
- Fix `CrewRegistry.__exit__` to call `self._save(self._reg)` instead of
  `_save_registry(self._reg)`
- Add a unit test asserting that a `CrewRegistry(path=tmp)` context manager reads
  and writes only `tmp`, not `REGISTRY_PATH`

## Capabilities

### New Capabilities
_None._

### Modified Capabilities
- `registry/durability` — the registry's durability and isolation guarantees now
  correctly apply to the instance path, not silently to the global one

## Impact

- `transport/registry.py` — two-line fix in `__enter__`/`__exit__`
- `tests/unit/test_registry.py` — new isolation test
