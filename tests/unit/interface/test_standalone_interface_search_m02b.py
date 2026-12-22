"""M02b standalone search regression against the frozen M02a B01 fixture."""

from __future__ import annotations

import json
import math
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest
import spglib

import calm
from calm.interface.matching import _orchestrator as matching
from calm.interface.model import CandidateCollection, InterfaceCandidate
from calm.interface.search import IncompleteSearchError, search_interfaces
from calm.interface.settings import SearchSettings
from calm.structure.tutorials import tutorial_structure
from calm.slab.surface import generate_surfaces


FIXTURE = (
    Path(__file__).resolve().parents[2]
    / "fixtures"
    / "material"
    / "m00a_b01_matching.json"
)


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
    settings = SearchSettings(
        max_principal_strain=0.15,
        max_atoms=1000,
        max_supercell_index=12,
        max_candidates=500,
        mismatch_weight=0.5,
        cond_max=1_000_000.0,
    )
    return search_interfaces(*surfaces, settings=settings)


@pytest.fixture(scope="module")
def zero_retention_result(surfaces):
    return search_interfaces(*surfaces, settings=SearchSettings(max_candidates=0))


@pytest.fixture
def fresh_zero_retention_result(surfaces):
    return search_interfaces(*surfaces, settings=SearchSettings(max_candidates=0))


def _assert_b01_audit(actual, frozen):
    expected = deepcopy(frozen)
    for side in ("surface_symmetry_A", "surface_symmetry_B"):
        assert frozen[side]["backend_version"] == "2.8.0"
        expected[side]["backend_version"] = spglib.__version__
    assert actual == expected


def test_b01_all_retained_candidates_and_audit_match_fixture(result):
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    _assert_b01_audit(result.audit, fixture["enumeration_audit"])
    assert len(result.candidates) == 60
    assert result.n_accepted_correspondences == 1392
    assert result.n_admitted == 60
    assert result.n_retained == 60
    assert result.complete and not result.truncated
    assert result.audit["identity_reduction"]["admitted_descriptions"] == 1392
    assert result.audit["identity_reduction"]["unique_final_pair_classes"] == 60
    assert len(result.admitted_population_witness) == 60
    assert result.admitted_population_witness == result.to_dict()["admitted_population_witness"]
    assert result.verify_identity()
    assert len(result.pareto) == 2
    assert result.best is result[0]
    assert result[0].principal_strains.shape == (2,)
    assert result[0].buildable and result[0].buildability_reason is None
    assert result[0].origin["accepted_correspondences"] == 1392
    assert result[0].origin["retained_count"] == 60
    assert result[0].origin["population_digest"] == result.admitted_population_digest


@pytest.fixture(scope="module")
def population(surfaces, result):
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    a, b = surfaces
    groups = defaultdict(list)
    original = matching._consider_candidate

    def observe(*args, **kw):
        # Capture inputs upstream of both coalescence and ranking.
        groups[kw["pair_canonicalization"].key].append((kw["geometry"], kw["source"]))
        return original(*args, **kw)

    with patch.object(matching, "_consider_candidate", observe):
        observed = calm.search_interfaces(a, b, **fixture["search"]["effective_settings"])
    assert observed.admitted_population_witness == result.admitted_population_witness
    return fixture, groups, observed


def _source_fields(g, s):
    # Map the built basis back to the enumerated source using exact 2x2 arithmetic.
    (a, b), (c, d) = g.build_right.tolist()
    assert a * d - b * c == 1
    right = np.array([[d, -b], [-c, a]]) @ np.array(
        s.factorization.source_right_factor
    ).reshape(2, 2)
    pair = np.array(s.source_pair).reshape(4, 2)
    assert np.array_equal(g.build_matrix @ right, pair)
    return {
        "representative_source_H_A": s.member_a.H.tolist(),
        "representative_source_H_B": s.member_b.H.tolist(),
        "representative_source_N_A": s.member_a.oriented_N.tolist(),
        "representative_source_N_B": s.member_b.oriented_N.tolist(),
        "representative_correspondence_U_B": np.array(s.correspondence)
        .reshape(2, 2)
        .tolist(),
        "representative_source_pair_matrix": pair.tolist(),
        "representative_source_right_factor": right.tolist(),
    }


