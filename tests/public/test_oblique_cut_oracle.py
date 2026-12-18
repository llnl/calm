"""S01: independently test finite cleavage before changing termination identity."""

from collections import Counter
from itertools import product
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("ase")
pytest.importorskip("spglib")

from ase import Atoms
from ase.build import bulk as ase_bulk
from ase.io import read
from scipy.optimize import linear_sum_assignment

import calm
from calm.bulk.bulk import Bulk
from calm.slab.oriented._finite_cut import (
    _add_boundary_vacuum,
    _measure_cut,
    _repeated_block,
    _shift_periodic_cut,
)
from calm.slab.oriented.termination_identity import StackingOrderExhausted

ALBITE = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "material"
    / "bravais"
    / "albite.cif"
)
TOL_A = 2e-8
SEAM_TOL = 2e-9


def _bulk(name):
    if name == "albite":
        raw = read(ALBITE, format="cif", fractional_occupancies=True)
    elif name == "skew":
        # Distinct species expose lateral wrapping mistakes even with the same count.
        raw = Atoms(
            "NaAlSiO",
            cell=[[3.0, 0, 0], [0.4, 4.0, 0], [0.41, 0.79, 5.0]],
            scaled_positions=[
                [0, 0, 0],
                [0.2, 0.4, 0.17],
                [0.61, 0.39, 0.4],
                [0.2, 0.3, 0.92],
            ],
            pbc=True,
        )
    elif name == "fcc":
        raw = ase_bulk("Cu", "fcc", a=3.6, cubic=True)
    else:
        raise ValueError(name)
    return raw, Bulk(raw)


def _near_prism_boundary(units, height):
    # Resolve floating-point noise only. The near-seam cases are much farther
    # from the boundary than these tolerances.
    arr = units.copy()
    for axis, end in enumerate((1.0, 1.0, height)):
        arr[np.abs(arr[:, axis]) <= SEAM_TOL, axis] = 0.0
        arr[np.abs(arr[:, axis] - end) <= SEAM_TOL, axis] = end
    return arr


def _enumerated_sites(parent, rotation, planar, extent, origin):
    """Enumerate bulk lattice images inside a Cartesian half-open prism.

    Take corners into parent fractional coordinates to bound the integer
    image box, then use Cartesian z and the in-plane basis to select sites.
    No CALM enumeration, wrapping, or plane membership routine is used.
    """
    prism = np.stack([*planar, [0.0, 0.0, extent]])
    corners = origin + np.array(list(product((0, 1), repeat=3))) @ prism
    rotated_parent = parent.cell.array @ rotation.T
    inv = np.linalg.inv(rotated_parent)
    bbox = corners @ inv
    atom_fractional = parent.get_scaled_positions(wrap=False)
    low = np.ceil(bbox.min(axis=0) - atom_fractional.max(axis=0) - SEAM_TOL).astype(int)
    high = np.floor(bbox.max(axis=0) - atom_fractional.min(axis=0) + SEAM_TOL).astype(
        int
    )
    assert int(np.prod(high - low + 1)) <= 4096, "reference fixture image box grew"
    shift = np.array(
        list(product(*(range(lo, hi + 1) for lo, hi in zip(low, high, strict=True))))
    )
    points = (
        (atom_fractional[None, :, :] + shift[:, None, :]) @ rotated_parent
    ).reshape(-1, 3)
    symbols = np.tile(parent.numbers, len(shift))
    ref = points - origin
    units = np.column_stack((ref[:, :2] @ np.linalg.inv(planar[:, :2]), ref[:, 2]))
    units = _near_prism_boundary(units, extent)
    take = np.all((units >= 0) & (units < [1, 1, extent]), axis=1)
    return symbols[take], units[take]


def _assert_same_motif(numbers, observed, ref_numbers, reference, planar):
    actual = np.column_stack(
        (observed[:, :2] @ np.linalg.inv(planar[:, :2]), observed[:, 2])
    )
    assert Counter(numbers) == Counter(ref_numbers)
    for species in set(numbers):
        left = actual[numbers == species]
        right = reference[ref_numbers == species]
        delta = left[:, None, :] - right[None, :, :]
        # This tests equality on the torus, not nearest-neighbor distances.
        delta[:, :, :2] -= np.rint(delta[:, :, :2])
        error = np.linalg.norm(delta @ np.vstack([planar, [0, 0, 1]]), axis=2)
        rows, cols = linear_sum_assignment(error)
        assert np.max(error[rows, cols]) <= TOL_A
    np.testing.assert_allclose(
        [actual[:, 2].min(), actual[:, 2].max()],
        [reference[:, 2].min(), reference[:, 2].max()],
        rtol=0,
        atol=TOL_A,
    )


