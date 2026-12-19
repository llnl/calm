"""Independent checks of exact primitive repeats and bounded classification."""

from itertools import product

from ase import Atoms
from ase.build import bulk
import numpy as np
import pytest

import calm
from calm.bulk.bulk import Bulk
from calm.slab.oriented._primitive import primitive_normal_repeat
from calm.slab.oriented.termination_identity import StackingOrderExhausted
from calm.slab.oriented.terminations import identify_unique_terminations
from calm.structure._molecular import ImageEdge, validate_group
from tests.slab.crystal_inputs import BONDS, CELL, IDS, SHIFTS, carbonate


def _cubic_oracle(hkl, lattice):
    # All translations in half-cell units out to the conventional vector
    # 2h. No shorter normal translation can lie outside this cube.
    h = np.array(hkl) // np.gcd.reduce(hkl)
    bound = int(np.ceil(2 * np.linalg.norm(h)))
    points = np.array(list(product(range(-bound, bound + 1), repeat=3)))
    if lattice == "fcc":
        points = points[points.sum(axis=1) % 2 == 0]
    else:
        points = points[np.all(points % 2 == points[:, :1] % 2, axis=1)]
    projections = points @ h
    step = np.gcd.reduce(projections)
    normal = points[(projections > 0) & np.all(np.cross(points, h) == 0, axis=1)]
    shortest = normal[np.argmin(normal @ h)]
    return shortest, shortest @ h // step


@pytest.mark.parametrize("cubic", [True, False], ids=["conventional", "primitive"])
@pytest.mark.parametrize("metal,lattice,a", [("Cu", "fcc", 3.61), ("W", "bcc", 3.16)])
@pytest.mark.parametrize(
    "hkl", [(1, 0, 0), (1, 1, 1), (2, 1, 0), (-2, -2, 0), (2, -4, 2)]
)
def test_shortest_centered_normal_translation(hkl, metal, lattice, a, cubic):
    crystal = Bulk(bulk(metal, lattice, a=a, cubic=cubic))
    half_cells, order = _cubic_oracle(hkl, lattice)
    if metal == "Cu":
        known = {(1, 0, 0): 2, (1, 1, 1): 3, (2, 1, 0): 10}
        if hkl in known:
            assert order == known[hkl]
    (cut,) = identify_unique_terminations(
        crystal,
        hkl,
        layers=1,
        surface_symmetry_mode="identity_only",
    )
    assert cut["stacking_translation_status"] == "exact"
    assert cut["normal_repeat_order"] == cut["stacking_translation_order"] == order
    vector = cut["normal_repeat_translation_primitive"] @ crystal.prim_cell
    np.testing.assert_allclose(vector, half_cells * (a / 2), atol=1e-12, rtol=0)
    assert order * cut["normal_period_A"] == pytest.approx(
        np.linalg.norm(vector), abs=1e-12
    )


def test_antifluorite_period_counts_steps_and_planes_separately():
    crystal = Bulk(calm.tutorial_structure("li2o"))
    cuts = identify_unique_terminations(crystal, (1, 1, 1), layers=4)
    assert len(cuts) == 3
    for cut in cuts:
        assert cut["stacking_translation_status"] == "exact"
        assert cut["normal_repeat_order"] == 3
        assert cut["layers_per_stacking_translation"] == 3
        assert cut["decorated_stacking_period_layers"] == 9
        vector = cut["normal_repeat_translation_primitive"] @ crystal.prim_cell
        np.testing.assert_allclose(
            vector, crystal.conv.cell[0, 0] * np.ones(3), atol=1e-12, rtol=0
        )


def test_skew_repeat_transports_declared_sites_in_their_own_images():
    source = carbonate()
    cell = CELL.copy()
    cell[2, 0] = 1.25  # c advances by a/4 laterally. 4c - a is normal.
    source.set_cell(cell)
    source.positions += SHIFTS @ cell
    group = validate_group(
        IDS[:4], [ImageEdge("C", IDS[j], SHIFTS[0] - SHIFTS[j]) for j in range(1, 4)]
    )
    repeat = primitive_normal_repeat(cell.T, (0, 0, 1))
    assert repeat.order == 4
    assert repeat.translation_primitive == (-1, 0, 4)
    images = np.array([group.images[key] for key in IDS[:4]])
    motif = source.positions[:4] + images @ cell
    translated = source.positions[:4] + (images + repeat.translation_primitive) @ cell
    np.testing.assert_allclose(translated, motif + [0, 0, 32], atol=1e-12, rtol=0)
    np.testing.assert_allclose(
        translated[1:] - translated[0], BONDS, atol=1e-12, rtol=0
    )


