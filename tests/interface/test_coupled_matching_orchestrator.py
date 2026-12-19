from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pytest

import calm.interface.matching._orchestrator as coupled
import calm.interface.matching._surface_symmetry as surface_symmetry
import calm.interface.matching.search as matching
from calm.interface.matching._audit_trace import _capture_admitted_match_records
from calm.interface.matching._correspondence import (
    CorrespondenceEnumerationLimitError,
    enumerate_basis_correspondences_2d,
)
from calm.interface.matching._pair_identity import (
    canonicalize_primitive_pair_2d,
)
from calm.interface.matching._surface_orbits import (
    _prepare_short_vectors,
    _short_vector_rejections,
)
from calm.interface.matching._types import (
    PairIdentityPolicy2D,
    PrimitiveMatchClass2D,
)
from calm.interface.config import PrototypeSearchConfig
from calm.interface.matching.search import enumerate_primitive_match_classes
from calm.math2d.normal_forms import enumerate_hnf_2d_by_index
from calm.math2d.paired_lattice import (
    determinantal_divisor_rank2,
    primitiveize_pair_matrix_2d,
)
from reference.coupled_match_reference import (
    FULL_D4_DISCOVERY_BY_INDEX,
    FULL_SQUARE_GROUP,
    IDENTITY_PAIR_KEY_FULL,
    SIGMA5_PAIR_KEY_FULL,
    SIGMA5_PAIR_KEYS_PROPER,
)


@dataclass(frozen=True)
class _Cell:
    array: np.ndarray


@dataclass(frozen=True)
class _AtomsLike:
    cell: _Cell


@dataclass(frozen=True)
class _Slab:
    atoms: _AtomsLike
    n_atoms: int = 1


def _square_slab(*, n_atoms: int = 1) -> _Slab:
    return _Slab(
        atoms=_AtomsLike(cell=_Cell(np.diag([1.0, 1.0, 10.0]))),
        n_atoms=n_atoms,
    )


def _slab_from_basis(basis: np.ndarray, *, n_atoms: int = 1) -> _Slab:
    cell = np.eye(3, dtype=float)
    cell[:2, :2] = np.asarray(basis, dtype=float).T
    cell[2, 2] = 10.0
    return _Slab(atoms=_AtomsLike(cell=_Cell(cell)), n_atoms=n_atoms)


def _install_group(
    monkeypatch: pytest.MonkeyPatch,
    operations: tuple[np.ndarray, ...],
) -> None:
    monkeypatch.setattr(
        surface_symmetry,
        "resolve_surface_pointgroup_2d",
        lambda *_args, **_kwargs: SimpleNamespace(operations=operations),
    )


def _slow_full_member_keys(
    basis_a: np.ndarray,
    basis_b: np.ndarray,
    *,
    k_max: int,
    strain_limit: float,
) -> set[tuple[int, ...]]:
    identity_group = (np.eye(2, dtype=int),)
    policy = PairIdentityPolicy2D(
        pair_symmetry="full",
        correspondence_orientation="proper",
        identify_material_exchange=False,
    )
    keys: set[tuple[int, ...]] = set()
    for k_a in range(1, k_max + 1):
        for k_b in range(1, k_max + 1):
            for h_a in enumerate_hnf_2d_by_index(k_a):
                n_a = np.asarray(h_a, dtype=int)
                physical_a = basis_a @ n_a
                gram_a = physical_a.T @ physical_a
                for h_b in enumerate_hnf_2d_by_index(k_b):
                    n_b = np.asarray(h_b, dtype=int)
                    physical_b = basis_b @ n_b
                    gram_b = physical_b.T @ physical_b
                    correspondences = enumerate_basis_correspondences_2d(
                        gram_a,
                        gram_b,
                        eps_principal_max=strain_limit,
                        orientation="proper",
                        metric_tolerance=1.0e-10,
                        entry_limit=100,
                    )
                    for correspondence in correspondences:
                        source = np.vstack([n_a, n_b @ correspondence.U_B])
                        primitive = primitiveize_pair_matrix_2d(
                            source
                        ).primitive_matrix
                        canonical = canonicalize_primitive_pair_2d(
                            primitive,
                            point_group_A=identity_group,
                            point_group_B=identity_group,
                            policy=policy,
                        )
                        keys.add(canonical.key)
    return keys


def _square_group(*, reverse: bool = False) -> tuple[np.ndarray, ...]:
    operations = tuple(
        np.asarray(operation, dtype=int).reshape(2, 2)
        for operation in FULL_SQUARE_GROUP
    )
    return tuple(reversed(operations)) if reverse else operations


def _install_square_group(
    monkeypatch: pytest.MonkeyPatch,
    *,
    reverse: bool = False,
) -> None:
    operations = _square_group(reverse=reverse)
    _install_group(monkeypatch, operations)


def _run_square(
    *,
    k_max: int,
    atom_limit: int = 100_000,
    pair_symmetry: str = "full",
) -> list[PrimitiveMatchClass2D]:
    slab = _square_slab()
    return coupled.enumerate_coupled_match_classes_core(
        slab,
        slab,
        k_max=k_max,
        cond_max=1.0e9,
        w_match=1.0,
        eps_principal_max=1.0e-10,
        N_at_max=atom_limit,
        surface_metric_tolerance=1.0e-10,
        pair_symmetry_policy=pair_symmetry,
        correspondence_orientation="proper",
        correspondence_entry_limit=100,
    )