def test_b01_historical_classes_and_recipes_remain_admitted(population, surfaces):
    fixture, groups, result = population
    _assert_b01_audit(result.audit, fixture["enumeration_audit"])
    assert result.n_accepted_correspondences == sum(map(len, groups.values())) == 1392
    assert result.n_admitted == result.n_retained == len(groups) == 60
    assert result.complete and not result.truncated and result.verify_identity()
    actual = {tuple(c.pair_identity["primitive_pair_key"]): c for c in result}
    historical = fixture["search"]["retained_candidates"]
    assert len(actual) == len(historical) == 60
    assert (
        actual.keys()
        == groups.keys()
        == {tuple(r["pair_identity"]["primitive_pair_key"]) for r in historical}
    )
    for row in historical:
        key = tuple(row["pair_identity"]["primitive_pair_key"])
        candidate = actual[key]
        assert candidate.pair_identity == row["pair_identity"]
        assert candidate.occurrence_identity_valid
        assert candidate.n_atoms_estimate == row["n_atoms_estimate"]
        for field in ("is_pareto", "pareto_rank", "pareto_d_cell_key", "d_size"):
            assert getattr(candidate, field) == row[field]
        source = row["source_provenance"]
        for field in (
            "source_count",
            "source_index_pairs",
            "minimum_source_indices",
            "repeat_indices",
        ):
            assert candidate.source_provenance[field] == source[field]
        old_maps = row["supercell_a_N_tot"] + row["supercell_b_N_tot"]
        old_fields = {
            k: v for k, v in source.items() if k.startswith("representative_")
        }
        historical_matches = [
            g for g, s in groups[key]
            if g.build_matrix.tolist() == old_maps and _source_fields(g, s) == old_fields
        ]
        assert len(historical_matches) == 1
        old = historical_matches[0]
        _check_physical_metrics(
            surfaces, old.build_matrix, old.ai_strain.principal_strains,
            (old.ai_strain.d_cell, old.ai_strain.d_area, old.ai_strain.d_shape),
        )


def _batch(entries):
    # Independent reduction of the full list, with no running rank or float buckets.
    budget = 64 * np.finfo(float).eps
    minimum = min(g.match_score for g, _ in entries)
    near = [(g, s) for g, s in entries if g.match_score - minimum <= budget]
    distance = min(g.ai_strain.d_cell for g, _ in near)

    def integer_order(item):
        g, s = item
        return (
            g.atom_count,
            s.member_a.k,
            s.member_b.k,
            s.factorization.repeat_index,
            tuple(s.member_a.H.flat),
            tuple(s.member_b.H.flat),
            tuple(s.member_a.oriented_N.flat),
            tuple(s.member_b.oriented_N.flat),
            s.correspondence,
        )

    return min(
        (
            p
            for p in near
            if p[0].ai_strain.d_cell - distance <= budget * max(1.0, distance)
        ),
        key=integer_order,
    )


def test_b01_exact_representatives_against_full_batch(population, surfaces):
    _, groups, result = population
    expected = {key: _batch(entries) for key, entries in groups.items()}

    # Independent set reduction over all selected sources, without a sorted scan.
    remaining = set(expected)
    ordered = []
    budget = 64 * math.ulp(1.0)
    while remaining:
        score = min(expected[k][0].match_score for k in remaining)
        band = {k for k in remaining if expected[k][0].match_score - score <= budget}
        remaining -= band
        while band:
            distance = min(expected[k][0].ai_strain.d_cell for k in band)
            tied = {
                k for k in band
                if expected[k][0].ai_strain.d_cell - distance <= budget * max(1, distance)
            }
            ordered.extend(sorted(tied, key=lambda k: (expected[k][0].atom_count, k)))
            band -= tied

    for rank, (key, c) in enumerate(zip(ordered, result, strict=True)):
        g, s = expected[key]
        assert c.rank == rank and tuple(c.pair_identity["primitive_pair_key"]) == key
        assert np.array_equal(np.vstack((c.supercell_a, c.supercell_b)), g.build_matrix)
        assert np.array_equal(c.rotation_a, g.build_r_a) and np.array_equal(
            c.rotation_b, g.build_r_b
        )
        _check_physical_metrics(
            surfaces, g.build_matrix, c.principal_strains, (c.d_cell, c.d_area, c.d_shape),
        )
        assert c.principal_strains.shape == (2,)
        assert c.max_principal_strain <= result.settings.max_principal_strain
        # B01 has 20 source atoms, Nmax=1000, eta=.15 and equal weights.
        size = math.log(c.n_atoms_estimate / 20)
        assert c.d_size == size
        assert c.score == 0.5 * (c.d_cell / (2 * math.sqrt(2) * 0.15)) + 0.5 * (
            size / math.log(50)
        )
        assert c.score == g.match_score and c.d_size == g.d_size
        assert (c.d_cell, c.d_area, c.d_shape) == (
            g.ai_strain.d_cell,
            g.ai_strain.d_area,
            g.ai_strain.d_shape,
        )
        for field, value in _source_fields(g, s).items():
            assert c.source_provenance[field] == value
        built = c.build(gap=1.5, periodic_gap=2.5)
        atoms = built.to_ase()
        info = atoms.info["calm:interface_construction"]
        assert info["occurrence_id"] == c.occurrence_id
        assert np.array_equal(info["supercell_a_N_tot"], g.build_matrix[:2])
        assert np.array_equal(info["supercell_b_N_tot"], g.build_matrix[2:])

        # M03a checks absolute lengths in angstroms. Unequal contacts
        # distinguish the A-top/B-bottom gap from the periodic one.
        for side, surface, rotation, transform in (
            ("A", surfaces[0], g.build_r_a, g.build_matrix[:2]),
            ("B", surfaces[1], g.build_r_b, g.build_matrix[2:]),
        ):
            basis = rotation @ surface.to_ase().cell.array[:2, :2].T @ transform
            deformed = built.strain_state["F_" + side][:2, :2] @ basis
            np.testing.assert_allclose(deformed, atoms.cell.array[:2, :2].T, atol=1e-12, rtol=0)
        za = atoms.positions[built.side_a_indices, 2]
        zb = atoms.positions[built.side_b_indices, 2]
        gaps = (zb.min() - za.max(), atoms.cell[2, 2] + za.min() - zb.max())
        np.testing.assert_allclose(gaps, (1.5, 2.5), atol=1e-10, rtol=0)


