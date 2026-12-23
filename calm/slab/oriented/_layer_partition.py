"""Bounded partition of occupied heights on a periodic normal axis."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from math import ulp

import numpy as np

from calm.exceptions import UnsupportedOperationError

_PARTITION_WORK_LIMIT = 250_000
LayerPartition = tuple[tuple[int, ...], ...]


class LayerPartitionError(UnsupportedOperationError):
    """A physical layer partition could not be resolved."""


def layer_roundoff_A(period_A: float) -> float:
    """Absolute arithmetic slack for Cartesian layer and gap comparisons."""
    return max(1e-10, 16 * ulp(period_A))


def _minimum_paths(
    furthest: np.ndarray, suffix: list[int], spend: Callable[[int], None],
) -> Iterator[tuple[int, ...]]:
    """Enumerate shortest paths in a forward interval graph without recursion."""
    last = len(suffix) - 1

    def successors(node: int) -> Iterator[int]:
        stop = int(furthest[node])
        spend(stop - node)
        return (
            nxt for nxt in range(node + 1, stop + 1)
            if suffix[nxt] == suffix[node] - 1
        )

    path = [0]
    stack = [successors(0)]
    while stack:
        nxt = next(stack[-1], None)
        if nxt is None:
            stack.pop()
            path.pop()
        elif nxt == last:
            yield (*path, last)
        else:
            path.append(nxt)
            stack.append(successors(nxt))


def periodic_layer_partitions(
    phases: np.ndarray, *, period_A: float, tolerance_A: float,
) -> tuple[LayerPartition, ...]:
    """Return all unresolved optimal partitions, each in cyclic order.

    A boundary sits in a gap. An edge between two boundaries is feasible
    when the sites between them span at most tolerance_A. In any linear
    traversal, choosing the furthest feasible endpoint minimizes the number
    of remaining groups: moving the start forward can only trim earlier
    groups. All optimal paths can still be recovered from the suffix counts.
    """
    order = np.argsort(phases, kind="stable")
    size = len(order)
    if not size:
        return ()
    z = phases[order] * period_A
    slack = layer_roundoff_A(period_A)
    limit = tolerance_A + slack
    gaps = np.diff(np.r_[z, z[0] + period_A])
    boundaries = np.flatnonzero(gaps > slack)
    if not boundaries.size:
        raise LayerPartitionError(
            f"No resolvable layer boundary at Cartesian tolerance {tolerance_A:g} Å."
        )
    count = len(boundaries)
    extended = np.r_[z, z + period_A]
    indices = np.r_[boundaries, boundaries + size]

    def groups(cuts: tuple[int, ...]) -> LayerPartition:
        starts = (cuts[-1] - size + 1, *(cut + 1 for cut in cuts[:-1]))
        return tuple(
            tuple(map(int, order[np.arange(start, cut + 1) % size]))
            for start, cut in zip(starts, cuts, strict=True)
        )

    if np.any(extended[indices[1:count + 1]] - extended[boundaries + 1] > limit):
        raise LayerPartitionError(
            f"A run of unresolved height gaps exceeds the layer span {tolerance_A:g} Å."
        )
    compulsory = np.flatnonzero(gaps[boundaries] > limit)
    if len(compulsory) == count:
        return (groups(tuple(map(int, boundaries))),)

    work = 0

    def spend(steps: int) -> None:
        nonlocal work
        work += steps
        if work > _PARTITION_WORK_LIMIT:
            raise LayerPartitionError(
                f"Termination layer partition search exhausted its work bound "
                f"for {count} gaps at Cartesian tolerance {tolerance_A:g} Å."
            )

    # Any compulsory boundary is present in every solution. Otherwise try
    # every possible starting boundary to include all cyclic optima.
    starts = (int(compulsory[0]),) if compulsory.size else range(count)
    spend(count * len(starts))
    ends = np.searchsorted(
        extended[indices], extended[indices[:-1] + 1] + limit, side="right",
    ) - 1
    minimum = count + 1
    traversals = []
    for start in starts:
        furthest = np.minimum(ends[start:start + count] - start, count)
        suffix = [0] * (count + 1)
        for i in range(count - 1, -1, -1):
            suffix[i] = 1 + suffix[furthest[i]]
        if suffix[0] < minimum:
            minimum = suffix[0]
            traversals.clear()
        if suffix[0] == minimum:
            traversals.append((start, furthest, suffix))

    scores: dict[tuple[int, ...], tuple[float, ...]] = {}
    for start, furthest, suffix in traversals:
        for path in _minimum_paths(furthest, suffix, spend):
            spend(len(path))
            cuts = tuple(sorted(int(indices[start + i] % size) for i in path[:-1]))
            if cuts not in scores:
                scores[cuts] = tuple(sorted(gaps[list(cuts)], reverse=True))
    # Compare each gap rank against a maximum over all remaining candidates.
    # Pairwise approximate comparisons do not define a transitive ordering.
    for rank in range(minimum):
        if len(scores) == 1:
            break
        spend(len(scores))
        best = max(score[rank] for score in scores.values())
        scores = {cuts: score for cuts, score in scores.items() if best - score[rank] <= slack}
    if len(scores) > 1:
        spend(len(scores) * size)
    return tuple(groups(cuts) for cuts in sorted(scores))


def certify_equivalent_partitions(
    partitions: tuple[LayerPartition, ...], *, cell: np.ndarray,
    positions: np.ndarray, symbols: list[str],
    normal: np.ndarray, operations: Iterable[np.ndarray],
) -> bool:
    """Require proper, normal-preserving isometries of the full decoration.

    A periodic site bijection that maps every group preserves its ordered
    successor and the intervening cut. Lifting that operation to one period
    between the cut planes consequently maps both finite faces.
    """
    from scipy.spatial import cKDTree

    epsilon = 1e-9
    inverse_cell = np.linalg.inv(cell)
    radius = epsilon / np.linalg.svd(cell, compute_uv=False)[-1]
    if radius >= 0.5:
        return False
    fractional = (positions @ inverse_cell) % 1
    fractional[fractional == 1] = 0
    tree = cKDTree(fractional, boxsize=1)
    labels = np.asarray(symbols)
    populations = Counter(symbols)
    anchor = min(range(len(symbols)), key=lambda i: populations[symbols[i]])
    targets = np.flatnonzero(labels == labels[anchor])
    frame = np.stack((cell[0], cell[1], normal), axis=1)
    inverse_frame = np.linalg.inv(frame)
    period = float(cell[2] @ normal)
    phases = ((positions @ normal) / period) % 1.0

    def endpoints(partition: LayerPartition):
        decorated = []
        for group in partition:
            sites = np.asarray(group)
            heights = phases[sites]
            planes = []
            for endpoint in (group[0], group[-1]):
                delta = heights - phases[endpoint]
                planes.append(sites[np.abs(delta - np.rint(delta)) * period <= layer_roundoff_A(period)])
            decorated.append((sites, *planes))
        return decorated

    def partition_key(groups, mapping: np.ndarray):
        return frozenset(tuple(frozenset(mapping[sites]) for sites in group) for group in groups)

    reference = endpoints(partitions[0])
    alternatives = partitions[1:]
    index = np.arange(len(positions))
    pending = {partition_key(endpoints(groups), index) for groups in alternatives}
    work = len(alternatives) * len(symbols)
    for operation in operations:
        if round(np.linalg.det(operation)) != 1:
            continue
        plane_map = np.eye(3)
        plane_map[:2, :2] = operation
        rotation = frame @ plane_map @ inverse_frame
        lattice = cell @ rotation.T @ inverse_cell
        if not (
            np.allclose(rotation.T @ rotation, np.eye(3), atol=1e-12, rtol=0)
            and np.max(np.linalg.norm((lattice - np.rint(lattice)) @ cell, axis=1)) <= epsilon
        ):
            continue
        rotated = positions @ rotation.T @ inverse_cell
        for target in targets:
            work += len(symbols)
            if work > _PARTITION_WORK_LIMIT:
                return False
            points = (rotated + (fractional[target] - rotated[anchor])) % 1
            distances, neighbors = tree.query(points, k=2)
            indices = neighbors[:, 0]
            if (
                np.any(distances[:, 0] > radius) or np.any(distances[:, 1] <= radius)
                or len(np.unique(indices)) != len(symbols)
                or not np.array_equal(labels[indices], labels)
            ):
                continue
            residual = points - fractional[indices]
            if np.max(np.linalg.norm((residual - np.rint(residual)) @ cell, axis=1)) > epsilon:
                continue
            pending.discard(partition_key(reference, indices))
            if not pending:
                return True
    return False
