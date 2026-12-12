"""Unit tests for transport/registry.py — CrewRegistry instance-path isolation.

Covers the TRN-422 regression: CrewRegistry(path=tmp) used as a context
manager must read and write only its instance path, never the module-level
REGISTRY_PATH.
"""

from __future__ import annotations

import json
from pathlib import Path


def test_context_manager_reads_and_writes_only_instance_path(tmp_path: Path) -> None:
    """A CrewRegistry(path=isolated) context manager never touches REGISTRY_PATH."""
    from transport import registry as reg_mod
    from transport.registry import CrewRegistry

    isolated_path = tmp_path / "isolated.json"
    global_path = reg_mod.REGISTRY_PATH

    isolated_path.write_text(json.dumps({"crews": {
        "isocrew": {
            "container": "gs-isocrew",
            "image": "localhost/spec-ops:latest",
            "status": "stopped",
        },
    }}))

    registry = CrewRegistry(path=isolated_path)
    with registry:
        crew = registry.get("isocrew")
        assert crew is not None, "crew seeded in the isolated file must be visible"
        assert crew.status == "stopped"
        crew.status = "running"
        registry.put(crew)

    written = json.loads(isolated_path.read_text())
    assert written["crews"]["isocrew"]["status"] == "running", \
        "the mutation must be persisted to the instance path"

    assert not global_path.exists(), \
        "REGISTRY_PATH must not be created or written by the context manager"
