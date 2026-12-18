"""S03: a prototype finite comparison, without changing public v2 identities."""

from dataclasses import replace
from fractions import Fraction
from itertools import combinations, product
from math import lcm, sqrt

import numpy as np
import pytest

pytest.importorskip("ase")
pytest.importorskip("spglib")

from ase import Atoms
from ase.build import bulk as ase_bulk
from ase.io import read

import calm
from calm.bulk.bulk import Bulk
from calm.slab.oriented._finite_halfspace import (
    _PatternStatus,
    _compare_patterns,
    _rooted_halfspace,
)
from calm.slab.oriented.model import build_oriented_slab
from calm.slab.oriented.termination_identity import (
    StackingOrderExhausted,
    _cut_above_layer,
    enumerate_decorated_termination_classes,
)
from calm.slab.oriented.terminations import (
    _extract_decorated_periodic_layers,
    _surface_symmetry_operations,
)
from test_oblique_cut_oracle import (
    ALBITE,
    _assert_same_motif,
    _bulk,
    _enumerated_sites,
    _independent_frame,
)


def _patterns_agree(a, b, **controls):
    result = _compare_patterns(a, b, **controls)
    assert result.status is not _PatternStatus.UNRESOLVED
    return result.status is _PatternStatus.MATCH


def _one(bulk, hkl):
    return build_oriented_slab(bulk, hkl=hkl, layers=1, vacuum=None, center_slab=False)


def _v2_classes(layers, period, advance, operations):
    return enumerate_decorated_termination_classes(
        layers,
        normal_period_A=period,
        stacking_translation_frac=advance,
        slab_repeat_count=1,
        symmetry_operations=operations,
    )


def _same_root_pairs(bulk, one, layers, operations, direction):
    motifs = [
        _rooted_halfspace(
            bulk, one, cut=_cut_above_layer(layers, i), direction=direction
        )
        for i in range(len(layers))
    ]
    return {
        (i, j)
        for i, j in combinations(range(len(layers)), 2)
        if any(_patterns_agree(motifs[i], motifs[j], operation=op) for op in operations)
    }


@pytest.mark.parametrize(
    ("source", "miller", "known_classes"),
    [
        (lambda: ase_bulk("Cu", "fcc", a=3.6), (1, 1, 1), ((0,),)),
        (lambda: ase_bulk("Si", "diamond", a=5.43), (1, 1, 1), ((0,), (1,))),
        (lambda: ase_bulk("Mg", "hcp", a=3.2, c=5.2), (0, 0, 1), ((0, 1),)),
        (
            lambda: ase_bulk("ZnO", "wurtzite", a=3.25, c=5.2, u=0.382),
            (0, 0, 1),
            ((0, 2), (1, 3)),
        ),
        (lambda: calm.tutorial_structure("li2o"), (1, 1, 1), ((0,), (1,), (2,))),
        pytest.param(
            lambda: read(ALBITE.with_name("quartz.cif")),
            (0, 0, 1),
            ((0, 3, 6), (1, 4, 7), (2, 5, 8)),
            marks=pytest.mark.filterwarnings(
                "ignore:crystal system 'trigonal' is not interpreted for space group:UserWarning"
            ),
        ),
        (lambda: read(ALBITE.with_name("rutile.cif")), (1, 1, 0), ((0,), (1,), (2,))),
    ],
    ids=["fcc", "diamond", "hcp", "wurtzite", "antifluorite", "quartz", "rutile"],
)
def test_finite_relation_agrees_with_v2_for_selected_commensurate_cut_fixtures(
    source,
    miller,
    known_classes,
):
    bulk = Bulk(source())
    one = _one(bulk, miller)
    layers, period, advance = _extract_decorated_periodic_layers(
        one.block, layer_tolerance_A=0.3
    )
    ops = _surface_symmetry_operations(
        one.block,
        symprec=bulk.symprec,
        mode="discover",
        angle_tolerance=1e-8,
        metric_tolerance=1e-5,
    ).operations
    v2 = _v2_classes(layers, period, advance, ops)
    assert tuple(item.equivalent_layer_indices for item in v2) == known_classes
    pairs = {
        pair for item in v2 for pair in combinations(item.equivalent_layer_indices, 2)
    }
    assert _same_root_pairs(bulk, one, layers, ops, -1) == pairs
    assert _same_root_pairs(bulk, one, layers, ops, +1) == pairs


