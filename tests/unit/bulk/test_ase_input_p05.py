"""Independent Cu and LiF controls for ASE frames and site properties."""

from __future__ import annotations

import numpy as np
import pytest
from ase.build import bulk
from ase.constraints import FixAtoms, FixBondLength
from ase.calculators.emt import EMT

import calm


def annotated():
    atoms = calm.tutorial_structure("cu")
    atoms.set_tags([10, 11, 12, 13])
    atoms.new_array("site_weight", np.array([1.25, 0, 1.1, 3.5], dtype=np.float32))
    atoms.info["experiment"] = {"sample": [1, None, "original", True]}
    atoms.set_constraint(FixAtoms(indices=[2, 0]))
    atoms.calc = EMT()
    return atoms


def test_original_and_exports_are_detached():
    atoms = annotated()
    material = calm.Material.from_ase(atoms)
    assert atoms.calc is not None
    for value in (atoms, material.to_ase()):
        value.positions[0] = 99
        value.set_tags([0] * 4)
        value.info["experiment"]["sample"].append("changed")
        value.arrays["site_weight"][2] = 9
        value.constraints[0].index[0] = 1
    result = material.to_ase()
    expected = annotated()
    assert result.calc is None and result.info == expected.info
    assert result.constraints[0].get_indices().tolist() == [2, 0]
    for name in expected.arrays:
        assert result.arrays[name].dtype == expected.arrays[name].dtype
        np.testing.assert_array_equal(result.arrays[name], expected.arrays[name])
    exported = material.conventional_atoms()
    np.testing.assert_array_equal(exported.get_tags(), expected.get_tags())
    assert set(exported.constraints[0].get_indices()) == {2, 0}
    exported.info.clear()
    assert material.conventional_atoms().info


def test_reordered_and_rotated_conventional_cell():
    atoms = calm.tutorial_structure("lif")[[7, 0, 2, 4, 3, 5, 1, 6]]
    atoms.set_tags(np.arange(len(atoms)) + 10)
    atoms.set_constraint(FixAtoms(indices=[3, 6]))
    atoms.rotate(31, "z", rotate_cell=True)
    atoms.positions += atoms.cell.array[0]
    mat = calm.Material.from_ase(atoms)
    cell = mat.conventional_atoms()
    assert np.linalg.det(cell.cell.array) > 0
    np.testing.assert_array_equal(mat.to_ase().cell.array, atoms.cell.array)
    # In this cubic example the standardized lattice aligns its first
    # vector with x. Match the physical positions after undoing the rotation.
    unrotated = atoms.copy()
    unrotated.rotate(-31, "z", rotate_cell=True)
    indices = []
    for row in cell.positions:
        delta = (unrotated.positions - row) @ np.linalg.inv(cell.cell.array)
        matches = np.flatnonzero(np.linalg.norm(delta - np.rint(delta), axis=1) < 1e-8)
        assert len(matches) == 1
        indices.append(int(matches[0]))
    np.testing.assert_array_equal(cell.get_tags(), atoms.get_tags()[indices])
    assert cell.constraints[0].get_indices().tolist() == [
        i for i, x in enumerate(indices) if x in (3, 6)
    ]
    assert mat.standardization["property_transfer"]["conventional"] == [
        [i] for i in indices
    ]
    with pytest.raises(ValueError, match="Ambiguous.*tags.*original_only"):
        mat.primitive_atoms()


def test_replication_and_reduction():
    atoms = bulk("Cu", "fcc", a=3.61)
    atoms.set_tags([7])
    atoms.set_constraint(FixAtoms(indices=[0]))
    mat = calm.Material.from_ase(atoms)
    conventional = mat.conventional_atoms()
    assert conventional.get_tags().tolist() == [7] * 4
    assert conventional.constraints[0].get_indices().tolist() == list(range(4))
    assert mat.standardization["property_transfer"]["conventional"] == [[0]] * 4
    repeated = conventional.repeat((2, 1, 1))
    reduced = calm.Material.from_ase(repeated).primitive_atoms()
    assert reduced.get_tags().tolist() == [7]
    assert reduced.constraints[0].get_indices().tolist() == [0]
    assert reduced.get_volume() == pytest.approx(3.61**3 / 4)
    repeated.set_constraint(FixAtoms(indices=[0]))
    with pytest.raises(ValueError, match="Ambiguous FixAtoms.*original_only"):
        calm.Material.from_ase(repeated).primitive_atoms()


