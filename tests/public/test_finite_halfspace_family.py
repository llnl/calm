"""S03 family qualification: closed inputs, independent Cartesian evidence."""

from dataclasses import FrozenInstanceError, replace
from itertools import combinations

import numpy as np
import pytest

pytest.importorskip("ase")
pytest.importorskip("spglib")

from ase import Atoms
from ase.build import bulk as ase_bulk
from ase.data import atomic_numbers

from calm.bulk.bulk import Bulk
from calm.slab.oriented import _finite_halfspace_family as family
from calm.slab.oriented._finite_halfspace import _PatternStatus
from calm.slab.oriented._finite_halfspace_family import (
    _FamilyUnresolved,
    _audit_family,
    _resolved_gaps,
)
from calm.slab.oriented.termination_identity import (
    StackingOrderExhausted,
    enumerate_decorated_termination_classes,
)
from calm.slab.oriented.terminations import _extract_decorated_periodic_layers
from test_finite_halfspace_audit import _one
from test_oblique_cut_oracle import (
    TOL_A,
    _assert_same_motif,
    _bulk,
    _enumerated_sites,
    _independent_frame,
)

_I = ((1, 0), (0, 1))
_MINUS_I = ((-1, 0), (0, -1))
_HKL = (1, 1, 1)


def test_signed_albite_all_atomic_gaps_and_both_directed_motifs_match_cartesian_oracle():
    _, bulk = _bulk("albite")
    audit = _audit_family(bulk, hkl=_HKL)
    assert audit.version == "private-finite-gap-family/1"
    assert audit.hkl == _HKL and audit.operations == (_I,)
    assert tuple(f.direction for f in audit.faces) == (-1, 1)
    assert audit.primitive_symbols == tuple(bulk.prim.get_chemical_symbols())
    np.testing.assert_array_equal(audit.conventional_cell_A, bulk.conv.cell.array)
    assert dict(audit.work_limits)["max_candidates"] == 32
    with pytest.raises(FrozenInstanceError):
        audit.gaps[0].cut = 0
    cell = np.array(audit.oriented_cell_A)
    r = np.array(audit.rotation_to_slab)
    parent, d, m = _independent_frame(bulk, _HKL, r, cell, 1)
    assert audit.primitive_miller == tuple(m)
    # Independent integer parent-image tiling in a right Cartesian prism.
    # It gets the occupied heights from 3D clipping, not the family code,
    # CALM's termination enumeration, or the chosen cut roots.
    numbers, sites = _enumerated_sites(parent, r, cell[:2], d, np.zeros(3))
    assert len(sites) == len(parent) == 26
    assert sorted(numbers) == sorted(parent.numbers)
    heights = np.sort(sites[:, 2])
    lower = heights
    upper = np.r_[heights[1:], heights[0] + d]
    assert min(upper - lower) > 0.00228

    signatures = [[], []]
    for idx, (gap, lo, hi) in enumerate(zip(audit.gaps, lower, upper, strict=True)):
        cut = float(gap.cut)
        np.testing.assert_allclose(
            heights[0] + d * np.array([float(gap.lower), float(gap.upper), cut]),
            [lo, hi, (lo + hi) / 2],
            rtol=0,
            atol=TOL_A,
        )
        assert lo + TOL_A < heights[0] + cut * d < hi - TOL_A
        origin = np.array([0.0, 0.0, heights[0]]) + cut * cell[2]
        first_numbers, first_coords = _enumerated_sites(parent, r, cell[:2], d, origin)
        ref_numbers, ref = _enumerated_sites(parent, r, cell[:2], 3 * d, origin)
        assert len(ref_numbers) == 3 * len(parent)
        for face_id, face in enumerate(audit.faces):
            z = face.direction * first_coords[:, 2]
            z -= z.min()
            signatures[face_id].append(
                np.concatenate(
                    [np.sort(z[first_numbers == n]) for n in sorted(set(numbers))]
                )
            )
            expected = ref.copy()
            depth = face.direction * ref[:, 2]
            expected[:, 2] = depth - depth.min()
            if face.direction == -1:
                # The upper motif is rooted in the last reference step.
                expected[:, :2] -= 2 * cell[2, :2] @ np.linalg.inv(cell[:2, :2])
            motif = face.motifs[idx]
            assert motif.direction == face.direction
            tiled = np.vstack(
                [
                    np.array(motif.sites)
                    + [k * float(motif.advance[0]), k * float(motif.advance[1]), k * d]
                    for k in range(3)
                ]
            )
            observed_numbers = np.tile([atomic_numbers[s] for s in motif.symbols], 3)
            _assert_same_motif(
                observed_numbers,
                tiled @ np.vstack([cell[:2], [0, 0, 1]]),
                ref_numbers,
                expected,
                cell[:2],
            )

    singles = tuple((i,) for i in range(26))
    assert len(audit.gaps) == 26
    for face, depths in zip(audit.faces, signatures, strict=True):
        # Sorted species-resolved depth bottleneck excludes every pair
        # regardless of what lateral operations were tried.
        minimum = min(np.max(np.abs(a - b)) for a, b in combinations(depths, 2))
        assert minimum > 0.2284
        assert [
            (record.source, record.target, record.operation, record.inverse)
            for record in face.comparisons
        ] == [(i, j, _I, _I) for i, j in combinations(range(26), 2)]
        assert all(
            rec.forward.status is rec.reverse.status is _PatternStatus.NO_MATCH
            for rec in face.comparisons
        )
        assert face.classes == singles
    assert audit.ordered_observation_classes == singles

    import calm

    with pytest.raises(StackingOrderExhausted, match="max_order=96"):
        calm.generate_surfaces(
            calm.Material.from_ase(parent, property_policy="original_only"),
            miller=_HKL,
            layers=2,
        )