def test_same_species_and_mean_layers_do_not_certify_equal_contact_motifs():
    # Each pair has the same positions in the plane and the same mean height
    # relative to its layer, but its rumpling reverses which element is outermost.
    bulk = Bulk(
        Atoms(
            "NaClNaCl",
            cell=[4, 5, 5],
            pbc=True,
            scaled_positions=[
                [0.1, 0.2, 0.23],
                [0.6, 0.7, 0.27],
                [0.1, 0.2, 0.77],
                [0.6, 0.7, 0.73],
            ],
        ),
        symprec=1e-8,
        no_idealize=True,
    )
    one = _one(bulk, (0, 0, 1))
    layers, period, advance = _extract_decorated_periodic_layers(
        one.block, layer_tolerance_A=0.3
    )
    ops = (np.eye(2, dtype=int),)
    assert tuple(
        item.equivalent_layer_indices
        for item in _v2_classes(
            layers,
            period,
            advance,
            ops,
        )
    ) == ((0, 1),)
    assert _same_root_pairs(bulk, one, layers, ops, -1) == set()
    assert len(calm.generate_surfaces(bulk.prim, miller=(0, 0, 1), layers=1)) == 1
    motifs = [
        _rooted_halfspace(bulk, one, cut=_cut_above_layer(layers, i), direction=-1)
        for i in range(2)
    ]
    assert {
        label
        for label, site in zip(motifs[0].symbols, motifs[0].sites, strict=True)
        if site[2] == 0
    } == {"Cl"}
    assert {
        label
        for label, site in zip(motifs[1].symbols, motifs[1].sites, strict=True)
        if site[2] == 0
    } == {"Na"}


@pytest.mark.parametrize(
    "hkl", [(1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 1), (-1, -1, -1)]
)
@pytest.mark.parametrize("direction", [-1, +1])
def test_albite_one_step_predicts_four_direct_cartesian_repeats(hkl, direction):
    _, bulk = _bulk("albite")
    one = _one(bulk, hkl)
    cell = one.block.cell.array
    rotation = one.transforms.R_conv_to_slab
    parent, d, m = _independent_frame(bulk, hkl, rotation, cell, 1)
    phase = 0.31
    pattern = _rooted_halfspace(bulk, one, cut=phase, direction=direction)
    assert len(pattern.sites) == 26
    assert lcm(*(s.denominator for s in pattern.advance)) > 96
    assert sqrt(float(pattern.step_squared_A2)) == pytest.approx(d, rel=0, abs=1e-10)
    site_phase = (parent.get_scaled_positions(wrap=False) @ m) % 1
    site_phase[np.isclose(site_phase, 1, rtol=0, atol=2e-9)] = 0
    origin = np.array([0.0, 0.0, d * float(site_phase.min())]) + phase * cell[2]
    true_numbers, true_sites = _enumerated_sites(
        parent, rotation, cell[:2], 4 * d, origin
    )
    true_depth = direction * true_sites[:, 2]
    true_sites[:, 2] = true_depth - true_depth.min()
    if direction < 0:
        # Outermost step of a four-step slab is on the last parent image.
        # Express the physically equivalent sequence in its declared frame;
        # no best-shift fitting is used against the independently tiled prism.
        true_sites[:, :2] -= 3 * cell[2, :2] @ np.linalg.inv(cell[:2, :2])
    motif = np.array(pattern.sites)
    tiled = np.vstack(
        [
            motif
            + [k * float(pattern.advance[0]), k * float(pattern.advance[1]), k * d]
            for k in range(4)
        ]
    )
    numbers = np.tile(one.block.numbers, 4)
    _assert_same_motif(
        numbers,
        tiled @ np.vstack([cell[:2], [0, 0, 1]]),
        true_numbers,
        true_sites,
        cell[:2],
    )


