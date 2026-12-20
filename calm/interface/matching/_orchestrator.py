"""Coupled-v2 primitive lattice-match orchestration.

This module assembles the exact arithmetic, surface-orbit, correspondence, and
pair-identity kernels. Every admitted source correspondence is primitiveized
locally and aggregated online by the exact primitive coupled-pair key.
"""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from math import gcd, isfinite
from typing import Any, Literal

import numpy as np

from calm.operations import reporting
from calm.interface.matching.conditioning import DEFAULT_SUPERCELL_CONDITION_LIMIT
from calm.math2d._exact_rank2 import (
    Matrix2Tuple,
    Matrix4x2Tuple,
    ensure_np_int_tuple,
    multiply2_tuple,
)
from calm.math2d.paired_lattice import (
    _PrimitivePairFactorizationTuple,
    _canonicalize_common_right_rank2_tuple,
    _primitiveize_pair_tuple_2d,
)
from calm.math2d._core import sym2
from calm.math2d.spd2x2 import _GeodesicCache2D, cholesky2_spd, invsqrt_spd
from calm.symmetry.reduction import oriented_gauss_reduce_2d

from calm.interface.matching._correspondence import (
    DEFAULT_CORRESPONDENCE_ENTRY_LIMIT,
    CorrespondenceEnumerationLimitError,
    _PreparedCorrespondenceMetric2D,
    _enumerate_basis_correspondence_records_prepared_2d,
    _prepare_correspondence_metric_2d,
)
from calm.interface.matching._pair_identity import (
    _PairIdentityContext2D,
    _PairIdentityWitness,
    _PairOrbitCache,
    _prepare_pair_identity_context_2d,
    _primitive_pair_witness,
)
from calm.interface.matching._surface_orbits import (
    _ShortVectors,
    _build_surface_cell_orbit_index_prepared,
    _prepare_short_vectors,
    _prepare_surface_orbit_build_context_2d,
    _short_vector_rejections,
)
from calm.interface.matching._types import (
    PairCanonicalization2D,
    PairIdentityPolicy2D,
    PrimitiveMatchCandidate2D,
    PrimitiveMatchClass2D,
    SourceMatchProvenance2D,
    SurfaceCellMember2D,
    SurfaceCellOrbit2D,
    _finite_nonnegative_value,
    _positive_integer_value,
)
from calm.interface.matching._utils import (
    _compute_d_size,
    _compute_match_score,
    _finite_nonnegative_float,
    _finite_positive_float,
    _normalize_d_cell,
    _normalize_d_size,
    _positive_integer,
    _prim_inplane_basis_2d,
    _unit_interval_float,
    compute_valid_hnf_index_pairs,
)
from calm.interface.matching._audit_trace import (
    _admitted_match_trace_is_active,
    _build_admitted_match_record,
    _build_search_trace_context,
    _emit_admitted_match_record,
    _emit_search_context,
    _search_context_trace_is_active,
)
from calm.interface.matching.audit import (
    CoupledIdentityReductionCounts,
    CoupledMatchEnumerationAudit,
    CoupledSearchSpaceCounts,
)
from calm.interface.config import (
    CorrespondenceOrientation,
    DEFAULT_CORRESPONDENCE_ORIENTATION,
    DEFAULT_IDENTIFY_MATERIAL_EXCHANGE,
    DEFAULT_PAIR_SYMMETRY_POLICY,
    PairSymmetryPolicy,
)
from calm.interface.types import AffineInvariantStrain2D, ZMStrain2D


# Representative-shape comparison is only an optimization.  Bound its work
# independently; an over-limit result is treated as inconclusive.
_PREFILTER_CORRESPONDENCE_ENTRY_LIMIT = 128


class SurfaceReductionError(RuntimeError):
    """A failed surface reduction left a scheduled index pair unresolved."""

    def __init__(self, index_pair: tuple[int, int], failed: tuple[int, int]):
        self.index_pair = index_pair
        self.failed = failed
        super().__init__(
            f"Surface reduction failed at index pair {index_pair}: "
            f"{failed[0]} unresolved on A, {failed[1]} on B."
        )


def _strict_bool(name: str, value: object) -> bool:
    if not isinstance(value, (bool, np.bool_)):
        raise TypeError(f"{name} must be a boolean")
    return bool(value)


def _validate_policy(
    *,
    pair_symmetry_policy: object,
    correspondence_orientation: object,
    identify_material_exchange: object,
) -> PairIdentityPolicy2D:
    return PairIdentityPolicy2D(
        pair_symmetry=pair_symmetry_policy,  # type: ignore[arg-type]
        correspondence_orientation=correspondence_orientation,  # type: ignore[arg-type]
        identify_material_exchange=_strict_bool(
            "identify_material_exchange",
            identify_material_exchange,
        ),
    )


def _determinant_2d(matrix: np.ndarray) -> int:
    return int(matrix[0, 0]) * int(matrix[1, 1]) - int(matrix[0, 1]) * int(matrix[1, 0])


