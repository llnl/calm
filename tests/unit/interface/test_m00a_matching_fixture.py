"""Compact regression coverage for the captured M00a B01 matching search."""

from __future__ import annotations

import json
from pathlib import Path

from calm.analysis.pareto import canonical_d_cell_key


FIXTURE = (
    Path(__file__).resolve().parents[2]
    / "fixtures"
    / "material"
    / "m00a_b01_matching.json"
)


def _fixture() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def test_b01_settings_and_complete_population_are_distinct_from_retention() -> None:
    fixture = _fixture()
    settings = fixture["search"]["effective_settings"]
    assert settings == {
        "max_principal_strain": 0.15,
        "max_atoms": 1000,
        "max_supercell_index": 12,
        "max_candidates": 500,
        "mismatch_weight": 0.5,
        "cond_max": 1_000_000.0,
        "surface_symmetry_mode": "discover",
        "surface_symprec": 1e-5,
        "surface_angle_tolerance": 1e-8,
        "surface_metric_tolerance": 1e-5,
    }
    complete = fixture["complete_population"]
    assert complete["admitted_descriptions"] == 1392
    assert complete["final_admitted_coupled_classes"] == 60
    assert complete["retained_candidates"] == 60
    assert fixture["search"]["retained_count"] == 60
    assert fixture["search"]["retention_is_complete_for_case"] is True
    assert complete["is_truncated"] is False
    assert len(fixture["enumeration_audit"]["pairs"]) == 12


def test_b01_ordered_faces_exact_maps_metrics_and_front_membership() -> None:
    fixture = _fixture()
    surfaces = fixture["case"]["ordered_surfaces"]
    assert surfaces["A"]["contact_face"] == "top"
    assert surfaces["B"]["contact_face"] == "bottom"
    candidates = fixture["search"]["retained_candidates"]
    assert [candidate["rank"] for candidate in candidates] == list(range(60))
    assert len({tuple(candidate["pair_identity"]["primitive_pair_key"]) for candidate in candidates}) == 60
    assert sum(candidate["is_pareto"] for candidate in candidates) == 2
    assert [candidate["rank"] for candidate in candidates if candidate["is_pareto"]] == [0, 1]

    best = candidates[0]
    assert best["supercell_a_N_tot"] == [[2, -1], [1, 2]]
    assert best["supercell_b_N_tot"] == [[-2, 0], [0, -2]]
    assert best["pair_identity"] == {
        "key_version": 1,
        "primitive_pair_key": [-2, -5, 1, 0, -2, -4, 0, 2],
        "pair_symmetry_policy": "full",
        "correspondence_orientation": "proper",
        "material_exchange_identified": False,
    }
    assert best["n_atoms_estimate"] == 88
    assert best["d_cell"] == 0.054181595117068625
    assert best["match_score"] == 0.2532191421502535
    assert best["is_pareto"] is True
    assert best["pareto_rank"] == 1
    assert best["pareto_d_cell_key"] == canonical_d_cell_key(best["d_cell"])


def test_b04_admitted_and_retained_counts_from_audit_are_not_interchangeable() -> None:
    fixture = _fixture()
    audit = fixture["enumeration_audit"]
    assert audit["identity_reduction"]["unique_final_pair_classes"] == 60
    assert audit["identity_reduction"]["admitted_descriptions"] == 1392
    assert audit["totals"]["pairs"]["primitive_classes_created"] == 60
    assert fixture["search"]["effective_settings"]["max_candidates"] == 500
    assert len(fixture["search"]["retained_candidates"]) == 60