def _check_physical_metrics(surfaces, maps, principal_strains, distances):
    # Independent of the matching kernel's inverse square root and eigenvalue
    # path. Singular values of B @ inv(A) are invariant under the two gauges.
    a, b = (
        surface.to_ase().cell.array[:2, :2].T @ transform
        for surface, transform in zip(surfaces, (maps[:2], maps[2:]), strict=True)
    )
    deformation = np.linalg.solve(a.T, b.T).T
    strains = np.sort(np.log(np.linalg.svd(deformation, compute_uv=False)))
    # Forming Gram matrices squares the basis condition number. Use the
    # kernel's 64-epsilon roundoff scale for the small dense operations,
    # restricted here to well-conditioned B01 bases. Both signed strains
    # enter each distance with Lipschitz factor at most 2 sqrt(2) in max norm.
    condition = max(np.linalg.cond(a), np.linalg.cond(b))
    assert condition <= 16
    error = 64 * np.finfo(float).eps * condition**2
    np.testing.assert_allclose(principal_strains, strains, rtol=0, atol=error)
    expected = (2 * np.linalg.norm(strains), math.sqrt(2) * abs(sum(strains)),
                math.sqrt(2) * abs(strains[1] - strains[0]))
    np.testing.assert_allclose(
        distances, expected,
        rtol=0, atol=2 * math.sqrt(2) * error,
    )


def test_b01_source_order_changes_the_historical_rank_three_recipe(population):
    fixture, _, result = population
    historical = fixture["search"]["retained_candidates"][3]
    key = tuple(historical["pair_identity"]["primitive_pair_key"])
    chosen = next(c for c in result if tuple(c.pair_identity["primitive_pair_key"]) == key)
    # The lower A Hermite form wins inside both windows. The original
    # witness is still admitted. Rank is not an identifier across searches.
    assert historical["source_provenance"]["representative_source_H_A"] > [[11, 2], [0, 1]]
    assert chosen.source_provenance["representative_source_H_A"] == [[11, 2], [0, 1]]
    assert chosen.supercell_a.tolist() == [[2, -3], [1, 4]]
    assert chosen.supercell_a.tolist() != historical["supercell_a_N_tot"]
    assert chosen.supercell_b.tolist() == historical["supercell_b_N_tot"]


def test_candidate_recipe_correspondence_and_identity_are_ordered(result, surfaces):
    a, b = surfaces
    candidate = result[0]
    assert candidate.surface_a.scientific_id == a.scientific_id
    assert candidate.surface_b.scientific_id == b.scientific_id
    assert candidate.surface_a is not a
    assert candidate.surface_b is not b
    assert candidate.supercell_a.shape == candidate.supercell_b.shape == (2, 2)
    assert abs(round(np.linalg.det(candidate.supercell_a))) == candidate.k_a
    assert abs(round(np.linalg.det(candidate.supercell_b))) == candidate.k_b
    assert candidate.correspondence["source_provenance"] == candidate.source_provenance
    assert candidate.scientific_id.startswith("science:candidate:v1:")
    assert candidate.occurrence_id.startswith("science:occurrence:v1:")
    assert result.scientific_id.startswith("science:search:v1:")
    assert candidate.source_search_request_id == result.search_request_id
    assert candidate.source_search_request_id.startswith("science:search_request:v1:")
    assert a.scientific_id != b.scientific_id

    with pytest.raises(AttributeError, match="immutable"):
        candidate._rank = 14
    exposed_map = candidate.supercell_a
    exposed_map[0, 0] = -999
    assert candidate.supercell_a[0, 0] != -999
    with pytest.raises(AttributeError):
        result.n_retained = -1
    with pytest.raises(AttributeError):
        del candidate._sealed
    detached_audit = result.audit
    detached_audit["implementation"] = "changed"
    assert result.audit["implementation"] != "changed"
    detached_witness = result.admitted_population_witness
    detached_witness[0]["score"] = -1
    assert result.admitted_population_witness[0]["score"] != -1
    assert result.verify_identity()
    with pytest.raises(AttributeError):
        result.candidates._candidates = ()
    with pytest.raises(AttributeError):
        del result.candidates._sealed
    detached_surface = candidate.surface_a
    with pytest.raises(AttributeError):
        detached_surface._scientific_id = "tampered"
    with pytest.raises(AttributeError):
        del detached_surface._sealed
    exposed_settings = result.settings
    exposed_settings.__dict__["max_candidates"] = 1
    assert result.settings.max_candidates == 500
    exposed_origin = candidate.origin
    exposed_origin["accepted_correspondences"] = -2
    assert candidate.origin["accepted_correspondences"] == 1392


