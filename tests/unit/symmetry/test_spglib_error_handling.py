"""The same scientific outcomes apply to both spglib failure modes."""

import numpy as np
import pytest


@pytest.fixture
def crystal_pair(monkeypatch):
    ase = pytest.importorskip("ase")
    pytest.importorskip("spglib")
    monkeypatch.setenv("SPGLIB_OLD_ERROR_HANDLING", "False")
    cell = np.eye(3) * 3.6
    valid = ase.Atoms("Cu", scaled_positions=[[0, 0, 0]], cell=cell, pbc=True)
    overlap = ase.Atoms("Cu2", scaled_positions=[[0, 0, 0]] * 2, cell=cell, pbc=True)
    return valid, overlap


def test_valid_cubic_crystal_and_failed_bulk_symmetry(crystal_pair):
    from calm.symmetry.spglib_adapter import get_spacegroup, get_standardized_cell_data

    valid, overlap = crystal_pair
    standardized = get_standardized_cell_data(valid)
    assert get_spacegroup(valid) == "Pm-3m (221)"
    assert len(standardized.conventional) == len(standardized.primitive) == 1
    np.testing.assert_allclose(standardized.conventional.cell.array, valid.cell.array)
    with pytest.raises(ValueError, match="could not determine a symmetry dataset"):
        get_standardized_cell_data(overlap)
    with pytest.raises(ValueError, match="could not determine a space group"):
        get_spacegroup(overlap)


def test_surface_symmetry_fails_closed(crystal_pair):
    from calm.exceptions import SurfaceSymmetryDiscoveryError
    from calm.symmetry.surface_resolver import resolve_surface_pointgroup_2d

    valid, overlap = crystal_pair
    assert len(resolve_surface_pointgroup_2d(valid).operations) == 8
    with pytest.raises(SurfaceSymmetryDiscoveryError) as caught:
        resolve_surface_pointgroup_2d(overlap)
    assert caught.value.provenance.status == "failed"
    assert caught.value.provenance.operation_count == 0
    assert caught.value.provenance.failure_type == "ValueError"


def test_fingerprint_keeps_optional_spacegroup_metadata(crystal_pair):
    from calm.bulk.fingerprinting import atoms_fingerprint_to_dict

    valid, overlap = crystal_pair
    _, metadata = atoms_fingerprint_to_dict(valid)
    assert metadata["spacegroup"] == {"number": 221, "international": "Pm-3m"}
    fingerprint, metadata = atoms_fingerprint_to_dict(overlap)
    assert fingerprint["numbers"] == [29, 29]
    assert metadata["spacegroup"] is None
