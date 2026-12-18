"""Private S03 certification for a finite, explicitly declared gap family."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations
from math import ceil, floor, isfinite, isqrt
from typing import TYPE_CHECKING, Sequence

import numpy as np

from calm.slab.oriented._finite_cut import _CUT_SEAM_FRAC, _repeated_block
from calm.slab.oriented._finite_halfspace import (
    _PatternResult,
    _PatternStatus,
    _RootedHalfspace,
    _compare_patterns,
    _rooted_halfspace,
)
from calm.slab.oriented._lattice import _positive_integer
from calm.slab.oriented._periodic_motif_metric import (
    _Budget,
    _BudgetEnded,
    _Gram,
    _MetricShift,
    _Point,
    _det,
    _inside,
)
from calm.symmetry.surface_group import (
    _determinant_2d,
    _exact_integer_matrix_2d,
    _inverse_key_2d,
)

if TYPE_CHECKING:
    from calm.bulk.bulk import Bulk

_Operation = tuple[tuple[int, int], tuple[int, int]]
_IDENTITY: _Operation = ((1, 0), (0, 1))
_PHASE_GUARD = Fraction(float(4 * _CUT_SEAM_FRAC))


class _FamilyUnresolved(ValueError):
    """The declared evidence cannot certify a complete gap-family partition."""


@dataclass(frozen=True)
class _Gap:
    """Open interval in the signed stacking chart, with its midpoint cut."""

    lower: Fraction
    upper: Fraction  # May be 1 at the periodic seam.
    cut: Fraction


@dataclass(frozen=True)
class _ReciprocalPair:
    source: int
    target: int
    operation: _Operation
    inverse: _Operation
    forward: _PatternResult
    reverse: _PatternResult


@dataclass(frozen=True)
class _FaceAudit:
    direction: int
    motifs: tuple[_RootedHalfspace, ...]
    comparisons: tuple[_ReciprocalPair, ...]
    classes: tuple[tuple[int, ...], ...]


@dataclass(frozen=True)
class _FamilyCertificate:
    """In-memory evidence only; not a public ID, storage schema or reusable hash."""

    version: str
    hkl: tuple[int, int, int]
    primitive_miller: tuple[int, int, int]
    conventional_cell_A: tuple[tuple[float, ...], ...]
    primitive_cell_A: tuple[tuple[float, ...], ...]
    primitive_fractional_sites: tuple[tuple[float, ...], ...]
    primitive_symbols: tuple[str, ...]
    oriented_cell_A: tuple[tuple[float, ...], ...]
    rotation_to_slab: tuple[tuple[float, ...], ...]
    phase_guard: Fraction
    position_tolerance_A: Fraction
    depth_tolerance_A: Fraction
    operations: tuple[_Operation, ...]
    work_limits: tuple[tuple[str, int], ...]
    gaps: tuple[_Gap, ...]
    faces: tuple[_FaceAudit, _FaceAudit]  # Upper then lower, never swapped to match.
    # Equality of separately compared ordered observations, not proof that
    # one joint operation and shift map a two-sided slab.
    ordered_observation_classes: tuple[tuple[int, ...], ...]


def _resolved_gaps(phases: Sequence[float], max_candidates: int) -> tuple[_Gap, ...]:
    """Freeze all uniquely resolved occupied phases of the stored one-step slab."""
    if len(phases) == 0:
        raise _FamilyUnresolved("Cannot certify gaps of an empty step.")
    if len(phases) > max_candidates:
        raise _FamilyUnresolved("Candidate gap budget exceeded.")
    values = []
    for phase in phases:
        if not isfinite(phase):
            raise _FamilyUnresolved("Non-finite atomic stacking phase.")
        shifted = Fraction(float(phase)) % 1
        seam_distance = min(shifted, 1 - shifted)
        if seam_distance <= Fraction(8, 2**52):
            # The builder anchors the first plane at zero. This guard covers
            # only round-off when recovering that stored origin from Cartesian
            # positions; a second possible owner is refused below.
            shifted = Fraction(0)
        elif seam_distance <= _PHASE_GUARD:
            raise _FamilyUnresolved("A site is too near the periodic seam to certify.")
        values.append(shifted)
    values.sort()
    if values[0] != 0:
        raise _FamilyUnresolved(
            "No verified occupied plane anchors the stacking origin."
        )
    gaps = []
    for lower, upper in zip(values, [*values[1:], values[0] + 1], strict=True):
        if upper - lower <= 2 * _PHASE_GUARD:
            raise _FamilyUnresolved("Coincident or unresolved occupied planes.")
        cut = (lower + upper) / 2
        if min(cut % 1, 1 - cut % 1) <= _PHASE_GUARD:
            raise _FamilyUnresolved("Gap midpoint is too near the periodic seam.")
        gaps.append(_Gap(lower, upper, cut))
    return tuple(gaps)


def _key(values: np.ndarray) -> _Operation:
    return tuple(tuple(int(x) for x in row) for row in values.tolist())


def _declared_group(operations: Sequence[Sequence[Sequence[int]]], gram: _Gram):
    if len(operations) < 1 or len(operations) > 12:
        raise ValueError("Declare between one and twelve signed plane operations.")
    result = {}
    for operation in operations:
        matrix = _exact_integer_matrix_2d("operation", operation)
        if abs(_determinant_2d(matrix)) != 1:
            raise ValueError("Every plane operation must be unimodular.")
        exact = matrix.astype(object)
        physical = np.array(gram, dtype=object)
        if not np.array_equal(exact.T @ physical @ exact, physical):
            raise _FamilyUnresolved(
                "Cannot certify an inexact plane isometry in this audit."
            )
        op = _key(matrix)
        if op in result:
            raise ValueError("Plane operations must be unique.")
        result[op] = _key(np.array(_inverse_key_2d(matrix), dtype=object).reshape(2, 2))
    matrices = {op: np.array(op, dtype=object) for op in result}
    if (
        _IDENTITY not in result
        or not all(inverse in result for inverse in result.values())
        or not all(
            _key(x @ y) in result for x in matrices.values() for y in matrices.values()
        )
    ):
        raise ValueError(
            "Declared operations must be a group, including identity and inverses."
        )
    return result


def _transform(operation: _Operation, point: _Point) -> _Point:
    (a, b), (c, d) = operation
    x, y = point
    return a * x + b * y, c * x + d * y


def _match_witness_valid(
    a: _RootedHalfspace,
    b: _RootedHalfspace,
    operation: _Operation,
    witness: _PatternResult,
    position: Fraction,
    depth: Fraction,
    budget: _Budget,
) -> bool:
    """Check the saved assignment, units and metric without rerunning matching."""
    shift = witness.shift
    assigned = witness.atom_map
    if (
        shift is None
        or assigned is None
        or shift.radicand < 0
        or sorted(assigned) != list(range(len(a.sites)))
        or a.direction != b.direction
        or a.step_squared_A2 != b.step_squared_A2
        or tuple(value % 1 for value in _transform(operation, a.advance)) != b.advance
    ):
        return False
    gram = b.surface_gram_A2
    r2 = position**2
    # Dual-metric radius plus bounds on the radical displacement. Floor
    # square roots plus a guard are exact upper bounds for finite enumeration.
    bound = tuple(
        isqrt(floor(r2 * gram[1 - i][1 - i] / _det(gram)))
        + 1
        + isqrt(floor(shift.radicand * shift.direction[i] ** 2))
        + 1
        for i in range(2)
    )
    for i, j in enumerate(assigned):
        u, v, z = (Fraction(value) for value in a.sites[i])
        x, y, w = (Fraction(value) for value in b.sites[j])
        if a.symbols[i] != b.symbols[j] or abs(z - w) > depth:
            return False
        p, q = _transform(operation, (u, v))
        x, y = x - p, y - q
        dx, dy = x - shift.base[0], y - shift.base[1]
        if not _has_verified_lift(shift, gram, r2, x, y, dx, dy, bound, budget):
            return False
    return True


def _has_verified_lift(
    shift: _MetricShift,
    gram: _Gram,
    r2: Fraction,
    x: Fraction,
    y: Fraction,
    dx: Fraction,
    dy: Fraction,
    bound: tuple[int, ...],
    budget: _Budget,
) -> bool:
    for i in range(ceil(-bound[0] - dx), floor(bound[0] - dx) + 1):
        for j in range(ceil(-bound[1] - dy), floor(bound[1] - dy) + 1):
            budget.lift_check()
            if _inside(shift, (x + i, y + j), gram, r2):
                return True
    return False


def _inverted_witness(witness: _PatternResult, inverse: _Operation) -> _PatternResult:
    shift = witness.shift
    assigned = witness.atom_map
    assert shift is not None and assigned is not None
    undo = [0] * len(assigned)
    for i, j in enumerate(assigned):
        undo[j] = i
    base = tuple((-x) % 1 for x in _transform(inverse, shift.base))
    direction = tuple(-x for x in _transform(inverse, shift.direction))
    return _PatternResult(
        _PatternStatus.MATCH, _MetricShift(base, direction, shift.radicand), tuple(undo)
    )


def _certified_pair(
    a: _RootedHalfspace,
    b: _RootedHalfspace,
    operation: _Operation,
    inverse: _Operation,
    forward: _PatternResult,
    reverse: _PatternResult,
    position: Fraction,
    depth: Fraction,
    budget: _Budget,
) -> bool:
    if _PatternStatus.UNRESOLVED in (forward.status, reverse.status):
        raise _FamilyUnresolved("At least one directional relation is unresolved.")
    if forward.status is not reverse.status:
        raise _FamilyUnresolved("Forward and inverse-operation decisions disagree.")
    if forward.status is _PatternStatus.NO_MATCH:
        if any(
            r.shift is not None or r.atom_map is not None for r in (forward, reverse)
        ):
            raise _FamilyUnresolved("An excluded pair cannot carry a match witness.")
        return False
    for left, right, op, inv, evidence in (
        (a, b, operation, inverse, forward),
        (b, a, inverse, operation, reverse),
    ):
        if not _match_witness_valid(left, right, op, evidence, position, depth, budget):
            raise _FamilyUnresolved(
                "A directional match has an invalid physical witness."
            )
        inverted = _inverted_witness(evidence, inv)
        if not _match_witness_valid(
            right, left, inv, inverted, position, depth, budget
        ):
            raise _FamilyUnresolved(
                "A directional witness is not valid under inversion."
            )
    return True


def _clique_classes(
    size: int, matches: set[tuple[int, int]]
) -> tuple[tuple[int, ...], ...]:
    """Partition only if the pairwise evidence already defines disjoint cliques."""
    neighborhoods = [{i} for i in range(size)]
    for i, j in matches:
        neighborhoods[i].add(j)
        neighborhoods[j].add(i)
    if any(neighborhoods[i] != neighborhoods[j] for i, j in matches):
        raise _FamilyUnresolved("The matched relation contains a non-clique component.")
    return tuple(
        tuple(sorted(neighbors))
        for i, neighbors in enumerate(neighborhoods)
        if i == min(neighbors)
    )


def _audit_family(
    bulk: Bulk,
    *,
    hkl: tuple[int, int, int],
    operations: Sequence[Sequence[Sequence[int]]] = (_IDENTITY,),
    position_tolerance_A: float = 1e-6,
    depth_tolerance_A: float = 1e-6,
    max_candidates: int = 32,
    max_pairs: int = 65_536,
    max_trials: int = 1_024,
    max_lifts: int = 131_072,
    max_verify_lifts: int = 131_072,
) -> _FamilyCertificate:
    """Certify all ordered gap pairs under one exact declared plane group.

    Both directed faces are evaluated, with one shared frozen gap list.
    This single-parent pilot deliberately refuses unresolved or coincident
    planes; it does not borrow the current termination layer clustering.
    It never creates surface IDs, switches to a public fallback, or
    returns an incomplete partition.
    """
    controls = {
        name: _positive_integer(name, value)
        for name, value in (
            ("max_candidates", max_candidates),
            ("max_pairs", max_pairs),
            ("max_trials", max_trials),
            ("max_lifts", max_lifts),
            ("max_verify_lifts", max_verify_lifts),
        )
    }
    if any(
        not isfinite(x) or x <= 0 for x in (position_tolerance_A, depth_tolerance_A)
    ):
        raise ValueError("Require positive finite tolerances in Å.")
    position = Fraction(float(position_tolerance_A))
    depth = Fraction(float(depth_tolerance_A))
    one = _repeated_block(bulk, hkl, None, 1, reduce_inplane=True)
    extracted = one.block.get_scaled_positions(wrap=False)[:, 2]
    gaps = _resolved_gaps(extracted, controls["max_candidates"])
    replay = _Budget(trials=0, lift_checks=controls["max_verify_lifts"])
    kwargs = dict(
        position_tolerance_A=float(position),
        depth_tolerance_A=float(depth),
        max_pairs=controls["max_pairs"],
        max_trials=controls["max_trials"],
        max_lifts=controls["max_lifts"],
    )
    faces = []
    accepted_per_face = []
    first = _rooted_halfspace(bulk, one, cut=float(gaps[0].cut), direction=-1)
    declared = _declared_group(operations, first.surface_gram_A2)
    for direction in (-1, 1):
        motifs = tuple(
            first
            if i == 0 and direction == -1
            else _rooted_halfspace(bulk, one, cut=float(gap.cut), direction=direction)
            for i, gap in enumerate(gaps)
        )
        accepted = set()
        comparisons = []
        for i, j in combinations(range(len(gaps)), 2):
            for op, inv in declared.items():
                a, b = motifs[i], motifs[j]
                forward = _compare_patterns(a, b, operation=op, **kwargs)
                reverse = _compare_patterns(b, a, operation=inv, **kwargs)
                try:
                    if _certified_pair(
                        a, b, op, inv, forward, reverse, position, depth, replay
                    ):
                        accepted.add((i, j))
                except (_BudgetEnded, _FamilyUnresolved) as exc:
                    detail = str(exc) or "Reciprocal witness lift budget exhausted."
                    raise _FamilyUnresolved(
                        f"Face {direction:+d}, gaps {i}/{j}, operation {op}: {detail}"
                    ) from exc
                comparisons.append(_ReciprocalPair(i, j, op, inv, forward, reverse))
        accepted_per_face.append(accepted)
        try:
            classes = _clique_classes(len(gaps), accepted)
        except _FamilyUnresolved as exc:
            raise _FamilyUnresolved(f"Face {direction:+d}: {exc}") from exc
        faces.append(_FaceAudit(direction, motifs, tuple(comparisons), classes))
    return _FamilyCertificate(
        version="private-finite-gap-family/1",
        hkl=tuple(int(x) for x in hkl),
        primitive_miller=tuple(int(x) for x in one.transforms.miller_primitive),
        conventional_cell_A=tuple(map(tuple, bulk.conv.cell.array.tolist())),
        primitive_cell_A=tuple(map(tuple, bulk.prim.cell.array.tolist())),
        primitive_fractional_sites=tuple(
            map(tuple, bulk.prim.get_scaled_positions(wrap=False).tolist())
        ),
        primitive_symbols=tuple(bulk.prim.get_chemical_symbols()),
        oriented_cell_A=tuple(map(tuple, one.block.cell.array.tolist())),
        rotation_to_slab=tuple(map(tuple, one.transforms.R_conv_to_slab.tolist())),
        phase_guard=_PHASE_GUARD,
        position_tolerance_A=position,
        depth_tolerance_A=depth,
        operations=tuple(declared),
        work_limits=tuple(controls.items()),
        gaps=gaps,
        faces=(faces[0], faces[1]),
        ordered_observation_classes=_clique_classes(
            len(gaps), accepted_per_face[0] & accepted_per_face[1]
        ),
    )
