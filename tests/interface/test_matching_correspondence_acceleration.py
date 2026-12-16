"""Acceleration contracts for complete basis-correspondence enumeration."""

from __future__ import annotations

from unittest.mock import patch

import numpy as np
import pytest

from calm.interface.matching import _correspondence as correspondence
from calm.math2d.sym2x2 import eigvals2_spd


def _exact_records(values: tuple[object, ...]) -> tuple[tuple[object, ...], ...]:
    return tuple(
        (
            tuple(int(value) for value in item.U_B.ravel()),
            tuple(float(value).hex() for value in item.principal_strains),
            tuple(float(value).hex() for value in item.transformed_gram_B.ravel()),
        )
        for item in values
    )


def test_whitening_uses_the_exact_common_scale_across_probes_and_partners() -> None:
    prepare = correspondence._prepare_correspondence_metric_2d
    a = prepare("A", np.eye(2), tolerance=0.0)
    b = prepare("B", np.diag([0.9, 1.0]), tolerance=0.0)
    larger = prepare("B", np.diag([0.9, 1.25]), tolerance=0.0)
    controls = dict(
        eps_principal_max=0.2, orientation="all", metric_tolerance=0.0, entry_limit=None,
    )
    enumerate_prepared = correspondence._enumerate_basis_correspondence_records_prepared_2d
    correspondence._clear_correspondence_caches()
    with patch.object(
        correspondence, "invsqrt_spd", wraps=correspondence.invsqrt_spd,
    ) as whiten:
        probe = enumerate_prepared(a, a, existence_only=True, **controls)
        full = enumerate_prepared(a, a, **controls)
        assert probe.records and set(probe.records) <= set(full.records)
        assert enumerate_prepared(a, b, **controls).records
        assert whiten.call_count == 1
        result = enumerate_prepared(a, larger, **controls)
        assert whiten.call_count == 2
        np.testing.assert_array_equal(whiten.call_args.args[0], np.eye(2) / 1.25)
        assert enumerate_prepared(a, b, **{**controls, "orientation": "proper"}).records
        assert whiten.call_count == 2

    strains = dict(result.records)[(1, 0, 0, 1)]
    np.testing.assert_allclose(strains, 0.5 * np.log([0.9, 1.25]), atol=1e-15, rtol=0)


def test_whitening_keys_preserve_signed_zero_and_survive_record_cache_hits() -> None:
    prepare = correspondence._prepare_correspondence_metric_2d
    positive = prepare("A", np.eye(2), tolerance=0.0)
    negative = prepare("A", [[1.0, -0.0], [-0.0, 1.0]], tolerance=0.0)
    controls = dict(
        eps_principal_max=0.0, orientation="proper", metric_tolerance=0.0, entry_limit=1,
    )
    enumerate_prepared = correspondence._enumerate_basis_correspondence_records_prepared_2d
    correspondence._clear_correspondence_caches()
    records = enumerate_prepared(positive, positive, **controls)
    assert enumerate_prepared(negative, positive, **controls) == records
    assert correspondence._enumerate_cached.cache_info().misses == 2
    assert correspondence._whiten_metric.cache_info().misses == 2
    fresh = prepare("A", np.eye(2), tolerance=0.0)
    assert enumerate_prepared(fresh, positive, **controls) is records
    assert correspondence._enumerate_cached.cache_info().hits == 1