def _safe_atom_lower_bound(
    k_a: int,
    k_b: int,
    n_a: int,
    n_b: int,
) -> int:
    common = gcd(k_a, k_b)
    return (k_a // common) * n_a + (k_b // common) * n_b


def _admitted_d_cell_for_scoring(
    ai_strain: AffineInvariantStrain2D,
    *,
    strain_limit: float,
    metric_tolerance: float,
) -> float | None:
    """Return the strictly admitted cell distance used for scoring.

    Correspondence enumeration uses ``metric_tolerance`` as a numerical
    search slack.  Final primitive candidates must still satisfy the declared
    physical strain limit.  A tolerance-only correspondence is therefore
    discarded here rather than promoted into a scientific match.

    At an exact zero strain limit, roundoff can leave a dimensionless residual
    of a few machine epsilons after the primitive build gauge is reconstructed.
    Such a residual is numerically indistinguishable from zero and must score
    as zero instead of producing ``inf`` through division by a zero maximum.
    """

    roundoff_slack = 64.0 * np.finfo(float).eps * max(1.0, strain_limit)
    maximum_strain = ai_strain.max_abs_principal_strain
    if maximum_strain <= strain_limit + roundoff_slack:
        if strain_limit == 0.0:
            return 0.0
        return ai_strain.d_cell

    search_slack = (
        64.0
        * np.finfo(float).eps
        * max(
            1.0,
            strain_limit + metric_tolerance,
        )
    )
    numerical_search_limit = strain_limit + metric_tolerance + search_slack
    if maximum_strain <= numerical_search_limit:
        return None
    raise RuntimeError("primitive metrics violate the correspondence enumeration bound")


def _matrix_key(matrix: np.ndarray) -> Matrix2Tuple:
    """Flatten a validated integer member matrix to native Python integers."""

    a, b, c, d = matrix.ravel().tolist()
    return a, b, c, d


@dataclass(frozen=True, slots=True)
class _AlignedBasis2D:
    """Search-owned alignment and the physical columns it produced."""

    rotation: np.ndarray
    physical: np.ndarray


def _alignment_gauge(
    basis: np.ndarray,
    *,
    directions: dict[tuple[bytes, bool], np.ndarray] | None = None,
) -> _AlignedBasis2D:
    """Align a build basis and retain the matrix checked for handedness."""

    matrix = np.asarray(basis, dtype=float)
    if matrix.shape != (2, 2) or not np.all(np.isfinite(matrix)):
        raise RuntimeError("build basis must be a finite 2x2 matrix")
    first = matrix[:, 0]
    reflected = float(np.linalg.det(matrix)) < 0.0
    key = (first.tobytes(), reflected)
    # The first vector and handedness fix the rotation, but the resulting
    # basis must still be checked for every distinct second vector.
    if directions is not None and key in directions:
        rotation = directions[key]
    else:
        rotation = _alignment_rotation(first, reflected=reflected)
        if directions is not None:
            directions[key] = rotation
    aligned = rotation @ matrix
    if float(np.linalg.det(aligned)) <= 0.0:
        raise RuntimeError("build alignment gauge must produce a right-handed basis")
    aligned.flags.writeable = False
    return _AlignedBasis2D(rotation, aligned)


def _alignment_rotation(first: np.ndarray, *, reflected: bool) -> np.ndarray:
    length = float(np.linalg.norm(first))
    if not np.isfinite(length) or length <= 0.0:
        raise RuntimeError("build basis must have a nonzero first vector")
    rotation = np.array(
        [
            [first[0] / length, first[1] / length],
            [-first[1] / length, first[0] / length],
        ],
        dtype=float,
    )
    if not np.allclose(rotation.T @ rotation, np.eye(2), atol=1e-12, rtol=1e-12):
        raise RuntimeError("build alignment rotation is not orthogonal")
    if reflected:
        rotation = np.diag([1.0, -1.0]) @ rotation
    determinant = float(np.linalg.det(rotation))
    if not np.isclose(abs(determinant), 1.0, atol=1e-12, rtol=1e-12):
        raise RuntimeError("build alignment gauge has invalid determinant")
    rotation.flags.writeable = False
    return rotation


@dataclass(slots=True)
class _BuildGaugeCache:
    """Reuse exact 2x2 build inputs within one search, never across searches."""

    right_by_grams: dict[tuple[bytes, bytes], np.ndarray] = field(default_factory=dict)
    physical_bases: dict[tuple[bytes, bytes], np.ndarray] = field(default_factory=dict)
    metrics: dict[bytes, tuple[np.ndarray, float]] = field(default_factory=dict)
    geodesics: _GeodesicCache2D = field(default_factory=_GeodesicCache2D)
    strain_origins: dict[bytes, tuple[np.ndarray, np.ndarray]] = field(default_factory=dict)
    directions: dict[tuple[bytes, bool], np.ndarray] = field(default_factory=dict)
    alignments: dict[bytes, _AlignedBasis2D] = field(default_factory=dict)
    strain_by_grams: dict[tuple[bytes, bytes], AffineInvariantStrain2D] = field(
        default_factory=dict
    )

    def physical_basis(self, basis: np.ndarray, block: np.ndarray) -> np.ndarray:
        """Apply a 2×2 integer block once per exact float64 surface basis."""

        key = (basis.tobytes(), block.tobytes())
        physical = self.physical_bases.get(key)
        if physical is None:
            physical = basis @ block
            physical.flags.writeable = False
            self.physical_bases[key] = physical
        return physical

    def metric(self, basis: np.ndarray) -> tuple[np.ndarray, float]:
        """Reuse the unscaled Gram matrix of one exact physical basis."""

        key = basis.tobytes()
        if key not in self.metrics:
            gram = basis.T @ basis
            self.metrics[key] = gram, float(np.max(np.abs(gram)))
        return self.metrics[key]

    def scaled_grams(
        self, basis_a: np.ndarray, basis_b: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray]:
        gram_a, scale_a = self.metric(basis_a)
        gram_b, scale_b = self.metric(basis_b)
        metric_scale = max(scale_a, scale_b)
        if not isfinite(metric_scale) or metric_scale <= 0.0:
            raise RuntimeError("primitive physical metrics must have finite positive scale")
        return gram_a / metric_scale, gram_b / metric_scale

    def alignment(self, basis: np.ndarray) -> _AlignedBasis2D:
        key = basis.tobytes()
        if key not in self.alignments:
            self.alignments[key] = _alignment_gauge(basis, directions=self.directions)
        return self.alignments[key]

    def affine_strain(
        self, scaled_a: np.ndarray, scaled_b: np.ndarray
    ) -> AffineInvariantStrain2D:
        """Share private strain tensors only for identical ordered build metrics."""

        key = (scaled_a.tobytes(), scaled_b.tobytes())
        if key not in self.strain_by_grams:
            if key[0] not in self.strain_origins:
                a = sym2(scaled_a)
                self.strain_origins[key[0]] = a, invsqrt_spd(a)
            a, inverse = self.strain_origins[key[0]]
            self.strain_by_grams[key] = AffineInvariantStrain2D._from_symmetric_grams(
                a, sym2(scaled_b), X=inverse,
            )
        return self.strain_by_grams[key]


def _common_right_build(
    primitive_matrix: np.ndarray,
    *,
    basis_a: np.ndarray,
    basis_b: np.ndarray,
    cache: _BuildGaugeCache | None = None,
) -> tuple[np.ndarray, np.ndarray, _AlignedBasis2D, _AlignedBasis2D]:
    """Return the integer build and its search-owned gauges and aligned bases.

    The common integer basis is selected by reducing the affine-invariant
    midpoint of the two primitive physical metrics.  The same proper right
    transform is then applied to both integer blocks.  Independent orthogonal
    Cartesian gauges fix deterministic right-handed embeddings; a reflection
    appears only for an explicitly orientation-reversed correspondence. The
    right transform and both alignments are shared and read-only.
    """

    primitive = np.asarray(primitive_matrix, dtype=int)
    if cache is None:
        cache = _BuildGaugeCache()
    basis_a = np.asarray(basis_a, dtype=float)
    basis_b = np.asarray(basis_b, dtype=float)
    physical_a = cache.physical_basis(basis_a, primitive[:2])
    physical_b = cache.physical_basis(basis_b, primitive[2:])
    # The midpoint depends only on the ordered, scaled metrics. Keep the
    # exact float64 bits here, including signed zero and roundoff differences.
    scaled_a, scaled_b = cache.scaled_grams(physical_a, physical_b)
    key = (scaled_a.tobytes(), scaled_b.tobytes())
    if key not in cache.right_by_grams:
        midpoint = cache.geodesics.midpoint(scaled_a, scaled_b)
        midpoint_basis = cholesky2_spd(midpoint, upper=True)
        _reduced, right, _embedding = oriented_gauss_reduce_2d(midpoint_basis)
        right = np.asarray(right, dtype=int)
        if _determinant_2d(right) != 1:
            raise RuntimeError("common build transform must have determinant +1")
        right.flags.writeable = False
        cache.right_by_grams[key] = right
    right = cache.right_by_grams[key]

    build = primitive @ right
    aligned_a = cache.alignment(cache.physical_basis(basis_a, build[:2]))
    aligned_b = cache.alignment(cache.physical_basis(basis_b, build[2:]))
    return build, right, aligned_a, aligned_b


def _primitive_atom_count(
    primitive_matrix: np.ndarray,
    *,
    n_a: int,
    n_b: int,
) -> int:
    determinant_a = abs(_determinant_2d(primitive_matrix[:2, :]))
    determinant_b = abs(_determinant_2d(primitive_matrix[2:, :]))
    if determinant_a <= 0 or determinant_b <= 0:
        raise RuntimeError("primitive pair blocks must both have full rank")
    return determinant_a * n_a + determinant_b * n_b


@dataclass(frozen=True, slots=True)
class _CandidateGeometry2D:
    """Primitive-pair geometry shared by every repeated source witness."""

    primitive_matrix: np.ndarray
    build_matrix: np.ndarray
    build_right: np.ndarray
    build_r_a: np.ndarray
    build_r_b: np.ndarray
    ai_strain: AffineInvariantStrain2D
    physical_a: np.ndarray
    physical_b: np.ndarray
    atom_count: int
    d_size: float
    match_score: float


def _build_candidate_geometry(
    *,
    primitive_matrix: np.ndarray,
    build_cache: _BuildGaugeCache,
    basis_a: np.ndarray,
    basis_b: np.ndarray,
    n_a: int,
    n_b: int,
    atom_limit: int,
    strain_limit: float,
    metric_tolerance: float,
    weight: float,
    d_size_max: float,
) -> _CandidateGeometry2D | None:
    """Build translation-independent geometry once per primitive pair."""

    primitive = np.asarray(primitive_matrix, dtype=int)
    atom_count = _primitive_atom_count(
        primitive,
        n_a=n_a,
        n_b=n_b,
    )
    if atom_count > atom_limit:
        return None

    build_matrix, build_right, aligned_a, aligned_b = _common_right_build(
        primitive,
        basis_a=basis_a,
        basis_b=basis_b,
        cache=build_cache,
    )
    scaled_a, scaled_b = build_cache.scaled_grams(aligned_a.physical, aligned_b.physical)
    ai_strain = build_cache.affine_strain(scaled_a, scaled_b)
    admitted_d_cell = _admitted_d_cell_for_scoring(
        ai_strain,
        strain_limit=strain_limit,
        metric_tolerance=metric_tolerance,
    )
    if admitted_d_cell is None:
        return None

    d_size = _compute_d_size(float(atom_count), n_a, n_b)
    d_cell_max = 2.0 * np.sqrt(2.0) * strain_limit
    match_score = _compute_match_score(
        _normalize_d_cell(admitted_d_cell, d_cell_max),
        _normalize_d_size(d_size, d_size_max),
        weight,
    )
    return _CandidateGeometry2D(
        primitive_matrix=primitive,
        build_matrix=build_matrix,
        build_right=build_right,
        build_r_a=aligned_a.rotation,
        build_r_b=aligned_b.rotation,
        ai_strain=ai_strain,
        physical_a=aligned_a.physical,
        physical_b=aligned_b.physical,
        atom_count=atom_count,
        d_size=d_size,
        match_score=match_score,
    )


@dataclass(frozen=True, slots=True)
class _SourceDescription:
    """Search-owned inputs for ranking a source before copying its witnesses."""

    member_a: SurfaceCellMember2D
    member_b: SurfaceCellMember2D
    correspondence: Matrix2Tuple
    source_pair: Matrix4x2Tuple
    factorization: _PrimitivePairFactorizationTuple


def _build_source_provenance(source: _SourceDescription) -> SourceMatchProvenance2D:
    """Detach a full, validated witness for a representative or trace record."""

    member_a, member_b = source.member_a, source.member_b
    factorization = source.factorization
    return SourceMatchProvenance2D(
        source_H_A=member_a.H.copy(),
        source_H_B=member_b.H.copy(),
        source_orbit_key_A=member_a.surface_orbit_key,
        source_orbit_key_B=member_b.surface_orbit_key,
        source_N_A=member_a.oriented_N.copy(),
        source_N_B=member_b.oriented_N.copy(),
        correspondence_U_B=np.asarray(source.correspondence, dtype=int).reshape(2, 2),
        source_pair_matrix=np.asarray(source.source_pair, dtype=int).reshape(4, 2),
        source_right_factor=np.asarray(
            factorization.source_right_factor, dtype=int
        ).reshape(2, 2),
        repeat_index=factorization.repeat_index,
        maximal_minors=factorization.maximal_minors,
    )


def _candidate_rank_from_parts(
    *,
    geometry: _CandidateGeometry2D,
    pair_canonicalization: _PairIdentityWitness,
    source: _SourceDescription,
    source_index_pair: tuple[int, int],
) -> tuple[object, ...]:
    # Validate even sources that will lose the comparison. A nonfinite
    # score cannot safely participate in the minimum-anchored subtraction.
    return (
        _finite_nonnegative_value("match_score", geometry.match_score),
        _finite_nonnegative_value("d_cell", geometry.ai_strain.d_cell),
        _positive_integer_value("atom_count", geometry.atom_count),
        _finite_nonnegative_value("d_size", geometry.d_size),
        pair_canonicalization.key,
        source_index_pair,
        source.factorization.repeat_index,
        _matrix_key(source.member_a.H),
        _matrix_key(source.member_b.H),
        source.source_pair[:4],
        _matrix_key(source.member_b.oriented_N),
        source.correspondence,
    )


def _build_candidate(
    *,
    geometry: _CandidateGeometry2D,
    provenance: SourceMatchProvenance2D,
    pair_canonicalization: PairCanonicalization2D,
    pair_identity_policy: PairIdentityPolicy2D,
    weight: float,
) -> PrimitiveMatchCandidate2D:
    """Materialize a final representative, including its reporting diagnostics."""

    primitive_matrix = geometry.primitive_matrix
    build_matrix = geometry.build_matrix
    return PrimitiveMatchCandidate2D(
        primitive_N_A=primitive_matrix[:2, :],
        primitive_N_B=primitive_matrix[2:, :],
        build_N_A=build_matrix[:2, :],
        build_N_B=build_matrix[2:, :],
        # The cached transforms can be shared by either side and many classes.
        # Each returned representative owns independently writable matrices.
        build_common_right_transform=geometry.build_right.copy(),
        build_R_A=geometry.build_r_a.copy(),
        build_R_B=geometry.build_r_b.copy(),
        pair_canonicalization=pair_canonicalization,
        pair_identity_policy=pair_identity_policy,
        source_provenance=provenance,
        # The frozen strain object contains writable arrays. Detach them only
        # when a representative leaves the private geometry cache.
        ai_strain=deepcopy(geometry.ai_strain),
        zm_strain=ZMStrain2D.from_bases(geometry.physical_a, geometry.physical_b),
        atom_count=geometry.atom_count,
        d_size=geometry.d_size,
        match_score=geometry.match_score,
        w_match=weight,
    )


# Dimensionless comparison budget, using the correspondence kernel's 64-eps
# scale for source selection and class ranking only. Admission and Pareto
# classification have their own policies.
_SOURCE_ROUNDOFF = 64.0 * float(np.finfo(float).eps)


@dataclass(slots=True)
class _RankedSource:
    rank: tuple[object, ...]
    geometry: _CandidateGeometry2D
    source: _SourceDescription
    provenance: SourceMatchProvenance2D | None
    pair_canonicalization: _PairIdentityWitness

    @property
    def witness(self) -> tuple[object, ...]:
        # Lattice indices, repeat, HNFs, oriented A and B maps and B
        # correspondence. These determine the exact stacked source matrix.
        return self.rank[5:]

    @property
    def tie_key(self) -> tuple[int, tuple[object, ...]]:
        # Exchanging unequal slab populations can change the atom count
        # inside a class, including at unit mismatch weight.
        return self.geometry.atom_count, self.witness


@dataclass(slots=True)
class _PendingMatchClass:
    """Keep one integer witness per distinct competitive score/distance pair."""

    pair_identity_policy: PairIdentityPolicy2D
    weight: float
    source_count: int = 0
    source_index_pairs: set[tuple[int, int]] = field(default_factory=set)
    repeat_indices: set[int] = field(default_factory=set)

    contenders: dict[tuple[float, float], _RankedSource] = field(default_factory=dict)

    def select(self) -> _RankedSource:
        """Apply both minimum-anchored windows within this class, in order.

        The minimum distance may rise when a lower score excludes an earlier
        source. Never discard a source by distance during traversal.
        """
        best_score = min(self.contenders)[0]
        eligible = [
            (distance, entry)
            for (score, distance), entry in self.contenders.items()
            if score - best_score <= _SOURCE_ROUNDOFF
        ]
        best_distance = min(distance for distance, _ in eligible)
        budget = _SOURCE_ROUNDOFF * max(1.0, best_distance)
        return min(
            (entry for distance, entry in eligible if distance - best_distance <= budget),
            key=lambda entry: entry.tie_key,
        )

    def materialize(self, winner: _RankedSource) -> PrimitiveMatchClass2D:
        provenance = winner.provenance
        if provenance is None:
            provenance = _build_source_provenance(winner.source)
        return PrimitiveMatchClass2D(
            pair_key=winner.pair_canonicalization.key,
            representative=_build_candidate(
                geometry=winner.geometry,
                provenance=provenance,
                pair_canonicalization=winner.pair_canonicalization.materialize(),
                pair_identity_policy=self.pair_identity_policy,
                weight=self.weight,
            ),
            source_count=self.source_count,
            source_index_pairs=self.source_index_pairs,
            repeat_indices=self.repeat_indices,
        )


def _consider_candidate(
    classes_by_key: dict[tuple[int, ...], _PendingMatchClass],
    representative_ranks: dict[tuple[int, ...], tuple[object, ...]],
    *,
    geometry: _CandidateGeometry2D,
    source: _SourceDescription,
    provenance: SourceMatchProvenance2D | None,
    pair_canonicalization: _PairIdentityWitness,
    pair_identity_policy: PairIdentityPolicy2D,
    weight: float,
) -> bool:
    pair_key = pair_canonicalization.key
    # Each member validates k == abs(det(H)) at construction.
    source_index_pair = (source.member_a.k, source.member_b.k)
    repeat_index = source.factorization.repeat_index
    rank = _candidate_rank_from_parts(
        geometry=geometry,
        pair_canonicalization=pair_canonicalization,
        source=source,
        source_index_pair=source_index_pair,
    )
    match_class = classes_by_key.get(pair_key)
    created = match_class is None
    if match_class is None:
        match_class = _PendingMatchClass(pair_identity_policy=pair_identity_policy, weight=weight)
        classes_by_key[pair_key] = match_class
        representative_ranks[pair_key] = rank
    elif rank < representative_ranks[pair_key]:
        representative_ranks[pair_key] = rank

    # The running minimum can only fall. Recheck earlier entries at finalization.
    score, distance = float(rank[0]), float(rank[1])
    if score - float(representative_ranks[pair_key][0]) <= _SOURCE_ROUNDOFF:
        metrics = (score, distance)
        current = match_class.contenders.get(metrics)
        entry = _RankedSource(rank, geometry, source, provenance, pair_canonicalization)
        if current is None or entry.tie_key < current.tie_key:
            match_class.contenders[metrics] = entry
    match_class.source_count += 1
    match_class.source_index_pairs.add(source_index_pair)
    match_class.repeat_indices.add(repeat_index)
    return created


def _copy_surface_audit(
    audit: CoupledMatchEnumerationAudit,
    stats_a: dict[int, dict[str, int]],
    stats_b: dict[int, dict[str, int]],
) -> None:
    """Copy exact surface-orbit accounting into the coupled audit."""

    for k in range(1, audit.k_max + 1):
        for target, stats in (
            (audit.surface_A, stats_a),
            (audit.surface_B, stats_b),
        ):
            values = stats.get(k, {})
            target.hnf_generated[k - 1] = int(values.get("hnf_total", 0))
            target.reduction_failed[k - 1] = int(values.get("reduction_failed", 0))
            target.condition_rejected[k - 1] = int(values.get("condition_rejected", 0))
            target.admitted_members[k - 1] = int(values.get("generated_members", 0))
            target.comparison_orbits[k - 1] = int(values.get("orbit_count", 0))


_MetricCacheKey = tuple[float, tuple[int, ...], bytes]
_MetricCache = dict[_MetricCacheKey, _PreparedCorrespondenceMetric2D]


def _prepared_correspondence_metric(
    metric: np.ndarray,
    *,
    metric_tolerance: float,
    cache: _MetricCache,
) -> _PreparedCorrespondenceMetric2D:
    """Prepare one search-owned metric once from its exact float payload."""

    matrix = np.asarray(metric, dtype=float)
    key = (float(metric_tolerance), matrix.shape, matrix.tobytes())
    prepared = cache.get(key)
    if prepared is None:
        prepared = _prepare_correspondence_metric_2d(
            "correspondence metric",
            matrix,
            tolerance=metric_tolerance,
        )
        cache[key] = prepared
    return prepared


def _orbit_pair_prefilter_status(
    orbit_a: SurfaceCellOrbit2D,
    orbit_b: SurfaceCellOrbit2D,
    *,
    strain_limit: float,
    metric_tolerance: float,
    entry_limit: int | None,
    metric_caches: tuple[_MetricCache, _MetricCache] | None = None,
) -> Literal["admitted", "rejected", "inconclusive"]:
    """Classify the optimization-only representative-shape prefilter."""

    cache_a, cache_b = ({}, {}) if metric_caches is None else metric_caches
    metric_a = _prepared_correspondence_metric(
        orbit_a.representative.shape_gram,
        metric_tolerance=metric_tolerance,
        cache=cache_a,
    )
    metric_b = _prepared_correspondence_metric(
        orbit_b.representative.shape_gram,
        metric_tolerance=metric_tolerance,
        cache=cache_b,
    )
    try:
        enumeration = _enumerate_basis_correspondence_records_prepared_2d(
            metric_a,
            metric_b,
            eps_principal_max=strain_limit,
            orientation="all",
            existence_only=True,
            metric_tolerance=metric_tolerance,
            entry_limit=(
                _PREFILTER_CORRESPONDENCE_ENTRY_LIMIT
                if entry_limit is None
                else entry_limit
            ),
        )
    except CorrespondenceEnumerationLimitError:
        return "inconclusive"
    return "admitted" if enumeration.records else "rejected"


def _resolve_surface_groups(
    slab_a: Any,
    slab_b: Any,
    *,
    surface_symmetry_mode: str,
    surface_symprec: float,
    surface_angle_tolerance: float,
    surface_metric_tolerance: float,
) -> tuple[tuple[np.ndarray, ...], tuple[np.ndarray, ...]]:
    from calm.interface.matching._surface_symmetry import resolve_surface_pointgroup_2d

    resolution_a = resolve_surface_pointgroup_2d(
        slab_a,
        mode=surface_symmetry_mode,
        symprec=surface_symprec,
        angle_tolerance=surface_angle_tolerance,
        metric_tolerance=surface_metric_tolerance,
    )
    resolution_b = resolve_surface_pointgroup_2d(
        slab_b,
        mode=surface_symmetry_mode,
        symprec=surface_symprec,
        angle_tolerance=surface_angle_tolerance,
        metric_tolerance=surface_metric_tolerance,
    )
    return tuple(resolution_a.operations), tuple(resolution_b.operations)


def _primitive_indices_by_repeat(k_a: int, k_b: int) -> dict[int, tuple[int, int]]:
    """A common right factor divides both absolute block determinants."""

    common = gcd(k_a, k_b)
    return {
        repeat: (k_a // repeat, k_b // repeat)
        for repeat in range(1, common + 1)
        if common % repeat == 0
    }


@dataclass(frozen=True, slots=True)
class _CoupledMatchSearchPlan:
    """Validated search-wide inputs and catalogs for one coupled search."""

    n_a: int
    n_b: int
    k_max: int
    condition_limit: float
    weight: float
    strain_limit: float
    atom_limit: int
    metric_tolerance: float
    entry_limit: int | None
    policy: PairIdentityPolicy2D
    basis_a: np.ndarray
    basis_b: np.ndarray
    point_group_a: tuple[np.ndarray, ...]
    point_group_b: tuple[np.ndarray, ...]
    orbit_index_a: dict[int, tuple[SurfaceCellOrbit2D, ...]]
    orbit_index_b: dict[int, tuple[SurfaceCellOrbit2D, ...]]
    short_vectors_a: dict[int, _ShortVectors]
    short_vectors_b: dict[int, _ShortVectors]
    pair_identity_context: _PairIdentityContext2D
    d_size_max: float
    index_pairs: tuple[tuple[int, int], ...]
    last_source_by_primitive: dict[tuple[int, int], tuple[int, int]]
    last_source_by_surface_index: dict[int, tuple[int, int]]


@dataclass(slots=True)
class _PrimitiveIndexRecords:
    """Reusable records for one ordered pair of primitive block determinants."""

    identity_cache: dict[Matrix4x2Tuple, _PairIdentityWitness] = field(default_factory=dict)
    pair_orbit_cache: _PairOrbitCache = field(default_factory=dict)
    geometry_cache: dict[Matrix4x2Tuple, _CandidateGeometry2D | None] = field(
        default_factory=dict
    )


@dataclass(slots=True)
class _CoupledMatchSearchState:
    """Mutable aggregation and reuse state owned by one coupled search."""

    audit: CoupledMatchEnumerationAudit | None
    build_cache: _BuildGaugeCache = field(default_factory=_BuildGaugeCache)
    primitive_cache: dict[Matrix4x2Tuple, _PrimitivePairFactorizationTuple] = field(
        default_factory=dict
    )
    primitive_records: dict[tuple[int, int], _PrimitiveIndexRecords] = field(
        default_factory=dict
    )
    correspondence_metric_cache: dict[int, _MetricCache] = field(default_factory=dict)
    classes_by_key: dict[tuple[int, ...], _PendingMatchClass] = field(
        default_factory=dict
    )
    representative_ranks: dict[tuple[int, ...], tuple[object, ...]] = field(
        default_factory=dict
    )
    admitted_source_count: int = 0
    unique_admitted_sources: int = 0
    unique_admitted_primitives: int = 0
    unique_common_right_classes: int = 0

    def finish_primitive_indices(self, indices: tuple[int, int]) -> None:
        """Count and release a group after its last scheduled source pair."""

        records = self.primitive_records.pop(indices)
        if self.audit is None:
            return
        # A common right unimodular action preserves both absolute block
        # determinants. Its classes are therefore disjoint across groups.
        common_right_keys = set()
        for key, geometry in records.geometry_cache.items():
            if geometry is not None:
                self.unique_admitted_primitives += 1
                common_right_keys.add(_canonicalize_common_right_rank2_tuple(key).key)
        self.unique_common_right_classes += len(common_right_keys)


def _prepare_coupled_match_search(
    slab_a: Any,
    slab_b: Any,
    *,
    k_max: int,
    cond_max: float,
    w_match: float,
    eps_principal_max: float,
    n_at_max: int,
    reduction_kwargs: dict[str, Any] | None,
    surface_symmetry_mode: str,
    surface_symprec: float,
    surface_angle_tolerance: float,
    surface_metric_tolerance: float,
    pair_symmetry_policy: PairSymmetryPolicy,
    correspondence_orientation: CorrespondenceOrientation,
    identify_material_exchange: bool,
    correspondence_entry_limit: int | None,
    point_group_a: tuple[np.ndarray, ...] | None,
    point_group_b: tuple[np.ndarray, ...] | None,
    audit: CoupledMatchEnumerationAudit | None,
) -> tuple[_CoupledMatchSearchPlan, _CoupledMatchSearchState]:
    """Validate inputs and prepare every search-wide immutable object."""

    n_a = _positive_integer("slab_A.n_atoms", slab_a.n_atoms)
    n_b = _positive_integer("slab_B.n_atoms", slab_b.n_atoms)
    k_limit = _positive_integer("k_max", k_max)
    if audit is not None:
        if not isinstance(audit, CoupledMatchEnumerationAudit):
            raise TypeError("audit must be a CoupledMatchEnumerationAudit")
        if audit.k_max != k_limit:
            raise ValueError("audit.k_max must equal k_max")

    condition_limit = _finite_positive_float("cond_max", cond_max)
    weight = _unit_interval_float("w_match", w_match)
    strain_limit = _finite_nonnegative_float("eps_principal_max", eps_principal_max)
    atom_limit = _positive_integer("N_at_max", n_at_max)
    metric_tolerance = _finite_nonnegative_float(
        "surface_metric_tolerance", surface_metric_tolerance
    )
    entry_limit = (
        None
        if correspondence_entry_limit is None
        else _positive_integer("correspondence_entry_limit", correspondence_entry_limit)
    )
    if reduction_kwargs is not None and not isinstance(reduction_kwargs, dict):
        raise TypeError("reduction_kwargs must be a dictionary or None")
    policy = _validate_policy(
        pair_symmetry_policy=pair_symmetry_policy,
        correspondence_orientation=correspondence_orientation,
        identify_material_exchange=identify_material_exchange,
    )

    basis_a, area_a = _prim_inplane_basis_2d(slab_a)
    basis_b, area_b = _prim_inplane_basis_2d(slab_b)
    if (point_group_a is None) != (point_group_b is None):
        raise ValueError("point_group_A and point_group_B must be supplied together")
    if point_group_a is None:
        group_a, group_b = _resolve_surface_groups(
            slab_a,
            slab_b,
            surface_symmetry_mode=surface_symmetry_mode,
            surface_symprec=surface_symprec,
            surface_angle_tolerance=surface_angle_tolerance,
            surface_metric_tolerance=metric_tolerance,
        )
    else:
        group_a = tuple(np.asarray(operation, dtype=int) for operation in point_group_a)
        group_b = tuple(np.asarray(operation, dtype=int) for operation in point_group_b)

    surface_context_a = _prepare_surface_orbit_build_context_2d(
        prim_basis=basis_a,
        PG_ops=group_a,
        cond_max=condition_limit,
        reduction_kwargs=reduction_kwargs,
    )
    surface_context_b = _prepare_surface_orbit_build_context_2d(
        prim_basis=basis_b,
        PG_ops=group_b,
        cond_max=condition_limit,
        reduction_kwargs=reduction_kwargs,
    )
    surface_stats_a: dict[int, dict[str, int]] = {}
    surface_stats_b: dict[int, dict[str, int]] = {}
    orbit_index_a = _build_surface_cell_orbit_index_prepared(
        context=surface_context_a,
        k_max=k_limit,
        stats=surface_stats_a,
    )
    if surface_context_a.key == surface_context_b.key:
        orbit_index_b = orbit_index_a
        surface_stats_b = surface_stats_a
    else:
        orbit_index_b = _build_surface_cell_orbit_index_prepared(
            context=surface_context_b,
            k_max=k_limit,
            stats=surface_stats_b,
        )
    if audit is not None:
        _copy_surface_audit(audit, surface_stats_a, surface_stats_b)

    pair_identity_context = _prepare_pair_identity_context_2d(
        point_group_A=group_a,
        point_group_B=group_b,
        policy=policy,
    )
    index_pairs_array = compute_valid_hnf_index_pairs(
        area_a,
        area_b,
        k_limit,
        k_limit,
        strain_limit,
    )
    index_pairs = tuple((int(k_a), int(k_b)) for k_a, k_b in index_pairs_array)
    # A missing member matters only if it could have a partner. Exclusions
    # by area, the safe atom bound or the partner's condition limit stand.
    if any(
        row["reduction_failed"]
        for stats in (surface_stats_a, surface_stats_b)
        for row in stats.values()
    ):
        for k_a, k_b in index_pairs:
            failed_a = surface_stats_a[k_a]["reduction_failed"]
            failed_b = surface_stats_b[k_b]["reduction_failed"]
            if not (failed_a or failed_b):
                continue
            if _safe_atom_lower_bound(k_a, k_b, n_a, n_b) > atom_limit:
                continue
            if (failed_a or orbit_index_a[k_a]) and (failed_b or orbit_index_b[k_b]):
                raise SurfaceReductionError((k_a, k_b), (failed_a, failed_b))

    if audit is not None:
        valid_index_pairs = set(index_pairs)
        for k_a in range(1, k_limit + 1):
            for k_b in range(1, k_limit + 1):
                if (k_a, k_b) not in valid_index_pairs:
                    audit.pairs.increment(
                        max(k_a, k_b),
                        "area_bound_rejected",
                    )

        member_counts_a = {
            k: sum(len(orbit.members) for orbit in orbit_index_a.get(k, ()))
            for k in range(1, k_limit + 1)
        }
        member_counts_b = {
            k: sum(len(orbit.members) for orbit in orbit_index_b.get(k, ()))
            for k in range(1, k_limit + 1)
        }
        surface_a_totals = audit.surface_A.totals()
        surface_b_totals = audit.surface_B.totals()
        area_admissible_hnf_pairs = sum(
            member_counts_a[k_a] * member_counts_b[k_b]
            for k_a, k_b in index_pairs
        )
        atom_lower_bound_admissible_hnf_pairs = sum(
            member_counts_a[k_a] * member_counts_b[k_b]
            for k_a, k_b in index_pairs
            if _safe_atom_lower_bound(k_a, k_b, n_a, n_b) <= atom_limit
        )
        audit.search_space = CoupledSearchSpaceCounts(
            raw_hnf_pairs=(
                surface_a_totals["hnf_generated"]
                * surface_b_totals["hnf_generated"]
            ),
            searchable_hnf_pairs=(
                surface_a_totals["admitted_members"]
                * surface_b_totals["admitted_members"]
            ),
            area_admissible_hnf_pairs=area_admissible_hnf_pairs,
            atom_lower_bound_admissible_hnf_pairs=(
                atom_lower_bound_admissible_hnf_pairs
            ),
            orbit_prefilter_surviving_hnf_pairs=0,
        )

    short_vectors_a = {
        k: _prepare_short_vectors(orbits) for k, orbits in orbit_index_a.items()
    }
    if orbit_index_b is orbit_index_a:
        short_vectors_b = short_vectors_a
    else:
        short_vectors_b = {
            k: _prepare_short_vectors(orbits) for k, orbits in orbit_index_b.items()
        }
    plan = _CoupledMatchSearchPlan(
        n_a=n_a,
        n_b=n_b,
        k_max=k_limit,
        condition_limit=condition_limit,
        weight=weight,
        strain_limit=strain_limit,
        atom_limit=atom_limit,
        metric_tolerance=metric_tolerance,
        entry_limit=entry_limit,
        policy=policy,
        basis_a=basis_a,
        basis_b=basis_b,
        point_group_a=group_a,
        point_group_b=group_b,
        orbit_index_a=orbit_index_a,
        orbit_index_b=orbit_index_b,
        short_vectors_a=short_vectors_a,
        short_vectors_b=short_vectors_b,
        pair_identity_context=pair_identity_context,
        d_size_max=_compute_d_size(float(atom_limit), n_a, n_b),
        index_pairs=index_pairs,
        # Use the actual traversal order, including nonconsecutive multiples.
        last_source_by_primitive={
            primitive: source
            for source in index_pairs
            for primitive in _primitive_indices_by_repeat(*source).values()
        },
        # A surface index can occur on either side. Atom-pruned pairs never
        # reach the orbit prefilter and cannot reuse a prepared metric.
        last_source_by_surface_index={
            index: source
            for source in index_pairs
            if _safe_atom_lower_bound(*source, n_a, n_b) <= atom_limit
            for index in source
        },
    )
    if _search_context_trace_is_active():
        _emit_search_context(_build_search_trace_context(plan))
    return plan, _CoupledMatchSearchState(audit=audit)


def _traverse_orbit_pair(
    plan: _CoupledMatchSearchPlan,
    state: _CoupledMatchSearchState,
    *,
    orbit_a: SurfaceCellOrbit2D,
    orbit_b: SurfaceCellOrbit2D,
    metric_caches: tuple[_MetricCache, _MetricCache],
    records_by_repeat: dict[int, _PrimitiveIndexRecords],
    audit_k: int,
) -> None:
    """Traverse one admitted surface-orbit pair and aggregate its sources."""

    audit = state.audit
    cache_a, cache_b = metric_caches
    strain_limit = plan.strain_limit
    metric_tolerance = plan.metric_tolerance
    entry_limit = plan.entry_limit
    policy = plan.policy
    n_a = plan.n_a
    n_b = plan.n_b
    atom_limit = plan.atom_limit
    basis_a = plan.basis_a
    basis_b = plan.basis_b
    weight = plan.weight
    d_size_max = plan.d_size_max
    pair_identity_context = plan.pair_identity_context
    if audit is not None:
        audit.pairs.increment(audit_k, "orbit_pairs_considered")
    prefilter_status = _orbit_pair_prefilter_status(
        orbit_a,
        orbit_b,
        strain_limit=strain_limit,
        metric_tolerance=metric_tolerance,
        entry_limit=entry_limit,
        metric_caches=metric_caches,
    )
    if audit is not None:
        audit.pairs.increment(
            audit_k,
            f"orbit_prefilter_{prefilter_status}",
        )
    if prefilter_status == "rejected":
        return

    primitive_cache = state.primitive_cache
    classes_by_key = state.classes_by_key
    representative_ranks = state.representative_ranks
    policy = plan.policy

    for member_a in orbit_a.members:
        for member_b in orbit_b.members:
            correspondence_stats: dict[str, int] = {}
            if audit is not None:
                audit.pairs.increment(audit_k, "member_pairs_expanded")
                audit.pairs.increment(audit_k, "correspondence_domains")
            metric_a = _prepared_correspondence_metric(
                member_a.oriented_gram,
                metric_tolerance=metric_tolerance,
                cache=cache_a,
            )
            metric_b = _prepared_correspondence_metric(
                member_b.oriented_gram,
                metric_tolerance=metric_tolerance,
                cache=cache_b,
            )
            try:
                enumeration = _enumerate_basis_correspondence_records_prepared_2d(
                    metric_a,
                    metric_b,
                    eps_principal_max=plan.strain_limit,
                    orientation=policy.correspondence_orientation,
                    metric_tolerance=metric_tolerance,
                    entry_limit=entry_limit,
                    stats=(correspondence_stats if audit is not None else None),
                )
            except CorrespondenceEnumerationLimitError:
                if audit is not None:
                    audit.pairs.increment(
                        audit_k,
                        "correspondence_limit_failures",
                    )
                raise
            if audit is not None:
                audit.pairs.increment(
                    audit_k,
                    "correspondence_column_pairs_tested",
                    correspondence_stats["column_pairs_tested"],
                )
                audit.pairs.increment(
                    audit_k,
                    "unimodular_correspondences_tested",
                    correspondence_stats["unimodular_states_tested"],
                )
                audit.pairs.increment(
                    audit_k,
                    "strain_admissible_correspondences",
                    correspondence_stats["strain_admissible_states"],
                )

            if not enumeration.records:
                continue
            source_n_a = _matrix_key(member_a.oriented_N)
            source_n_b = _matrix_key(member_b.oriented_N)
            source_atoms = member_a.k * n_a + member_b.k * n_b
            for transform_key, enumerated_strains in enumeration.records:
                transformed_b = multiply2_tuple(source_n_b, transform_key)
                ensure_np_int_tuple(transformed_b, name="source_N_B @ correspondence_U_B")
                source_key = source_n_a + transformed_b
                factorization = primitive_cache.get(source_key)
                new_source = factorization is None
                if factorization is None:
                    factorization = _primitiveize_pair_tuple_2d(source_key)
                    primitive_cache[source_key] = factorization
                    if audit is not None:
                        audit.pairs.increment(
                            audit_k,
                            "unique_source_pairs_primitiveized",
                        )
                elif audit is not None:
                    audit.pairs.increment(
                        audit_k,
                        "primitiveization_cache_hits",
                    )
                if audit is not None and factorization.repeat_index > 1:
                    audit.pairs.increment(
                        audit_k,
                        "nonprimitive_repetitions",
                    )

                # The unimodular correspondence preserves both source indices.
                # Dividing by the common right factor reduces both by its index.
                if source_atoms > atom_limit * factorization.repeat_index:
                    if audit is not None:
                        audit.pairs.increment(
                            audit_k,
                            "primitive_atom_rejected",
                        )
                    continue

                primitive_key = factorization.primitive_matrix
                records = records_by_repeat[factorization.repeat_index]
                pair_canonicalization = records.identity_cache.get(primitive_key)
                if pair_canonicalization is None:
                    pair_canonicalization = _primitive_pair_witness(
                        primitive_key,
                        context=pair_identity_context,
                        orbit_cache=records.pair_orbit_cache,
                    )
                    records.identity_cache[primitive_key] = pair_canonicalization

                geometry_cache = records.geometry_cache
                if primitive_key not in geometry_cache:
                    geometry_cache[primitive_key] = _build_candidate_geometry(
                        primitive_matrix=np.asarray(primitive_key, dtype=int).reshape(4, 2),
                        build_cache=state.build_cache,
                        basis_a=basis_a,
                        basis_b=basis_b,
                        n_a=n_a,
                        n_b=n_b,
                        atom_limit=atom_limit,
                        strain_limit=strain_limit,
                        metric_tolerance=metric_tolerance,
                        weight=weight,
                        d_size_max=d_size_max,
                    )
                geometry = geometry_cache[primitive_key]
                if geometry is None:
                    if audit is not None:
                        audit.pairs.increment(
                            audit_k,
                            "strict_strain_rejected",
                        )
                    continue

                source = _SourceDescription(
                    member_a=member_a,
                    member_b=member_b,
                    correspondence=transform_key,
                    source_pair=source_key,
                    factorization=factorization,
                )
                provenance = None
                if audit is not None:
                    audit.pairs.increment(audit_k, "candidates_admitted")
                    if new_source:
                        state.unique_admitted_sources += 1
                audit_index = state.admitted_source_count
                state.admitted_source_count += 1
                if _admitted_match_trace_is_active():
                    provenance = _build_source_provenance(source)
                    _emit_admitted_match_record(
                        _build_admitted_match_record(
                            audit_index=audit_index,
                            audit_k=audit_k,
                            basis_A=basis_a,
                            basis_B=basis_b,
                            n_atoms_A=n_a,
                            n_atoms_B=n_b,
                            member_A=member_a,
                            member_B=member_b,
                            enumerated_principal_log_strains=enumerated_strains,
                            geometry=geometry,
                            provenance=provenance,
                            pair_canonicalization=pair_canonicalization.materialize(),
                            pair_identity_policy=policy,
                        )
                    )
                class_created = _consider_candidate(
                    classes_by_key,
                    representative_ranks,
                    geometry=geometry,
                    source=source,
                    provenance=provenance,
                    pair_canonicalization=pair_canonicalization,
                    pair_identity_policy=policy,
                    weight=weight,
                )
                if audit is not None:
                    audit.pairs.increment(
                        audit_k,
                        (
                            "primitive_classes_created"
                            if class_created
                            else "sources_aggregated_by_pair_key"
                        ),
                    )


def _traverse_scheduled_index_pair(
    plan: _CoupledMatchSearchPlan,
    state: _CoupledMatchSearchState,
    *,
    k_a: int,
    k_b: int,
) -> None:
    """Traverse one area-admitted pair of HNF indices."""

    audit = state.audit
    audit_k = max(k_a, k_b)
    if audit is not None:
        audit.pairs.increment(audit_k, "index_pairs_scheduled")
    if _safe_atom_lower_bound(k_a, k_b, plan.n_a, plan.n_b) > plan.atom_limit:
        if audit is not None:
            audit.pairs.increment(audit_k, "atom_lower_bound_rejected")
        return

    indices_by_repeat = _primitive_indices_by_repeat(k_a, k_b)
    records_by_repeat = {
        repeat: state.primitive_records.setdefault(indices, _PrimitiveIndexRecords())
        for repeat, indices in indices_by_repeat.items()
    }
    metric_caches = (
        state.correspondence_metric_cache.setdefault(k_a, {}),
        state.correspondence_metric_cache.setdefault(k_b, {}),
    )
    orbits_a = plan.orbit_index_a.get(k_a, ())
    orbits_b = plan.orbit_index_b.get(k_b, ())
    rejected = None
    if orbits_a and orbits_b:
        rejected = _short_vector_rejections(
            plan.short_vectors_a[k_a],
            plan.short_vectors_b[k_b],
            effective_strain=plan.strain_limit + plan.metric_tolerance,
            entry_limit=plan.entry_limit or _PREFILTER_CORRESPONDENCE_ENTRY_LIMIT,
        )
    for i, orbit_a in enumerate(orbits_a):
        for j, orbit_b in enumerate(orbits_b):
            if rejected is not None and rejected[i, j]:
                if audit is not None:
                    audit.pairs.increment(audit_k, "orbit_pairs_considered")
                    audit.pairs.increment(audit_k, "orbit_prefilter_rejected")
                continue
            _traverse_orbit_pair(
                plan,
                state,
                orbit_a=orbit_a,
                orbit_b=orbit_b,
                metric_caches=metric_caches,
                records_by_repeat=records_by_repeat,
                audit_k=audit_k,
            )

    # The source matrix fixes (k_a, k_b) by its two absolute determinants.
    # Only the saturated primitive can recur at another scheduled index pair.
    state.primitive_cache.clear()
    for index in (k_a, k_b):
        if plan.last_source_by_surface_index[index] == (k_a, k_b):
            state.correspondence_metric_cache.pop(index, None)
    for indices in indices_by_repeat.values():
        if plan.last_source_by_primitive[indices] == (k_a, k_b):
            state.finish_primitive_indices(indices)


def _rank_class_keys(
    ranks: dict[tuple[int, ...], tuple[object, ...]],
) -> list[tuple[int, ...]]:
    """Order selected representatives by score, distance, size and exact key.

    Anchor each band at its minimum so nearby values cannot chain. Each
    class participates in at most three sorts, O(n log n) in total. Only
    the order changes. The winning source owns all reported metrics.
    """
    keys = sorted(ranks, key=ranks.__getitem__)
    start = 0
    while start < len(keys):
        score = float(ranks[keys[start]][0])
        stop = start + 1
        while stop < len(keys) and float(ranks[keys[stop]][0]) - score <= _SOURCE_ROUNDOFF:
            stop += 1
        if stop > start + 1:
            keys[start:stop] = sorted(keys[start:stop], key=lambda k: ranks[k][1])
            first = start
            while first < stop:
                distance = float(ranks[keys[first]][1])
                budget = _SOURCE_ROUNDOFF * max(1.0, distance)
                end = first + 1
                while end < stop and float(ranks[keys[end]][1]) - distance <= budget:
                    end += 1
                keys[first:end] = sorted(keys[first:end], key=lambda k: (ranks[k][2], k))
                first = end
        start = stop
    return keys


def _finalize_coupled_match_search(
    state: _CoupledMatchSearchState,
) -> list[PrimitiveMatchClass2D]:
    """Consume traversal caches and return deterministically ordered classes."""

    # Pending sources own the geometry, identity and factorization needed below.
    state.build_cache = _BuildGaugeCache()

    # Rank only after selecting one complete source per class.
    winners = {}
    for key, pending in state.classes_by_key.items():
        winner = pending.select()
        winners[key] = winner
        state.representative_ranks[key] = winner.rank
        pending.contenders.clear()

    keys = _rank_class_keys(state.representative_ranks)
    classes = [state.classes_by_key[key].materialize(winners[key]) for key in keys]
    if state.audit is not None:
        search_space = state.audit.search_space
        if search_space is None:
            raise RuntimeError(
                "coupled matcher did not prepare search-space accounting"
            )
        pair_totals = state.audit.pairs.totals()
        state.audit.search_space = CoupledSearchSpaceCounts(
            raw_hnf_pairs=search_space.raw_hnf_pairs,
            searchable_hnf_pairs=search_space.searchable_hnf_pairs,
            area_admissible_hnf_pairs=search_space.area_admissible_hnf_pairs,
            atom_lower_bound_admissible_hnf_pairs=(
                search_space.atom_lower_bound_admissible_hnf_pairs
            ),
            orbit_prefilter_surviving_hnf_pairs=pair_totals[
                "member_pairs_expanded"
            ],
        )
        state.audit.identity_reduction = CoupledIdentityReductionCounts(
            admitted_descriptions=pair_totals["candidates_admitted"],
            unique_admitted_source_pairs=state.unique_admitted_sources,
            unique_admitted_primitive_pairs=state.unique_admitted_primitives,
            unique_admitted_common_right_classes=state.unique_common_right_classes,
            unique_final_pair_classes=len(classes),
        )
        state.audit.validate()
    return classes


def enumerate_coupled_match_classes_core(
    slab_A: Any,
    slab_B: Any,
    *,
    k_max: int = 10,
    cond_max: float = DEFAULT_SUPERCELL_CONDITION_LIMIT,
    w_match: float = 1.0,
    eps_principal_max: float = 0.15,
    N_at_max: int = 1000,
    reduction_kwargs: dict[str, Any] | None = None,
    surface_symmetry_mode: str = "discover",
    surface_symprec: float = 1e-5,
    surface_angle_tolerance: float = 1e-8,
    surface_metric_tolerance: float = 1e-5,
    pair_symmetry_policy: PairSymmetryPolicy = DEFAULT_PAIR_SYMMETRY_POLICY,
    correspondence_orientation: CorrespondenceOrientation = (
        DEFAULT_CORRESPONDENCE_ORIENTATION
    ),
    identify_material_exchange: bool = DEFAULT_IDENTIFY_MATERIAL_EXCHANGE,
    correspondence_entry_limit: int | None = DEFAULT_CORRESPONDENCE_ENTRY_LIMIT,
    point_group_A: tuple[np.ndarray, ...] | None = None,
    point_group_B: tuple[np.ndarray, ...] | None = None,
    audit: CoupledMatchEnumerationAudit | None = None,
) -> list[PrimitiveMatchClass2D]:
    """Enumerate complete primitive coupled-pair classes in the finite domain."""

    plan, state = _prepare_coupled_match_search(
        slab_A,
        slab_B,
        k_max=k_max,
        cond_max=cond_max,
        w_match=w_match,
        eps_principal_max=eps_principal_max,
        n_at_max=N_at_max,
        reduction_kwargs=reduction_kwargs,
        surface_symmetry_mode=surface_symmetry_mode,
        surface_symprec=surface_symprec,
        surface_angle_tolerance=surface_angle_tolerance,
        surface_metric_tolerance=surface_metric_tolerance,
        pair_symmetry_policy=pair_symmetry_policy,
        correspondence_orientation=correspondence_orientation,
        identify_material_exchange=identify_material_exchange,
        correspondence_entry_limit=correspondence_entry_limit,
        point_group_a=point_group_A,
        point_group_b=point_group_B,
        audit=audit,
    )
    for k_a, k_b in reporting.matching_pairs(plan.index_pairs, k_max):
        _traverse_scheduled_index_pair(
            plan,
            state,
            k_a=k_a,
            k_b=k_b,
        )
    return _finalize_coupled_match_search(state)


__all__ = [
    "CorrespondenceOrientation",
    "PairSymmetryPolicy",
    "enumerate_coupled_match_classes_core",
]