def test_oblique_audit_does_not_enable_public_albite_fallback():
    raw, _ = _bulk("albite")
    material = calm.Material.from_ase(raw, property_policy="original_only")
    with pytest.raises(StackingOrderExhausted, match="max_order=96"):
        calm.generate_surfaces(material, miller=(1, 1, 1), layers=2)


def test_signed_advance_and_metric_and_direction_are_required():
    _, bulk = _bulk("skew")
    one = _one(bulk, (1, 0, 0))
    top = _rooted_halfspace(bulk, one, cut=0.31, direction=-1)
    bottom = _rooted_halfspace(bulk, one, cut=0.31, direction=+1)
    assert top.advance == tuple((-s) % 1 for s in bottom.advance)
    assert not _patterns_agree(top, bottom)
    assert not _patterns_agree(
        top,
        replace(
            top, advance=((top.advance[0] + Fraction(1, 10**12)) % 1, top.advance[1])
        ),
    )
    assert not _patterns_agree(
        top,
        replace(top, step_squared_A2=top.step_squared_A2 + Fraction(1, 10**12)),
    )


def test_physical_equivalence_survives_reordering_origin_and_integer_gauges():
    _, bulk = _bulk("skew")
    one = _one(bulk, (1, 0, 0))
    reference = _rooted_halfspace(bulk, one, cut=0.31, direction=-1)
    changed = one.block[::-1]
    changed.translate(0.43 * changed.cell[2] + [0.31, -0.42, 0])
    changed.wrap(eps=0)
    translated = _rooted_halfspace(
        bulk, replace(one, block=changed), cut=0.74, direction=-1
    )
    assert _patterns_agree(reference, translated)

    altered = one.block.copy()
    # Change the stacking t by one planar lattice vector, then choose a
    # different unimodular basis for the same plane. Columns map old uv to
    # new by [[1,0],[-1,1]], regardless of the centering of the oblique prism.
    h = np.array([[1, 1, 0], [0, 1, 0], [1, 0, 1]])
    altered.set_cell(h @ altered.cell.array)
    altered.wrap(eps=0)
    g = _rooted_halfspace(bulk, replace(one, block=altered), cut=0.31, direction=-1)
    assert _patterns_agree(reference, g, operation=((1, 0), (-1, 1)))


def test_one_translation_must_align_every_depth_and_tolerance_is_not_transitive():
    _, bulk = _bulk("skew")
    one = _one(bulk, (1, 0, 0))
    a = _rooted_halfspace(bulk, one, cut=0.31, direction=-1)

    # Two symbols at different depths mean an independently aligned
    # translation on each layer would hide a moved atom.
    def perturb(du):
        p = list(a.sites)
        u, v, z = p[-1]
        p[-1] = (u + du, v, z)
        return replace(a, sites=tuple(p))

    eps = 1e-6 / sqrt(float(a.surface_gram_A2[0][0]))
    b = perturb(1.5 * eps)
    c = perturb(3.0 * eps)
    assert _patterns_agree(a, b)
    assert _patterns_agree(b, c)
    assert not _patterns_agree(a, c)


def test_incomplete_or_changed_species_motif_is_rejected():
    _, bulk = _bulk("skew")
    one = _one(bulk, (1, 0, 0))
    incomplete = one.block[:-1]
    changed = one.block.copy()
    changed.numbers[0] = 2
    for corrupted in (incomplete, changed):
        with pytest.raises(ValueError, match="complete primitive atomic motif"):
            _rooted_halfspace(
                bulk, replace(one, block=corrupted), cut=0.31, direction=-1
            )


