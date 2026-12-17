"""Count exposed ends by clipping an explicit, small Cartesian tiling."""

from collections import Counter
from types import SimpleNamespace

from ase import Atoms
import numpy as np
import pytest

import calm
from calm.slab._molecular import severed_edges
from calm.structure._molecular import ImageEdge, validate_group
from tests.slab.test_carbonate_images import carbonate

IDS = ("C", "O1", "O2", "O3", "Li1", "Li2")
FORWARD = ImageEdge("C", "O1", (0, 0, 0))
REVERSE = ImageEdge("O1", "C", (0, 0, 0))


@pytest.fixture(scope="module", params=(1, 3))
def cut(request):
    return calm.generate_surfaces(
        carbonate(), miller=(0, 0, 1), layers=request.param, vacuum=5
    ).one(termination_shift=0)


def _check(surface, *groups):
    return severed_edges(
        surface, primitive_site_ids=IDS,
        groups=(validate_group(IDS[:2], edges) for edges in groups),
    )


@pytest.mark.parametrize("groups", [
    ((FORWARD,),), ((REVERSE,),), ((FORWARD, REVERSE),), ((FORWARD, FORWARD),),
    ((REVERSE, FORWARD), (FORWARD,), (REVERSE, REVERSE)),
])
def test_one_exposed_end_per_face_retains_all_declarations(cut, groups):
    before = cut.to_ase()
    broken = _check(cut, *groups)
    assert len(broken) == 1
    pair, = broken
    assert pair.edge == groups[0][0]
    assert [(d.group_index, d.edge_index, d.edge) for d in pair.declarations] == [
        (i, j, edge) for i, group in enumerate(groups) for j, edge in enumerate(group)
    ]
    assert {pair.edge.source: pair.source_face, pair.edge.target: pair.target_face} == {
        "C": "top", "O1": "bottom",
    }
    assert before.symbols[pair.source_index] == pair.edge.source[0]
    assert before.symbols[pair.target_index] == pair.edge.target[0]
    np.testing.assert_array_equal(cut.to_ase().positions, before.positions)


def _tiled_ends(cut, offset):
    """Enumerate raw C and O1 heights. Never use CALM's repeat or shift math."""
    low = .84
    high = low + cut.layers * 8
    atoms = cut.to_ase()
    expected = Counter()
    for k in range(-9, 11):  # covers both endpoints for |offset| ≤ 6 and ≤ 3 layers
        carbon, oxygen = .2 + 8*k, 1.48 + 8*(k + offset)
        for symbol, inside, other in (("C", carbon, oxygen), ("O", oxygen, carbon)):
            if low <= inside < high and not low <= other < high:
                # The lowest retained plane is O1 at 1.48 Å, padded to 5 Å.
                z = inside - 1.48 + 5.
                index, = [i for i, atom in enumerate(atoms)
                          if atom.symbol == symbol and abs(atom.z - z) < 2e-8]
                expected["top" if other >= high else "bottom", index] += 1
    return expected


@pytest.mark.parametrize("offset", [-6, -3, -1, 0, 1, 2, 6])
def test_image_membership_against_cartesian_tiling(cut, offset):
    # Different lateral images remain different declared bonds even
    # when their exposed atoms and normal repeats coincide.
    a = ImageEdge("C", "O1", (2, -1, offset))
    reverse = ImageEdge("O1", "C", (-2, 1, -offset))
    b = ImageEdge("C", "O1", (2, 1, offset))
    expected = _tiled_ends(cut, offset)
    atoms = cut.to_ase()
    for groups in (((a, reverse), (b,)), ((reverse,), (b,), (a, a))):
        broken = _check(cut, *groups)
        for edge in (groups[0][0], b):
            observed = Counter()
            for pair in broken:
                if pair.edge == edge:
                    observed[pair.source_face, pair.source_index] += 1
                    observed[pair.target_face, pair.target_index] += 1
                    for label, index, order in (
                        (edge.source, pair.source_index, pair.source_order),
                        (edge.target, pair.target_index, pair.target_order),
                    ):
                        assert atoms[index].symbol == label[0]
                        dz = 0. if label == "C" else 1.28
                        assert atoms[index].z - atoms[0].z == pytest.approx(dz + 8*order, abs=2e-8)
                    # Complementary ends are separate copies displaced by
                    # an integer number of whole slab repeats.
                    distance = pair.source_order + edge.shift[2] - pair.target_order
                    assert distance != 0 and distance % cut.layers == 0
                    assert pair.source_face == ("top" if distance > 0 else "bottom")
            assert observed == expected
        assert len(broken) == 2 * sum(n for (face, _), n in expected.items() if face == "top")
        if broken:
            assert {d.edge for d in broken[0].declarations} == {a, reverse}
            assert len(broken[0].declarations) == sum(e != b for g in groups for e in g)


def test_long_bonds_retain_distinct_occurrences_and_share_evidence(cut):
    a = ImageEdge("C", "O1", (0, 0, 5))
    b = ImageEdge("C", "O1", (0, 0, -5))
    pairs = _check(cut, (a, a), (b,))
    assert len(pairs) == 2 * cut.layers
    for edge, side in ((a, "top"), (b, "bottom")):
        rows = [p for p in pairs if p.edge == edge]
        assert len(rows) == cut.layers
        assert all(p.source_face == side for p in rows)
        assert all(p.declarations is rows[0].declarations for p in rows)
        assert len({p.source_index for p in rows}) == len({p.target_index for p in rows}) == cut.layers


def _seam_cut(height, *, padding=0., oxygen_displacement=0.):
    # Exactly one normal repeat, [0, 1). Use exact ASE images of a motif
    # at the seam to exercise ties that registered mid-gap cuts avoid.
    motif = Atoms("CO", cell=np.eye(3), pbc=True,
                  positions=[[0., 0., height - round(height)], [.25, .25, .25]])
    slab = motif.copy()
    slab.positions[0, 2] = height
    slab.positions[1, 2] += oxygen_displacement
    surface = SimpleNamespace(
        material=SimpleNamespace(primitive_atoms=motif.copy), layers=1, vacuum_per_side=padding,
        to_ase=slab.copy,
        transforms={"supercell_reference": "primitive", "M_conv_to_slab_cart": np.eye(3),
                    "miller_primitive": (0, 0, 1)},
    )
    group = validate_group(IDS[:2], (FORWARD,))
    return severed_edges(surface, primitive_site_ids=IDS[:2], groups=(group,))


@pytest.mark.parametrize("height, exposed", [
    (np.nextafter(-1e-12, -np.inf), True),
    (-1e-12, False),
    (np.nextafter(-1e-12, np.inf), False),
    (0., False),
    (1., False),
])
def test_half_open_boundary_tie_is_independent_of_cartesian_residual(height, exposed):
    broken = _seam_cut(height)
    assert [(p.source_face, p.target_face) for p in broken] == ([("top", "bottom")] if exposed else [])


def test_boundary_tolerance_cannot_swallow_positive_padding():
    padding = 2.**-41
    pair, = _seam_cut(-padding, padding=padding)
    assert (pair.source_face, pair.target_face) == ("top", "bottom")


def test_reject_displaced_partner_even_when_image_orders_would_match():
    with pytest.raises(ValueError, match="Cannot verify primitive site images"):
        _seam_cut(0., oxygen_displacement=3e-8)
