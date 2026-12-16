"""Focused M02c1 candidate collection behavior using standalone search output."""

from __future__ import annotations

import csv

import pytest

from calm.interface.model import CandidateCollection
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


@pytest.fixture(scope="module")
def result(surfaces):
    return search_interfaces(
        *surfaces,
        settings=SearchSettings(
            max_principal_strain=0.15,
            max_atoms=1000,
            max_supercell_index=12,
            max_candidates=500,
        ),
    )


def test_collection_sequence_slicing_and_empty(result):
    candidates = result.candidates
    assert len(candidates) == 60
    assert candidates[-1] is result[-1]
    assert candidates[3:8].__class__ is CandidateCollection
    assert [item.occurrence_id for item in candidates[3:8]] == [
        item.occurrence_id for item in candidates
    ][3:8]
    empty = candidates.where(rank=(-2, -1))
    assert isinstance(empty, CandidateCollection)
    assert len(empty) == 0
    assert repr(empty) == "CandidateCollection(n=0)"


def test_result_reads_only_construct_collections_for_selections(result, monkeypatch):
    expected = tuple(result.candidates)
    initialize = CandidateCollection.__init__
    constructions = 0

    def count_construction(self, *args, **kwargs):
        nonlocal constructions
        constructions += 1
        initialize(self, *args, **kwargs)

    monkeypatch.setattr(CandidateCollection, "__init__", count_construction)
    assert result.best is expected[0]
    assert result[-1] is expected[-1]
    assert tuple(result) == expected
    assert all(result[i] is candidate for i, candidate in enumerate(expected))
    with pytest.raises(IndexError):
        result[len(expected)]
    assert constructions == 0

    subset = result[7:2:-1]
    assert isinstance(subset, CandidateCollection)
    assert tuple(subset) == expected[7:2:-1]
    assert constructions == 1


def test_result_projections_detach_search_evidence(result, monkeypatch):
    front = tuple(item for item in result if item.is_pareto)
    for projection in (
        result.candidates,
        result.candidate_collection,
        result[::-1],
        result.top(3),
        result.where(is_pareto=True),
        result.pareto,
    ):
        assert tuple(projection.pareto(scope="search")) == tuple(
            item for item in projection if item.is_pareto
        )
        monkeypatch.setitem(projection._search_evidence["witness"][0], "rank", -1)
        assert tuple(result.pareto) == front


def test_where_exact_range_and_source_selectors(result):
    candidates = result.candidates
    selected = candidates.where(
        score=(None, candidates[5].score),
        miller_a=candidates[5].miller_a,
        termination_bottom_b=candidates[5].surface_b.termination_bottom,
    )
    assert all(item.score <= candidates[5].score for item in selected)
    assert all(item.miller_a == candidates[5].miller_a for item in selected)
    assert [item for item in candidates if item in selected] == list(selected)
    assert candidates.where(is_pareto=True)
    with pytest.raises(ValueError, match="Unknown candidate filter"):
        candidates.where(missing=1)
    with pytest.raises(ValueError, match="inverted"):
        candidates.where(score=(1.0, 0.0))


def test_top_stable_order_and_mixed_origin_score_rejection(result, surfaces):
    candidates = result.candidates
    assert len(candidates.top(0)) == 0
    ranked = candidates.top(5, by="score")
    expected = sorted(enumerate(candidates), key=lambda pair: (pair[1].score, pair[0]))[:5]
    assert list(ranked) == [candidate for _, candidate in expected]
    reversed_result = search_interfaces(
        surfaces[1],
        surfaces[0],
        settings=SearchSettings(
            max_principal_strain=0.15,
            max_atoms=1000,
            max_supercell_index=12,
            max_candidates=500,
        ),
    )
    mixed = CandidateCollection((candidates[0], reversed_result[0]))
    with pytest.raises(ValueError, match="one search origin"):
        mixed.top(by="score")
    assert len(mixed.top(by="d_cell")) == 1


def test_search_and_collection_pareto_keep_distinct_scope_and_provenance(result):
    candidates = result.candidates
    search_front = candidates.pareto(scope="search")
    assert all(candidate.is_pareto for candidate in search_front)
    assert search_front._selection_evidence["scope"] == "search"
    assert search_front._selection_evidence["population_size"] == result.n_admitted
    assert search_front._search_evidence["search_id"] == result.scientific_id

    collection_front = candidates[:8].pareto(scope="collection")
    assert collection_front._selection_evidence["scope"] == "collection"
    assert collection_front._selection_evidence["population_size"] == 8
    # Original authoritative membership is never overwritten by recomputation.
    witness_by_key = {
        tuple(row["primitive_pair_key"]): row for row in result.admitted_population_witness
    }
    assert all(
        candidate.is_pareto
        == witness_by_key[tuple(candidate.pair_identity["primitive_pair_key"])]["is_pareto"]
        for candidate in collection_front
    )
    assert len(CandidateCollection().pareto(scope="collection")) == 0
    with pytest.raises(ValueError, match="scope"):
        candidates.pareto(scope="implicit")


def test_rows_csv_and_concise_representations(result, tmp_path):
    candidates = result.candidates.top(3).pareto(scope="collection")
    rows = candidates.to_rows()
    assert rows == [] or {
        "scientific_id", "occurrence_id", "miller_a", "miller_b",
        "termination_top_a", "termination_bottom_b", "selection_scope",
    } <= rows[0].keys()
    destination = tmp_path / "candidates.csv"
    candidates.write_table(destination)
    with destination.open(encoding="utf-8", newline="") as stream:
        records = list(csv.DictReader(stream))
    assert len(records) == len(rows)
    assert repr(result[0]).startswith("InterfaceCandidate(A=")
    assert "accepted=1392" in repr(result)
    assert "score=[" in repr(result.candidates)