def test_search_checks_shared_sources_once_and_detaches_mutable_views(surfaces):
    from calm.interface import model
    from calm.slab.surface import Surface

    with (
        patch.object(
            Surface, "snapshot_copy", autospec=True, side_effect=Surface.snapshot_copy
        ) as copies,
        patch.object(
            model, "_validate_surface_slab_binding", wraps=model._validate_surface_slab_binding
        ) as bindings,
    ):
        search = search_interfaces(*surfaces, settings=SearchSettings(max_candidates=8))
    assert len(search) == 8
    assert bindings.call_count == 2
    assert copies.call_count <= 4  # One ordered pair each for matching and the result.

    expected = surfaces[0].to_ase()
    prototype = search[0].group_prototype
    for atoms in (
        search[0].surface_a._atoms, search[0]._source_atoms_a,
        search[0]._matching_slab_a_atoms, prototype.slab_a.atoms,
        prototype.slab_a.source_surface_snapshot._atoms,
    ):
        atoms.positions[:] += 1
        atoms.info["calm:termination_identity"].clear()
    for candidate in (search[0], search[-1]):
        for atoms in (candidate.surface_a.to_ase(), candidate.group_prototype.slab_a.atoms):
            np.testing.assert_array_equal(atoms.positions, expected.positions)
            assert atoms.info == expected.info
    assert search.verify_identity()


def test_verification_rechecks_distinct_snapshots_even_with_the_same_id(surfaces):
    from calm.interface import model

    search = search_interfaces(*surfaces, settings=SearchSettings(max_candidates=8))
    validate = model._validate_surface_identity_snapshot
    with patch.object(model, "_validate_surface_identity_snapshot", wraps=validate) as checks:
        assert search.verify_identity()
    checked = [call.args[0] for call in checks.call_args_list]
    assert len(checked) == len(set(checked)) <= 4
    assert search[0]._surface_a in checked and search[0]._surface_b in checked

    distinct = search[-1].surface_a
    object.__setattr__(search[-1], "_surface_a", distinct)
    assert search.verify_identity()
    distinct._atoms.positions[0, 0] += 1
    assert search[0].occurrence_identity_valid
    assert not search[-1].occurrence_identity_valid
    assert not search.verify_identity()
    object.__setattr__(search[-1], "_surface_a", search[0]._surface_b)
    assert not search.verify_identity()


def test_candidate_collection_and_search_validation(surfaces):
    a, b = surfaces
    assert isinstance(search_interfaces(a, b, settings=SearchSettings(max_candidates=0)).candidates, CandidateCollection)
    with pytest.raises(TypeError, match="two Surface"):
        search_interfaces(object(), b)
    with pytest.raises(TypeError, match="settings"):
        search_interfaces(a, b, settings=object())
    with pytest.raises(ValueError):
        SearchSettings(max_candidates=-1).validate()
    with pytest.raises(ValueError):
        SearchSettings(max_principal_strain=0).validate()
    with pytest.raises(TypeError):
        SearchSettings(max_supercell_index=True).validate()


def test_candidate_and_occurrence_ids_are_deterministic_and_role_ordered(surfaces):
    a, b = surfaces
    controls = SearchSettings(
        max_principal_strain=0.15,
        max_atoms=1000,
        max_supercell_index=12,
        max_candidates=500,
        mismatch_weight=0.5,
        cond_max=1_000_000.0,
    )
    repeated = search_interfaces(a, b, settings=controls)
    assert repeated.scientific_id == search_interfaces(a, b, settings=controls).scientific_id
    assert [c.scientific_id for c in repeated] == [c.scientific_id for c in search_interfaces(a,b,settings=controls)]
    assert [c.occurrence_id for c in repeated] == [c.occurrence_id for c in search_interfaces(a,b,settings=controls)]

    reversed_order = search_interfaces(b, a, settings=controls)
    assert repeated.search_request_id != reversed_order.search_request_id
    assert set(c.scientific_id for c in repeated).isdisjoint(
        c.scientific_id for c in reversed_order
    )
    numeric_alias = SearchSettings(
        max_principal_strain=0.15,
        max_atoms=1000,
        max_supercell_index=12,
        max_candidates=500,
        mismatch_weight=0,
        cond_max=1_000_000,
    )
    numeric_canonical = SearchSettings(
        max_principal_strain=0.15,
        max_atoms=1000,
        max_supercell_index=12,
        max_candidates=500,
        mismatch_weight=0.0,
        cond_max=1_000_000.0,
    )
    assert search_interfaces(a, b, settings=numeric_alias).scientific_id == search_interfaces(
        a, b, settings=numeric_canonical
    ).scientific_id