def _run_zero_tolerance_rectangular(
    *,
    scale: float,
    weight: float,
) -> list[PrimitiveMatchClass2D]:
    basis = scale * np.diag([1.0, 1.4])
    return coupled.enumerate_coupled_match_classes_core(
        _slab_from_basis(basis),
        _slab_from_basis(basis),
        k_max=2,
        cond_max=1.0e9,
        w_match=weight,
        eps_principal_max=0.0,
        N_at_max=4,
        surface_symmetry_mode="identity_only",
        surface_metric_tolerance=1.0e-10,
        pair_symmetry_policy="full",
        correspondence_orientation="proper",
        correspondence_entry_limit=None,
    )


def _representative_signature(
    match_class: PrimitiveMatchClass2D,
) -> tuple[object, ...]:
    representative = match_class.representative
    provenance = representative.source_provenance
    return (
        match_class.pair_key,
        representative.atom_count,
        provenance.repeat_index,
        tuple(int(value) for value in provenance.source_H_A.ravel()),
        tuple(int(value) for value in provenance.source_H_B.ravel()),
        tuple(int(value) for value in provenance.correspondence_U_B.ravel()),
    )


@pytest.mark.parametrize("weight", [0.0, 0.5, 1.0])
def test_zero_tolerance_exact_matches_have_finite_scale_invariant_scores(
    weight: float,
) -> None:
    reference = _run_zero_tolerance_rectangular(scale=1.0, weight=weight)

    assert reference
    assert all(
        np.isfinite(match_class.representative.match_score)
        for match_class in reference
    )
    if weight == 1.0:
        assert all(
            match_class.representative.match_score == pytest.approx(0.0)
            for match_class in reference
        )

    reference_keys = [match_class.pair_key for match_class in reference]
    reference_scores = [
        match_class.representative.match_score for match_class in reference
    ]
    for scale in (1.0e-75, 1.0e75):
        scaled = _run_zero_tolerance_rectangular(
            scale=scale,
            weight=weight,
        )
        assert [match_class.pair_key for match_class in scaled] == reference_keys
        assert [
            match_class.representative.match_score for match_class in scaled
        ] == pytest.approx(reference_scores)


def test_zero_tolerance_rejects_tolerance_only_shape_mismatch() -> None:
    sheared = np.array([[1.0, 1.0e-9], [0.0, 1.0]])

    classes = coupled.enumerate_coupled_match_classes_core(
        _slab_from_basis(np.eye(2)),
        _slab_from_basis(sheared),
        k_max=1,
        cond_max=1.0e9,
        w_match=0.5,
        eps_principal_max=0.0,
        N_at_max=2,
        surface_symmetry_mode="identity_only",
        surface_metric_tolerance=1.0e-8,
        pair_symmetry_policy="full",
        correspondence_orientation="proper",
        correspondence_entry_limit=None,
    )

    assert classes == []


def test_orbit_prefilter_limit_is_inconclusive_not_fatal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    orbit = SimpleNamespace(
        representative=SimpleNamespace(shape_gram=np.eye(2, dtype=float))
    )

    def over_limit(*_args, **_kwargs):
        raise CorrespondenceEnumerationLimitError(
            required_entry_bound=129,
            entry_limit=128,
        )

    monkeypatch.setattr(
        coupled,
        "_enumerate_basis_correspondence_records_prepared_2d",
        over_limit,
    )

    assert coupled._orbit_pair_prefilter_status(
        orbit,
        orbit,
        strain_limit=0.15,
        metric_tolerance=1.0e-8,
        entry_limit=128,
    ) == "inconclusive"


