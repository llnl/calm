"""Unpadded finite cuts retain their stacking and build two periodic contacts."""

import numpy as np
import pytest

import calm


@pytest.mark.parametrize("layers", [1, 2, 3, 4])
def test_cu_111_keeps_fcc_stacking_and_normal_repeat(layers):
    copper = calm.tutorial_structure("cu")
    a = copper.cell[0, 0]
    spacing = a / np.sqrt(3)
    surface = calm.generate_surfaces(copper, miller=(1, 1, 1), layers=layers, vacuum=0).one()
    slab = surface.to_ase()
    np.testing.assert_allclose(slab.cell[2], [0, 0, layers * spacing], atol=1e-11, rtol=0)
    assert surface.vacuum_per_side == 0.0
    assert surface.vacuum == pytest.approx(spacing, abs=1e-11)
    order = np.argsort(slab.positions[:, 2])
    np.testing.assert_allclose(
        slab.positions[order, 2], (np.arange(layers) + 0.5) * spacing, atol=1e-11, rtol=0
    )
    # Adjacent layers occupy different hollows. Shearing the atoms to
    # straighten c would change their lateral offset.
    slab.pbc = (True, True, False)
    for lower, upper in zip(order[:-1], order[1:], strict=True):
        offset = slab.get_distance(lower, upper, mic=True, vector=True)
        assert np.linalg.norm(offset[:2]) == pytest.approx(a / np.sqrt(6), abs=1e-11)
    # ABC stacking returns to the first hollow after three steps, not two.
    for step, lateral in ((2, a / np.sqrt(6)), (3, 0.0)):
        if layers > step:
            offset = slab.get_distance(order[0], order[step], mic=True, vector=True)
            assert np.linalg.norm(offset[:2]) == pytest.approx(lateral, abs=1e-11)


@pytest.mark.parametrize(
    "miller", [(1, 1, 1), (1, -1, 1), (2, 1, 0), (2, 1, 1), (3, 1, 1), (1, 0, 0)]
)
def test_zero_vacuum_cu_ni_builds_both_contacts(miller):
    surfaces = [
        calm.generate_surfaces(calm.tutorial_structure(key), miller=miller, layers=2, vacuum=0).one()
        for key in ("cu", "ni")
    ]
    search = calm.search_interfaces(
        *surfaces, max_principal_strain=0.07, max_supercell_index=3, max_atoms=200, max_candidates=6
    )
    gaps = {"periodic_gap": 2.1} if miller == (1, -1, 1) else {}
    interface = search.best.build(alpha=0.5, gap=2.4, translation=(0.2, 0.35), **gaps)
    for source in (*surfaces, interface):
        atoms = source.to_ase()
        a, b, c = atoms.cell
        assert np.all(atoms.pbc)
        assert np.cross(a, b) @ c > 0
        np.testing.assert_allclose([a @ c, b @ c], 0.0, atol=1e-11)

    atoms = interface.to_ase()
    cu = atoms.positions[atoms.numbers == 29, 2]
    ni = atoms.positions[atoms.numbers == 28, 2]
    assert ni.min() - cu.max() == pytest.approx(2.4, abs=1e-11)
    across_boundary = cu.min() + atoms.cell[2, 2] - ni.max()
    assert across_boundary == pytest.approx(gaps.get("periodic_gap", 2.4), abs=1e-11)


@pytest.mark.parametrize("vacuum", [0.0, 1e-6, 10.0])
@pytest.mark.parametrize("layers", [1, 2])
def test_cu_111_matching_preserves_the_two_faces(vacuum, layers):
    from calm.interface.matching._surface_symmetry import resolve_surface_pointgroup_2d

    surface = calm.generate_surfaces(
        calm.tutorial_structure("cu"), miller=(1, 1, 1), layers=layers, vacuum=vacuum
    ).one()
    slab = surface.to_ase()
    original = slab.copy()
    group = resolve_surface_pointgroup_2d(slab)
    np.testing.assert_array_equal(slab.cell.array, original.cell.array)
    np.testing.assert_array_equal(slab.positions, original.positions)
    # A single triangular layer admits six rotations and six mirrors.
    # In a bilayer, a 180° turn would require swapping layers through c.
    assert len(group.operations) == (12 if layers == 1 else 6)
    assert any(np.array_equal(op, -np.eye(2)) for op in group.operations) == (layers == 1)