def _synthetic_motif(sites, symbols):
    _, bulk = _bulk("skew")
    a = _rooted_halfspace(bulk, _one(bulk, (1, 0, 0)), cut=0.31, direction=-1)
    return replace(
        a,
        sites=tuple(tuple(float(x) for x in row) for row in sites),
        symbols=tuple(symbols),
    )


def _gram(aa=1, ab=0, bb=1):
    aa, ab, bb = (Fraction(value) for value in (aa, ab, bb))
    return ((aa, ab), (ab, bb))


def test_closed_lateral_boundary_and_pair_midpoint():
    eps = 1 / 32
    a = replace(_synthetic_motif([(0, 0, 0), (0, 0, 1)], "AB"), surface_gram_A2=_gram())
    b = replace(a, sites=((0, 0, 0), (2 * eps, 0, 1)))
    for src, dst, expected_base in ((a, b, eps), (b, a, 1 - eps)):
        answer = _compare_patterns(src, dst, position_tolerance_A=eps)
        assert answer.status is _PatternStatus.MATCH
        assert answer.shift.base == (Fraction(expected_base), 0)
        assert answer.shift.radicand == 0
        assert answer.atom_map == (0, 1)
    outside = replace(b, sites=((0, 0, 0), (float(np.nextafter(2 * eps, 1)), 0, 1)))
    assert not _patterns_agree(a, outside, position_tolerance_A=eps)


def test_budget_cannot_certify_distinctness():
    a = replace(_synthetic_motif([(0, 0, 0), (0, 0, 1)], "AB"), surface_gram_A2=_gram())
    b = replace(a, sites=((0, 0, 0), (3 / 64, 0, 1)))
    assert _patterns_agree(a, a, max_trials=1)
    for controls in (dict(max_trials=1), dict(max_pairs=3), dict(max_lifts=1)):
        answer = _compare_patterns(a, b, position_tolerance_A=1 / 32, **controls)
        assert answer.status is _PatternStatus.UNRESOLVED
        assert answer.shift is answer.atom_map is None
    assert _patterns_agree(a, b, position_tolerance_A=1 / 32)

    # An enormous but positive definite dual norm must not allocate a range.
    skew = replace(a, surface_gram_A2=_gram(Fraction(1, 2**144), 0, 1))
    assert (
        _compare_patterns(skew, skew, max_lifts=1).status is _PatternStatus.UNRESOLVED
    )


def test_nearly_equal_metrics_do_not_claim_uncertain_boundary():
    a = replace(_synthetic_motif([(0, 0, 0), (0, 0, 1)], "AB"), surface_gram_A2=_gram())
    b = replace(
        a,
        sites=((0, 0, 0), (1 / 16, 0, 1)),
        surface_gram_A2=_gram(1 + Fraction(1, 2**51)),
    )
    for x, y in ((a, b), (b, a)):
        assert _compare_patterns(x, y, position_tolerance_A=1 / 32).status is (
            _PatternStatus.UNRESOLVED
        )
        assert _patterns_agree(x, y, position_tolerance_A=9 / 256)
        assert not _patterns_agree(x, y, position_tolerance_A=7 / 256)


def test_perfect_matching_can_reassign_an_earlier_partner_and_rules_out_hall_failure():
    a = _synthetic_motif([(0, 0, 1 / 16), (0, 0, 0), (0, 0, 1 / 2)], "AAA")
    b = replace(a, sites=((0, 0, 1 / 32), (0, 0, 3 / 32), (0, 0, 1 / 2)))
    # Row zero can use either first or second column; row one can use only
    # the first column. First-available greedy matching would fail.
    answer = _compare_patterns(a, b, depth_tolerance_A=1 / 16, max_trials=1)
    assert answer.status is _PatternStatus.MATCH
    assert answer.atom_map == (1, 0, 2)
    assert answer.shift.base == (0, 0)
    assert answer.shift.radicand == 0

    a = replace(a, sites=((0, 0, 0), (0, 0, 0), (0, 0, 1)))
    b = replace(b, sites=((0, 0, 0), (0, 0, 1), (0, 0, 1)))
    # Every row and column is nonempty but both initial rows need the same
    # partner. Merely checking nearest neighbors would overclaim a match.
    deficient = _compare_patterns(a, b, depth_tolerance_A=1 / 16)
    assert deficient.status is _PatternStatus.NO_MATCH
    assert deficient.shift is deficient.atom_map is None