def test_grouping_identity_uses_canonical_material_and_effective_surface_controls():
    source = tutorial_structure("lif")
    reordered = source[[*range(len(source) - 1, -1, -1)]]
    first = generate_surfaces(
        source, miller=(1, 0, 0), layers=4, vacuum=15.0
    ).one(termination_top="LiF", termination_shift=0)
    second = generate_surfaces(
        reordered, miller=(1, 0, 0), layers=4, vacuum=15.0
    ).one(termination_top="LiF", termination_shift=0)
    b = generate_surfaces(
        tutorial_structure("li2o"), miller=(1, 0, 0), layers=4, vacuum=15.0
    ).one(termination_bottom="O", termination_shift=1)
    a_result = search_interfaces(
        first,
        b,
        settings=SearchSettings(
            max_principal_strain=0.15,
            max_atoms=1000,
            max_supercell_index=12,
            max_candidates=500,
        ),
    )
    reordered_result = search_interfaces(
        second,
        b,
        settings=SearchSettings(
            max_principal_strain=0.15,
            max_atoms=1000,
            max_supercell_index=12,
            max_candidates=500,
        ),
    )
    assert first.scientific_id != second.scientific_id
    assert a_result[0].prototype_group_key == reordered_result[0].prototype_group_key


def test_unbounded_finite_correspondence_request_fails_closed_with_diagnostics(surfaces):
    with pytest.raises(IncompleteSearchError) as error:
        search_interfaces(
            *surfaces,
            settings=SearchSettings(
                max_principal_strain=1000.0,
                max_supercell_index=1,
                max_candidates=1,
            ),
        )
    assert error.value.settings.max_supercell_index == 1
    assert error.value.diagnostic


def test_standalone_matching_does_not_require_project_api(result):
    assert isinstance(result, object)
    assert result.n_retained == len(result.candidates)
    assert result.to_dict()["n_admitted"] == result.n_admitted
    assert result.verify_identity()
    assert all(candidate.occurrence_identity_valid for candidate in result)
    original_count = result[0]._origin["accepted_correspondences"]
    result[0]._origin["accepted_correspondences"] = -2
    assert not result.verify_identity()
    result[0]._origin["accepted_correspondences"] = original_count
    assert result.verify_identity()
    original_origin_size = result[0]._origin["population_size"]
    result[0]._origin["population_size"] = -1
    assert not result[0].occurrence_identity_valid
    assert not result.verify_identity()
    result[0]._origin["population_size"] = original_origin_size
    assert result.verify_identity()
    original_score = result[0]._origin["score"]
    result[0]._origin["score"] = original_score + 1.0
    assert not result[0].occurrence_identity_valid
    assert not result.verify_identity()
    result[0]._origin["score"] = original_score
    assert result.verify_identity()
    original_rank = result[0]._rank
    object.__setattr__(result[0], "_rank", original_rank + 1)
    assert not result.verify_identity()
    object.__setattr__(result[0], "_rank", original_rank)
    assert result.verify_identity()
    assert all(isinstance(candidate, InterfaceCandidate) for candidate in result)


def test_factory_context_is_search_owned_and_result_revalidates_mutable_evidence(result):
    # There is no parallel factory/context protocol exposed: the supported
    # constructor and handoff remain the public standalone search operation.
    with pytest.raises(TypeError, match="search-owned"):
        InterfaceCandidate.from_prototype(
            None,
            surface_a=result.surface_a,
            surface_b=result.surface_b,
            rank=0,
            ordinal=0,
            search_request_id=result.search_request_id,
            settings=result.settings.to_dict(),
            source_witness=result[0].source_provenance,
        )

    original_rank = result[0]._origin["rank"]
    result[0]._origin["rank"] = original_rank + 10
    assert not result[0].occurrence_identity_valid
    assert not result.verify_identity()
    result[0]._origin["rank"] = original_rank
    assert result.verify_identity()

    original_score = result._population_witness[0]["score"]
    result._population_witness[0]["score"] = original_score + 1.0
    assert not result.verify_identity()
    result._population_witness[0]["score"] = original_score
    assert result.verify_identity()

    object.__setattr__(result._surface_a, "_sealed", False)
    atoms = result._surface_a.to_ase()
    atoms.pbc[:] = False
    object.__setattr__(result._surface_a, "_atoms", atoms)
    assert not result.verify_identity()


def _rebuild_search_result(result, **overrides):
    values = {
        "surface_a": result.surface_a,
        "surface_b": result.surface_b,
        "settings": result.settings,
        "candidates": CandidateCollection(),
        "n_accepted_correspondences": result.n_accepted_correspondences,
        "n_admitted": result.n_admitted,
        "audit": result.audit,
        "admitted_population_digest": result.admitted_population_digest,
        "admitted_population_witness": result.admitted_population_witness,
        "pareto_policy": result.pareto_policy,
        "pareto_policy_version": result.pareto_policy_version,
        "identity_payload": deepcopy(result._identity_payload),
        "search_request_id": result.search_request_id,
        "requested_settings": result.requested_settings,
    }
    values.update(overrides)
    return type(result)(**values)


