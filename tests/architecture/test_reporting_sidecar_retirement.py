"""Guard complete retirement of the automatic public reporting sidecar."""

from __future__ import annotations

import inspect
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_public_contract_has_no_sidecar_export_or_schema() -> None:
    contract = json.loads(
        (ROOT / "engineering" / "architecture" / "current-public-contract.json").read_text(
            encoding="utf-8"
        )
    )
    exports = {row["name"] for row in contract["exports"]}
    assert "UnsupportedPublicSidecarSchemaError" not in exports
    persistence = contract["persistence"]
    assert persistence["database_schema_version"] == "calm.snapshot_project.v1"
    assert "public_sidecar_schema_version" not in persistence
    assert all("sidecar" not in key for key in persistence)
