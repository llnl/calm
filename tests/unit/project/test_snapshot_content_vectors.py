"""Verify original v1 snapshot IDs independently of live calculations."""

from __future__ import annotations

import json
from contextlib import contextmanager
from pathlib import Path

import pytest

pytest.importorskip("sqlalchemy")

from calm.project.storage.store import StoredSnapshot, _normalize


# The envelopes are the exact inputs behind the original passing assertions
# listed in the fixture. The live suites still compute and check those cases.
FIXTURE = Path(__file__).resolve().parents[2] / "fixtures/project/snapshot-content-v1.json"
VECTORS = json.loads(FIXTURE.read_text(encoding="utf-8"))["vectors"]


@contextmanager
def replay_archived_interface_images():
    """Build fixture inputs with the exact in-plane images used before snapping."""
    import numpy as np

    from calm.structure import ase_adapter

    def wrap_archived(atoms, *, clamp_z):
        # These vectors use the fully periodic two-contact build. Reproduce
        # its original modulo-only placement, including floating-point 1.0.
        assert not clamp_z and np.all(atoms.pbc)
        scaled = atoms.get_scaled_positions(wrap=False)
        scaled[:, :2] = np.mod(scaled[:, :2], 1.0)
        atoms.set_scaled_positions(scaled)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(ase_adapter, "wrap_interface_coordinates", wrap_archived)
        yield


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