@pytest.mark.parametrize("factor", [2**-16, 1, 2**16])
@pytest.mark.parametrize("sign", [-1, 1])
def test_transport_through_integer_basis_change(factor, sign):
    columns = np.array([[4, 0, 1], [0, 5, 0], [0, 0, 6]]) * factor
    change = np.array([[1, 1, 0], [0, 1, 0], [2, -1, 1]])
    m = change.T @ [0, 0, 3 * sign]
    repeat = primitive_normal_repeat(columns @ change, m)
    assert repeat.order == 4
    np.testing.assert_array_equal(
        change @ repeat.translation_primitive, np.array([-1, 0, 4]) * sign
    )


def _skew_crystal(tilt):
    return Bulk(
        Atoms(
            "SiO",
            cell=[[4, 0, 0], [0, 5, 0], [tilt, 0, 6]],
            scaled_positions=[[0.1, 0.11, 0.1], [0.2, 0.28, 0.53]],
            pbc=True,
        ),
        symprec=1e-8,
        no_idealize=True,
    )


@pytest.mark.parametrize(
    "tilt,status,q", [(1, "exact", 4), (1 + 2**-32, "near", 2**34)]
)
def test_small_fractional_residual_is_insufficient_for_exact_closure(tilt, status, q):
    # u = tilt / 4. Both pass at four steps, only one returns exactly.
    cuts = identify_unique_terminations(
        _skew_crystal(tilt),
        (0, 0, 1),
        max_stacking_order=4,
        surface_symmetry_mode="identity_only",
    )
    assert len(cuts) == 2
    for cut in cuts:
        assert cut["stacking_translation_order"] == 4
        assert cut["stacking_translation_status"] == status
        assert cut["normal_repeat_order"] == q
        assert cut["decorated_stacking_period_layers"] == 8


def test_exhaustion_is_a_classification_limit_even_with_a_known_repeat():
    crystal = _skew_crystal(1 / 32)
    assert primitive_normal_repeat(crystal.prim_cell.T, (0, 0, 1)).order == 128
    with pytest.raises(StackingOrderExhausted, match="max_order=96"):
        identify_unique_terminations(crystal, (0, 0, 1), layers=1)


def test_near_coincidence_must_still_meet_the_classification_tolerance():
    # Four steps miss the lattice by 2^-32 in fractional coordinates.
    with pytest.raises(StackingOrderExhausted, match="max_order=4"):
        identify_unique_terminations(
            _skew_crystal(1 + 2**-32),
            (0, 0, 1),
            max_stacking_order=4,
            stacking_tolerance_frac=1e-12,
            surface_symmetry_mode="identity_only",
        )


def test_nearly_cubic_metric_does_not_imply_cubic_closure():
    n = 2**40
    # Cartesian normal direction (1, n/(n+1), 0) gives coprime
    # primitive coefficients ((n+1)^2, n^2, 0), beyond int64.
    repeat = primitive_normal_repeat(np.diag([1, 1 + 1 / n, 1]), (1, 1, 0))
    assert repeat.translation_primitive == ((n + 1) ** 2, n**2, 0)
    assert repeat.order == (n + 1) ** 2 + n**2


@pytest.mark.parametrize(
    "cell,hkl,message",
    [
        (np.eye(3), (0, 0, 0), "zero"),
        (np.zeros((3, 3)), (1, 1, 1), "singular"),
        (np.eye(2), (1, 1, 1), "shape"),
        (np.diag([1.0, 1.0, np.inf]), (1, 1, 1), "finite"),
    ],
)
def test_invalid_certificate_inputs(cell, hkl, message):
    with pytest.raises(ValueError, match=message):
        primitive_normal_repeat(cell, hkl)
