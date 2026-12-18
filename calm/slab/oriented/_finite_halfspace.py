"""Experimental pairwise audit of directed half-spaces, not registered IDs.

For a primitive in-plane repeat, one rooted slab step M and its lateral
advance s determine the semi-infinite motif: step k is M + (k*s, k*d).
No short perpendicular period is required. This module is not used by the
public termination classifier.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from enum import Enum
from fractions import Fraction
from typing import TYPE_CHECKING, Sequence

import numpy as np

from calm.slab.oriented._finite_cut import _measure_cut
from calm.slab.oriented._lattice import _positive_integer
from calm.slab.oriented._periodic_motif_metric import (
    _Budget,
    _BudgetEnded,
    _Edge,
    _Gram,
    _MetricShift,
    _det,
    _shift_witness,
)
from calm.symmetry.surface_group import (
    _determinant_2d,
    _exact_integer_matrix_2d,
    _inverse_key_2d,
)

if TYPE_CHECKING:
    from calm.bulk.bulk import Bulk
    from calm.slab.oriented.model import OrientedSlabResult


@dataclass(frozen=True)
class _RootedHalfspace:
    """One primitive surface motif, with Cartesian depth measured inward."""

    direction: int
    step_squared_A2: Fraction
    surface_gram_A2: tuple[tuple[Fraction, Fraction], tuple[Fraction, Fraction]]
    advance: tuple[Fraction, Fraction]
    symbols: tuple[str, ...]
    sites: tuple[tuple[float, float, float], ...]  # fractional u, v, then depth in Å


def _exact_step_metric(
    parent_rows: np.ndarray,
    integer_rows: np.ndarray,
) -> tuple[
    tuple[Fraction, Fraction],
    Fraction,
    tuple[tuple[Fraction, Fraction], tuple[Fraction, Fraction]],
]:
    """Project a stacking vector using the exact metric of stored parent rows."""
    parent = [[Fraction(float(value)) for value in row] for row in parent_rows]
    a, b, t = [
        [
            sum(int(n) * row[j] for n, row in zip(index, parent, strict=True))
            for j in range(3)
        ]
        for index in integer_rows
    ]
    aa, ab, bb = (
        sum(x * x for x in a),
        sum(x * y for x, y in zip(a, b, strict=True)),
        sum(x * x for x in b),
    )
    at, bt = (
        sum(x * y for x, y in zip(a, t, strict=True)),
        sum(x * y for x, y in zip(b, t, strict=True)),
    )
    den = aa * bb - ab * ab
    if den <= 0:
        raise ValueError("The in-plane metric must be positive definite.")
    s = (Fraction((bb * at - ab * bt) / den), Fraction((aa * bt - ab * at) / den))
    d2 = sum(x * x for x in t) - s[0] * at - s[1] * bt
    if d2 <= 0:
        raise ValueError("The stacking vector must advance normal to the surface.")
    return s, d2, ((aa, ab), (ab, bb))


def _rooted_halfspace(
    bulk: Bulk,
    one: OrientedSlabResult,
    *,
    cut: float,
    direction: int,
) -> _RootedHalfspace:
    """Record the physical motif of one verified, unsheared primitive step.

    Direction -1 reads inward from the upper surface; +1 reads inward from
    the lower surface. Only the arbitrary depth origin is removed. The exact
    advance is computed in the original stored primitive metric, not inferred
    from a rounded orthogonal export cell.
    """
    if direction not in (-1, 1):
        raise ValueError("Inward direction must be -1 or +1.")
    rotation = one.transforms.R_conv_to_slab
    primitive = bulk.prim
    if len(primitive) == 0 or Counter(one.block.numbers) != Counter(primitive.numbers):
        raise ValueError("Half-space audit requires a complete primitive atomic motif.")
    parent = primitive.cell.array
    cell = one.block.cell.array
    # Require a signed primitive Miller witness, not just an axis label.
    miller = one.transforms.miller_primitive
    # Reject any non-primitive block, unverified transformed frame, or shear.
    coordinates = cell @ rotation @ np.linalg.inv(parent)
    integer = np.rint(coordinates).astype(int)
    if not (
        np.allclose(rotation @ rotation.T, np.eye(3), rtol=0, atol=1e-10)
        and np.linalg.det(rotation) > 0
        and np.allclose(integer @ parent @ rotation.T, cell, rtol=0, atol=2e-8)
        and round(np.linalg.det(integer)) == 1
        and miller is not None
        and np.array_equal(integer @ np.array(miller), [0, 0, 1])
        and np.allclose(cell[:2, 2], 0, rtol=0, atol=2e-8)
        and cell[2, 2] > 0
    ):
        raise ValueError(
            "Half-space audit requires one unsheared primitive stacking step."
        )
    # Because the 3D cell is primitive and its in-plane rows span the full
    # plane sublattice, the complete one-step motif cannot have a nontrivial
    # in-plane translational stabilizer. A larger repeat would invalidate
    # direct equality of the advance modulo these two vectors.
    advance, step_squared, gram = _exact_step_metric(parent, integer)
    selected, _ = _measure_cut(one, one, cut, repeat_count=1)
    depths = direction * selected.positions[:, 2]
    depths -= depths.min()
    uv = selected.positions[:, :2] @ np.linalg.inv(cell[:2, :2])
    return _RootedHalfspace(
        direction=direction,
        step_squared_A2=step_squared,
        surface_gram_A2=gram,
        advance=tuple((direction * a) % 1 for a in advance),
        symbols=tuple(selected.get_chemical_symbols()),
        sites=tuple(
            tuple(float(x) for x in row) for row in np.column_stack((uv % 1, depths))
        ),
    )


class _PatternStatus(Enum):
    MATCH = "match"
    NO_MATCH = "no_match"
    UNRESOLVED = "unresolved"


@dataclass(frozen=True)
class _PatternResult:
    status: _PatternStatus
    # Common lateral shift in B's frame, after applying the supplied map to A.
    shift: _MetricShift | None = None
    # Index of the paired B atom for every A atom, in A order.
    atom_map: tuple[int, ...] | None = None


def _gram_rows(array: np.ndarray) -> _Gram:
    return tuple(tuple(Fraction(value) for value in row) for row in array)


def _is_psd(gram: _Gram) -> bool:
    return gram[0][0] >= 0 and gram[1][1] >= 0 and _det(gram) >= 0


def _metric_envelope(
    a: _Gram, b: _Gram, transform: np.ndarray
) -> tuple[_Gram, _Gram] | None:
    """Bound both declared metrics in one chart, in a basis-covariant way."""
    for gram in (a, b):
        if gram[0][1] != gram[1][0] or gram[0][0] <= 0 or _det(gram) <= 0:
            raise ValueError(
                "The comparison metrics must be symmetric positive definite."
            )
    inverse = np.array(_inverse_key_2d(transform), dtype=object).reshape(2, 2)
    metric_a = inverse.T @ np.array(a, dtype=object) @ inverse
    metric_b = np.array(b, dtype=object)
    if np.array_equal(metric_a, metric_b):
        return b, b
    # Work with a common symmetric metric. The Loewner (quadratic-form)
    # bounds are unchanged by a basis congruence or reversing the comparison.
    common = (metric_a + metric_b) / 2
    error = Fraction(64, 2**52)
    lower, upper = (1 - error) * common, (1 + error) * common
    if not all(
        _is_psd(_gram_rows(delta))
        for delta in (
            metric_a - lower,
            upper - metric_a,
            metric_b - lower,
            upper - metric_b,
        )
    ):
        return None
    return _gram_rows(lower), _gram_rows(upper)


def _compare_patterns(
    a: _RootedHalfspace,
    b: _RootedHalfspace,
    *,
    operation: Sequence[Sequence[int]] = ((1, 0), (0, 1)),
    position_tolerance_A: float = 1e-6,
    depth_tolerance_A: float = 1e-6,
    max_pairs: int = 65_536,
    max_trials: int = 1_024,
    max_lifts: int = 131_072,
) -> _PatternResult:
    """Compare two motifs under one supplied operation and one lateral offset.

    The caller supplies a verified operation or gauge map preserving the
    signed normal. Lateral distance minimizes over every integer image in
    the in-plane Gram metric. Lateral and inward-depth bounds are in Å and
    include equality. Stored floats represent rational numbers for deciding
    the constraints; this does not imply experimental precision.

    MATCH carries an exact algebraic shift and one atom bijection. NO_MATCH
    excludes this operation, not other operations. UNRESOLVED means the
    work budget ended or two near-equal stored metrics give inconclusive
    interval bounds. Completed exact-metric decisions are symmetric under
    inverse operations and invariant under unimodular rebasing; the
    approximate comparison is not transitive.
    """
    matrix = _exact_integer_matrix_2d("operation", operation)
    if abs(_determinant_2d(matrix)) != 1:
        raise ValueError("The in-plane comparison map must be unimodular.")
    max_pairs = _positive_integer("max_pairs", max_pairs)
    max_trials = _positive_integer("max_trials", max_trials)
    max_lifts = _positive_integer("max_lifts", max_lifts)
    tolerances = np.array([position_tolerance_A, depth_tolerance_A])
    if not np.all(np.isfinite(tolerances)) or np.any(tolerances <= 0):
        raise ValueError("Require positive finite tolerances in Å.")
    position_tol, depth_tol = (Fraction(float(value)) for value in tolerances)
    if a.direction != b.direction or a.step_squared_A2 != b.step_squared_A2:
        return _PatternResult(_PatternStatus.NO_MATCH)
    envelope = _metric_envelope(a.surface_gram_A2, b.surface_gram_A2, matrix)
    if envelope is None:
        return _PatternResult(_PatternStatus.NO_MATCH)
    lower, upper = envelope
    transform = matrix.tolist()
    advance = tuple(
        sum(x * s for x, s in zip(row, a.advance, strict=True)) % 1 for row in transform
    )
    if advance != b.advance or Counter(a.symbols) != Counter(b.symbols):
        return _PatternResult(_PatternStatus.NO_MATCH)
    n = len(a.sites)
    if n == 0 or n != len(a.symbols) or n != len(b.sites):
        raise ValueError("Comparison requires two complete, nonempty motifs.")
    if n * n > max_pairs:
        return _PatternResult(_PatternStatus.UNRESOLVED)

    left = [tuple(Fraction(value) for value in site) for site in a.sites]
    right = [tuple(Fraction(value) for value in site) for site in b.sites]
    left_uv = [
        tuple(
            sum(x * coord for x, coord in zip(row, (u, v), strict=True))
            for row in transform
        )
        for u, v, _ in left
    ]
    edges = [
        _Edge(i, j, ((u - x) % 1, (v - y) % 1))
        for i, (x, y) in enumerate(left_uv)
        for j, (u, v, depth) in enumerate(right)
        if a.symbols[i] == b.symbols[j] and abs(left[i][2] - depth) <= depth_tol
    ]
    budget = _Budget(max_trials, max_lifts)
    try:
        witness = _shift_witness(edges, n, upper, position_tol**2, budget)
        if witness is not None:
            return _PatternResult(_PatternStatus.MATCH, *witness)
        if lower != upper and _shift_witness(edges, n, lower, position_tol**2, budget):
            return _PatternResult(_PatternStatus.UNRESOLVED)
    except _BudgetEnded:
        return _PatternResult(_PatternStatus.UNRESOLVED)
    return _PatternResult(_PatternStatus.NO_MATCH)
