"""Exact, bounded common-shift witnesses on a rank-two metric torus."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations
from math import ceil, floor, isqrt
from typing import Iterator, NamedTuple

import numpy as np

_Point = tuple[Fraction, Fraction]
_Gram = tuple[_Point, _Point]
_ZERO = Fraction(0), Fraction(0)


class _Edge(NamedTuple):
    row: int
    col: int
    offset: _Point


@dataclass(frozen=True)
class _MetricShift:
    """Exact real shift: base + direction * sqrt(radicand), modulo Z²."""

    base: _Point
    direction: _Point = _ZERO
    radicand: Fraction = Fraction(0)


class _BudgetEnded(Exception):
    """Work ended before the full geometric decision could be made."""


@dataclass
class _Budget:
    trials: int
    lift_checks: int

    def trial(self) -> None:
        if not self.trials:
            raise _BudgetEnded
        self.trials -= 1

    def lift_check(self) -> None:
        if not self.lift_checks:
            raise _BudgetEnded
        self.lift_checks -= 1


def _dot_metric(x: _Point, g: _Gram, y: _Point) -> Fraction:
    return x[0] * (g[0][0] * y[0] + g[0][1] * y[1]) + x[1] * (
        g[1][0] * y[0] + g[1][1] * y[1]
    )


def _det(g: _Gram) -> Fraction:
    return g[0][0] * g[1][1] - g[0][1] * g[1][0]


def _subtract(x: _Point, y: _Point) -> _Point:
    return x[0] - y[0], x[1] - y[1]


def _nonpositive(a: Fraction, b: Fraction, c: Fraction) -> bool:
    """Test a + b sqrt(c) <= 0 without excluding tangencies by roundoff."""
    if b == 0 or c == 0:
        return a <= 0
    if b > 0:
        return a < 0 and a * a >= b * b * c
    return a <= 0 or a * a <= b * b * c


def _inside(shift: _MetricShift, p: _Point, gram: _Gram, r2: Fraction) -> bool:
    d = _subtract(shift.base, p)
    a = _dot_metric(d, gram, d) - r2
    if shift.radicand == 0:
        return a <= 0
    q = shift.direction
    c = shift.radicand
    return _nonpositive(a + _dot_metric(q, gram, q) * c, 2 * _dot_metric(d, gram, q), c)


def _partner_lifts(
    edges: list[_Edge], anchor: _Point, gram: _Gram, r2: Fraction, budget: _Budget
) -> list[_Edge]:
    """List pair-disks meeting the anchor disk, in the latter's chart."""
    det = _det(gram)
    # Cauchy-Schwarz in G: |v_i|² <= (G^-1)_ii ||v||²_G.
    # Integer upper bounds around the rational center are safe; the exact
    # metric filter below rejects every lift outside the radius 2r.
    bounds = [isqrt(floor(4 * r2 * gram[i][i] / det)) + 1 for i in (1, 0)]
    lifted = []
    for edge in edges:
        x, y = _subtract(edge.offset, anchor)
        # Do not materialize ranges: a valid but extremely skew basis may
        # have many representable lifts. Count every probe before using it.
        for i in range(ceil(-bounds[0] - x), floor(bounds[0] - x) + 1):
            for j in range(ceil(-bounds[1] - y), floor(bounds[1] - y) + 1):
                budget.lift_check()
                p = x + i, y + j
                if _dot_metric(p, gram, p) <= 4 * r2:
                    lifted.append(_Edge(edge.row, edge.col, p))
    return lifted


def _matching(
    lifts: list[_Edge],
    shift: _MetricShift,
    gram: _Gram,
    r2: Fraction,
    adjacency: np.ndarray,
    budget: _Budget,
) -> tuple[int, ...] | None:
    from scipy.optimize import linear_sum_assignment

    adjacency.fill(False)
    for i, j, offset in lifts:
        if not adjacency[i, j]:
            budget.lift_check()
            adjacency[i, j] = _inside(shift, offset, gram, r2)
    if not (np.all(adjacency.any(axis=0)) and np.all(adjacency.any(axis=1))):
        return None
    rows, cols = linear_sum_assignment(~adjacency)
    if not np.all(adjacency[rows, cols]):
        return None
    order = np.empty(len(rows), dtype=int)
    order[rows] = cols
    return tuple(order.tolist())


def _intersections(
    a: _Point, b: _Point, gram: _Gram, r2: Fraction
) -> Iterator[_MetricShift]:
    """Generate the intersections of two equal metric circle boundaries."""
    dx, dy = d = _subtract(b, a)
    d2 = _dot_metric(d, gram, d)
    if d2 > 4 * r2:
        return
    midpoint = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    if d2 == 4 * r2:
        yield _MetricShift(midpoint)
        return
    # q = J G d (perpendicular to d in G) and q^T G q = det(G) d^T G d.
    q = -(gram[1][0] * dx + gram[1][1] * dy), gram[0][0] * dx + gram[0][1] * dy
    c = (r2 - d2 / 4) / (_det(gram) * d2)
    yield _MetricShift(midpoint, q, c)
    yield _MetricShift(midpoint, (-q[0], -q[1]), c)


def _shift_witness(
    edges: list[_Edge], n: int, gram: _Gram, r2: Fraction, budget: _Budget
) -> tuple[_MetricShift, tuple[int, ...]] | None:
    """Find one matching shift or exhaust every anchor chart."""
    counts = np.bincount([edge.row for edge in edges], minlength=n)
    if np.any(counts == 0) or len({edge.col for edge in edges}) != n:
        return None
    anchor = int(np.argmin(counts))
    adjacency = np.empty((n, n), dtype=bool)
    for partner in (edge for edge in edges if edge.row == anchor):
        lifts = _partner_lifts(edges, partner.offset, gram, r2, budget)
        centers = sorted({edge.offset for edge in lifts} - {_ZERO})
        centers.insert(0, _ZERO)
        for center in centers:
            budget.trial()
            shift = _MetricShift(center)
            if _inside(shift, _ZERO, gram, r2):
                order = _matching(lifts, shift, gram, r2, adjacency, budget)
                if order is not None:
                    return _translate(shift, partner.offset), order
        # A nonempty intersection of equal-radius closed disks contains either
        # a center or a vertex where two noncoincident boundaries cross or
        # touch. This also covers duplicates and singleton intersections.
        for a, b in combinations(centers, 2):
            budget.trial()  # Bound pair enumeration even when no intersection exists.
            for shift in _intersections(a, b, gram, r2):
                if _inside(shift, _ZERO, gram, r2):
                    order = _matching(lifts, shift, gram, r2, adjacency, budget)
                    if order is not None:
                        return _translate(shift, partner.offset), order
    return None


def _translate(shift: _MetricShift, origin: _Point) -> _MetricShift:
    a, b = shift.base
    return _MetricShift(
        ((a + origin[0]) % 1, (b + origin[1]) % 1),
        shift.direction,
        shift.radicand,
    )
