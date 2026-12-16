"""Exact primitive coupled-pair identity for the coupled-v2 matcher.

The final equivalence relation is

``M' = diag(P_A, P_B) M U``,

where the admitted parent-surface operations act independently on the two
blocks and one common right unimodular basis change acts on both blocks.
Optional material exchange is a separate, explicit policy.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from functools import cached_property
from typing import cast

import numpy as np

from calm.math2d._exact_rank2 import (
    Matrix2Tuple,
    Matrix4x2Tuple,
    det2_tuple,
    exact_matrix2_tuple,
    exact_matrix4x2_tuple,
    left_multiply2_tuple,
    multiply2_tuple,
    tuple_to_int_array,
)
from calm.math2d.paired_lattice import (
    _SAFE_PIVOT_ENTRY,
    _canonicalize_common_right_rank2_tuple,
    _determinantal_divisor_tuple,
)

from calm.interface.config import PairSymmetryPolicy
from calm.interface.matching._types import PairCanonicalization2D, PairIdentityPolicy2D

_PairMap = tuple[int, Matrix2Tuple]
_PairOrbitCache = dict[_PairMap, tuple[int, int]]


def _matrix_key(matrix: np.ndarray) -> Matrix2Tuple:
    return exact_matrix2_tuple(matrix, name="matrix")


def _validate_group(
    operations: Sequence[np.ndarray],
    *,
    name: str,
) -> tuple[np.ndarray, ...]:
    if not operations:
        raise ValueError(f"{name} must be nonempty")

    unique: dict[Matrix2Tuple, np.ndarray] = {}
    for index, operation in enumerate(operations):
        key = exact_matrix2_tuple(operation, name=f"{name}[{index}]")
        if det2_tuple(key) not in {-1, 1}:
            raise ValueError(f"{name}[{index}] must be unimodular")
        unique[key] = tuple_to_int_array(
            key,
            shape=(2, 2),
            name=f"{name}[{index}]",
        )
    return tuple(unique[key] for key in sorted(unique))


def restrict_surface_group_for_pair_identity(
    operations: Sequence[np.ndarray],
    policy: PairSymmetryPolicy,
) -> tuple[np.ndarray, ...]:
    """Return deterministic admitted operations for one pair-identity policy."""
    if policy not in {"proper", "full"}:
        raise ValueError("policy must be 'proper' or 'full'")

    group = _validate_group(operations, name="operations")
    if policy == "full":
        return tuple(np.asarray(operation, dtype=np.int_) for operation in group)

    proper = tuple(
        np.asarray(operation, dtype=np.int_)
        for operation in group
        if det2_tuple(_matrix_key(operation)) == 1
    )
    if not proper:
        raise ValueError("proper pair identity requires a determinant +1 operation")
    return proper


@dataclass(frozen=True)
class _PairIdentityContext2D:
    """Validated search-scoped state for primitive-pair canonicalization."""

    group_a_items: tuple[tuple[Matrix2Tuple, np.ndarray], ...]
    group_b_items: tuple[tuple[Matrix2Tuple, np.ndarray], ...]
    exchange_modes: tuple[bool, ...]
    sign_pair_limit: int

    @cached_property
    def orbit_entry_limit(self) -> int:
        """Check closure only for searches that reuse the orbit index."""

        if True in self.exchange_modes:
            return 0
        return _orbit_entry_limit(
            tuple(key for key, _ in self.group_a_items),
            tuple(key for key, _ in self.group_b_items),
        )


def _orbit_entry_limit(
    group_a: Sequence[Matrix2Tuple], group_b: Sequence[Matrix2Tuple],
) -> int:
    """Require closed groups and safe arithmetic even for omitted images."""

    if len(group_a) == len(group_b) == 1:
        return 0
    max_row_sum = 0
    for group in (group_a, group_b):
        operations = set(group)
        for left in group:
            if any(multiply2_tuple(left, right) not in operations for right in group):
                return 0
            a, b, c, d = left
            max_row_sum = max(max_row_sum, abs(a) + abs(b), abs(c) + abs(d))
    return _SAFE_PIVOT_ENTRY // max_row_sum


def _pair_map(a: Matrix2Tuple, b: Matrix2Tuple) -> _PairMap:
    """Represent B @ inv(A) exactly with positive denominator |det(A)|."""

    determinant = det2_tuple(a)
    x, y, z, w = a
    adjugate = (w, -y, -z, x) if determinant > 0 else (-w, y, z, -x)
    return abs(determinant), multiply2_tuple(b, adjugate)


def _index_pair_orbit(
    canonical: Matrix4x2Tuple,
    context: _PairIdentityContext2D,
    cache: _PairOrbitCache,
) -> None:
    """Index the ordered operation witnesses for one saturated pair orbit.

    For full-rank A the graph of T = B @ inv(A) is the rational column
    plane. Saturation makes the lattice exactly its integer points. Thus
    equal maps differ only by a common unimodular basis change. For a
    canonical map C the preimage under (P_A, P_B) is inv(P_B) @ C @ P_A.
    Closed groups give all preimages the same minimum. Iterating in policy
    order keeps the first witness even when the minimum has stabilizers.
    """

    denominator, numerator = _pair_map(canonical[:4], canonical[4:])
    inverses_b = []
    for key, _ in context.group_b_items:
        a, b, c, d = key
        inverses_b.append((d, -b, -c, a) if det2_tuple(key) > 0 else (-d, b, c, -a))
    operations_a = context.group_a_items
    if context.sign_pair_limit:
        operations_a = operations_a[:len(operations_a) // 2]
    for i, (operation_a, _) in enumerate(operations_a):
        product = multiply2_tuple(numerator, operation_a)
        for j, inverse_b in enumerate(inverses_b):
            preimage = (denominator, multiply2_tuple(inverse_b, product))
            cache.setdefault(preimage, (i, j))


def _sign_pair_limit(
    group_a: Sequence[Matrix2Tuple], group_b: Sequence[Matrix2Tuple],
) -> int:
    """Bound source entries for which simultaneous negation is safe."""
    max_row_sum = 0
    for group in (group_a, group_b):
        operations = set(group)
        for a, b, c, d in group:
            if (-a, -b, -c, -d) not in operations:
                return 0
            max_row_sum = max(max_row_sum, abs(a) + abs(b), abs(c) + abs(d))

    # For a pivot P with entries bounded by m, each entry of its column
    # HNF H is at most |det(P)|. Thus P^-1 H has entries bounded by 2m.
    # Leave room to negate every such witness, including losing pivots.
    return np.iinfo(np.int_).max // (2 * max_row_sum)


def _prepare_pair_identity_context_2d(
    *,
    point_group_A: Sequence[np.ndarray],
    point_group_B: Sequence[np.ndarray],
    policy: PairIdentityPolicy2D,
) -> _PairIdentityContext2D:
    """Validate pair-identity policy and point groups once per search."""

    if not isinstance(policy, PairIdentityPolicy2D):
        raise TypeError("policy must be a PairIdentityPolicy2D")
    group_a = restrict_surface_group_for_pair_identity(
        point_group_A,
        policy.pair_symmetry,
    )
    group_b = restrict_surface_group_for_pair_identity(
        point_group_B,
        policy.pair_symmetry,
    )
    keys_a = tuple(_matrix_key(operation) for operation in group_a)
    keys_b = tuple(_matrix_key(operation) for operation in group_b)
    return _PairIdentityContext2D(
        group_a_items=tuple(zip(keys_a, group_a, strict=True)),
        group_b_items=tuple(zip(keys_b, group_b, strict=True)),
        exchange_modes=(False, True) if policy.identify_material_exchange else (False,),
        sign_pair_limit=_sign_pair_limit(keys_a, keys_b),
    )


def _canonicalize_primitive_pair_tuple_2d(
    source: Matrix4x2Tuple,
    *,
    context: _PairIdentityContext2D,
    orbit_cache: _PairOrbitCache | None = None,
) -> PairCanonicalization2D:
    """Canonicalize one validated tuple using search-scoped group state."""

    if _determinantal_divisor_tuple(source) != 1:
        raise ValueError("primitive_matrix must be saturated")

    block_a = cast(Matrix2Tuple, source[:4])
    block_b = cast(Matrix2Tuple, source[4:])

    # (-A, -B) differs from (A, B) by the common right action -I. If both
    # operation sets contain their negatives, the first half of sorted A
    # wins every such tie, with all B operations still available.
    operations_a = context.group_a_items
    operations_b = context.group_b_items
    max_entry = max(map(abs, source))
    if max_entry <= context.sign_pair_limit:
        operations_a = operations_a[:len(operations_a) // 2]
    if orbit_cache is not None and (
        max_entry > context.orbit_entry_limit or det2_tuple(block_a) == 0
    ):
        orbit_cache = None
    if orbit_cache is not None:
        indices = orbit_cache.get(_pair_map(block_a, block_b))
        if indices is not None:
            # Recompute the pivot and right witness in this source's basis.
            i, j = indices
            operations_a = (context.group_a_items[i],)
            operations_b = (context.group_b_items[j],)
            orbit_cache = None
    images_a = tuple(
        (left_multiply2_tuple(key, block_a), operation)
        for key, operation in operations_a
    )
    images_b = tuple(
        (left_multiply2_tuple(key, block_b), operation)
        for key, operation in operations_b
    )
    best = None
    for exchanged in context.exchange_modes:
        for image_a, operation_a in images_a:
            for image_b, operation_b in images_b:
                transformed = cast(
                    Matrix4x2Tuple, image_b + image_a if exchanged else image_a + image_b
                )
                candidate = _canonicalize_common_right_rank2_tuple(transformed)
                # The context orders unique operations by their integer keys,
                # with the unexchanged mode first. The first minimum therefore
                # also wins the exchange, A-operation and B-operation ties.
                if best is None or candidate.key < best.key:
                    best = candidate
                    best_operation_a = operation_a
                    best_operation_b = operation_b
                    best_exchanged = exchanged

    if best is None:
        raise RuntimeError("pair canonicalization produced no candidates")
    if orbit_cache is not None:
        _index_pair_orbit(best.key, context, orbit_cache)

    return PairCanonicalization2D(
        key=best.key,
        canonical_matrix=tuple_to_int_array(
            best.key,
            shape=(4, 2),
            name="canonicalize_primitive_pair_2d(canonical_matrix)",
        ),
        point_operation_A=np.array(best_operation_a, dtype=np.int_, copy=True),
        point_operation_B=np.array(best_operation_b, dtype=np.int_, copy=True),
        common_right_transform=tuple_to_int_array(
            best.right_transform,
            shape=(2, 2),
            name="canonicalize_primitive_pair_2d(common_right_transform)",
        ),
        pivot_rows=best.pivot_rows,
        material_exchange_applied=best_exchanged,
    )


def canonicalize_primitive_pair_2d(
    primitive_matrix: np.ndarray,
    *,
    point_group_A: Sequence[np.ndarray],
    point_group_B: Sequence[np.ndarray],
    policy: PairIdentityPolicy2D,
) -> PairCanonicalization2D:
    """Canonicalize one primitive coupled pair under the declared equivalence."""

    source_array = np.asarray(primitive_matrix)
    if source_array.shape != (4, 2):
        raise ValueError("primitive_matrix must have shape (4, 2)")
    source = exact_matrix4x2_tuple(source_array, name="primitive_matrix")
    context = _prepare_pair_identity_context_2d(
        point_group_A=point_group_A,
        point_group_B=point_group_B,
        policy=policy,
    )
    return _canonicalize_primitive_pair_tuple_2d(source, context=context)


__all__ = [
    "PairSymmetryPolicy",
    "canonicalize_primitive_pair_2d",
    "restrict_surface_group_for_pair_identity",
]