@pytest.mark.parametrize("retained", [0, 1, 8])
def test_result_constructor_hashes_search_identity_once(surfaces, monkeypatch, retained):
    from calm.interface import results

    result = search_interfaces(*surfaces, settings=SearchSettings(max_candidates=retained))
    assert result.n_retained == retained
    digest = results.canonical_identity_digest_v2
    calls = 0

    def count_search_digest(payload, *, domain):
        nonlocal calls
        if isinstance(payload, dict) and payload.get("kind") == "search":
            assert domain is results.CanonicalIdentityDomain.SCIENTIFIC_IDENTITY
            calls += 1
        return digest(payload, domain=domain)

    monkeypatch.setattr(results, "canonical_identity_digest_v2", count_search_digest)
    rebuilt = _rebuild_search_result(result, candidates=result.candidates)
    assert calls == 1
    assert rebuilt.scientific_id == result.scientific_id
    assert rebuilt.to_dict() == result.to_dict()


def test_result_constructor_rejects_corrupted_candidate_occurrence(result, monkeypatch):
    candidate = result[-1]
    monkeypatch.setitem(candidate._origin, "search_id", "science:search:v1:" + "0" * 64)
    with pytest.raises(ValueError, match="Candidate occurrence context differs"):
        _rebuild_search_result(result, candidates=result.candidates)


def test_zero_retention_rejects_requested_settings_that_resolve_differently(
    zero_retention_result,
):
    result = zero_retention_result
    requested = SearchSettings(max_candidates=1)
    with pytest.raises(ValueError, match="resolve to effective settings"):
        _rebuild_search_result(result, requested_settings=requested)


def test_ranking_policy_is_bound_to_the_search_request(zero_retention_result):
    from calm.interface.search import _derive_search_request_identity

    result = zero_retention_result
    payload = deepcopy(result._identity_payload)
    assert payload.pop("ranking_policy") == "anchored_weighted_cell_size_score_v2"
    with pytest.raises(ValueError, match="request ID does not match"):
        _rebuild_search_result(result, identity_payload=payload)
    old_id, _ = _derive_search_request_identity(
        result.surface_a, result.surface_b, result.requested_settings,
        ranking_policy="baseline_weighted_cell_size_score_v1",
    )
    payload["search_request_id"] = old_id
    old = _rebuild_search_result(result, identity_payload=payload, search_request_id=old_id)
    assert old.verify_identity() and old.search_request_id != result.search_request_id
    payload["ranking_policy"] = "unknown"
    with pytest.raises(ValueError, match="Unsupported search ranking policy"):
        _rebuild_search_result(result, identity_payload=payload, search_request_id=old_id)


def test_zero_retention_derives_request_id_from_request_inputs(zero_retention_result):
    result = zero_retention_result
    payload = deepcopy(result._identity_payload)
    payload["search_request_id"] = "science:search_request:v1:" + "f" * 64
    with pytest.raises(ValueError, match="request ID does not match"):
        _rebuild_search_result(
            result,
            search_request_id=payload["search_request_id"],
            identity_payload=payload,
        )


@pytest.mark.parametrize(
    ("field", "value"),
    (("pareto_policy", "unsupported_policy"), ("pareto_policy_version", 999)),
)
def test_zero_retention_rejects_unsupported_pareto_policy(
    zero_retention_result, field, value
):
    with pytest.raises(ValueError, match="Unsupported standalone search Pareto"):
        _rebuild_search_result(zero_retention_result, **{field: value})


@pytest.mark.parametrize(
    ("field", "value"),
    (("n_accepted_correspondences", -1), ("n_admitted", -1)),
)
def test_zero_retention_rejects_negative_population_counts(
    zero_retention_result, field, value
):
    with pytest.raises(ValueError, match="nonnegative integer"):
        _rebuild_search_result(zero_retention_result, **{field: value})


def test_zero_retention_checks_population_counts_against_enumeration_audit(
    zero_retention_result,
):
    result = zero_retention_result
    with pytest.raises(ValueError, match="audit counts disagree"):
        _rebuild_search_result(
            result,
            n_accepted_correspondences=result.n_accepted_correspondences - 1,
        )


def test_zero_retention_checks_audit_index_bound_against_effective_settings(
    zero_retention_result,
):
    from calm.interface.search import _derive_search_request_identity

    result = zero_retention_result
    settings = SearchSettings(max_supercell_index=13, max_candidates=0)
    payload = deepcopy(result._identity_payload)
    request_id, _ = _derive_search_request_identity(
        result.surface_a, result.surface_b, settings
    )
    payload["search_request_id"] = request_id
    payload["effective_settings"] = settings.to_dict()
    with pytest.raises(ValueError, match="audit counts disagree"):
        _rebuild_search_result(
            result,
            settings=settings,
            requested_settings=settings,
            search_request_id=request_id,
            identity_payload=payload,
        )


