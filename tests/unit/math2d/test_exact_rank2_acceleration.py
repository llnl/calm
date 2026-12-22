"""Equivalence guards for the scalar exact-rank-two acceleration kernels."""

from __future__ import annotations

import numpy as np
import pytest

from calm.math2d import paired_lattice
from calm.math2d._exact_rank2 import (
    clear_exact_rank2_caches,
    exact_matrix2_tuple,
    exact_matrix4x2_tuple,
    hnf2_col_with_transform_tuple,
)
from calm.math2d.normal_forms import hnf2_col_with_transform
from calm.math2d.paired_lattice import (
    _canonicalize_common_right_rank2_tuple,
    _clear_paired_lattice_caches,
    canonicalize_common_right_rank2,
)
from reference.coupled_match_reference import (
    canonicalize_common_right_rank2 as reference_common_right,
)
from reference.coupled_match_reference import (
    hnf2_col_with_transform as reference_hnf,
)


def _determinant(matrix: tuple[int, int, int, int]) -> int:
    a, b, c, d = matrix
    return a * d - b * c


def test_scalar_hnf_matches_reference_for_random_full_rank_matrices() -> None:
    rng = np.random.default_rng(20260729)

    checked = 0
    while checked < 500:
        values = tuple(int(value) for value in rng.integers(-50, 51, size=4))
        if _determinant(values) == 0:
            continue
        production = hnf2_col_with_transform_tuple(values)
        reference = reference_hnf(values)
        assert production == (reference.hnf, reference.right_transform)
        checked += 1


def test_scalar_common_right_matches_reference_for_random_rank_two_pairs() -> None:
    rng = np.random.default_rng(20260730)

    checked = 0
    while checked < 200:
        values = tuple(int(value) for value in rng.integers(-12, 13, size=8))
        rows = tuple((values[offset], values[offset + 1]) for offset in range(0, 8, 2))
        if not any(
            first[0] * second[1] - first[1] * second[0]
            for index, first in enumerate(rows)
            for second in rows[index + 1 :]
        ):
            continue
        production = _canonicalize_common_right_rank2_tuple(values)
        reference = reference_common_right(values)
        assert production.canonical_matrix == reference.canonical_matrix
        assert production.right_transform == reference.right_transform
        assert production.pivot_rows == reference.pivot_rows
        assert production.key == reference.key
        checked += 1


def test_common_right_reduces_every_tied_minimum_and_no_larger_prefix(monkeypatch) -> None:
    source = (1, 0, 0, 1, -1, 1, 1, 1)
    reduced = []

    def record(pivot):
        reduced.append(pivot)
        return hnf2_col_with_transform_tuple(pivot)

    _clear_paired_lattice_caches()
    monkeypatch.setattr(paired_lattice, "hnf2_col_with_transform_tuple", record)
    actual = _canonicalize_common_right_rank2_tuple(source)
    expected = reference_common_right(source)
    # Only pivots (1, 3) and (2, 3) yield a negative leading entry.
    assert reduced == [(0, 1, 1, 1), (-1, 1, 1, 1)]
    assert actual.key == expected.key
    assert actual.right_transform == expected.right_transform
    assert actual.pivot_rows == expected.pivot_rows


def test_common_right_zero_rows_and_range_boundary_match_exhaustive_reference() -> None:
    limit = paired_lattice._SAFE_PIVOT_ENTRY
    for source in (
        (0, 0, 0, 0, 3, -6, 1, 1),
        (3, -6, 0, 0, 1, 1, 0, 0),
        (limit, 1, 0, 1, -1, 0, 1, 1),
        (limit + 1, 1, 0, 1, -1, 0, 1, 1),
    ):
        actual = _canonicalize_common_right_rank2_tuple(source)
        expected = reference_common_right(source)
        assert actual.key == expected.key
        assert actual.right_transform == expected.right_transform
        assert actual.pivot_rows == expected.pivot_rows


def test_common_right_checks_overflow_even_on_a_losing_pivot() -> None:
    n = 2 * paired_lattice._SAFE_PIVOT_ENTRY + 2
    # Pivot (2, 3) loses on its leading entry but has HNF diagonal n² - 1.
    with pytest.raises(OverflowError, match="hnf2_col_with_transform"):
        _canonicalize_common_right_rank2_tuple((1, 0, 0, 1, n, 1, 1, n))


def test_public_array_results_are_fresh_when_scalar_results_are_cached() -> None:
    matrix_2d = np.array([[2, 3], [5, 7]], dtype=int)
    expected_hnf, expected_transform = hnf2_col_with_transform(matrix_2d)
    first_hnf, first_transform = hnf2_col_with_transform(matrix_2d)
    first_hnf[0, 0] = 999
    first_transform[0, 0] = 999
    second_hnf, second_transform = hnf2_col_with_transform(matrix_2d)
    np.testing.assert_array_equal(second_hnf, expected_hnf)
    np.testing.assert_array_equal(second_transform, expected_transform)

    pair = np.array(
        [[2, -1], [1, 2], [2, 1], [-1, 2]],
        dtype=int,
    )
    expected = canonicalize_common_right_rank2(pair)
    first = canonicalize_common_right_rank2(pair)
    first.canonical_matrix[0, 0] = 999
    first.right_transform[0, 0] = 999
    second = canonicalize_common_right_rank2(pair)
    np.testing.assert_array_equal(second.canonical_matrix, expected.canonical_matrix)
    np.testing.assert_array_equal(second.right_transform, expected.right_transform)
    assert second.key == expected.key
    assert second.pivot_rows == expected.pivot_rows


def test_scalar_caches_are_bounded_and_record_exact_reuse() -> None:
    clear_exact_rank2_caches()
    _clear_paired_lattice_caches()

    matrix_2d = exact_matrix2_tuple(
        np.array([[2, 3], [5, 7]], dtype=int),
        name="matrix_2d",
    )
    hnf2_col_with_transform_tuple(matrix_2d)
    hnf2_col_with_transform_tuple(matrix_2d)
    hnf_info = hnf2_col_with_transform_tuple.cache_info()
    assert hnf_info.maxsize == 512
    assert hnf_info.currsize == 1
    assert hnf_info.misses == 1
    assert hnf_info.hits == 1

    pair = exact_matrix4x2_tuple(
        np.array([[2, -1], [1, 2], [2, 1], [-1, 2]], dtype=int),
        name="pair",
    )
    _canonicalize_common_right_rank2_tuple(pair)
    _canonicalize_common_right_rank2_tuple(pair)
    common_info = _canonicalize_common_right_rank2_tuple.cache_info()
    assert common_info.maxsize == 512
    assert common_info.currsize == 1
    assert common_info.misses == 1
    assert common_info.hits == 1