def _independent_frame(bulk, hkl, rotation, cell, layers):
    parent = bulk.prim
    reciprocal = np.linalg.solve(bulk.conv.cell.array, hkl)
    centering = len(bulk.conv) // len(parent)
    m_float = centering * (parent.cell.array @ reciprocal)
    m = np.rint(m_float).astype(int)
    np.testing.assert_allclose(m_float, m, rtol=0, atol=TOL_A)
    m //= np.gcd.reduce(np.abs(m))
    normal = reciprocal / np.linalg.norm(reciprocal)
    d = 1 / np.linalg.norm(np.linalg.solve(parent.cell.array, m))
    np.testing.assert_allclose(rotation.T @ rotation, np.eye(3), rtol=0, atol=TOL_A)
    assert np.linalg.det(rotation) == pytest.approx(1, rel=0, abs=TOL_A)
    np.testing.assert_allclose(rotation @ normal, [0, 0, 1], rtol=0, atol=TOL_A)
    np.testing.assert_allclose(cell[:2, 2], [0, 0], rtol=0, atol=TOL_A)
    assert cell[2, 2] == pytest.approx(layers * d, rel=0, abs=TOL_A)
    assert np.linalg.norm(np.cross(*cell[:2])) == pytest.approx(
        abs(np.linalg.det(parent.cell.array)) / d, rel=0, abs=TOL_A
    )
    indices = cell @ rotation @ np.linalg.inv(parent.cell.array)
    integer = np.rint(indices).astype(int)
    np.testing.assert_allclose(indices, integer, rtol=0, atol=TOL_A)
    np.testing.assert_array_equal(integer @ m, [0, 0, layers])
    assert np.linalg.det(integer) == pytest.approx(layers, rel=0, abs=TOL_A)
    return parent, d, m


@pytest.mark.parametrize(
    ("name", "hkl", "layers", "phase"),
    [
        ("albite", (1, 0, 0), 1, 0.27),
        ("albite", (0, 1, 0), 2, 0.41),
        ("albite", (0, 0, 1), 3, 0.63),
        ("albite", (1, 1, 1), 2, 0.98),
        ("albite", (0, -1, 0), 2, 0.31),
        # Near both sides of the canonical [0,1) seam.
        ("skew", (1, 0, 0), 3, 1.0 - 2e-6),
        ("skew", (1, 0, 0), 3, 0.0),
        ("skew", (1, 0, 0), 3, 2e-6),
        ("skew", (1, 0, 0), 3, 0.61 - 2e-6),
        ("skew", (1, 0, 0), 3, 0.61 + 2e-6),
        pytest.param("skew", (1, 0, 0), 3, 0.61, id="skew-exact-si-plane"),
        ("fcc", (1, 1, 1), 3, 1.0 - 2e-6),
        ("fcc", (1, 1, 1), 2, 0.5),
    ],
)
def test_finite_cut_matches_independent_bulk_images(name, hkl, layers, phase):
    _, bulk = _bulk(name)
    one = _repeated_block(bulk, hkl, None, 1, reduce_inplane=True)
    result = _repeated_block(bulk, hkl, one, layers, reduce_inplane=True)
    cell = result.block.cell.array
    rotation = result.transforms.R_conv_to_slab
    parent, d, m = _independent_frame(bulk, hkl, rotation, cell, layers)
    # Builder establishes its uncut zero at the lowest atomic phase. Derive
    # that phase from parent sites rather than matching a measured output.
    phase_in_parent = (parent.get_scaled_positions(wrap=False) @ m) % 1.0
    phase_in_parent[np.isclose(phase_in_parent, 1.0, rtol=0, atol=SEAM_TOL)] = 0.0
    base_origin = np.array([0.0, 0.0, float(phase_in_parent.min()) * d])

    # The selected output origin moves by a fraction of the FULL stacking
    # vector. Removing only its normal component changes lateral registry.
    origin = base_origin + phase / layers * cell[2]
    numbers, reference = _enumerated_sites(
        parent, rotation, cell[:2], layers * d, origin
    )
    assert len(numbers) == layers * len(parent)
    cut, span = _measure_cut(one, result, phase, repeat_count=layers)
    assert span == pytest.approx(np.ptp(reference[:, 2]), rel=0, abs=TOL_A)
    np.testing.assert_allclose(cut.cell.array, cell, rtol=0, atol=TOL_A)
    np.testing.assert_array_equal(cut.pbc, [True, True, True])
    _assert_same_motif(cut.numbers, cut.positions, numbers, reference, cell[:2])

    # A normal export cell with vacuum is a change of boundary representation,
    # not a shear or a second cleavage. Align only the declared normal padding.
    isolated = _add_boundary_vacuum(cut, vacuum=3.0, center_slab=True)
    np.testing.assert_allclose(isolated.cell.array[:2], cell[:2], rtol=0, atol=TOL_A)
    expected_c = [0, 0, np.ptp(reference[:, 2]) + 6.0]
    np.testing.assert_allclose(isolated.cell[2], expected_c, rtol=0, atol=TOL_A)
    np.testing.assert_array_equal(isolated.pbc, cut.pbc)
    observed = isolated.positions.copy()
    observed[:, 2] -= 3.0 - reference[:, 2].min()
    _assert_same_motif(isolated.numbers, observed, numbers, reference, cell[:2])


