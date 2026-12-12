"""Helpers for driving the real registry file in unit tests (TRN-422).

``CrewRegistry.__enter__``/``__exit__`` now read and write the instance path
(the conftest-patched ``REGISTRY_PATH``, per-test tmp dir) instead of the
module-level ``_load_registry``/``_save_registry`` functions. Tests therefore
seed the registry file directly and assert against a read-through view rather
than mocking the load/save seam.
"""

from __future__ import annotations

import json
from collections.abc import MutableMapping
from typing import Any


def read_registry(reg_mod) -> dict:
    """Return the current on-disk registry dict (empty when absent)."""
    path = reg_mod.REGISTRY_PATH
    if not path.exists():
        return {"crews": {}}
    return json.loads(path.read_text())


def seed_registry(reg_mod, crews: dict[str, Any]) -> "FileBackedCrews":
    """Write *crews* to the registry file and return a live view of it."""
    path = reg_mod.REGISTRY_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"crews": crews}))
    return FileBackedCrews(reg_mod)


class FileBackedCrews(MutableMapping):
    """Dict-like read-through view of the crews map in the registry file.

    Reads always reflect the latest on-disk state (the registry is reloaded
    from disk on every ``with registry:`` enter), and ``__setitem__`` /
    ``__delitem__`` persist immediately so tests can simulate concurrent
    writers.
    """

    def __init__(self, reg_mod) -> None:
        self._reg_mod = reg_mod

    def _crews(self) -> dict[str, Any]:
        return read_registry(self._reg_mod).get("crews", {})

    def _write(self, crews: dict[str, Any]) -> None:
        path = self._reg_mod.REGISTRY_PATH
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"crews": crews}))

    def __getitem__(self, key: str) -> Any:
        return _PersistingEntry(self, key, self._crews()[key])

    def __setitem__(self, key: str, value: Any) -> None:
        crews = self._crews()
        crews[key] = value
        self._write(crews)

    def __delitem__(self, key: str) -> None:
        crews = self._crews()
        del crews[key]
        self._write(crews)

    def __iter__(self):
        return iter(self._crews())

    def __len__(self) -> int:
        return len(self._crews())

    def __contains__(self, key: object) -> bool:
        return key in self._crews()


class _PersistingEntry(dict):
    """Dict view of one crew entry that persists nested mutations to disk.

    Mirrors the old mocked-backing semantics where ``crews[cid]["key"] = val``
    mutated the live registry entry in place.
    """

    def __init__(self, view: "FileBackedCrews", crew_id: str, data: dict) -> None:
        super().__init__(data)
        self._view = view
        self._crew_id = crew_id

    def _flush(self) -> None:
        crews = self._view._crews()
        crews[self._crew_id] = dict(self)
        self._view._write(crews)

    def __setitem__(self, key, value) -> None:
        super().__setitem__(key, value)
        self._flush()

    def __delitem__(self, key) -> None:
        super().__delitem__(key)
        self._flush()

    def update(self, *args, **kwargs) -> None:
        super().update(*args, **kwargs)
        self._flush()

    def pop(self, key, *default):
        result = super().pop(key, *default)
        self._flush()
        return result

    def setdefault(self, key, default=None):
        result = super().setdefault(key, default)
        self._flush()
        return result

    def clear(self) -> None:
        super().clear()
        self._flush()
