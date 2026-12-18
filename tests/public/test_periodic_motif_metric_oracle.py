"""Independent minimum-enclosing-disk oracle for small periodic motifs."""

from dataclasses import replace
from fractions import Fraction
from itertools import combinations, permutations, product

import numpy as np

from calm.slab.oriented._finite_halfspace import (
    _PatternStatus,
    _RootedHalfspace,
    _compare_patterns,
)

_Q = Fraction
_ZERO = (_Q(0), _Q(0))
_I = ((1, 0), (0, 1))
_G = ((_Q(4), _Q(15, 4)), (_Q(15, 4), _Q(241, 64)))


def _dot(a, b, g):
    return sum(a[i] * g[i][j] * b[j] for i in range(2) for j in range(2))


def _sub(a, b):
    return tuple(x - y for x, y in zip(a, b, strict=True))


def _mat_vec(matrix, vector):
    return tuple(sum(x * y for x, y in zip(row, vector, strict=True)) for row in matrix)


def _minimum_disk_squared(points, g):
    # This oracle enumerates assignments first and computes the smallest
    # enclosing disk radius, not intersections at the specified tolerance.
    # Support is one point, a diameter, or a triangle circumcircle.
    centers = list(points)
    centers.extend(
        tuple((x + y) / 2 for x, y in zip(a, b, strict=True))
        for a, b in combinations(points, 2)
    )
    for a, b, c in combinations(points, 3):
        ell, m = _mat_vec(g, _sub(b, a)), _mat_vec(g, _sub(c, a))
        den = ell[0] * m[1] - ell[1] * m[0]
        if den:
            u = (_dot(b, b, g) - _dot(a, a, g)) / 2
            v = (_dot(c, c, g) - _dot(a, a, g)) / 2
            centers.append(
                ((u * m[1] - ell[1] * v) / den, (ell[0] * v - u * m[0]) / den)
            )
    return min(max(_dot(_sub(c, p), _sub(c, p), g) for p in points) for c in centers)


def _best_squared(a, b, tol):
    g = b.surface_gram_A2
    n = len(a.sites)
    assert n <= 3
    det = g[0][0] * g[1][1] - g[0][1] ** 2
    # From the triangle inequality, every relevant relative displacement
    # in a radius-tol disk is <=2*tol. Its fractional coordinates have
    # magnitude <3 by the independently checked reciprocal-basis bound.
    assert all(4 * tol**2 * g[i][i] / det < 9 for i in range(2))
    best = None
    for order in permutations(range(n)):
        if any(
            a.symbols[i] != b.symbols[j] or a.sites[i][2] != b.sites[j][2]
            for i, j in enumerate(order)
        ):
            continue
        offsets = [
            tuple(_Q(b.sites[j][k]) - _Q(a.sites[i][k]) for k in range(2))
            for i, j in enumerate(order)
        ]
        image_lists = [[_ZERO]]
        for p in offsets[1:]:
            x, y = (q % 1 for q in _sub(p, offsets[0]))
            lifts = ((x + i, y + j) for i, j in product(range(-4, 5), repeat=2))
            image_lists.append([q for q in lifts if _dot(q, q, g) <= 4 * tol**2])
        for points in product(*image_lists):
            value = _minimum_disk_squared(points, g)
            best = value if best is None else min(best, value)
    return best


def _not_positive(a, b, c):
    if c == 0 or b == 0:
        return a <= 0
    if a == 0 or (a > 0) == (b > 0):
        return b <= 0
    return (a * a - b * b * c) * (1 if a > 0 else -1) <= 0


def _verify_witness(a, b, result, tol, op):
    assert sorted(result.atom_map) == list(range(len(a.sites)))
    base = result.shift.base
    q = result.shift.direction
    r = result.shift.radicand
    g = b.surface_gram_A2
    for i, j in enumerate(result.atom_map):
        assert a.symbols[i] == b.symbols[j] and a.sites[i][2] == b.sites[j][2]
        p = _mat_vec(op, tuple(_Q(x) for x in a.sites[i][:2]))
        x, y = (
            xx % 1 for xx in _sub(_sub(tuple(_Q(xx) for xx in b.sites[j][:2]), p), base)
        )
        # Fixture bounds cover the algebraic displacement and all useful lifts.
        assert all(qi**2 * r < 1 for qi in q)
        residuals = (
            (x + k, y + offset_y) for k, offset_y in product(range(-4, 5), repeat=2)
        )
        assert any(
            _not_positive(
                _dot(d, d, g) + r * _dot(q, q, g) - tol**2, -2 * _dot(d, q, g), r
            )
            for d in residuals
        )


def test_metric_relation_matches_exact_small_disk_oracle_under_rebasing():
    rng = np.random.default_rng(1711)
    tol = _Q(1, 16)
    u, inverse = ((1, 1), (0, 1)), ((1, -1), (0, 1))
    columns = tuple(zip(*inverse, strict=True))
    h = tuple(tuple(_dot(x, y, _G) for y in columns) for x in columns)
    statuses = set()

    def rebase(a):
        return replace(
            a,
            surface_gram_A2=h,
            sites=tuple((*[x % 1 for x in _mat_vec(u, p[:2])], p[2]) for p in a.sites),
        )

    for case in range(100):
        original = rng.integers([0, 0, 0], [128, 128, 2], size=(3, 3))
        if case % 4 == 0:
            original = np.array([[0, 0, 0], [0, 16, 0], [24, 16, 0]])
        moved = original.copy()
        moved[:, :2] += [106, 26] + rng.integers(-5, 6, size=(3, 2))
        moved[:, :2] %= 128
        order = rng.permutation(3)
        labels = rng.choice(["Na", "Cl"], size=3)
        a = _RootedHalfspace(
            1,
            _Q(9),
            _G,
            _ZERO,
            tuple(labels),
            tuple(map(tuple, original / [128, 128, 1])),
        )
        b = replace(
            a,
            symbols=tuple(labels[order]),
            sites=tuple(map(tuple, moved[order] / [128, 128, 1])),
        )
        best = _best_squared(a, b, tol)
        expected = (
            _PatternStatus.MATCH
            if best is not None and best <= tol**2
            else _PatternStatus.NO_MATCH
        )
        for left, right, op in (
            (a, b, _I),
            (b, a, _I),
            (a, rebase(b), u),
            (rebase(b), a, inverse),
            (rebase(a), rebase(b), _I),
        ):
            got = _compare_patterns(
                left, right, position_tolerance_A=float(tol), operation=op
            )
            assert got.status is expected, (case, best, got, op)
            if expected is _PatternStatus.MATCH:
                _verify_witness(left, right, got, tol, op)
            else:
                assert got.shift is got.atom_map is None
            statuses.add(got.status)
    assert statuses == {_PatternStatus.MATCH, _PatternStatus.NO_MATCH}