def test_zero_retention_binds_retained_count_to_effective_cap(zero_retention_result):
    from calm.interface.search import _derive_search_request_identity

    result = zero_retention_result
    settings = SearchSettings(max_supercell_index=12, max_candidates=1)
    payload = deepcopy(result._identity_payload)
    request_id, _ = _derive_search_request_identity(
        result.surface_a, result.surface_b, settings
    )
    payload["search_request_id"] = request_id
    payload["effective_settings"] = settings.to_dict()
    with pytest.raises(ValueError, match="Completed search identity disagrees"):
        _rebuild_search_result(
            result,
            settings=settings,
            requested_settings=settings,
            search_request_id=request_id,
            identity_payload=payload,
        )


@pytest.mark.parametrize(
    ("field", "value"),
    (("algorithm", "bogus"), ("pareto_policy_version", True), ("retained", False)),
)
def test_zero_retention_rejects_forged_search_identity_metadata(
    zero_retention_result, field, value
):
    payload = deepcopy(zero_retention_result._identity_payload)
    payload[field] = value
    with pytest.raises(ValueError, match="Completed search identity disagrees"):
        _rebuild_search_result(zero_retention_result, identity_payload=payload)


def test_zero_retention_verifier_revalidates_semantics_after_private_mutation(
    fresh_zero_retention_result,
):
    result = fresh_zero_retention_result
    assert result.verify_identity()
    object.__setattr__(result, "n_accepted_correspondences", -1)
    assert not result.verify_identity()


@pytest.mark.parametrize(
    "mutation",
    ("bad_audit", "bad_policy", "forged_request", "negative_count"),
)
def test_zero_retention_verifier_rejects_rehashed_contradictory_evidence(
    fresh_zero_retention_result, mutation
):
    result = fresh_zero_retention_result
    assert result.verify_identity()
    if mutation == "bad_audit":
        audit = deepcopy(result._audit_payload)
        audit["identity_reduction"]["admitted_descriptions"] -= 1
        audit_digest = _audit_digest(audit)
        object.__setattr__(result, "_audit_payload", audit)
        object.__setattr__(result, "_audit_identity_digest", audit_digest)
        payload = deepcopy(result._identity_payload)
        payload["enumeration_audit_digest"] = audit_digest
        object.__setattr__(result, "_identity_payload", payload)
        object.__setattr__(result, "_search_digest", _search_digest(payload))
    elif mutation == "bad_policy":
        object.__setattr__(result, "pareto_policy", "unsupported_policy")
        payload = deepcopy(result._identity_payload)
        payload["pareto_policy"] = "unsupported_policy"
        object.__setattr__(result, "_identity_payload", payload)
        object.__setattr__(result, "_search_digest", _search_digest(payload))
    elif mutation == "forged_request":
        forged = "science:search_request:v1:" + "f" * 64
        object.__setattr__(result, "search_request_id", forged)
        payload = deepcopy(result._identity_payload)
        payload["search_request_id"] = forged
        object.__setattr__(result, "_identity_payload", payload)
        object.__setattr__(result, "_search_digest", _search_digest(payload))
    elif mutation == "negative_count":
        object.__setattr__(result, "n_accepted_correspondences", -1)
    else:
        raise AssertionError(mutation)
    assert not result.verify_identity()


def _audit_digest(payload):
    from calm.keys._canonical_v2 import (
        CanonicalIdentityDomain,
        canonical_identity_digest_v2,
    )
    from calm.interface.results import _identity_tree

    return canonical_identity_digest_v2(
        _identity_tree(payload), domain=CanonicalIdentityDomain.REGRESSION_SIGNATURE
    )


def _search_digest(payload):
    from calm.keys._canonical_v2 import (
        CanonicalIdentityDomain,
        canonical_identity_digest_v2,
    )
    from calm.interface.results import _identity_tree

    return canonical_identity_digest_v2(
        {
            "schema": "calm.scientific_snapshot",
            "version": 1,
            "kind": "search",
            "payload": _identity_tree(payload),
        },
        domain=CanonicalIdentityDomain.SCIENTIFIC_IDENTITY,
    )


@pytest.mark.parametrize(
    "field",
    ("pareto_policy_version", "retained", "admitted", "accepted_descriptions"),
)
def test_zero_retention_verifier_rejects_noninteger_identity_counts(
    fresh_zero_retention_result, field
):
    result = fresh_zero_retention_result
    assert result.verify_identity()
    payload = deepcopy(result._identity_payload)
    payload[field] = (
        True if field == "pareto_policy_version" else float(payload[field])
    )
    object.__setattr__(result, "_identity_payload", payload)
    object.__setattr__(result, "_search_digest", _search_digest(payload))
    if field == "pareto_policy_version":
        object.__setattr__(result, "pareto_policy_version", True)
    assert not result.verify_identity()


def test_zero_retention_verifier_rejects_integral_float_audit_counts(
    fresh_zero_retention_result,
):
    result = fresh_zero_retention_result
    assert result.verify_identity()
    audit = deepcopy(result._audit_payload)
    first_total = audit["totals"]["pairs"]["candidates_admitted"]
    audit["totals"]["pairs"]["candidates_admitted"] = float(first_total)
    with pytest.raises(ValueError, match="totals do not match"):
        _rebuild_search_result(result, audit=audit)