@pytest.mark.parametrize(("eps", "expected"), [(1 / 32, False), (1 / 16, True)])
def test_hexagonal_isometry_gives_same_decision_forward_and_backward(eps, expected):
    motif = _synthetic_motif([(0, 0, 0), (1 / 4, 1 / 8, 1)], "AB")
    a = replace(motif, advance=(Fraction(0),) * 2, surface_gram_A2=_gram(1, 1 / 2, 1))
    # The residual is (3/64, 3/64) after applying the hexagonal rotation.
    # A fractional component test at 1/32 used to match in one direction
    # and reject in the other. The minimum common radius is 3*sqrt(3)/128 Å.
    b = replace(a, sites=((0, 0, 0), (-1 / 8 + 3 / 64, 3 / 8 + 3 / 64, 1)))
    assert (
        _patterns_agree(a, b, position_tolerance_A=eps, operation=((0, -1), (1, 1)))
        is expected
    )
    assert (
        _patterns_agree(b, a, position_tolerance_A=eps, operation=((1, 1), (-1, 0)))
        is expected
    )


def test_skew_minimum_image_is_not_componentwise_rounding():
    a = replace(
        _synthetic_motif([(0, 0, 0), (0, 0, 1)], "AB"),
        surface_gram_A2=_gram(4, 15 / 4, 241 / 64),
    )
    d = Fraction(63, 128)
    b = replace(a, sites=((0, 0, 0), (d, d, 1)))
    eps = Fraction(9, 64)

    # Cartesian lattice vectors (2,0) and (15/8,1/2), no Gram helper shared.
    def norm2(x, y):
        return (2 * x + Fraction(15, 8) * y) ** 2 + (y / 2) ** 2

    # For a two-site motif the common radius is half the shortest relative
    # displacement. Any candidate within 2*eps has both shifts in [-2,2]:
    # from |y|/2<=2*eps and |2x+(15/8)y|<=2*eps. Independent Cartesian check.
    best = min(norm2(d + i, d + j) for i, j in product(range(-2, 3), repeat=2))
    assert best < 4 * eps**2 < norm2(d, d)
    assert _patterns_agree(a, b, position_tolerance_A=float(eps))


def test_three_disks_need_more_than_pairwise_overlap():
    a = replace(
        _synthetic_motif([(0, 0, 0), (0, 0, 1), (0, 0, 2)], "ABC"),
        surface_gram_A2=_gram(),
    )
    # Acute triangle; its circumcenter is (1/8, 3/32) and radius is 5/32.
    b = replace(a, sites=((0, 0, 0), (1 / 4, 0, 1), (1 / 8, 1 / 4, 2)))
    assert not _patterns_agree(a, b, position_tolerance_A=0.15)
    result = _compare_patterns(a, b, position_tolerance_A=5 / 32)
    assert result.status is _PatternStatus.MATCH
    assert result.atom_map == (0, 1, 2)
    # Interpret the exact witness; any of the two-circle pairs can supply it.
    x, y = (
        float(c) + float(q) * sqrt(float(result.shift.radicand))
        for c, q in zip(result.shift.base, result.shift.direction, strict=True)
    )
    assert (x % 1, y % 1) == pytest.approx((1 / 8, 3 / 32), rel=0, abs=1e-15)
