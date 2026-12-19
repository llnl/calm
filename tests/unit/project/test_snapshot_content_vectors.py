"""Verify original v1 snapshot IDs independently of live calculations."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("sqlalchemy")

from calm.project.storage.store import StoredSnapshot, _normalize


# The envelopes are the exact inputs behind the original passing assertions
# listed in the fixture. The live suites still compute and check those cases.
FIXTURE = Path(__file__).resolve().parents[2] / "fixtures/project/snapshot-content-v1.json"
VECTORS = json.loads(FIXTURE.read_text(encoding="utf-8"))["vectors"]


@pytest.mark.parametrize(
    "expected_id, envelope",
    tuple(VECTORS.items()),
    ids=[f"{row['kind']}-{content_id[-10:]}" for content_id, row in VECTORS.items()],
)
def test_snapshot_content_v1_fixed_input(expected_id: str, envelope: dict) -> None:
    dependencies = tuple(tuple(edge) for edge in envelope["dependencies"])
    snapshot = StoredSnapshot(
        kind=envelope["kind"],
        codec_version=envelope["codec_version"],
        scientific_id=envelope["scientific_id"],
        payload=envelope["payload"],
        dependencies=dependencies[::-1],
    )
    payload, normalized_dependencies, content_id = _normalize(snapshot)

    assert content_id == expected_id
    assert payload == envelope["payload"]
    assert normalized_dependencies == dependencies