def test_zero_retention_verifier_rejects_rehashed_null_audit_totals(
    fresh_zero_retention_result,
):
    result = fresh_zero_retention_result
    assert result.verify_identity()
    audit = deepcopy(result._audit_payload)
    audit["totals"] = None
    audit_digest = _audit_digest(audit)
    payload = deepcopy(result._identity_payload)
    payload["enumeration_audit_digest"] = audit_digest
    object.__setattr__(result, "_audit_payload", audit)
    object.__setattr__(result, "_audit_identity_digest", audit_digest)
    object.__setattr__(result, "_identity_payload", payload)
    object.__setattr__(result, "_search_digest", _search_digest(payload))
    assert not result.verify_identity()


def test_zero_retention_verifier_rejects_boolean_effective_settings_payload(
    fresh_zero_retention_result,
):
    result = fresh_zero_retention_result
    assert result.verify_identity()
    payload = deepcopy(result._identity_payload)
    payload["effective_settings"]["max_candidates"] = False
    object.__setattr__(result, "_identity_payload", payload)
    object.__setattr__(result, "_search_digest", _search_digest(payload))
    assert not result.verify_identity()


def test_zero_retention_verifier_rejects_boolean_effective_cap(
    fresh_zero_retention_result,
):
    result = fresh_zero_retention_result
    assert result.verify_identity()
    object.__setattr__(result._settings, "max_candidates", False)
    assert not result.verify_identity()


@pytest.mark.parametrize(("filters", "error", "message"), [
    ({"zzz": 1, "aaa": 2}, ValueError, "Unknown candidate filter(s): aaa, zzz."),
    ({"rank": (1,)}, ValueError, "Numeric range for 'rank' must have two bounds."),
    ({"rank": (3, 2)}, ValueError, "Numeric range for 'rank' is inverted."),
    ({"rank": (None, True)}, TypeError, "Numeric bounds for 'rank' must be finite numbers or None."),
    ({"score": float("nan")}, TypeError, "Filter 'score' requires a finite number or inclusive range."),
    ({"rank": [0, 3]}, TypeError, "Filter 'rank' requires a finite number or inclusive range."),
    ({"miller_a": (True, 0, 0)}, TypeError, "miller_a must be an exact Miller triple."),
    ({"is_pareto": 1}, TypeError, "Filter 'is_pareto' requires bool."),
    ({"termination_bottom_b": None}, TypeError, "Filter 'termination_bottom_b' requires str."),
])
def test_candidate_selector_error_contract_applies_even_to_empty_input(filters, error, message):
    with pytest.raises(error) as exc:
        CandidateCollection().where(**filters)
    assert str(exc.value) == message


def test_candidate_view_preserves_order_and_csv_layout(result, tmp_path):
    import csv

    # Start with an intentionally reversed view and include both endpoints.
    selected = result.candidates[3::-1].where(
        rank=(0, 2), miller_a=[1, 0, 0], termination_bottom_b="O",
    )
    assert all(
        actual is expected
        for actual, expected in zip(selected, result.candidates[2::-1], strict=True)
    )
    assert type(selected) is CandidateCollection and selected.__class__.__module__ == "calm.interface.model"

    path = tmp_path / "candidates.CSV"
    rows = selected.to_rows()
    selected.write_table(path)
    with path.open(encoding="utf-8", newline="") as stream:
        csv_rows = list(csv.DictReader(stream))
    assert list(csv_rows[0]) == list(rows[0])
    assert [row["rank"] for row in csv_rows] == ["2", "1", "0"]
    assert csv_rows[0]["miller_a"] == "1,0,0"
    assert "selection_scope" not in rows[0]
    unchanged = path.read_bytes()
    with pytest.raises(FileExistsError):
        selected.write_table(path)
    assert path.read_bytes() == unchanged
    bad_path = tmp_path / "candidates.tsv"
    with pytest.raises(ValueError, match=r"\.csv extension"):
        selected.write_table(bad_path)
    assert not bad_path.exists()

    # Nonempty projected rows still expose selection evidence; empty CSVs keep
    # the full legacy header, even after a filtered population is discarded.
    front = result.candidates.pareto(scope="search")
    assert front and all(row["selection_scope"] == "search" for row in front.to_rows())
    front.write_table(path, overwrite=True)
    assert path.read_bytes().startswith(b",".join(key.encode() for key in front.to_rows()[0]))
    empty = selected.where(rank=10000)
    assert empty.to_rows() == []
    empty.write_table(path, overwrite=True)
    with path.open(encoding="utf-8", newline="") as stream:
        assert list(csv.reader(stream)) == [list(front.to_rows()[0])]



def test_candidate_csv_header_errors_do_not_truncate_existing_destination(tmp_path):
    class InvalidRows(CandidateCollection):
        def to_rows(self):
            return [None]

    path = tmp_path / "existing.csv"
    path.write_bytes(b"unchanged")
    with pytest.raises(TypeError):
        InvalidRows().write_table(path, overwrite=True)
    assert path.read_bytes() == b"unchanged"