def test_orbit_prefilter_still_rejects_completed_empty_search(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    orbit = SimpleNamespace(
        representative=SimpleNamespace(shape_gram=np.eye(2, dtype=float))
    )
    monkeypatch.setattr(
        coupled,
        "_enumerate_basis_correspondence_records_prepared_2d",
        lambda *_args, **_kwargs: SimpleNamespace(records=()),
    )

    assert coupled._orbit_pair_prefilter_status(
        orbit,
        orbit,
        strain_limit=0.15,
        metric_tolerance=1.0e-8,
        entry_limit=128,
    ) == "rejected"


def _shape_orbit(gram: np.ndarray) -> SimpleNamespace:
    return SimpleNamespace(representative=SimpleNamespace(shape_gram=gram))


@pytest.mark.parametrize("scale", [1e-140, 1.0, 1e140])
def test_short_vector_rejections_agree_with_full_shape_probe(scale: float) -> None:
    grams = [
        np.diag([0.6, 0.9]),
        np.array([[0.6, 0.2], [0.2, 1.1]]),
        np.array([[0.8, 0.4], [0.4, 1.3]]),
        np.array([[1.0, 0.5], [0.5, 1.0]]),
        np.array([[1.3, -0.4], [-0.4, 0.8]]),
        np.eye(2),
        np.diag(np.exp([-0.3, 0.3])),
        np.diag([0.25, 4.0]),
    ]
    orbits = [_shape_orbit(scale * gram) for gram in grams]
    vectors = _prepare_short_vectors(orbits)
    rejected = _short_vector_rejections(
        vectors, vectors, effective_strain=0.15, entry_limit=128,
    )
    assert rejected is not None
    assert rejected[0, 1]  # Only the fourth length violates the strain bound.
    assert rejected[2, 3]  # All four pass without the log area constraint.
    assert not rejected[2, 4]  # Swapped axes and a sign change at a reduction tie.
    assert not rejected[5, 6]  # Opposite principal stretches at the limit.
    assert not rejected.diagonal().any()
    for i, j in zip(*np.nonzero(rejected), strict=True):
        assert coupled._orbit_pair_prefilter_status(
            orbits[i], orbits[j],
            strain_limit=0.149, metric_tolerance=0.001, entry_limit=128,
        ) == "rejected"


def test_short_vector_screen_defers_uncertain_metrics_and_entry_limits() -> None:
    square = _shape_orbit(np.eye(2))
    narrow = _shape_orbit(np.diag([0.0625, 16.0]))
    orbits = [
        square, narrow,
        _shape_orbit(np.array([[1.0, 0.51], [0.51, 1.0]])),
        _shape_orbit(np.diag([1e-4, 1e4])),
        _shape_orbit(np.eye(2) * 1e-200),
        _shape_orbit(np.eye(2) * 1e200),
    ]
    vectors = _prepare_short_vectors(orbits)
    assert vectors.valid.tolist() == [True, True, False, False, False, False]
    assert coupled._orbit_pair_prefilter_status(
        square, narrow, strain_limit=0.1, metric_tolerance=0.0, entry_limit=3,
    ) == "inconclusive"
    for limit in (3, 4):
        rejected = _short_vector_rejections(
            vectors, vectors, effective_strain=0.1, entry_limit=limit,
        )
        assert rejected is not None
        assert rejected[0, 1] == (limit == 4)
        assert not rejected[2:, :].any()
        assert not rejected[:, 2:].any()


def test_short_vector_screen_reduces_probes_preserving_order_trace_and_audit() -> None:
    slab = _square_slab()

    def run():
        audit = coupled.CoupledMatchEnumerationAudit.empty(k_max=6)
        with (
            patch.object(
                coupled, "_orbit_pair_prefilter_status",
                wraps=coupled._orbit_pair_prefilter_status,
            ) as probe,
            _capture_admitted_match_records() as records,
        ):
            classes = coupled.enumerate_coupled_match_classes_core(
                slab, slab, k_max=6, eps_principal_max=0.0,
                surface_symmetry_mode="identity_only", audit=audit,
            )
        audit.validate()
        return probe.call_count, (
            [_representative_signature(item) for item in classes],
            [record.to_dict() for record in records],
            audit.to_dict(cumulative=False),
        )

    with patch.object(coupled, "_short_vector_rejections", return_value=None):
        original_probes, expected = run()
    screened_probes, actual = run()
    assert 0 < screened_probes < original_probes
    assert actual == expected


def test_exact_index5_stage_counts_match_frozen_oracle(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_square_group(monkeypatch)
    monkeypatch.setattr(
        coupled,
        "compute_valid_hnf_index_pairs",
        lambda *_args, **_kwargs: np.array([[5, 5]], dtype=int),
    )
    original_enumerator = (
        coupled._enumerate_basis_correspondence_records_prepared_2d
    )
    counts = {
        "orbit_pair_schedules": 0,
        "shape_compatible_orbit_pairs": 0,
        "member_pairs_expanded": 0,
        "correspondence_states": 0,
    }

    def counting_enumerator(*args, **kwargs):
        result = original_enumerator(*args, **kwargs)
        if kwargs["orientation"] == "all":
            counts["orbit_pair_schedules"] += 1
            if result.records:
                counts["shape_compatible_orbit_pairs"] += 1
        else:
            counts["member_pairs_expanded"] += 1
            counts["correspondence_states"] += len(result.records)
        return result

    monkeypatch.setattr(
        coupled,
        "_enumerate_basis_correspondence_records_prepared_2d",
        counting_enumerator,
    )
    classes = _run_square(k_max=5)

    assert counts == {
        "orbit_pair_schedules": 9,
        "shape_compatible_orbit_pairs": 3,
        "member_pairs_expanded": 12,
        "correspondence_states": 32,
    }
    assert len(classes) == 2
    assert sum(match_class.source_count for match_class in classes) == 32


def test_equal_square_k5_recovers_full_d4_identity_and_sigma5(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_square_group(monkeypatch)

    classes = _run_square(k_max=5)
    by_key = {match_class.pair_key: match_class for match_class in classes}

    assert set(by_key) == {IDENTITY_PAIR_KEY_FULL, SIGMA5_PAIR_KEY_FULL}
    sigma5 = by_key[SIGMA5_PAIR_KEY_FULL]
    assert (5, 5) in sigma5.source_index_pairs
    assert 1 in sigma5.repeat_indices
    assert sigma5.representative.atom_count == 10

    identity = by_key[IDENTITY_PAIR_KEY_FULL]
    assert (5, 5) in identity.source_index_pairs
    assert 5 in identity.repeat_indices
    assert identity.representative.atom_count == 2


def test_equal_square_k5_proper_symmetry_retains_three_ordered_classes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_square_group(monkeypatch)

    classes = _run_square(k_max=5, pair_symmetry="proper")

    assert {match_class.pair_key for match_class in classes} == {
        IDENTITY_PAIR_KEY_FULL,
        *SIGMA5_PAIR_KEYS_PROPER,
    }


def test_every_representative_is_primitive_and_reconstructs_its_source(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_square_group(monkeypatch)

    for match_class in _run_square(k_max=5):
        candidate = match_class.representative
        primitive = np.vstack(
            [candidate.primitive_N_A, candidate.primitive_N_B]
        )
        provenance = candidate.source_provenance

        assert determinantal_divisor_rank2(primitive) == 1
        assert np.array_equal(
            primitive @ provenance.source_right_factor,
            provenance.source_pair_matrix,
        )
        assert np.array_equal(
            primitive @ candidate.build_common_right_transform,
            np.vstack([candidate.build_N_A, candidate.build_N_B]),
        )
        assert round(np.linalg.det(candidate.build_common_right_transform)) == 1
        assert round(np.linalg.det(candidate.build_R_A)) == 1
        assert round(np.linalg.det(candidate.build_R_B)) == 1


def test_safe_atom_lower_bound_allows_repeated_sources_to_primitiveize(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_square_group(monkeypatch)

    classes = _run_square(k_max=5, atom_limit=2)

    assert [match_class.pair_key for match_class in classes] == [
        IDENTITY_PAIR_KEY_FULL
    ]
    identity = classes[0]
    assert identity.representative.atom_count == 2
    assert (5, 5) in identity.source_index_pairs
    assert 5 in identity.repeat_indices


def test_full_d4_inventory_through_k30_matches_exact_reference(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_square_group(monkeypatch)

    classes = _run_square(k_max=30)
    by_key = {match_class.pair_key: match_class for match_class in classes}

    assert set(by_key) == {
        key for _first_index, key in FULL_D4_DISCOVERY_BY_INDEX
    }
    for first_index, key in FULL_D4_DISCOVERY_BY_INDEX:
        assert min(
            max(index_pair) for index_pair in by_key[key].source_index_pairs
        ) == first_index
    sigma5 = by_key[SIGMA5_PAIR_KEY_FULL]
    assert {(5, 5), (25, 25), (30, 30)} <= sigma5.source_index_pairs
    assert {1, 5, 6} <= sigma5.repeat_indices


def test_enumeration_and_group_order_do_not_change_classes_or_representatives(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_square_group(monkeypatch)
    forward = _run_square(k_max=5)

    original_index_pairs = coupled.compute_valid_hnf_index_pairs
    monkeypatch.setattr(
        coupled,
        "compute_valid_hnf_index_pairs",
        lambda *args, **kwargs: original_index_pairs(*args, **kwargs)[::-1],
    )
    _install_square_group(monkeypatch, reverse=True)
    reversed_order = _run_square(k_max=5)

    assert [match_class.pair_key for match_class in reversed_order] == [
        match_class.pair_key for match_class in forward
    ]
    assert [
        _representative_signature(match_class) for match_class in reversed_order
    ] == [_representative_signature(match_class) for match_class in forward]


@pytest.mark.parametrize(
    "basis",
    [
        np.array([[1.0, 0.0], [0.0, 1.7]]),
        np.array([[1.0, 0.35], [0.0, 1.2]]),
    ],
)
def test_orbit_bundle_path_matches_slow_full_member_reference(
    monkeypatch: pytest.MonkeyPatch,
    basis: np.ndarray,
) -> None:
    identity_group = (np.eye(2, dtype=int),)
    _install_group(monkeypatch, identity_group)
    slab = _slab_from_basis(basis)

    classes = coupled.enumerate_coupled_match_classes_core(
        slab,
        slab,
        k_max=3,
        cond_max=1.0e9,
        w_match=1.0,
        eps_principal_max=1.0e-10,
        N_at_max=100_000,
        surface_metric_tolerance=1.0e-10,
        pair_symmetry_policy="full",
        correspondence_orientation="proper",
        correspondence_entry_limit=100,
    )
    reference_keys = _slow_full_member_keys(
        basis,
        basis,
        k_max=3,
        strain_limit=1.0e-10,
    )

    assert {match_class.pair_key for match_class in classes} == reference_keys


def test_explicit_coupled_api_projects_authoritative_search_result(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    coupled_result = [object()]
    monkeypatch.setattr(
        matching,
        "search_primitive_match_classes",
        lambda *_a, **_k: SimpleNamespace(match_classes=tuple(coupled_result)),
    )
    slab = _square_slab()
    config = PrototypeSearchConfig(surface_symmetry_mode="identity_only")

    assert enumerate_primitive_match_classes(slab, slab, config) == coupled_result


def test_search_scoped_context_reuses_identical_surface_catalog(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_square_group(monkeypatch)
    original_surface_builder = coupled._build_surface_cell_orbit_index_prepared
    original_pair_context = coupled._prepare_pair_identity_context_2d
    counts = {"surface_catalogs": 0, "pair_contexts": 0}

    def counting_surface_builder(*args, **kwargs):
        counts["surface_catalogs"] += 1
        return original_surface_builder(*args, **kwargs)

    def counting_pair_context(*args, **kwargs):
        counts["pair_contexts"] += 1
        return original_pair_context(*args, **kwargs)

    monkeypatch.setattr(
        coupled,
        "_build_surface_cell_orbit_index_prepared",
        counting_surface_builder,
    )
    monkeypatch.setattr(
        coupled,
        "_prepare_pair_identity_context_2d",
        counting_pair_context,
    )

    classes = _run_square(k_max=5)

    assert classes
    assert counts == {"surface_catalogs": 1, "pair_contexts": 1}


def test_primitive_geometry_is_reused_and_candidates_are_materialized_lazily(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _install_square_group(monkeypatch)
    original_geometry_builder = coupled._build_candidate_geometry
    original_candidate_builder = coupled._build_candidate
    counts = {"geometries": 0, "candidates": 0}

    def counting_geometry_builder(*args, **kwargs):
        counts["geometries"] += 1
        return original_geometry_builder(*args, **kwargs)

    def counting_candidate_builder(*args, **kwargs):
        counts["candidates"] += 1
        return original_candidate_builder(*args, **kwargs)

    monkeypatch.setattr(
        coupled,
        "_build_candidate_geometry",
        counting_geometry_builder,
    )
    monkeypatch.setattr(
        coupled,
        "_build_candidate",
        counting_candidate_builder,
    )

    classes = _run_square(k_max=5)
    source_count = sum(match_class.source_count for match_class in classes)

    assert source_count == 92
    assert counts["geometries"] == 52
    assert counts["geometries"] < source_count
    assert counts["candidates"] == len(classes) == 2


def test_primitive_records_survive_until_the_last_scheduled_multiple(monkeypatch) -> None:
    _install_square_group(monkeypatch)
    expected = _run_square(k_max=5)
    # The last multiple of two comes after an unrelated pair. The primitive
    # identity also occurs before its own source index is visited.
    order = (2, 3, 4, 1, 5)
    monkeypatch.setattr(
        coupled, "compute_valid_hnf_index_pairs",
        lambda *args, **kwargs: np.array([(k, k) for k in order]),
    )
    traverse = coupled._traverse_scheduled_index_pair
    retained = []

    def observe(plan, state, *, k_a, k_b):
        traverse(plan, state, k_a=k_a, k_b=k_b)
        assert not state.primitive_cache
        retained.append(set(state.primitive_records))

    monkeypatch.setattr(coupled, "_traverse_scheduled_index_pair", observe)
    with (
        patch.object(
            coupled, "_primitive_pair_witness", wraps=coupled._primitive_pair_witness,
        ) as identify,
        patch.object(
            coupled, "_build_candidate_geometry", wraps=coupled._build_candidate_geometry,
        ) as solve,
    ):
        actual = _run_square(k_max=5)

    assert retained == [
        {(1, 1), (2, 2)}, {(1, 1), (2, 2)}, {(1, 1)}, {(1, 1)}, set(),
    ]
    assert identify.call_count == solve.call_count == 52
    assert sum(item.source_count for item in actual) == 92
    assert [_representative_signature(item) for item in actual] == [
        _representative_signature(item) for item in expected
    ]


def test_prepared_metrics_expire_after_last_usable_index_on_either_side(monkeypatch) -> None:
    _install_square_group(monkeypatch)
    # Indices 1 and 2 swap sides after a gap. The last pair is atom-pruned
    # and must not extend the lifetime of the metrics for index 1.
    schedule = ((2, 1), (3, 3), (1, 2), (1, 4))
    monkeypatch.setattr(
        coupled, "compute_valid_hnf_index_pairs", lambda *args: np.array(schedule),
    )
    traverse = coupled._traverse_scheduled_index_pair
    retained = []

    def observe(plan, state, *, k_a, k_b):
        traverse(plan, state, k_a=k_a, k_b=k_b)
        caches = state.correspondence_metric_cache
        assert all(caches.values())
        retained.append(set(caches))

    monkeypatch.setattr(coupled, "_traverse_scheduled_index_pair", observe)
    slab = _square_slab()
    assert coupled.enumerate_coupled_match_classes_core(
        slab, slab, k_max=4, eps_principal_max=0.7, N_at_max=3,
    )
    assert retained == [{1, 2}, {1, 2}, set(), set()]


def test_source_audit_counts_duplicates_once_and_excludes_atom_rejections(monkeypatch) -> None:
    _install_square_group(monkeypatch)
    (expected,) = _run_square(k_max=5, atom_limit=2)
    enumerate_records = coupled._enumerate_basis_correspondence_records_prepared_2d

    def duplicate_sources(*args, **kwargs):
        result = enumerate_records(*args, **kwargs)
        if kwargs.get("existence_only"):
            return result
        for field in (
            "column_pairs_tested", "unimodular_states_tested", "strain_admissible_states",
        ):
            kwargs["stats"][field] *= 2
        return SimpleNamespace(records=result.records * 2)

    monkeypatch.setattr(
        coupled, "_enumerate_basis_correspondence_records_prepared_2d", duplicate_sources,
    )
    audit = coupled.CoupledMatchEnumerationAudit.empty(k_max=5)
    slab = _square_slab()
    (actual,) = coupled.enumerate_coupled_match_classes_core(
        slab, slab, k_max=5, eps_principal_max=1.0e-10, N_at_max=2,
        pair_symmetry_policy="full", correspondence_orientation="proper", audit=audit,
    )
    totals = audit.pairs.totals()
    assert totals["unique_source_pairs_primitiveized"] == 92
    assert totals["primitiveization_cache_hits"] == 92
    assert totals["primitive_atom_rejected"] > 0
    assert audit.identity_reduction is not None
    assert audit.identity_reduction.unique_admitted_source_pairs == expected.source_count
    assert audit.identity_reduction.admitted_descriptions == 2 * expected.source_count
    assert actual.source_count == 2 * expected.source_count


def test_identity_matrices_are_only_materialized_for_results_and_traces(monkeypatch) -> None:
    _install_square_group(monkeypatch)
    materialize = coupled._PairIdentityWitness.materialize
    witnesses = []

    def observe(witness):
        witnesses.append(witness)
        return materialize(witness)

    monkeypatch.setattr(coupled._PairIdentityWitness, "materialize", observe)
    classes = _run_square(k_max=5)
    assert len(witnesses) == len(classes) == 2
    first = materialize(witnesses[0])
    second = materialize(witnesses[0])
    for name in (
        "canonical_matrix", "point_operation_A", "point_operation_B", "common_right_transform",
    ):
        np.testing.assert_array_equal(getattr(first, name), getattr(second, name))
        assert not np.shares_memory(getattr(first, name), getattr(second, name))

    witnesses.clear()
    with _capture_admitted_match_records() as records:
        traced = _run_square(k_max=5)
    assert len(records) == 92
    assert len(witnesses) == len(records) + len(traced)


def test_diagnostics_wait_for_final_representatives_even_with_tracing(monkeypatch) -> None:
    _install_square_group(monkeypatch)
    expected = _run_square(k_max=5)
    # Visit repeated sources first so that the identity winner is replaced.
    index_pairs = coupled.compute_valid_hnf_index_pairs
    monkeypatch.setattr(
        coupled, "compute_valid_hnf_index_pairs",
        lambda *args, **kwargs: index_pairs(*args, **kwargs)[::-1],
    )
    with (
        patch.object(
            coupled.ZMStrain2D, "from_bases", wraps=coupled.ZMStrain2D.from_bases,
        ) as diagnostic,
        _capture_admitted_match_records() as records,
    ):
        actual = _run_square(k_max=5)

    assert len(records) == 92
    assert diagnostic.call_count == len(actual) == 2
    for before, after in zip(expected, actual, strict=True):
        assert _representative_signature(after) == _representative_signature(before)
        assert after.representative.match_score == before.representative.match_score
        assert after.representative.zm_strain == before.representative.zm_strain


def test_diagnostic_uses_both_aligned_physical_bases(monkeypatch) -> None:
    _install_group(monkeypatch, (np.eye(2, dtype=int),))
    a = np.array([[1.0, 0.25], [0.0, 1.2]])
    b = np.array([[1.1, 0.3], [0.0, 1.15]])
    classes = coupled.enumerate_coupled_match_classes_core(
        _slab_from_basis(a), _slab_from_basis(b),
        k_max=3, eps_principal_max=0.2, correspondence_orientation="all",
    )
    assert classes
    for item in classes:
        candidate = item.representative
        expected = coupled.ZMStrain2D.from_bases(
            candidate.build_R_A @ (a @ candidate.build_N_A),
            candidate.build_R_B @ (b @ candidate.build_N_B),
        )
        assert candidate.zm_strain == expected


def test_source_witnesses_are_lazy_except_when_tracing(monkeypatch) -> None:
    _install_square_group(monkeypatch)
    with patch.object(
        coupled, "_build_source_provenance", wraps=coupled._build_source_provenance,
    ) as build:
        classes = _run_square(k_max=5)
        assert build.call_count == len(classes) == 2
        source = build.call_args_list[0].args[0]
        first = coupled._build_source_provenance(source)
        second = coupled._build_source_provenance(source)
        for name in (
            "source_H_A", "source_H_B", "source_N_A", "source_N_B",
            "correspondence_U_B", "source_pair_matrix", "source_right_factor",
        ):
            assert not np.shares_memory(getattr(first, name), getattr(second, name))
        build.reset_mock()
        with _capture_admitted_match_records() as records:
            traced = _run_square(k_max=5)
        assert build.call_count == len(records) == 92

    assert [_representative_signature(item) for item in traced] == [
        _representative_signature(item) for item in classes
    ]
    for plain, observed in zip(classes, traced, strict=True):
        assert plain.source_count == observed.source_count
        assert plain.source_index_pairs == observed.source_index_pairs
        assert plain.repeat_indices == observed.repeat_indices


def test_core_entrypoint_composes_preparation_traversal_and_finalization(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan = SimpleNamespace(index_pairs=((1, 2), (3, 4)))
    state = object()
    expected = [object()]
    traversed: list[tuple[int, int]] = []

    monkeypatch.setattr(
        coupled,
        "_prepare_coupled_match_search",
        lambda *_args, **_kwargs: (plan, state),
    )

    def traverse(_plan, _state, *, k_a, k_b):
        assert _plan is plan
        assert _state is state
        traversed.append((k_a, k_b))

    monkeypatch.setattr(coupled, "_traverse_scheduled_index_pair", traverse)

    def finalize(_state):
        assert _state is state
        return expected

    monkeypatch.setattr(coupled, "_finalize_coupled_match_search", finalize)

    result = coupled.enumerate_coupled_match_classes_core(
        _square_slab(),
        _square_slab(),
    )

    assert traversed == [(1, 2), (3, 4)]
    assert result is expected


def test_build_gauges_reuse_only_exact_inputs_and_protect_shared_arrays() -> None:
    cache = coupled._BuildGaugeCache()
    primitive = np.vstack([np.eye(2, dtype=int)] * 2)
    basis = np.eye(2)
    nearby = basis.copy()
    nearby[0, 0] = np.nextafter(1.0, 2.0)

    def build(basis_b):
        return coupled._common_right_build(
            primitive, basis_a=basis, basis_b=basis_b, cache=cache,
        )

    with (
        patch.object(cache.geodesics, "midpoint", wraps=cache.geodesics.midpoint) as midpoint,
        patch.object(coupled, "_alignment_gauge", wraps=coupled._alignment_gauge) as align,
    ):
        _, right, aligned_a, aligned_b = build(basis)
        assert aligned_a is aligned_b
        for matrix in (right, aligned_a.rotation, aligned_a.physical):
            with pytest.raises(ValueError, match="read-only"):
                matrix[:] = 0
        rebuilt = build(basis)
        assert rebuilt[1] is right
        assert rebuilt[2] is aligned_a
        assert midpoint.call_count == align.call_count == 1
        build(nearby)
        assert midpoint.call_count == align.call_count == 2
    fresh = coupled._common_right_build(primitive, basis_a=basis, basis_b=basis)
    for actual, expected in zip(rebuilt[:2], fresh[:2], strict=True):
        np.testing.assert_array_equal(actual, expected)
    for actual, expected in zip(rebuilt[2:], fresh[2:], strict=True):
        np.testing.assert_array_equal(actual.rotation, expected.rotation)
        np.testing.assert_array_equal(actual.physical, expected.physical)


def test_physical_basis_reuse_tracks_both_inputs_and_the_search() -> None:
    cache = coupled._BuildGaugeCache()
    basis = np.array([[1.25, 0.5], [0.0, 0.75]])
    block = np.array([[1, 2], [-1, 1]])
    initial = cache.physical_basis(basis, block)
    np.testing.assert_array_equal(initial, basis @ block)
    assert not initial.flags.writeable
    assert cache.physical_basis(basis.copy(), block.copy()) is initial
    assert coupled._BuildGaugeCache().physical_basis(basis, block) is not initial

    basis[1, 0] = -0.0
    assert cache.physical_basis(basis, block) is not initial
    basis[0, 0] = np.nextafter(basis[0, 0], 2.0)
    changed = cache.physical_basis(basis, block)
    np.testing.assert_array_equal(changed, basis @ block)
    block[0, 1] += 1
    np.testing.assert_array_equal(cache.physical_basis(basis, block), basis @ block)
    assert len(cache.physical_bases) == 4


def test_materialized_build_transforms_are_independently_writable(monkeypatch) -> None:
    _install_square_group(monkeypatch)
    with patch.object(coupled, "_build_candidate", wraps=coupled._build_candidate) as build:
        classes = _run_square(k_max=5)
    kwargs = build.call_args_list[0].kwargs
    geometry = kwargs["geometry"]
    original = classes[0].representative
    other = coupled._build_candidate(**kwargs)
    assert not np.shares_memory(original.build_R_A, original.build_R_B)
    for name, cached in (
        ("build_R_A", geometry.build_r_a),
        ("build_R_B", geometry.build_r_b),
        ("build_common_right_transform", geometry.build_right),
    ):
        matrix = getattr(original, name)
        assert not np.shares_memory(matrix, cached)
        assert not np.shares_memory(matrix, getattr(other, name))
        matrix[:] = 0
        np.testing.assert_array_equal(getattr(other, name), cached)


def test_traversal_geometry_is_released_before_candidates_are_materialized(monkeypatch) -> None:
    _install_square_group(monkeypatch)
    finalize = coupled._finalize_coupled_match_search
    build = coupled._build_candidate

    def check_finalization(state):
        assert not state.primitive_cache
        assert not state.primitive_records
        assert not state.correspondence_metric_cache
        assert state.build_cache.physical_bases

        def check_materialization(**kwargs):
            assert not state.primitive_cache
            assert not state.primitive_records
            assert not state.build_cache.physical_bases
            assert not state.build_cache.alignments
            return build(**kwargs)

        with patch.object(coupled, "_build_candidate", check_materialization):
            return finalize(state)

    monkeypatch.setattr(coupled, "_finalize_coupled_match_search", check_finalization)
    assert len(_run_square(k_max=5)) == 2


def test_alignment_reuses_directions_but_checks_each_basis() -> None:
    cache = coupled._BuildGaugeCache()
    basis = np.array([[3.0, 0.0], [4.0, 1.0]])
    sheared = np.array([[3.0, 3.0], [4.0, 5.0]])
    reflected = np.array([[3.0, 0.0], [4.0, -1.0]])
    with patch.object(
        coupled, "_alignment_rotation", wraps=coupled._alignment_rotation,
    ) as rotate:
        original = cache.alignment(basis)
        shear = cache.alignment(sheared)
        assert original.rotation is shear.rotation
        np.testing.assert_allclose(shear.rotation, [[0.6, 0.8], [-0.8, 0.6]])
        np.testing.assert_array_equal(shear.physical, shear.rotation @ sheared)
        assert rotate.call_count == 1
        reverse = cache.alignment(reflected)
        np.testing.assert_allclose(reverse.rotation, [[0.6, 0.8], [0.8, -0.6]])
        np.testing.assert_array_equal(reverse.physical, reverse.rotation @ reflected)
        assert rotate.call_count == 2
        with pytest.raises(RuntimeError, match="right-handed"):
            cache.alignment(np.array([[3.0, 0.0], [4.0, 0.0]]))


def test_build_metrics_reuse_raw_grams_with_pair_specific_scaling() -> None:
    cache = coupled._BuildGaugeCache()
    basis = np.array([[1.0, 0.25], [0.0, 1.0]])
    other = np.diag([2.0, 3.0])
    a, b = cache.scaled_grams(basis, other)
    np.testing.assert_array_equal(a, (basis.T @ basis) / 9.0)
    np.testing.assert_array_equal(b, (other.T @ other) / 9.0)
    a[:] = 0.0
    other[1, 1] = 4.0
    _, rescaled = cache.scaled_grams(other, basis.copy())
    np.testing.assert_array_equal(rescaled, (basis.T @ basis) / 16.0)
    assert len(cache.metrics) == 3


def test_affine_strain_reuse_preserves_metric_order_and_exact_bits() -> None:
    cache = coupled._BuildGaugeCache()
    a = np.eye(2)
    b = np.diag([0.75, 1.0])
    nearby = b.copy()
    nearby[0, 0] = np.nextafter(b[0, 0], 1.0)

    strain = cache.affine_strain(a, b)
    assert cache.affine_strain(a.copy(), b.copy()) is strain
    assert cache.affine_strain(a, nearby) is not strain
    reverse = cache.affine_strain(b, a)
    assert strain.principal_strains[0] < 0 < reverse.principal_strains[1]
    assert coupled._BuildGaugeCache().affine_strain(a, b) is not strain


def test_affine_whitening_reuses_only_the_exact_origin_within_one_search() -> None:
    cache = coupled._BuildGaugeCache()
    a = np.array([[1.0, 0.25], [0.25, 0.75]])
    b = np.array([[0.9, 0.2], [0.2, 0.8]])
    nearby = a.copy()
    nearby[1, 1] = np.nextafter(a[1, 1], 1.0)
    pairs = [(a, b), (a.copy(), a), (a, 0.01 * b), (nearby, b), (b, a)]
    with patch.object(coupled, "invsqrt_spd", wraps=coupled.invsqrt_spd) as whiten:
        results = [cache.affine_strain(left, right) for left, right in pairs]
        assert whiten.call_count == 3
        coupled._BuildGaugeCache().affine_strain(a, b)
        assert whiten.call_count == 4

    for (left, right), actual in zip(pairs, results, strict=True):
        expected = coupled.AffineInvariantStrain2D.from_grams(left, right)
        for name in ("mu", "principal_strains", "E", "E_iso", "E_dev"):
            np.testing.assert_array_equal(getattr(actual, name), getattr(expected, name))


def test_shared_affine_strain_arrays_stay_private_to_search(monkeypatch) -> None:
    _install_square_group(monkeypatch)
    strain_type = coupled.AffineInvariantStrain2D
    with (
        patch.object(
            strain_type, "_from_symmetric_grams", wraps=strain_type._from_symmetric_grams,
        ) as solve,
        patch.object(coupled, "_build_candidate", wraps=coupled._build_candidate) as build,
    ):
        classes = _run_square(k_max=5)

    keys = {(a.tobytes(), b.tobytes()) for (a, b), _ in solve.call_args_list}
    assert 0 < solve.call_count == len(keys) < 52  # 52 distinct primitive geometries
    private = [call.kwargs["geometry"].ai_strain for call in build.call_args_list]
    first, second = (item.representative.ai_strain for item in classes)
    for name in ("mu", "principal_strains", "E", "E_iso", "E_dev"):
        array = getattr(first, name)
        for other in [second, *private]:
            assert not np.shares_memory(array, getattr(other, name))


def test_coupled_search_state_owns_fresh_search_scoped_caches() -> None:
    first = coupled._CoupledMatchSearchState(audit=None)
    second = coupled._CoupledMatchSearchState(audit=None)
    assert first.build_cache is not second.build_cache

    cache_names = (
        "primitive_cache",
        "primitive_records",
        "correspondence_metric_cache",
        "classes_by_key",
        "representative_ranks",
    )
    for name in cache_names:
        first_cache = getattr(first, name)
        second_cache = getattr(second, name)
        assert first_cache == second_cache == {}
        assert first_cache is not second_cache

    first_records = coupled._PrimitiveIndexRecords()
    second_records = coupled._PrimitiveIndexRecords()
    for name in ("identity_cache", "pair_orbit_cache", "geometry_cache"):
        first_cache = getattr(first_records, name)
        second_cache = getattr(second_records, name)
        assert first_cache == second_cache == {}
        assert first_cache is not second_cache