def _hcp():
    return Bulk(ase_bulk("Mg", "hcp", a=3.2, c=5.2))


def test_positive_hcp_directed_control_agrees_with_v2():
    bulk = _hcp()
    hkl = (0, 0, 1)
    ops = (_I, _MINUS_I)
    audit = _audit_family(bulk, hkl=hkl, operations=ops)
    one = _one(bulk, hkl)
    layers, period, advance = _extract_decorated_periodic_layers(
        one.block, layer_tolerance_A=0.3
    )
    expected = tuple(
        item.equivalent_layer_indices
        for item in enumerate_decorated_termination_classes(
            layers,
            normal_period_A=period,
            stacking_translation_frac=advance,
            slab_repeat_count=1,
            symmetry_operations=ops,
        )
    )
    assert expected == ((0, 1),)
    for face in audit.faces:
        assert face.classes == expected
        identity, inverted = face.comparisons
        assert (
            identity.forward.status
            is identity.reverse.status
            is _PatternStatus.NO_MATCH
        )
        assert inverted.operation == inverted.inverse == _MINUS_I
        for direction in (inverted.forward, inverted.reverse):
            assert direction.status is _PatternStatus.MATCH
            assert direction.atom_map == (1, 0)
            assert direction.shift is not None
    # These are independent face observations, not a joint slab witness.
    assert audit.ordered_observation_classes == expected


def test_actual_depth_tolerance_chain_is_withheld_not_transitively_merged():
    bulk = Bulk(
        Atoms(
            "Cu4",
            positions=[[0, 0, z] for z in (0.0, 1.0, 2.0, 3.1)],
            cell=[2.8, 3.4, 4.2],
            pbc=True,
        ),
        symprec=1e-8,
        no_idealize=True,
    )
    with pytest.raises(_FamilyUnresolved, match="non-clique"):
        _audit_family(bulk, hkl=(0, 0, 1), depth_tolerance_A=0.15)


@pytest.mark.parametrize(
    ("phases", "message"),
    [
        ([0.0, 1 - 1e-12], "periodic seam"),
        ([0.0, 0.5, 0.5 + 1e-12], "unresolved occupied"),
        ([0.0, 1.0], "unresolved occupied"),
    ],
)
def test_frozen_gap_inventory_rejects_ambiguous_planes(phases, message):
    with pytest.raises(_FamilyUnresolved, match=message):
        _resolved_gaps(phases, max_candidates=32)


@pytest.mark.parametrize(
    ("budgets", "message"),
    [
        (dict(max_candidates=1), "Candidate gap budget"),
        (dict(max_pairs=1), "relation is unresolved"),
        (dict(max_lifts=1), "relation is unresolved"),
        (dict(max_verify_lifts=1), "Reciprocal witness lift budget exhausted"),
    ],
)
def test_resource_caps_return_no_partial_family(budgets, message):
    with pytest.raises(_FamilyUnresolved, match=message):
        _audit_family(_hcp(), hkl=(0, 0, 1), operations=(_I, _MINUS_I), **budgets)


def test_nonuniform_operation_set_is_not_certified():
    with pytest.raises(_FamilyUnresolved, match="inexact plane isometry"):
        _audit_family(_hcp(), hkl=(0, 0, 1), operations=(_I, ((1, 4), (0, 1))))
    with pytest.raises(ValueError, match="including identity"):
        _audit_family(_hcp(), hkl=(0, 0, 1), operations=(_MINUS_I,))


def test_inconsistent_reciprocal_decisions_return_no_family(monkeypatch):
    compare = family._compare_patterns
    calls = []

    def asymmetric(*args, **kwargs):
        result = compare(*args, **kwargs)
        calls.append(result.status)
        if len(calls) == 2:
            assert result.status is _PatternStatus.NO_MATCH
            return replace(result, status=_PatternStatus.MATCH)
        return result

    monkeypatch.setattr(family, "_compare_patterns", asymmetric)
    with pytest.raises(_FamilyUnresolved, match="inverse-operation decisions disagree"):
        _audit_family(_hcp(), hkl=(0, 0, 1))


def test_corrupted_atom_bijection_returns_no_family(monkeypatch):
    compare = family._compare_patterns

    def corrupt(*args, **kwargs):
        result = compare(*args, **kwargs)
        if result.status is _PatternStatus.MATCH:
            return replace(result, atom_map=(0, 0))
        return result

    monkeypatch.setattr(family, "_compare_patterns", corrupt)
    with pytest.raises(_FamilyUnresolved, match="invalid physical witness"):
        _audit_family(_hcp(), hkl=(0, 0, 1), operations=(_I, _MINUS_I))