def test_shared_transform_keys_keep_strains_and_public_arrays_independent() -> None:
    prepare = correspondence._prepare_correspondence_metric_2d
    a = prepare("A", np.eye(2), tolerance=0.0)
    b = prepare("B", np.diag([1.0, 1.1]), tolerance=0.0)
    controls = dict(
        eps_principal_max=0.1, orientation="proper", metric_tolerance=0.0, entry_limit=2,
    )
    correspondence._clear_correspondence_caches()
    enumerate_prepared = correspondence._enumerate_basis_correspondence_records_prepared_2d
    original = enumerate_prepared(a, a, **controls)
    stretched = enumerate_prepared(a, b, **controls)
    assert len(original.records) == len(stretched.records) == 4
    for (u, unstrained), (v, strained) in zip(original.records, stretched.records, strict=True):
        assert u is v
        assert unstrained == (0.0, 0.0)
        np.testing.assert_allclose(strained, (0.0, 0.5 * np.log(1.1)), atol=1e-15, rtol=0)

    public = correspondence.enumerate_basis_correspondences_2d
    first = public(np.eye(2), np.eye(2), **controls)
    second = public(np.eye(2), np.eye(2), **controls)
    for left, right in zip(first, second, strict=True):
        assert not np.shares_memory(left.U_B, right.U_B)
        assert not np.shares_memory(left.principal_strains, right.principal_strains)
        assert not np.shares_memory(left.transformed_gram_B, right.transformed_gram_B)


def test_eviction_preserves_exact_correspondences_and_domain_statistics() -> None:
    prepare = correspondence._prepare_correspondence_metric_2d
    enumerate_prepared = correspondence._enumerate_basis_correspondence_records_prepared_2d
    a = prepare("A", np.eye(2), tolerance=0.0)
    controls = dict(
        eps_principal_max=0.1, orientation="proper", metric_tolerance=0.0, entry_limit=2,
    )
    correspondence._clear_correspondence_caches()
    original_stats = {}
    original = enumerate_prepared(a, a, stats=original_stats, **controls)
    assert len(original.records) == 4

    # Each larger B supplies a distinct common scale for the same A. Both
    # the complete record and its normalized inverse must eventually expire.
    for i in range(1, 4097):
        b = prepare("B", np.diag([1.0, 1.0 + i / 50000]), tolerance=0.0)
        enumerate_prepared(a, b, **controls)

    records = correspondence._enumerate_cached.cache_info()
    roots = correspondence._whiten_metric.cache_info()
    assert records.currsize == 4096
    assert 0 < roots.currsize <= 1024
    repeated_stats = {}
    repeated = enumerate_prepared(a, a, stats=repeated_stats, **controls)
    assert correspondence._enumerate_cached.cache_info().misses == records.misses + 1
    assert correspondence._whiten_metric.cache_info().misses == roots.misses + 1
    assert repeated == original
    assert repeated_stats == original_stats

    correspondence._clear_correspondence_caches()
    assert correspondence._enumerate_cached.cache_info().currsize == 0
    assert correspondence._whiten_metric.cache_info().currsize == 0
    assert correspondence._signed_transform_keys.cache_info().currsize == 0


def test_whitened_spectrum_uses_both_off_diagonal_entries() -> None:
    inverse = np.array([[1.25, 0.25], [0.25, 0.75]])
    b = np.array([[1.0, 0.2], [0.20000000001, 1.2]])
    expected = 0.5 * np.log(eigvals2_spd(inverse @ b @ inverse))
    np.testing.assert_array_equal(correspondence._principal_strains(inverse, b), expected)


@pytest.mark.parametrize("threshold", [1, 4096])
def test_orbit_probe_stops_at_first_witness_without_truncating_full_search(
    monkeypatch, threshold,
) -> None:
    monkeypatch.setattr(correspondence, "_VECTOR_DETERMINANT_PAIR_THRESHOLD", threshold)
    correspondence._clear_correspondence_caches()
    metric = correspondence._prepare_correspondence_metric_2d(
        "G", np.eye(2), tolerance=0.0,
    )
    controls = dict(
        eps_principal_max=0.0, orientation="all", metric_tolerance=0.0, entry_limit=1,
    )
    enumerate_prepared = correspondence._enumerate_basis_correspondence_records_prepared_2d
    original = correspondence._principal_strains
    calls = 0

    def counted(*args):
        nonlocal calls
        calls += 1
        return original(*args)

    monkeypatch.setattr(correspondence, "_principal_strains", counted)
    probe = enumerate_prepared(metric, metric, existence_only=True, **controls)
    assert probe.records and calls == 1
    full = enumerate_prepared(metric, metric, **controls)
    assert set(probe.records) <= set(full.records)
    assert len(full.records) == 8
    stats = {}
    assert enumerate_prepared(metric, metric, stats=stats, **controls) == full
    assert stats["column_pairs_tested"] == 16
    assert stats["unimodular_states_tested"] == 8
    assert stats["strain_admissible_states"] == 8