def test_explicit_original_only_preserves_bulk_at_ordered_interface():
    cu = annotated()
    mat = calm.Material.from_ase(cu)
    with pytest.raises(ValueError, match="Slab.*original_only"):
        calm.generate_surfaces(mat, miller=(1, 0, 0), layers=2)
    source = calm.Material.from_ase(cu, property_policy="original_only")
    assert source.standardization["property_transfer"] == {"policy": "original_only"}
    assert not source.primitive_atoms().constraints
    assert "tags" not in source.conventional_atoms().arrays
    a = calm.generate_surfaces(source, miller=(1, 0, 0), layers=2).one()
    b = calm.generate_surfaces(
        calm.tutorial_structure("ni"), miller=(1, 0, 0), layers=2
    ).one()
    built = calm.search_interfaces(a, b, max_supercell_index=1).best.build()
    np.testing.assert_array_equal(
        built.surface_a.material.to_ase().get_tags(), cu.get_tags()
    )
    atoms = built.to_ase()
    assert np.all(atoms.numbers[list(built.side_a_indices)] == 29)
    assert np.all(atoms.numbers[list(built.side_b_indices)] == 28)


def test_unsupported_state_and_vector_ambiguity():
    atoms = annotated()
    atoms.info["sample"] = {"broken": [float("nan")]}
    with pytest.raises(ValueError, match="sample.*broken"):
        calm.Material.from_ase(atoms)
    atoms.info.clear()
    atoms.info["loop"] = atoms.info
    with pytest.raises(ValueError, match="acyclic"):
        calm.Material.from_ase(atoms)
    atoms.info.clear()
    atoms.set_constraint(FixBondLength(0, 1))
    with pytest.raises(ValueError, match="FixBondLengths"):
        calm.Material.from_ase(atoms, property_policy="original_only")
    atoms.set_constraint()
    atoms.new_array("objects", np.array([object()] * len(atoms), dtype=object))
    with pytest.raises(ValueError, match="objects"):
        calm.Material.from_ase(atoms)
    atoms.set_array("objects", None)
    atoms.set_momenta(np.ones((len(atoms), 3)))
    snapshot = calm.Material.from_ase(atoms)
    np.testing.assert_array_equal(snapshot.to_ase().get_momenta(), atoms.get_momenta())
    with pytest.raises(ValueError, match="rotate.*momenta"):
        snapshot.conventional_atoms()


def test_skewed_nonzero_origin_and_separate_constraint_groups():
    from ase import Atoms

    atoms = Atoms(
        "Si2",
        scaled_positions=[[0.31, 0.22, 0.411], [0.67, 0.03, 0.32]],
        cell=[[3.1, 0.4, 0.3], [0.8, 4.1, 0.9], [0.3, 0.21, 5.4]],
        pbc=True,
    )
    atoms.set_tags([4, 9])
    atoms.set_constraint([FixAtoms(indices=[1]), FixAtoms(indices=[0])])
    mat = calm.Material.from_ase(atoms)
    transform = mat.standardization
    assert np.linalg.norm(transform["origin_shift_standardized_frac"]) > 0.1
    original = atoms.get_scaled_positions()
    # This triclinic cell has a single change of Cartesian orientation and
    # an inversion center halfway between these sites, with no site reduction.
    expected = (original - original.mean(axis=0)) % 1.0
    for cell in (mat.conventional_atoms(), mat.primitive_atoms()):
        positions = cell.get_scaled_positions()
        for src, tag in enumerate((4, 9)):
            (index,) = np.flatnonzero(cell.get_tags() == tag)
            delta = positions[index] - expected[src]
            np.testing.assert_allclose(delta - np.rint(delta), 0, atol=1e-12)
            assert cell.constraints[1 - src].get_indices().tolist() == [index]
