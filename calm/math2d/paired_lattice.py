"""Exact arithmetic for coupled two-dimensional lattice pairs.

A coupled lattice pair is represented by a rank-two ``4 x 2`` integer matrix
whose upper and lower ``2 x 2`` blocks use the same abstract interface-cell
coordinates. This module provides the exact arithmetic needed to saturate that
paired column lattice and to canonicalize it under one common right
``GL(2, Z)`` basis change.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations
from math import gcd, isqrt

import numpy as np

from ._exact_rank2 import (
    Matrix2Tuple,
    Matrix4x2Tuple,
    _extended_gcd,
    det2_tuple,
    ensure_np_int_tuple,
    exact_matrix2_tuple,
    exact_matrix4x2_tuple,
    hnf2_col_with_transform_tuple,
    right_multiply_rows_tuple,
    tuple_to_int_array,
)
from .normal_forms import hnf2_col_with_transform

_IDENTITY_2D: Matrix2Tuple = (1, 0, 0, 1)
_PIVOT_ROWS = tuple(combinations(range(4), 2))
# For a pivot P with entries bounded by m, its column HNF H has entries
# at most |det(P)| <= 2m². Thus U = P^-1 H has entries at most 2m and
# every entry of the full pair M @ U is bounded by 4m².
_SAFE_PIVOT_ENTRY = isqrt(np.iinfo(np.int_).max // 4)
# Small bounded working set: common-right candidates have strong local reuse.
_COMMON_RIGHT_CACHE_SIZE = 512


@dataclass(frozen=True)
class PrimitivePairFactorization2D:
    """Exact source-to-primitive factorization of a coupled lattice pair."""

    primitive_matrix: np.ndarray
    source_right_factor: np.ndarray
    repeat_index: int
    maximal_minors: tuple[int, ...]


@dataclass(frozen=True, slots=True)
class _PrimitivePairFactorizationTuple:
    """Exact immutable factors for use inside the coupled search."""

    primitive_matrix: Matrix4x2Tuple
    source_right_factor: Matrix2Tuple
    repeat_index: int
    maximal_minors: tuple[int, ...]


@dataclass(frozen=True)
class CommonRightCanonicalization2D:
    """Canonical representative under one common right unimodular action."""

    canonical_matrix: np.ndarray
    right_transform: np.ndarray
    pivot_rows: tuple[int, int]
    key: tuple[int, ...]


@dataclass(frozen=True)
class _CommonRightCanonicalizationTuple:
    """Immutable scalar result retained by the bounded internal cache."""

    canonical_matrix: Matrix4x2Tuple
    right_transform: Matrix2Tuple
    pivot_rows: tuple[int, int]
    key: Matrix4x2Tuple


def _maximal_minors_tuple(matrix: Matrix4x2Tuple) -> tuple[int, ...]:
    # Preserve lexicographic row-pair order, including the signs.
    a, b, c, d, e, f, g, h = matrix
    return (
        a * d - b * c, a * f - b * e, a * h - b * g,
        c * f - d * e, c * h - d * g, e * h - f * g,
    )


def _divisor_from_minors(minors: tuple[int, ...]) -> int:
    divisor = gcd(*minors)
    if divisor == 0:
        raise ValueError("matrix must have rank two")
    return divisor


def _determinantal_divisor_tuple(matrix: Matrix4x2Tuple) -> int:
    return _divisor_from_minors(_maximal_minors_tuple(matrix))


def _exact_right_divide_tuple(
    matrix: Matrix4x2Tuple,
    right_factor: Matrix2Tuple,
) -> Matrix4x2Tuple | None:
    determinant = det2_tuple(right_factor)
    if determinant == 0:
        raise ValueError("right_factor must have full rank")

    a, b, c, d = right_factor
    adjugate: Matrix2Tuple = (d, -b, -c, a)
    numerators = right_multiply_rows_tuple(matrix, adjugate)
    if any(value % determinant != 0 for value in numerators):
        return None

    quotient = tuple(value // determinant for value in numerators)
    ensure_np_int_tuple(quotient, name="exact_right_divide_rank2(result)")
    if right_multiply_rows_tuple(quotient, right_factor) != matrix:
        raise RuntimeError("exact_right_divide_rank2: reconstruction failed")
    return quotient  # type: ignore[return-value]


@lru_cache(maxsize=_COMMON_RIGHT_CACHE_SIZE)
def _canonicalize_common_right_rank2_tuple(
    source: Matrix4x2Tuple,
) -> _CommonRightCanonicalizationTuple:
    bounded = max(map(abs, source)) <= _SAFE_PIVOT_ENTRY
    if not bounded:
        ensure_np_int_tuple(source, name="canonicalize_common_right_rank2(matrix)")

    rows = source[:2], source[2:4], source[4:6], source[6:8]
    # For a nonsingular pivot P ending in (c, d), the first column of U
    # must be sign(det(P)) * (d, -c) / gcd(c, d). Compare the first entry
    # of M @ U exactly before computing any remaining entries. A zero row
    # cannot participate in a nonsingular pivot.
    x, y = rows[0]
    projections = tuple(
        (x * d - y * c) // gcd(c, d) if c or d else 0 for c, d in rows
    )
    pivots = []
    minimum = None
    for first, second in _PIVOT_ROWS:
        pivot = rows[first] + rows[second]
        determinant = det2_tuple(pivot)
        if determinant == 0:
            continue
        # Outside the proven bound, evaluate even losing pivots so their
        # original HNF and witness overflow checks still run.
        if bounded:
            leading = projections[second] if determinant > 0 else -projections[second]
            if minimum is None or leading < minimum:
                minimum = leading
                pivots.clear()
            elif leading > minimum:
                continue
        pivots.append((first, second, pivot))

    best_key: Matrix4x2Tuple | None = None
    best_transform: Matrix2Tuple | None = None
    best_pivot: tuple[int, int] | None = None

    for first, second, pivot in pivots:
        _pivot_hnf, right_transform = hnf2_col_with_transform_tuple(pivot)
        transformed = right_multiply_rows_tuple(source, right_transform)
        if best_key is None or transformed < best_key:
            best_key = transformed
            best_transform = right_transform
            best_pivot = (first, second)

    if best_key is None or best_transform is None or best_pivot is None:
        raise ValueError("matrix must have rank two")

    if det2_tuple(best_transform) not in (-1, 1):
        raise RuntimeError("common-right witness is not unimodular")
    if right_multiply_rows_tuple(source, best_transform) != best_key:
        raise RuntimeError("common-right witness reconstruction failed")
    if not bounded:
        ensure_np_int_tuple(
            best_key,
            name="canonicalize_common_right_rank2(canonical_matrix)",
        )
        ensure_np_int_tuple(
            best_transform,
            name="canonicalize_common_right_rank2(right_transform)",
        )

    return _CommonRightCanonicalizationTuple(
        canonical_matrix=best_key,
        right_transform=best_transform,
        pivot_rows=best_pivot,
        key=best_key,
    )


def enumerate_row_hnf_2d_by_index(index: int) -> Iterator[np.ndarray]:
    """Enumerate canonical row-HNF matrices of one positive determinant."""
    if isinstance(index, (bool, np.bool_)) or not isinstance(index, (int, np.integer)):
        raise TypeError("index must be a positive integer")
    index_int = int(index)
    if index_int <= 0:
        raise ValueError("index must be a positive integer")
    if index_int > np.iinfo(np.int_).max:
        raise OverflowError("index is outside the supported np.int_ range")

    divisors: list[int] = []
    for divisor in range(1, isqrt(index_int) + 1):
        if index_int % divisor != 0:
            continue
        divisors.append(divisor)
        paired = index_int // divisor
        if paired != divisor:
            divisors.append(paired)

    for h11 in sorted(divisors):
        h22 = index_int // h11
        for h21 in range(h11):
            yield np.array([[h11, 0], [h21, h22]], dtype=np.int_)


def maximal_minors_rank2(matrix: np.ndarray) -> tuple[int, ...]:
    """Return the six exact ``2 x 2`` row minors of a ``4 x 2`` matrix."""
    source = exact_matrix4x2_tuple(matrix, name="maximal_minors_rank2(matrix)")
    return _maximal_minors_tuple(source)


def determinantal_divisor_rank2(matrix: np.ndarray) -> int:
    """Return the second determinantal divisor of a rank-two pair matrix."""
    source = exact_matrix4x2_tuple(
        matrix,
        name="determinantal_divisor_rank2(matrix)",
    )
    return _determinantal_divisor_tuple(source)


def exact_right_divide_rank2(
    matrix: np.ndarray,
    right_factor: np.ndarray,
) -> np.ndarray | None:
    """Return integral ``C`` satisfying ``matrix = C @ right_factor``.

    ``None`` is returned when the exact rational quotient is not integral.
    """
    source = exact_matrix4x2_tuple(
        matrix,
        name="exact_right_divide_rank2(matrix)",
    )
    factor = exact_matrix2_tuple(
        right_factor,
        name="exact_right_divide_rank2(right_factor)",
    )
    quotient = _exact_right_divide_tuple(source, factor)
    if quotient is None:
        return None
    return tuple_to_int_array(
        quotient,
        shape=(4, 2),
        name="exact_right_divide_rank2(result)",
    )


def canonicalize_common_right_rank2(
    matrix: np.ndarray,
) -> CommonRightCanonicalization2D:
    """Canonicalize a pair matrix under one common right ``GL(2, Z)`` action."""
    source = exact_matrix4x2_tuple(
        matrix,
        name="canonicalize_common_right_rank2(matrix)",
    )
    result = _canonicalize_common_right_rank2_tuple(source)
    return CommonRightCanonicalization2D(
        canonical_matrix=tuple_to_int_array(
            result.canonical_matrix,
            shape=(4, 2),
            name="canonicalize_common_right_rank2(canonical_matrix)",
        ),
        right_transform=tuple_to_int_array(
            result.right_transform,
            shape=(2, 2),
            name="canonicalize_common_right_rank2(right_transform)",
        ),
        pivot_rows=result.pivot_rows,
        key=result.key,
    )


def _row_hnf_factor(source: Matrix4x2Tuple, repeat_index: int) -> Matrix2Tuple:
    """Recover the row lattice basis ((a, 0), (b, d)) directly.

    The second coordinates generate dZ. Track a Bézout combination giving
    (b, d) while finding their gcd. The row lattice has index a*d equal
    to the gcd of the maximal minors, so reducing b modulo a fixes the
    unique row HNF used by the source-to-primitive factorization.
    """

    if repeat_index > np.iinfo(np.int_).max:
        raise OverflowError("index is outside the supported np.int_ range")
    b = d = 0
    for offset in range(0, 8, 2):
        x, y = source[offset], source[offset + 1]
        if y == 0:
            continue
        d, left, right = _extended_gcd(d, y)
        b = left * b + right * x
        if d == 1:
            break
    a = repeat_index // d
    return a, 0, b % a, d


def _primitiveize_pair_tuple_2d(
    source: Matrix4x2Tuple,
) -> _PrimitivePairFactorizationTuple:
    """Factor a validated integer pair without materializing array witnesses."""

    source_minors = _maximal_minors_tuple(source)
    repeat_index = _divisor_from_minors(source_minors)
    if repeat_index == 1:
        return _PrimitivePairFactorizationTuple(
            source, _IDENTITY_2D, 1, source_minors
        )

    factor = _row_hnf_factor(source, repeat_index)
    if det2_tuple(factor) != repeat_index:
        raise RuntimeError("primitive right-factor determinant mismatch")
    # Exact division also checks representability and reconstruction.
    primitive = _exact_right_divide_tuple(source, factor)
    if primitive is None or _determinantal_divisor_tuple(primitive) != 1:
        raise RuntimeError("no exact primitive factorization was found")
    return _PrimitivePairFactorizationTuple(
        primitive, factor, repeat_index, source_minors
    )


def primitiveize_pair_matrix_2d(
    matrix: np.ndarray,
) -> PrimitivePairFactorization2D:
    """Saturate the rank-two column lattice of a coupled pair matrix."""
    source = exact_matrix4x2_tuple(
        matrix,
        name="primitiveize_pair_matrix_2d(matrix)",
    )
    result = _primitiveize_pair_tuple_2d(source)
    return PrimitivePairFactorization2D(
        primitive_matrix=np.asarray(result.primitive_matrix, dtype=np.int_).reshape(4, 2),
        source_right_factor=np.asarray(result.source_right_factor, dtype=np.int_).reshape(2, 2),
        repeat_index=result.repeat_index,
        maximal_minors=result.maximal_minors,
    )


def _clear_paired_lattice_caches() -> None:
    """Clear bounded internal caches for deterministic measurements and tests."""
    _canonicalize_common_right_rank2_tuple.cache_clear()


__all__ = [
    "CommonRightCanonicalization2D",
    "PrimitivePairFactorization2D",
    "canonicalize_common_right_rank2",
    "determinantal_divisor_rank2",
    "enumerate_row_hnf_2d_by_index",
    "exact_right_divide_rank2",
    "hnf2_col_with_transform",
    "maximal_minors_rank2",
    "primitiveize_pair_matrix_2d",
]
