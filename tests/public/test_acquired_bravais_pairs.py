"""Cross-lattice qualification using archived, fully occupied COD CIFs.

Large strain caps here exercise geometric code paths, not plausible interfaces.
"""

from collections import Counter
from itertools import combinations
from math import log, radians, sin, sqrt
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("ase")
pytest.importorskip("spglib")

from ase.io import read

import calm
from calm.slab.oriented.termination_identity import StackingOrderExhausted

CIFS = Path(__file__).resolve().parents[1] / "fixtures" / "material" / "bravais"
TOL = 2e-7  # Å, Å² or dimensionless numerical agreement for these small models

# Surface areas from the published conventional parameters and in-plane
# centering, not saved CALM outputs. The Miller axes are CALM's standardized
# conventional axes; in particular the brookite axes are permuted from CIF.
CUTS = {
    "si": ((0, 0, 1), 5.4307**2 / 2, 4),  # cF, square
    "fe": ((1, 1, 0), 2.8665**2 / sqrt(2), 2),  # cI, centered rectangular
    "rutile": ((1, 0, 0), 2.95812 * 4.59373, 12),  # tP, rectangular
    "brookite": ((0, 1, 0), 5.145 * 5.447, 48),  # oP, rectangular
    "black-p": ((0, 0, 1), 3.31 * 10.5 / 2, 8),  # oC, centered rectangular
    "quartz": ((0, 0, 1), 4.91239**2 * sqrt(3) / 2, 18),  # hP, hexagonal
    "corundum": (
        (0, 0, 1),
        (2 * 5.12 * sin(radians(55.28 / 2))) ** 2 * sqrt(3) / 2,
        20,
    ),  # hR, hexagonal
    "li2co3": ((0, 1, 0), 8.3593 * 6.1975 * sin(radians(114.83)), 24),  # mC, oblique
    "zno": ((0, 0, 1), 3.2495**2 * sqrt(3) / 2, 8),  # near-hexagonal; see fixture notes
}
SETTINGS = dict(
    max_principal_strain=0.45, max_supercell_index=3, max_atoms=256, max_candidates=1000
)


def _read(name):
    return read(CIFS / f"{name}.cif", format="cif", fractional_occupancies=True)


def _cut(name, raw):
    material = calm.Material.from_ase(raw, property_policy="original_only")
    hkl, expected_area, n_atoms = CUTS[name]
    # Inspect the first enumerated termination by its explicit shift.
    surfaces = calm.generate_surfaces(material, miller=hkl, layers=2)
    slab = surfaces.one(termination_shift=0)
    assert slab.area == pytest.approx(expected_area, abs=TOL, rel=0)
    assert slab.n_atoms == n_atoms
    return slab


@pytest.fixture(scope="module")
def slabs():
    return {name: _cut(name, _read(name)) for name in CUTS}


def _counts(numbers):
    return Counter(map(int, numbers))


def _planes(numbers, heights):
    return tuple(
        _counts(numbers[np.isclose(heights, edge, atol=TOL, rtol=0)])
        for edge in (heights.min(), heights.max())
    )


