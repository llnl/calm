"""M02c2 ranking/retention qualification of the standalone B01 search."""

from __future__ import annotations

import math
from itertools import permutations

import pytest

from calm.interface.matching._orchestrator import _rank_class_keys
from calm.interface.search import search_interfaces
from calm.interface.settings import SearchSettings
from calm.structure.tutorials import tutorial_structure
from calm.slab.surface import generate_surfaces


@pytest.fixture(scope="module")
def surfaces():
    a = generate_surfaces(
        tutorial_structure("lif"), miller=(1, 0, 0), layers=4, vacuum=15.0
    ).one(termination_top="LiF", termination_shift=0)
    b = generate_surfaces(
        tutorial_structure("li2o"), miller=(1, 0, 0), layers=4, vacuum=15.0
    ).one(termination_bottom="O", termination_shift=1)
    return a, b


def _settings(**overrides):
    values = {
        "max_principal_strain": 0.15,
        "max_atoms": 1000,
        "max_supercell_index": 12,
        "max_candidates": 500,
        "mismatch_weight": 0.5,
        "cond_max": 1_000_000.0,
    }
    values.update(overrides)
    return SearchSettings(**values)


def test_b01_discrete_population_and_pareto_membership(surfaces):
    result = search_interfaces(*surfaces, settings=_settings())
    assert len(result) == result.n_admitted == 60
    assert [candidate.rank for candidate in result] == list(range(60))
    assert len({candidate.scientific_id for candidate in result}) == 60
    assert [candidate.rank for candidate in result if candidate.is_pareto] == [0, 1]


@pytest.mark.parametrize(
    ("cap", "expected_retained", "expected_truncated"),
    ((0, 0, True), (1, 1, True), (None, 25, True)),
)
def test_retention_caps_preserve_population_and_full_search_pareto(
    surfaces, cap, expected_retained, expected_truncated
):
    result = search_interfaces(*surfaces, settings=_settings(max_candidates=cap))
    assert result.n_accepted_correspondences == 1392
    assert result.n_admitted == 60
    assert result.n_retained == expected_retained
    assert result.settings.max_candidates == (25 if cap is None else cap)
    assert result.truncated is expected_truncated
    assert len(result.admitted_population_witness) == 60
    assert len(result.pareto) == min(2, expected_retained)
    assert all(candidate.pareto_population_size == 60 for candidate in result)
    assert [candidate.is_pareto for candidate in result] == [
        result.admitted_population_witness[candidate.rank]["is_pareto"]
        for candidate in result
    ]
    assert result.verify_identity()


def test_none_retention_setting_uses_effective_default_cap(surfaces):
    result = search_interfaces(*surfaces, settings=_settings(max_candidates=None))
    assert result.requested_settings.max_candidates is None
    assert result.settings.max_candidates == 25
    assert result.n_admitted == 60
    assert result.n_retained == 25
    assert result.truncated
    assert [candidate.rank for candidate in result] == list(range(25))


def test_empty_matching_population_returns_empty_complete_result(surfaces):
    result = search_interfaces(*surfaces, settings=_settings(max_atoms=1))
    assert result.n_accepted_correspondences == 0
    assert result.n_admitted == result.n_retained == 0
    assert result.complete and not result.truncated
    assert len(result.admitted_population_witness) == 0
    assert len(result.pareto) == 0
    assert result.verify_identity()


def test_class_order_is_anchored_inclusive_and_independent_of_traversal():
    eps = math.ulp(1.0)
    edge = 0.5 + 64 * eps
    # Each adjacent score gap fits, but the third exceeds the first anchor.
    # The second band must start afresh even when the third key is smallest.
    ranks = {
        (4,): (0.5, 0.25, 8),
        (3,): (edge, 0.25 + 64 * eps, 8),
        (2,): (math.nextafter(edge, math.inf), 0.25, 8),
        (1,): (0.5 + 96 * eps, 0.25, 8),
    }
    assert _rank_class_keys({}) == []
    for order in permutations(ranks):
        assert _rank_class_keys({k: ranks[k] for k in order}) == [(3,), (4,), (1,), (2,)]


def test_class_order_distance_size_and_separated_scores():
    eps = math.ulp(1.0)
    edge = 2 + 128 * eps
    ranks = {
        (1,): (0.5, math.nextafter(edge, math.inf), 4),
        (2,): (0.5, 2.0, 8),
        (3,): (0.5, edge, 6),
    }
    assert _rank_class_keys(ranks) == [(3,), (2,), (1,)]
    for delta in (-eps, eps, -0.01, 0.01):
        ranks = {(1,): (0.5 + delta, 0.25, 8), (2,): (0.5, 0.25, 8)}
        expected = [(2,), (1,)] if delta == 0.01 else [(1,), (2,)]
        assert _rank_class_keys(ranks) == expected