@pytest.mark.parametrize("hkl", [(1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 1)])
def test_finite_geometry_does_not_imply_classified_albite(hkl):
    raw, bulk = _bulk("albite")
    block = _repeated_block(bulk, hkl, None, 2, reduce_inplane=True).block
    assert len(block) == 52
    material = calm.Material.from_ase(raw, property_policy="original_only")
    with pytest.raises(
        StackingOrderExhausted, match="does not rule out finite slab geometry"
    ):
        calm.generate_surfaces(material, miller=hkl, layers=2)


def test_completed_empty_matching_is_distinct_from_unclassified_surface():
    copper = ase_bulk("Cu", "fcc", a=3.6, cubic=True)
    bigger = ase_bulk("Cu", "fcc", a=4.32, cubic=True)
    surfaces = [
        calm.generate_surfaces(x, miller=(1, 1, 1), layers=2).one()
        for x in (copper, bigger)
    ]
    assert np.log(surfaces[1].area / surfaces[0].area) > 2 * 0.01
    search = calm.search_interfaces(
        *surfaces, max_supercell_index=1, max_principal_strain=0.01
    )
    assert search.complete and search.n_admitted == search.n_retained == 0


def test_resolvable_subpicometer_phase_offsets_stay_on_the_correct_side():
    # Exactly coincident = lower boundary. An offset larger than the stored
    # fractional resolution must not be snapped, even if it is much smaller
    # than the Cartesian motif-comparison tolerance in the other tests.
    cell = [[4.0, 0, 0], [0, 4.0, 0], [1.0, 0.7, 5.0]]
    atom = Atoms("Si", cell=cell, scaled_positions=[[0, 0, 0.25]], pbc=True)
    delta = 4e-12
    below = _shift_periodic_cut(atom, 0.25 - delta, repeat_count=1)
    coincident = _shift_periodic_cut(atom, 0.25, repeat_count=1)
    above = _shift_periodic_cut(atom, 0.25 + delta, repeat_count=1)
    assert 0 < below.positions[0, 2] < 1e-9
    assert coincident.positions[0, 2] == 0
    assert 5.0 - 1e-9 < above.positions[0, 2] < 5.0
    # Selecting the upper image translates it along the full tilted c vector.
    np.testing.assert_allclose(above.positions[0, :2], [1.0, 0.7], atol=1e-10, rtol=0)


@pytest.mark.parametrize("offset", [5.00e-13, 5.03e-13, 4e-12])
def test_seam_writer_and_verifier_agree_at_stored_resolution(offset):
    _, bulk = _bulk("albite")
    one = _repeated_block(bulk, (1, 1, 1), None, 1, reduce_inplane=True)
    phase = 0.20398 + offset  # Al site at this phase in the archived primitive motif.
    cut, _ = _measure_cut(one, one, phase, repeat_count=1)
    i = np.argmin(np.abs(one.block.get_scaled_positions(wrap=False)[:, 2] - 0.20398))
    if offset == 5.00e-13:
        assert cut.positions[i, 2] == pytest.approx(0, abs=1e-14, rel=0)
    else:
        assert one.block.cell[2, 2] - 1e-9 < cut.positions[i, 2] < one.block.cell[2, 2]


@pytest.mark.parametrize("phase", [0.7818500000025029, 0.2952200000025029])
def test_three_step_verifier_accounts_for_rounding_and_ownership_window(phase):
    # A one-step rounded motif and a three-step rounded stored block disagree
    # on ownership by more than the width of either error considered alone.
    _, bulk = _bulk("albite")
    hkl = (1, 1, 1)
    one = _repeated_block(bulk, hkl, None, 1, reduce_inplane=True)
    repeated = _repeated_block(bulk, hkl, one, 3, reduce_inplane=True)
    cut, _ = _measure_cut(one, repeated, phase, repeat_count=3)
    assert len(cut) == 3 * len(one.block)
    assert np.all(cut.positions[:, 2] >= 0.0)
    assert np.all(cut.positions[:, 2] < cut.cell[2, 2])
