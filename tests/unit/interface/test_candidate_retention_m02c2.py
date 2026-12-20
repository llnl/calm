"""M02c2 ranking/retention qualification of the standalone B01 search."""

from __future__ import annotations

import pytest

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


def test_retention_boundary_tied_scores_use_kernel_secondary_order(surfaces):
    # Size alone gives an exact score tie without assuming identical strain
    # roundoff for distinct geometries.
    full = search_interfaces(*surfaces, settings=_settings(mismatch_weight=0))
    tied = [c for c in full if c.n_atoms_estimate == 176]
    assert len(tied) == 7 and len({c.score for c in tied}) == 1
    assert tied[0].d_cell < tied[-1].d_cell
    assert tied == sorted(
        tied, key=lambda c: (c.d_cell, tuple(c.pair_identity["primitive_pair_key"]))
    )
    start = tied[0].rank
    stop = start + 3
    capped = search_interfaces(
        *surfaces, settings=_settings(mismatch_weight=0, max_candidates=stop)
    )
    expected = [c.pair_identity for c in tied[:3]]
    assert [c.pair_identity for c in capped[start:]] == expected
    assert [c.pair_identity for c in full.candidates[start:].top(3, by="score")] == expected


def test_retention_boundaries_preserve_raw_score_order(surfaces):
    full = search_interfaces(*surfaces, settings=_settings())
    tie_group = full[52:58]
    scores = [candidate.score for candidate in tie_group]
    assert scores == sorted(scores)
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
