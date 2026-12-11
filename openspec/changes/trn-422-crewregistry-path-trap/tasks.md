# Tasks

## 1. Fix the context manager

- [ ] 1.1 In `transport/registry.py` `CrewRegistry.__enter__`, replace
  `self._reg = _load_registry()` with `self._reg = self._load()`.
  In `CrewRegistry.__exit__`, replace `_save_registry(self._reg)` with
  `self._save(self._reg)`.
  Verify: `python3 -m pytest tests/unit/test_registry.py -q` passes.

## 2. Test isolation

- [ ] 2.1 Add a unit test to `tests/unit/test_registry.py` asserting that
  `CrewRegistry(path=tmp_path / "isolated.json")` used as a context manager
  reads and writes only `tmp_path / "isolated.json"` — not `REGISTRY_PATH`.
  Seed a crew in the isolated file, enter the context, assert it's visible;
  assert `REGISTRY_PATH` is untouched.
  Verify: the new test passes and `REGISTRY_PATH` is not created in `tmp_path`.

## 3. Verification

- [ ] 3.1 Run `bash scripts/run.sh --unit` and confirm it passes.

## Workflow follow-up

- Archive this change after verification.