@pytest.mark.parametrize("first_diagonal", [0.25, 4.0])
def test_orbit_probe_checks_limit_but_skips_whitening_without_unimodular_pairs(
    monkeypatch, first_diagonal,
) -> None:
    prepare = correspondence._prepare_correspondence_metric_2d
    a = prepare("G_A", np.diag([first_diagonal, 4.0]), tolerance=0.0)
    b = prepare("G_B", np.eye(2), tolerance=0.0)
    controls = dict(
        eps_principal_max=0.0, orientation="all", metric_tolerance=0.0, existence_only=True,
    )
    enumerate_prepared = correspondence._enumerate_basis_correspondence_records_prepared_2d
    correspondence._clear_correspondence_caches()
    monkeypatch.setattr(
        correspondence, "invsqrt_spd", lambda _: pytest.fail("no pair to whiten"),
    )
    with pytest.raises(correspondence.CorrespondenceEnumerationLimitError):
        enumerate_prepared(a, b, entry_limit=1, **controls)
    assert not enumerate_prepared(a, b, entry_limit=2, **controls).records
    assert correspondence._whiten_metric.cache_info().currsize == 0


@pytest.mark.parametrize(("off_diagonal", "admitted"), [(0.25, True), (0.5, False)])
def test_orbit_probe_requires_a_strain_admissible_witness(off_diagonal, admitted) -> None:
    # The unit columns pass the length bounds. The first unimodular pair
    # reverses the off-diagonal sign and must fail the full metric test.
    prepare = correspondence._prepare_correspondence_metric_2d
    a = prepare("G_A", [[1.0, off_diagonal], [off_diagonal, 1.0]], tolerance=0.0)
    b = prepare("G_B", [[1.0, 0.25], [0.25, 1.0]], tolerance=0.0)
    probe = correspondence._enumerate_basis_correspondence_records_prepared_2d(
        a, b, eps_principal_max=0.0, orientation="all", metric_tolerance=0.0,
        entry_limit=None, existence_only=True,
    )
    assert bool(probe.records) is admitted


@pytest.mark.parametrize("threshold", [1, 4096])
@pytest.mark.parametrize("orientation", ["proper", "all"])
def test_opposite_transforms_share_strain_work_and_keep_both_records(
    monkeypatch, threshold, orientation,
) -> None:
    original = correspondence._principal_strains
    calls = 0

    def counted(*args):
        nonlocal calls
        calls += 1
        return original(*args)

    monkeypatch.setattr(correspondence, "_principal_strains", counted)
    monkeypatch.setattr(correspondence, "_VECTOR_DETERMINANT_PAIR_THRESHOLD", threshold)
    correspondence._clear_correspondence_caches()
    stats = {}
    metric = np.array([[2.0, -0.3], [-0.3, 1.5]])
    results = correspondence.enumerate_basis_correspondences_2d(
        metric, metric, eps_principal_max=0.7, orientation=orientation,
        metric_tolerance=1e-12, stats=stats,
    )
    assert (stats["determinant_chunks"] > 0) == (threshold == 1)
    assert 2 * calls == stats["unimodular_states_tested"] > 0
    records = {tuple(record.U_B.ravel()): record for record in results}
    assert len(records) == len(results) == stats["strain_admissible_states"] > 0
    assert list(records) == sorted(records)
    for record in results:
        opposite = records[tuple(-record.U_B.ravel())]
        np.testing.assert_array_equal(record.principal_strains, opposite.principal_strains)
        np.testing.assert_array_equal(record.transformed_gram_B, opposite.transformed_gram_B)
        assert not np.shares_memory(record.principal_strains, opposite.principal_strains)


