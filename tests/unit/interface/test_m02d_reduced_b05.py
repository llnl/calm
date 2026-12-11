"""Reduced-index standalone matching regression against tagged v1.0.0."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from calm.interface.search import search_interfaces
from calm.public.inputs.settings import SearchSettings
from calm.structure.tutorials import tutorial_structure
from calm.slab.surface import generate_surfaces


FIXTURE = (
    Path(__file__).resolve().parents[2]
    / "fixtures"
    / "material"
    / "m02d_reduced_b05.json"
)
MILLERS = ((1, 0, 0), (1, 1, 0), (1, 1, 1))
SELECTORS = {
    ("LiF", (1, 0, 0)): ("top", "LiF", 0),
    ("LiF", (1, 1, 0)): ("top", "LiF", 0),
    ("LiF", (1, 1, 1)): ("top", "Li", 0),
    ("Li2O", (1, 0, 0)): ("bottom", "O", 1),
    ("Li2O", (1, 1, 0)): ("bottom", "Li₂O", 0),
    ("Li2O", (1, 1, 1)): ("bottom", "O", 2),
}


def _geometry_digest(atoms) -> str:
    from calm.keys._canonical_v2 import (
        CanonicalIdentityDomain,
        canonical_identity_digest_v2,
    )

    return canonical_identity_digest_v2(
        {
            "numbers": np.asarray(atoms.numbers, dtype=np.int64),
            "cell": np.asarray(atoms.cell.array, dtype=np.float64),
            "positions": np.asarray(atoms.positions, dtype=np.float64),
            "pbc": np.asarray(atoms.pbc, dtype=np.bool_),
        },
        domain=CanonicalIdentityDomain.REGRESSION_SIGNATURE,
    )


@pytest.fixture(scope="module")
def qualification():
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    generated = {}
    surfaces = {}
    for material, tutorial in (("LiF", "lif"), ("Li2O", "li2o")):
        for miller in MILLERS:
            collection = generate_surfaces(
                tutorial_structure(tutorial), miller=miller, layers=3, vacuum=10.0
            )
            records = []
            face, label, shift = SELECTORS[(material, miller)]
            for surface in collection:
                row = {
                    "numbers": surface.to_ase().numbers.tolist(),
                    "top": surface.termination_top,
                    "bottom": surface.termination_bottom,
                    "shift": surface.termination_shift,
                    "n_atoms": surface.n_atoms,
                    "geometry_sha256": _geometry_digest(surface.to_ase()),
                    "cell_ASE_rows_A": surface.to_ase().cell.array.tolist(),
                    "positions_A": surface.to_ase().positions.tolist(),
                    "transforms": surface.transforms,
                }
                records.append(row)
                face_label = (
                    surface.termination_top if face == "top" else surface.termination_bottom
                )
                if face_label == label and surface.termination_shift == shift:
                    assert (material, miller) not in surfaces
                    surfaces[(material, miller)] = surface
            generated[(material, miller)] = records
    return fixture, generated, surfaces


def test_six_unoptimized_surface_families_match_baseline_geometry_and_transforms(
    qualification,
):
    fixture, generated, _ = qualification
    expected_families = fixture["families"]
    assert len(expected_families) == 6
    for expected in expected_families:
        key = (expected["material"], tuple(expected["miller"]))
        actual = generated[key]
        assert len(actual) == len(expected["terminations"])
        for actual_row, expected_row in zip(actual, expected["terminations"], strict=True):
            assert (
                actual_row["top"], actual_row["bottom"], actual_row["shift"]
            ) == (
                expected_row["top"],
                expected_row["bottom"],
                expected_row["shift"],
            )
            assert actual_row["n_atoms"] == expected_row["n_atoms"]
            assert actual_row["numbers"] == expected_row["numbers"]
            assert actual_row["cell_ASE_rows_A"] == expected_row["cell_ASE_rows_A"]
            expected_transform = expected_row["transform"]
            actual_transform = actual_row["transforms"]
            if actual_transform is None:
                actual_transform = actual_row["info"]["calm_oriented_slab_transforms"]
            expected_transform = (
                expected_transform.get("transforms", expected_transform)
                if isinstance(expected_transform, dict)
                else expected_transform
            )
            for field in (
                "U", "S_conv_to_surface_col", "U_inplane_col", "P_supercell_row",
                "R_conv_to_slab", "supercell_reference", "miller_primitive",
            ):
                assert field in actual_transform
                assert actual_transform[field] == expected_transform[field]
            delta = max(
                (
                    abs(float(a) - float(b))
                    for actual_position, expected_position in zip(
                        actual_row["positions_A"], expected_row["baseline_positions_A"],
                        strict=True,
                    )
                    for a, b in zip(actual_position, expected_position, strict=True)
                ),
                default=0.0,
            )
            position_scale = max(
                1.0,
                float(np.max(np.abs(actual_row["cell_ASE_rows_A"]))),
                float(np.max(np.abs(actual_row["positions_A"]))),
            )
            roundoff_envelope = 32 * np.finfo(np.float64).eps * position_scale
            assert delta <= roundoff_envelope
            for field, value in expected_row["transform"].items():
                if field in actual_transform:
                    assert actual_transform[field] == value

    assert fixture["comparison_policy"]["surface_geometry"].startswith(
        "Element order, ASE cell"
    )


def test_nine_reduced_cost_pairs_match_v100_candidates_and_enumeration(qualification):
    fixture, _, surfaces = qualification
    settings = SearchSettings(
        max_principal_strain=0.10,
        max_supercell_index=3,
        max_atoms=1000,
        max_candidates=1_000_000,
        mismatch_weight=0.5,
    )
    assert len(fixture["pairs"]) == 9
    for expected in fixture["pairs"]:
        hkl_a = tuple(expected["lif_miller"])
        hkl_b = tuple(expected["li2o_miller"])
        result = search_interfaces(
            surfaces[("LiF", hkl_a)], surfaces[("Li2O", hkl_b)], settings=settings
        )
        assert result.n_accepted_correspondences == expected["accepted_descriptions"]
        assert result.n_admitted == expected["admitted"]
        assert result.n_retained == expected["retained"]
        assert result.truncated is expected["truncated"]
        assert len(result.admitted_population_witness) == expected["admitted"]
        assert len(result) == len(expected["candidates"])
        actual_rows = []
        for candidate in result:
            actual_rows.append(
                {
                    "rank": candidate.rank,
                    "primitive_pair_key": candidate.pair_identity["primitive_pair_key"],
                    "pair_identity": candidate.pair_identity,
                    "supercell_a_N_tot": candidate.supercell_a.tolist(),
                    "supercell_b_N_tot": candidate.supercell_b.tolist(),
                    "score": candidate.score,
                    "principal_strains": candidate.principal_strains.tolist(),
                    "d_cell": candidate.d_cell,
                    "d_area": candidate.d_area,
                    "d_shape": candidate.d_shape,
                    "d_size": candidate.d_size,
                    "rel_da": candidate.rel_da,
                    "rel_db": candidate.rel_db,
                    "d_gamma_deg": candidate.d_gamma_deg,
                    "n_atoms_estimate": candidate.n_atoms_estimate,
                    "is_pareto": candidate.is_pareto,
                    "pareto_rank": candidate.pareto_rank,
                    "pareto_d_cell_key": candidate.pareto_d_cell_key,
                }
            )
        assert actual_rows == expected["candidates"]
        audit = result.audit
        for section, expected_counts in expected["enumeration"].items():
            if section in {"identity_reduction", "search_space"}:
                assert audit.get(section) == expected_counts
            else:
                assert audit["totals"][section] == expected_counts
        assert audit["pairs"] == expected["enumeration_by_k"]["pairs"]
        assert audit["surface_A"] == expected["enumeration_by_k"]["surface_A"]
        assert audit["surface_B"] == expected["enumeration_by_k"]["surface_B"]
        witness_by_key = {
            tuple(row["primitive_pair_key"]): row
            for row in result.admitted_population_witness
        }
        assert list(witness_by_key) == [
            tuple(candidate["primitive_pair_key"])
            for candidate in expected["candidates"]
        ]
        for candidate in expected["candidates"]:
            witness = witness_by_key[tuple(candidate["primitive_pair_key"])]
            assert candidate["rank"] == witness["rank"]
            assert candidate["score"] == witness["score"]
            assert candidate["is_pareto"] == witness["is_pareto"]
        assert len(result.pareto) == expected["pareto_count"]
        assert result.verify_identity()


def test_fixture_captures_empty_pair_populations_and_full_settings():
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert fixture["baseline_provenance"]["tag"] == "v1.0.0"
    assert len(fixture["baseline_provenance"]["peeled_commit"]) == 40
    assert fixture["settings"] == {
        "max_principal_strain": 0.1,
        "max_supercell_index": 3,
        "max_atoms": 1000,
        "max_candidates": 1_000_000,
        "mismatch_weight": 0.5,
        "layers": 3,
        "vacuum_A_per_side": 10.0,
    }
    assert len([row for row in fixture["pairs"] if row["admitted"] == 0]) == 8
    assert sum(row["admitted"] for row in fixture["pairs"]) == 1