def _assert_interface(a, b, match):
    # For an exact selected occurrence, the singular values of the map from
    # A's paired vectors to B's paired vectors give the principal log strains.
    # Rigid in-plane gauge rotations do not affect the singular values.
    atom_a, atom_b = a.to_ase(), b.to_ase()
    x = atom_a.cell.array[:2, :2].T @ match.supercell_a
    y = atom_b.cell.array[:2, :2].T @ match.supercell_b
    strain = np.sort(np.log(np.linalg.svd(y @ np.linalg.inv(x), compute_uv=False)))
    np.testing.assert_allclose(
        np.sort(match.principal_strains), strain, rtol=0, atol=TOL
    )
    ia, ib = (
        round(abs(np.linalg.det(m))) for m in (match.supercell_a, match.supercell_b)
    )
    assert (match.k_a, match.k_b) == (ia, ib)
    # Log area is linear along the metric geodesic. Check the off-midpoint
    # as well as the two ends, so an area average cannot pass by construction.
    area_a, area_b = ia * a.area, ib * b.area
    for alpha in (0.0, 0.35, 1.0):
        model = match.build(
            alpha=alpha, gap=2.0, periodic_gap=2.4, translation=(0.23, 0.71)
        )
        atoms = model.to_ase()
        assert atoms.pbc.all() and np.linalg.det(atoms.cell.array) > 0
        normal = np.cross(atoms.cell[0], atoms.cell[1])
        area = np.linalg.norm(normal)
        assert area == pytest.approx(
            area_a ** (1 - alpha) * area_b**alpha, abs=TOL, rel=0
        )
        normal /= area
        z = atoms.positions @ normal
        za, zb = z[model.side_a_indices], z[model.side_b_indices]
        height = atoms.cell[2] @ normal
        np.testing.assert_allclose(
            (zb.min() - za.max(), height + za.min() - zb.max()),
            (2.0, 2.4),
            atol=TOL,
            rtol=0,
        )
        assert sorted((*model.side_a_indices, *model.side_b_indices)) == list(
            range(len(atoms))
        )
        for source, members, heights, repeats in (
            (atom_a, model.side_a_indices, za, ia),
            (atom_b, model.side_b_indices, zb, ib),
        ):
            observed = atoms.numbers[members]
            assert _counts(observed) == Counter(
                {k: v * repeats for k, v in _counts(source.numbers).items()}
            )
            expected = _planes(source.numbers, source.positions[:, 2])
            assert _planes(observed, heights) == tuple(
                Counter({k: v * repeats for k, v in face.items()}) for face in expected
            )


@pytest.mark.filterwarnings(
    "ignore:crystal system 'trigonal' is not interpreted:UserWarning:ase.io.cif"
)
@pytest.mark.parametrize(("left", "right"), list(combinations(CUTS, 2)))
def test_acquired_bulk_pairs_produce_valid_bounded_interfaces(slabs, left, right):
    a, b = slabs[left], slabs[right]
    search = calm.search_interfaces(a, b, **SETTINGS)
    assert search.complete and search.n_admitted == search.n_retained
    if {left, right} in ({"fe", "brookite"}, {"fe", "li2co3"}):
        assert search.n_admitted == 0
        if right == "li2co3":
            # Even the largest allowed Fe repeat is too small in area.
            assert log(b.area / (3 * a.area)) > 2 * SETTINGS["max_principal_strain"]
        return
    assert search.n_admitted > 0
    match = min(search, key=lambda candidate: candidate.max_principal_strain)
    assert match.max_principal_strain <= SETTINGS["max_principal_strain"]
    _assert_interface(a, b, match)


@pytest.mark.filterwarnings(
    "ignore:crystal system 'trigonal' is not interpreted:UserWarning:ase.io.cif"
)
def test_cross_lattice_search_survives_equivalent_bulk_representation(slabs):
    a, b = slabs["rutile"], slabs["quartz"]
    raw = _read("rutile")[::-1]
    # Equivalent bulk with a proper rotation, shifted origin, and a unimodular
    # change of input vectors. The standardized Miller indices are unchanged.
    raw.set_cell(np.array([[1, 1, 0], [0, 1, 0], [0, 0, 1]]) @ raw.cell.array)
    raw.rotate(31, (1, 2, 3), rotate_cell=True)
    raw.translate((0.31, -0.6, 0.13))
    raw.wrap()
    transformed = _cut("rutile", raw)
    orig = calm.search_interfaces(a, b, **SETTINGS)
    moved = calm.search_interfaces(transformed, b, **SETTINGS)
    assert orig.complete and moved.complete

    def signature(search):
        return sorted(
            (c.k_a, c.k_b, *(round(float(e), 8) for e in c.principal_strains))
            for c in search
        )

    assert signature(orig) == signature(moved)


@pytest.mark.parametrize("hkl", [(1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 1)])
def test_acquired_triclinic_albite_reports_unclassified_cut(hkl):
    # Known limit: this archive fixture standardizes correctly, but the
    # current finite normal-repeat search cannot classify these cuts.
    # This is a surface error, not a successful empty interface search.
    material = calm.Material.from_ase(_read("albite"), property_policy="original_only")
    primitive = material.primitive_atoms()
    assert len(primitive) == 26
    assert np.linalg.det(primitive.cell.array) > 0
    with pytest.raises(StackingOrderExhausted, match="max_order=96"):
        calm.generate_surfaces(material, miller=hkl, layers=2)