def test_cu_ni_six_orientations_keep_one_order_through_selection():
    slabs = [
        generate_surfaces(
            tutorial_structure(key), miller=(1, 1, 1), layers=3, vacuum=0
        ).one(termination_shift=0)
        for key in ("cu", "ni")
    ]
    controls = dict(
        max_supercell_index=1, max_atoms=200, max_principal_strain=0.05,
        surface_symmetry_mode="identity_only",
    )
    result = search_interfaces(*slabs, **controls)
    assert result.n_accepted_correspondences == result.n_admitted == len(result) == 6
    keys = [tuple(c.pair_identity["primitive_pair_key"]) for c in result]
    assert len(set(keys)) == 6 and keys == sorted(keys)
    assert result.best.supercell_b.tolist() == [[-1, -1], [0, -1]]
    assert result[2].supercell_b.tolist() == [[-1, 0], [-1, -1]]
    assert result.best is result.top()[0] is result.pareto.top()[0]
    assert list(result[::-1].top(6)) == list(result)
    assert list(result.where(rank=(2, 5)).top(2)) == list(result[2:4])
    for i, (c, row) in enumerate(zip(result, result.admitted_population_witness, strict=True)):
        assert row["rank"] == c.rank == i and row["score"] == c.score
        assert tuple(row["primitive_pair_key"]) == keys[i]
        assert c in result.where(score=c.score)
    for cap in (1, 3):
        limited = search_interfaces(*slabs, max_candidates=cap, **controls)
        assert limited.admitted_population_witness == result.admitted_population_witness
        assert [c.scientific_id for c in limited] == [c.scientific_id for c in result[:cap]]


def test_retention_boundary_tied_scores_use_kernel_secondary_order(surfaces):
    # Size alone gives an exact score tie without assuming identical strain
    # roundoff for distinct geometries.
    full = search_interfaces(*surfaces, settings=_settings(mismatch_weight=0))
    tied = [c for c in full if c.n_atoms_estimate == 176]
    assert len(tied) == 7 and len({c.score for c in tied}) == 1
    distances = [c.d_cell for c in tied[1:]]
    assert tied[0].d_cell + 64 * math.ulp(1.0) < min(distances)
    assert max(distances) - min(distances) <= 64 * math.ulp(1.0)
    assert tied[1:] == sorted(tied[1:], key=lambda c: tuple(c.pair_identity["primitive_pair_key"]))
    start = tied[0].rank
    stop = start + 3
    capped = search_interfaces(
        *surfaces, settings=_settings(mismatch_weight=0, max_candidates=stop)
    )
    expected = [c.pair_identity for c in tied[:3]]
    assert [c.pair_identity for c in capped[start:]] == expected
    assert [c.pair_identity for c in full.candidates[start:].top(3, by="score")] == expected


def test_retention_boundaries_preserve_full_population_tie_order(surfaces):
    full = search_interfaces(*surfaces, settings=_settings())
    tie_group = full[52:58]
    scores = [candidate.score for candidate in tie_group]
    assert max(scores) - min(scores) <= 64 * math.ulp(1.0)
    keys = [tuple(c.pair_identity["primitive_pair_key"]) for c in tie_group]
    assert keys == sorted(keys)
    assert [candidate.rank for candidate in tie_group] == [52, 53, 54, 55, 56, 57]
    capped = search_interfaces(*surfaces, settings=_settings(max_candidates=4))
    expected = [candidate for candidate in full if candidate.is_pareto][:2]
    expected.extend(candidate for candidate in full if not candidate.is_pareto)
    expected = expected[:4]
    assert [candidate.scientific_id for candidate in capped] == [
        candidate.scientific_id for candidate in expected
    ]
    cut_tie = search_interfaces(*surfaces, settings=_settings(max_candidates=55))
    assert [candidate.rank for candidate in cut_tie][-1] == 54
    assert [candidate.pair_identity for candidate in cut_tie] == [
        candidate.pair_identity for candidate in full[:55]
    ]
    tied_top = full.candidates[52:55].top(3, by="score")
    assert [candidate.rank for candidate in tied_top] == [52, 53, 54]
    cap_inside_tie = search_interfaces(*surfaces, settings=_settings(max_candidates=53))
    assert [candidate.rank for candidate in cap_inside_tie][-3:] == [50, 51, 52]
    assert [candidate.pair_identity for candidate in cap_inside_tie] == [
        candidate.pair_identity for candidate in full[:53]
    ]


def test_collection_ranking_matches_full_search_and_is_stable(surfaces):
    result = search_interfaces(*surfaces, settings=_settings())
    ranked = result.candidates.top(12, by="score")
    assert [candidate.scientific_id for candidate in ranked] == [
        candidate.scientific_id for candidate in result[:12]
    ]
    assert [candidate.rank for candidate in result.candidates.top(8, by="rank")] == list(
        range(8)
    )
