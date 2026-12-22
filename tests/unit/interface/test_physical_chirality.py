"""Handedness of a labeled noncoplanar motif is a physical invariant."""

import json

import numpy as np
import pytest
from ase import Atoms
from ase.io import read

import calm
from calm.interface.building._kernel import prepare_interface_atoms


def motif():
    return Atoms("CHON", positions=np.array([1.1, 1.2, 1.2]) + [
        [0, 0, 0], [.9, .12, .04], [.13, .88, .07], [.21, .31, .93],
    ], cell=[4, 5, 7], pbc=True)


def signed_volume(atoms):
    # Species, not row order, define the orientation. Each short edge is
    # inside half the lateral period. Never wrap across the normal gap.
    assert sorted(atoms.symbols) == sorted("CHON")
    points = atoms.positions[[list(atoms.symbols).index(s) for s in "CHON"]]
    frac = (points[1:] - points[0]) @ np.linalg.inv(atoms.cell.array)
    frac[:, :2] -= np.rint(frac[:, :2])
    return np.linalg.det(frac @ atoms.cell.array) / 6


def test_chirality_survives_public_selection_build_and_permuted_poscar(tmp_path):
    expected = .698506 / 6  # scalar triple product of the three input offsets / 6
    surface = calm.generate_surfaces(motif(), miller=(0, 0, 1), layers=1, vacuum=5).one(termination_shift=1)
    assert signed_volume(surface.to_ase()) == pytest.approx(expected, abs=1e-10)
    matches = calm.search_interfaces(surface, surface, settings=calm.SearchSettings(
        max_supercell_index=1, max_principal_strain=.01, surface_symmetry_mode="identity_only",
    ))
    assert len(matches) == 2
    for i, candidate in enumerate(matches):
        for rotation in (candidate.rotation_a, candidate.rotation_b):
            assert np.linalg.det(rotation) == pytest.approx(1, abs=1e-12)
        built = candidate.build(gap=1.5, translation=(.83, .74))
        path, sidecar = calm.export(built, tmp_path / f"{i}.vasp", metadata="json")
        perm = json.loads(sidecar.read_text())["members"][0]["output_to_source"]
        assert sorted(perm) == list(range(8)) and perm != list(range(8))
        replay = read(path)[np.argsort(perm)]
        for structure in (built.to_ase(), replay):
            for side in (built.side_a_indices, built.side_b_indices):
                assert signed_volume(structure[side]) == pytest.approx(expected, abs=1e-10)


@pytest.mark.parametrize("side", ["A", "B"])
def test_signed_basis_cannot_cancel_an_improper_physical_rotation(side):
    mirror = np.diag([-1, 1, 1])
    atoms = motif()
    paired = {f"N_{s}3": np.eye(3, dtype=int) for s in "AB"}
    paired.update({f"R_{s}3": np.eye(3) for s in "AB"})
    paired[f"N_{side}3"] = mirror
    paired[f"R_{side}3"] = mirror.astype(float)
    with pytest.raises(ValueError, match="proper rotation"):
        prepare_interface_atoms(atoms, atoms, **paired, F_A=np.eye(3), F_B=np.eye(3), z_padding=2.)