def test_vectorized_determinant_screen_matches_scalar_path_exactly(
    monkeypatch,
) -> None:
    controls = {
        "eps_principal_max": 2.0,
        "orientation": "proper",
        "metric_tolerance": 1e-12,
        "entry_limit": None,
    }

    correspondence._clear_correspondence_caches()
    vector_stats: dict[str, int] = {}
    vectorized = correspondence.enumerate_basis_correspondences_2d(
        np.eye(2),
        np.eye(2),
        stats=vector_stats,
        **controls,
    )
    assert vector_stats["determinant_chunks"] > 0

    monkeypatch.setattr(
        correspondence,
        "_VECTOR_DETERMINANT_PAIR_THRESHOLD",
        10**12,
    )
    correspondence._clear_correspondence_caches()
    scalar_stats: dict[str, int] = {}
    scalar = correspondence.enumerate_basis_correspondences_2d(
        np.eye(2),
        np.eye(2),
        stats=scalar_stats,
        **controls,
    )

    assert scalar_stats["determinant_chunks"] == 0
    assert vector_stats["column_pairs_tested"] == 30_976
    assert scalar_stats["column_pairs_tested"] == 30_976
    assert _exact_records(vectorized) == _exact_records(scalar)


def test_large_frozen_correspondence_oracles_use_bounded_chunks() -> None:
    workloads = (
        (
            np.eye(2),
            np.eye(2),
            3.0,
            "proper",
            1_597_696,
            2_484,
        ),
        (
            np.array([[4.0, 1.2], [1.2, 1.5]]),
            np.array([[1.5, 0.4], [0.4, 3.0]]),
            2.7,
            "all",
            667_000,
            2_598,
        ),
    )

    for metric_a, metric_b, eps, orientation, pair_count, accepted in workloads:
        correspondence._clear_correspondence_caches()
        stats: dict[str, int] = {}
        results = correspondence.enumerate_basis_correspondences_2d(
            metric_a,
            metric_b,
            eps_principal_max=eps,
            orientation=orientation,
            metric_tolerance=1e-12,
            entry_limit=None,
            stats=stats,
        )
        assert stats["column_pairs_tested"] == pair_count
        assert stats["strain_admissible_states"] == accepted
        assert len(results) == accepted
        assert stats["determinant_chunks"] > 0
        assert stats["determinant_chunks"] < stats["first_column_candidates"]


def test_determinant_vectorization_falls_back_before_int64_overflow() -> None:
    safe = correspondence._INT64_DETERMINANT_SAFE_COMPONENT
    first = ((safe + 1, 0),)
    second = ((0, safe + 1),)

    assert not correspondence._use_vectorized_determinants(
        first * correspondence._VECTOR_DETERMINANT_PAIR_THRESHOLD,
        second,
    )


def test_prepared_enumeration_matches_public_records_and_reuses_validation() -> None:
    metric_a = np.array([[2.0, 0.25], [0.25, 1.5]])
    metric_b = np.array([[1.8, -0.1], [-0.1, 1.4]])
    prepared_a = correspondence._prepare_correspondence_metric_2d(
        "G_A",
        metric_a,
        tolerance=1e-12,
    )
    prepared_b = correspondence._prepare_correspondence_metric_2d(
        "G_B",
        metric_b,
        tolerance=1e-12,
    )
    correspondence._clear_correspondence_caches()
    prepared = correspondence._enumerate_basis_correspondence_records_prepared_2d(
        prepared_a,
        prepared_b,
        eps_principal_max=0.35,
        orientation="all",
        metric_tolerance=1e-12,
        entry_limit=None,
    )
    public = correspondence.enumerate_basis_correspondences_2d(
        metric_a,
        metric_b,
        eps_principal_max=0.35,
        orientation="all",
        metric_tolerance=1e-12,
        entry_limit=None,
    )

    assert tuple(record[0] for record in prepared.records) == tuple(
        tuple(int(value) for value in item.U_B.ravel())
        for item in public
    )
    assert tuple(record[1] for record in prepared.records) == tuple(
        tuple(float(value) for value in item.principal_strains)
        for item in public
    )
