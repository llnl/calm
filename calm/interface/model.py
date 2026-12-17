"""calm.interface.model

Data models for the v2 interface pipeline.

Separation of concerns
----------------------
- `InterfacePrototype` is a *recipe* (no atomistic interface is built).
- `Interface` is the atomistic structure produced in the build stage.

The underlying lattice-match enumeration still leverages the existing
`calm.interface.types` and `calm.interface.matching.search` pipeline; v2 wraps
those internals into stable, serializable objects.
"""

from __future__ import annotations

import hashlib
import json
import math
from copy import deepcopy
from types import MappingProxyType
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from numbers import Integral, Real
from typing import TYPE_CHECKING, Any, Literal, Mapping

from calm.operations.plotting import Plottable
from calm.operations.observation import ObservableInput, observed

if TYPE_CHECKING:
    from calm.slab.surface import Surface

    try:
        from ase import Atoms  # type: ignore
    except ImportError:  # pragma: no cover - type-only

        class Atoms:  # type: ignore
            pass

    # Forward type imports for typing-only names to avoid runtime import cost

import numpy as np
from calm.analysis.pareto import strain_size_pareto

from calm.interface.matching.zur_mcgill import zur_mcgill_diagnostic_metadata
from calm.math2d.paired_lattice import determinantal_divisor_rank2
from calm.keys._canonical_v2 import (
    CanonicalIdentityDomain,
    canonical_identity_digest_v2,
)

try:  # keep this module importable in lightweight/no-ASE environments
    from calm.slab.slab import Slab
except ModuleNotFoundError:  # pragma: no cover - optional dependency guard

    class Slab:  # type: ignore[no-redef]
        pass


def _strict_positive_integer(name: str, value: object) -> int:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Integral):
        raise TypeError(f"{name} must be a positive integer")
    result = int(value)
    if result <= 0:
        raise ValueError(f"{name} must be a positive integer")
    return result


def _strict_boolean(name: str, value: object) -> bool:
    if not isinstance(value, (bool, np.bool_)):
        raise TypeError(f"{name} must be a boolean")
    return bool(value)


def _finite_nonnegative_real(name: str, value: object) -> float:
    if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
        raise TypeError(f"{name} must be a finite nonnegative real")
    result = float(value)
    if not math.isfinite(result) or result < 0.0:
        raise ValueError(f"{name} must be a finite nonnegative real")
    return result


def _exact_integer_matrix_2d(name: str, value: object) -> np.ndarray:
    raw = np.asarray(value)
    if raw.shape != (2, 2):
        raise ValueError(f"{name} must be a 2x2 matrix")
    if np.issubdtype(raw.dtype, np.bool_):
        raise TypeError(f"{name} must contain exact integers, not booleans")
    if np.issubdtype(raw.dtype, np.integer):
        matrix = np.asarray(raw, dtype=np.int64)
    elif raw.dtype == object and all(
        isinstance(item, Integral) and not isinstance(item, (bool, np.bool_))
        for item in raw.ravel()
    ):
        matrix = np.asarray(raw, dtype=np.int64)
    else:
        raise TypeError(f"{name} must contain exact integers")
    return matrix


def _finite_matrix_2d(name: str, value: object) -> np.ndarray:
    matrix = np.asarray(value, dtype=float)
    if matrix.shape != (2, 2):
        raise ValueError(f"{name} must be a 2x2 matrix")
    if not np.all(np.isfinite(matrix)):
        raise ValueError(f"{name} must contain only finite values")
    return matrix


def _determinant_2d(matrix: np.ndarray) -> int:
    return int(matrix[0, 0]) * int(matrix[1, 1]) - int(matrix[0, 1]) * int(matrix[1, 0])


def _freeze_history_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return MappingProxyType(
            {
                key: _freeze_history_value(item)
                for key, item in deepcopy(dict(value)).items()
            }
        )
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_history_value(item) for item in value)
    return value


def _thaw_history_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {key: _thaw_history_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_thaw_history_value(item) for item in value]
    return deepcopy(value)


def _validate_physical_recipe_handedness(
    name: str,
    slab: Any,
    recipe: "SupercellRecipe2D",
) -> None:
    """Validate ``R_sup @ B_parent @ N_tot`` when slab atoms are available."""

    atoms = getattr(slab, "atoms", None)
    if atoms is None:
        return
    cell = getattr(atoms, "cell", None)
    rows = getattr(cell, "array", None)
    if rows is None:
        return
    rows = np.asarray(rows, dtype=float)
    if rows.shape != (3, 3) or not np.all(np.isfinite(rows)):
        raise ValueError(f"{name} parent slab cell must be a finite 3x3 matrix")
    parent_basis = rows[:2, :2].T
    physical_basis = recipe.R_sup @ parent_basis @ recipe.N_tot
    scale = float(np.max(np.abs(physical_basis)))
    if not math.isfinite(scale) or scale <= 0.0:
        raise ValueError(f"{name} physical in-plane basis must be nonsingular")
    determinant = float(np.linalg.det(physical_basis / scale))
    if not math.isfinite(determinant) or determinant <= 1.0e-14:
        raise ValueError(
            f"{name} recipe must produce a right-handed physical in-plane basis"
        )


def _matrix_payload(matrix: np.ndarray) -> list[list[int]]:
    return [[int(value) for value in row] for row in np.asarray(matrix)]


def _exact_integer_tuple(
    name: str,
    values: object,
    *,
    length: int,
    positive: bool = False,
) -> tuple[int, ...]:
    try:
        entries = tuple(values)  # type: ignore[arg-type]
    except TypeError as exc:
        raise TypeError(f"{name} must be an integer sequence") from exc
    if len(entries) != length:
        raise ValueError(f"{name} must contain {length} integers")
    if any(
        isinstance(value, (bool, np.bool_)) or not isinstance(value, Integral)
        for value in entries
    ):
        raise TypeError(f"{name} must contain exact integers")
    result = tuple(int(value) for value in entries)
    if positive and any(value <= 0 for value in result):
        raise ValueError(f"{name} must contain positive integers")
    return result


@dataclass(frozen=True)
class SupercellRecipe2D:
    """One build-ready two-dimensional slab supercell recipe.

    ``N_tot`` is the integer map used for atomistic construction. Coupled
    prototypes store primitive maps on both sides and use the same abstract
    interface-cell coordinates. ``R_sup`` is a Cartesian gauge; proper
    rotations are the default, while an improper gauge requires an explicit
    ``gauge_orientation="reflection_allowed"`` declaration.
    """

    k: int
    N_tot: np.ndarray
    R_sup: np.ndarray
    hnf_key_pg: tuple[int, int, int, int]
    cond: float
    S_red: np.ndarray | None = None
    G_red: np.ndarray | None = None
    gauge_orientation: Literal["proper", "reflection_allowed"] = "proper"

    def __post_init__(self) -> None:
        k = _strict_positive_integer("SupercellRecipe2D.k", self.k)
        integer_map = _exact_integer_matrix_2d("SupercellRecipe2D.N_tot", self.N_tot)
        determinant = _determinant_2d(integer_map)
        if determinant == 0:
            raise ValueError("SupercellRecipe2D.N_tot must be full rank")
        if abs(determinant) != k:
            raise ValueError("SupercellRecipe2D.k must equal abs(det(N_tot))")

        rotation = _finite_matrix_2d("SupercellRecipe2D.R_sup", self.R_sup)
        tolerance = 1.0e-10
        if not np.allclose(
            rotation.T @ rotation, np.eye(2), atol=tolerance, rtol=tolerance
        ):
            raise ValueError("SupercellRecipe2D.R_sup must be orthogonal")
        rotation_determinant = float(np.linalg.det(rotation))
        if not np.isclose(
            abs(rotation_determinant), 1.0, atol=tolerance, rtol=tolerance
        ):
            raise ValueError("SupercellRecipe2D.R_sup must have determinant +1 or -1")
        if self.gauge_orientation not in {"proper", "reflection_allowed"}:
            raise ValueError(
                "SupercellRecipe2D.gauge_orientation must be 'proper' or "
                "'reflection_allowed'"
            )
        if self.gauge_orientation == "proper" and rotation_determinant < 0.0:
            raise ValueError(
                "A proper SupercellRecipe2D gauge cannot contain a reflection"
            )
        key = _exact_integer_tuple(
            "SupercellRecipe2D.hnf_key_pg",
            self.hnf_key_pg,
            length=4,
        )
        condition = _finite_nonnegative_real("SupercellRecipe2D.cond", self.cond)
        reduced_basis = None
        if self.S_red is not None:
            reduced_basis = _finite_matrix_2d("SupercellRecipe2D.S_red", self.S_red)
        reduced_gram = None
        if self.G_red is not None:
            reduced_gram = _finite_matrix_2d("SupercellRecipe2D.G_red", self.G_red)

        object.__setattr__(self, "k", k)
        object.__setattr__(self, "N_tot", integer_map)
        object.__setattr__(self, "R_sup", rotation)
        object.__setattr__(self, "hnf_key_pg", key)
        object.__setattr__(self, "cond", condition)
        object.__setattr__(self, "S_red", reduced_basis)
        object.__setattr__(self, "G_red", reduced_gram)

    def to_dict(self) -> dict[str, Any]:
        """Return the sole supported persisted supercell representation."""

        return {
            "k": int(self.k),
            "N_tot": _matrix_payload(self.N_tot),
            "R_sup": np.asarray(self.R_sup, dtype=float).tolist(),
            "hnf_key_pg": list(self.hnf_key_pg),
            "cond": float(self.cond),
            "S_red": (
                None
                if self.S_red is None
                else np.asarray(self.S_red, dtype=float).tolist()
            ),
            "G_red": (
                None
                if self.G_red is None
                else np.asarray(self.G_red, dtype=float).tolist()
            ),
            "gauge_orientation": self.gauge_orientation,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "SupercellRecipe2D":
        """Rehydrate one current coupled supercell recipe."""

        if not isinstance(payload, Mapping):
            raise TypeError("SupercellRecipe2D payload must be a mapping")
        required = ("k", "N_tot", "R_sup", "hnf_key_pg", "cond")
        missing = [name for name in required if name not in payload]
        if missing:
            raise ValueError(
                "SupercellRecipe2D payload is missing fields: " + ", ".join(missing)
            )
        return cls(
            k=payload["k"],
            N_tot=payload["N_tot"],
            R_sup=payload["R_sup"],
            hnf_key_pg=payload["hnf_key_pg"],
            cond=payload["cond"],
            S_red=payload.get("S_red"),
            G_red=payload.get("G_red"),
            gauge_orientation=payload.get("gauge_orientation", "proper"),
        )


@dataclass(frozen=True)
class PairIdentity2D:
    """Versioned exact identity of one primitive coupled lattice pair."""

    key_version: int
    primitive_pair_key: tuple[int, ...]
    pair_symmetry_policy: Literal["proper", "full"]
    correspondence_orientation: Literal["proper", "all"]
    material_exchange_identified: bool

    def __post_init__(self) -> None:
        version = _strict_positive_integer(
            "PairIdentity2D.key_version", self.key_version
        )
        key = _exact_integer_tuple(
            "PairIdentity2D.primitive_pair_key",
            self.primitive_pair_key,
            length=8,
        )
        if self.pair_symmetry_policy not in {"proper", "full"}:
            raise ValueError(
                "PairIdentity2D.pair_symmetry_policy must be 'proper' or 'full'"
            )
        if self.correspondence_orientation not in {"proper", "all"}:
            raise ValueError(
                "PairIdentity2D.correspondence_orientation must be 'proper' or 'all'"
            )
        exchange = _strict_boolean(
            "PairIdentity2D.material_exchange_identified",
            self.material_exchange_identified,
        )
        object.__setattr__(self, "key_version", version)
        object.__setattr__(self, "primitive_pair_key", key)
        object.__setattr__(self, "material_exchange_identified", exchange)

    def to_dict(self) -> dict[str, Any]:
        return {
            "key_version": int(self.key_version),
            "primitive_pair_key": list(self.primitive_pair_key),
            "pair_symmetry_policy": self.pair_symmetry_policy,
            "correspondence_orientation": self.correspondence_orientation,
            "material_exchange_identified": bool(self.material_exchange_identified),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "PairIdentity2D":
        """Rehydrate one exact pair identity from a persisted mapping."""

        if not isinstance(payload, Mapping):
            raise TypeError("PairIdentity2D payload must be a mapping")
        return cls(
            key_version=payload.get("key_version"),
            primitive_pair_key=payload.get("primitive_pair_key"),
            pair_symmetry_policy=payload.get("pair_symmetry_policy"),
            correspondence_orientation=payload.get("correspondence_orientation"),
            material_exchange_identified=payload.get("material_exchange_identified"),
        )


@dataclass(frozen=True)
class MatchSourceProvenance2D:
    """Bounded source-state provenance for a primitive match class."""

    source_count: int
    minimum_source_indices: tuple[int, int]
    source_index_pairs: tuple[tuple[int, int], ...]
    repeat_indices: tuple[int, ...]
    representative_source_H_A: np.ndarray
    representative_source_H_B: np.ndarray
    representative_source_N_A: np.ndarray
    representative_source_N_B: np.ndarray
    representative_correspondence_U_B: np.ndarray
    representative_source_pair_matrix: np.ndarray
    representative_source_right_factor: np.ndarray

    def __post_init__(self) -> None:
        source_count = _strict_positive_integer(
            "MatchSourceProvenance2D.source_count", self.source_count
        )
        minimum_values = _exact_integer_tuple(
            "MatchSourceProvenance2D.minimum_source_indices",
            self.minimum_source_indices,
            length=2,
            positive=True,
        )
        minimum = (minimum_values[0], minimum_values[1])
        pairs = tuple(
            sorted(
                {
                    tuple(
                        _exact_integer_tuple(
                            "MatchSourceProvenance2D.source_index_pairs entry",
                            pair,
                            length=2,
                            positive=True,
                        )
                    )
                    for pair in self.source_index_pairs
                }
            )
        )
        if not pairs:
            raise ValueError(
                "MatchSourceProvenance2D.source_index_pairs cannot be empty"
            )
        if minimum not in pairs:
            raise ValueError(
                "minimum_source_indices must be included in source_index_pairs"
            )
        if source_count < len(pairs):
            raise ValueError(
                "source_count cannot be smaller than the recorded source pairs"
            )
        repeats = tuple(
            sorted(
                {
                    _exact_integer_tuple(
                        "MatchSourceProvenance2D.repeat_indices entry",
                        (value,),
                        length=1,
                        positive=True,
                    )[0]
                    for value in self.repeat_indices
                }
            )
        )
        if not repeats:
            raise ValueError("repeat_indices cannot be empty")

        source_h_a = _exact_integer_matrix_2d(
            "representative_source_H_A", self.representative_source_H_A
        )
        source_h_b = _exact_integer_matrix_2d(
            "representative_source_H_B", self.representative_source_H_B
        )
        expected_minimum = min(pairs, key=lambda pair: (max(pair), pair))
        if minimum != expected_minimum:
            raise ValueError(
                "minimum_source_indices must be the deterministic minimum "
                "recorded source pair"
            )
        representative_pair = (
            abs(_determinant_2d(source_h_a)),
            abs(_determinant_2d(source_h_b)),
        )
        if representative_pair not in pairs:
            raise ValueError("The representative source HNF indices must be recorded")
        source_n_a = _exact_integer_matrix_2d(
            "representative_source_N_A", self.representative_source_N_A
        )
        source_n_b = _exact_integer_matrix_2d(
            "representative_source_N_B", self.representative_source_N_B
        )
        correspondence = _exact_integer_matrix_2d(
            "representative_correspondence_U_B",
            self.representative_correspondence_U_B,
        )
        if abs(_determinant_2d(correspondence)) != 1:
            raise ValueError("representative_correspondence_U_B must be unimodular")
        source_pair = np.asarray(self.representative_source_pair_matrix)
        if source_pair.shape != (4, 2):
            raise ValueError("representative_source_pair_matrix must have shape (4, 2)")
        if not np.issubdtype(source_pair.dtype, np.integer):
            raise TypeError(
                "representative_source_pair_matrix must contain exact integers"
            )
        source_pair = np.asarray(source_pair, dtype=np.int64)
        expected_pair = np.vstack([source_n_a, source_n_b @ correspondence])
        if not np.array_equal(source_pair, expected_pair):
            raise ValueError(
                "representative_source_pair_matrix is inconsistent with the "
                "source maps and correspondence"
            )
        right_factor = _exact_integer_matrix_2d(
            "representative_source_right_factor",
            self.representative_source_right_factor,
        )
        representative_repeat = abs(_determinant_2d(right_factor))
        if representative_repeat not in repeats:
            raise ValueError("The representative source repeat index must be recorded")

        object.__setattr__(self, "source_count", source_count)
        object.__setattr__(self, "minimum_source_indices", minimum)
        object.__setattr__(self, "source_index_pairs", pairs)
        object.__setattr__(self, "repeat_indices", repeats)
        object.__setattr__(self, "representative_source_H_A", source_h_a)
        object.__setattr__(self, "representative_source_H_B", source_h_b)
        object.__setattr__(self, "representative_source_N_A", source_n_a)
        object.__setattr__(self, "representative_source_N_B", source_n_b)
        object.__setattr__(self, "representative_correspondence_U_B", correspondence)
        object.__setattr__(self, "representative_source_pair_matrix", source_pair)
        object.__setattr__(self, "representative_source_right_factor", right_factor)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_count": int(self.source_count),
            "minimum_source_indices": list(self.minimum_source_indices),
            "source_index_pairs": [list(pair) for pair in self.source_index_pairs],
            "repeat_indices": list(self.repeat_indices),
            "representative_source_H_A": _matrix_payload(
                self.representative_source_H_A
            ),
            "representative_source_H_B": _matrix_payload(
                self.representative_source_H_B
            ),
            "representative_source_N_A": _matrix_payload(
                self.representative_source_N_A
            ),
            "representative_source_N_B": _matrix_payload(
                self.representative_source_N_B
            ),
            "representative_correspondence_U_B": _matrix_payload(
                self.representative_correspondence_U_B
            ),
            "representative_source_pair_matrix": [
                [int(value) for value in row]
                for row in self.representative_source_pair_matrix
            ],
            "representative_source_right_factor": _matrix_payload(
                self.representative_source_right_factor
            ),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, Any]) -> "MatchSourceProvenance2D":
        """Rehydrate bounded source provenance from a persisted mapping."""

        if not isinstance(payload, Mapping):
            raise TypeError("MatchSourceProvenance2D payload must be a mapping")
        return cls(
            source_count=payload.get("source_count"),
            minimum_source_indices=payload.get("minimum_source_indices"),
            source_index_pairs=payload.get("source_index_pairs"),
            repeat_indices=payload.get("repeat_indices"),
            representative_source_H_A=payload.get("representative_source_H_A"),
            representative_source_H_B=payload.get("representative_source_H_B"),
            representative_source_N_A=payload.get("representative_source_N_A"),
            representative_source_N_B=payload.get("representative_source_N_B"),
            representative_correspondence_U_B=payload.get(
                "representative_correspondence_U_B"
            ),
            representative_source_pair_matrix=payload.get(
                "representative_source_pair_matrix"
            ),
            representative_source_right_factor=payload.get(
                "representative_source_right_factor"
            ),
        )


@dataclass(frozen=True)
class InterfacePrototype:
    """A lattice-matched interface recipe without atomistic construction."""

    prototype_uid: str

    slab_a_uid: str
    slab_b_uid: str

    miller_a: tuple[int, int, int]
    miller_b: tuple[int, int, int]

    supercell_a: SupercellRecipe2D
    supercell_b: SupercellRecipe2D

    # Ranking metrics recomputed from the primitive coupled relation.
    match_score: float
    d_size: float
    d_cell: float
    d_area: float
    d_shape: float
    rel_da: float
    rel_db: float
    d_gamma_deg: float

    # Convenience (not part of identity)
    n_atoms_interface: int
    slab_a: Slab = field(repr=False, compare=False)
    slab_b: Slab = field(repr=False, compare=False)

    # Exact primitive coupled-pair identity and bounded source provenance.
    pair_identity: PairIdentity2D
    source_provenance: MatchSourceProvenance2D

    # Authoritative full-population Pareto provenance. These fields do not
    # participate in crystallographic identity.
    is_pareto: bool = False
    pareto_rank: int | None = None
    pareto_policy: str | None = None
    pareto_policy_version: int | None = None
    pareto_population_scope: str | None = None
    pareto_population_size: int = 0
    pareto_d_cell_key: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.prototype_uid, str) or not self.prototype_uid:
            raise ValueError("InterfacePrototype.prototype_uid must be non-empty")
        if not isinstance(self.pair_identity, PairIdentity2D):
            raise TypeError("InterfacePrototype.pair_identity must be a PairIdentity2D")
        if not isinstance(self.source_provenance, MatchSourceProvenance2D):
            raise TypeError(
                "InterfacePrototype.source_provenance must be a MatchSourceProvenance2D"
            )

        _validate_physical_recipe_handedness(
            "Coupled-v2 side-A", self.slab_a, self.supercell_a
        )
        _validate_physical_recipe_handedness(
            "Coupled-v2 side-B", self.slab_b, self.supercell_b
        )

        primitive_build_pair = np.vstack(
            [self.supercell_a.N_tot, self.supercell_b.N_tot]
        )
        if determinantal_divisor_rank2(primitive_build_pair) != 1:
            raise ValueError(
                "Coupled-v2 prototype supercell maps must form a primitive pair"
            )
        provenance = self.source_provenance
        if not np.array_equal(
            primitive_build_pair @ provenance.representative_source_right_factor,
            provenance.representative_source_pair_matrix,
        ):
            raise ValueError(
                "Coupled-v2 source provenance must reconstruct from the "
                "primitive build pair"
            )

    # ---------------------------------------------------------------------
    # Stable public facade properties
    # ---------------------------------------------------------------------

    @property
    def hnf_key_a(self) -> tuple[int, int, int, int]:
        """Canonical 2×2 HNF key (point-group reduced) for slab A."""

        return self.supercell_a.hnf_key_pg

    @property
    def hnf_key_b(self) -> tuple[int, int, int, int]:
        """Canonical 2×2 HNF key (point-group reduced) for slab B."""

        return self.supercell_b.hnf_key_pg

    @property
    def identity_algorithm(self) -> str:
        """Return the sole supported scientific identity algorithm."""

        return "primitive_coupled_pair_v2"

    def to_dict(
        self,
        *,
        rank: int | None = None,
        include_fingerprints: bool = False,
        fingerprint_ndigits: int = 10,
    ) -> dict[str, Any]:
        """Return a JSON-serializable summary of the prototype.

        This method is intended as a stable façade for example scripts and
        downstream tools that want a consistent field naming scheme.

        Parameters
        ----------
        rank
            Optional rank to include in the output.
        include_fingerprints
            When True, include deterministic signature/fingerprint payloads.
            These are intended **only** for evidence/regression and should not
            be used for algorithmic pruning/ranking.
        fingerprint_ndigits
            Number of decimals used when rounding floating-point values in the
            included signature/fingerprint payloads.

        Returns
        -------
        dict
            JSON-serializable dictionary containing key metrics and identifiers.
        """

        out: dict[str, Any] = {
            "prototype_uid": self.prototype_uid,
            "identity_algorithm": self.identity_algorithm,
            "score": float(self.match_score),
            "d_cell": float(self.d_cell),
            "d_area": float(self.d_area),
            "d_shape": float(self.d_shape),
            "d_size": float(self.d_size),
            "rel_da": float(self.rel_da),
            "rel_db": float(self.rel_db),
            "d_gamma_deg": float(self.d_gamma_deg),
            "zur_mcgill_diagnostic": {
                **zur_mcgill_diagnostic_metadata(),
                "rel_da": float(self.rel_da),
                "rel_db": float(self.rel_db),
                "d_gamma_deg": float(self.d_gamma_deg),
            },
            "n_atoms_interface": int(self.n_atoms_interface),
            "is_pareto": bool(self.is_pareto),
            "pareto_rank": self.pareto_rank,
            "pareto_policy": self.pareto_policy,
            "pareto_policy_version": (
                None
                if self.pareto_policy_version is None
                else int(self.pareto_policy_version)
            ),
            "pareto_population_scope": self.pareto_population_scope,
            "pareto_population_size": int(self.pareto_population_size),
            "pareto_d_cell_key": self.pareto_d_cell_key,
            "hnf_key_a": list(map(int, self.hnf_key_a)),
            "hnf_key_b": list(map(int, self.hnf_key_b)),
            # `SupercellRecipe2D.k` is an integer (k-max / search bound).
            # Older experimental code represented this as a 2-tuple; we
            # intentionally serialize as an int for a stable JSON schema.
            "k_a": int(self.supercell_a.k),
            "k_b": int(self.supercell_b.k),
            "miller_a": list(map(int, self.miller_a)),
            "miller_b": list(map(int, self.miller_b)),
        }
        out["pair_identity"] = self.pair_identity.to_dict()
        out["source_provenance"] = self.source_provenance.to_dict()
        if rank is not None:
            out["rank"] = int(rank)

        if include_fingerprints:
            # NOTE: These are optional evidence payloads. They are not used by
            # any matching/ranking code-paths.
            nd = int(fingerprint_ndigits)
            out["signature"] = self.signature(ndigits=nd)
            # `fingerprint()` returns a JSON payload (for evidence ledgers).
            # `fingerprint_hash()` returns a compact deterministic SHA256.
            out["fingerprint"] = self.fingerprint_hash(ndigits=nd)
        return out

    def signature(self, *, ndigits: int = 10) -> str:
        """Deterministic regression signature; not a mathematical invariant."""

        nd = int(ndigits)
        payload = {
            "prototype_uid": self.prototype_uid,
            "hnf_key_a": list(map(int, self.hnf_key_a)),
            "hnf_key_b": list(map(int, self.hnf_key_b)),
            "miller_a": list(map(int, self.miller_a)),
            "miller_b": list(map(int, self.miller_b)),
            "k_a": int(self.supercell_a.k),
            "k_b": int(self.supercell_b.k),
            "score": round(float(self.match_score), nd),
            "d_cell": round(float(self.d_cell), nd),
            "d_area": round(float(self.d_area), nd),
            "d_shape": round(float(self.d_shape), nd),
            "d_size": round(float(self.d_size), nd),
            "rel_da": round(float(self.rel_da), nd),
            "rel_db": round(float(self.rel_db), nd),
            "d_gamma_deg": round(float(self.d_gamma_deg), nd),
            "n_atoms_interface": int(self.n_atoms_interface),
            "pair_identity": self.pair_identity.to_dict(),
        }
        blob = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(blob).hexdigest()

    def fingerprint(self, *, ndigits: int = 10, rank: int | None = None) -> dict[str, Any]:
        payload = {
            "prototype_uid": str(self.prototype_uid),
            "hnf_key_a": list(map(int, self.hnf_key_a)),
            "hnf_key_b": list(map(int, self.hnf_key_b)),
            "k_a": int(self.supercell_a.k),
            "k_b": int(self.supercell_b.k),
            "miller_a": list(map(int, self.miller_a)),
            "miller_b": list(map(int, self.miller_b)),
            "score": round(float(self.match_score), int(ndigits)),
            "d_cell": round(float(self.d_cell), int(ndigits)),
            "d_area": round(float(self.d_area), int(ndigits)),
            "d_shape": round(float(self.d_shape), int(ndigits)),
            "d_size": round(float(self.d_size), int(ndigits)),
            "rel_da": round(float(self.rel_da), int(ndigits)),
            "rel_db": round(float(self.rel_db), int(ndigits)),
            "d_gamma_deg": round(float(self.d_gamma_deg), int(ndigits)),
            "n_atoms_interface": int(self.n_atoms_interface),
            "pair_identity": self.pair_identity.to_dict(),
        }
        if rank is not None:
            payload["rank"] = int(rank)
        return payload

    def fingerprint_hash(self, *, ndigits: int = 10) -> str:
        blob = json.dumps(
            self.fingerprint(ndigits=ndigits, rank=None),
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        return hashlib.sha256(blob).hexdigest()


def _validate_surface_identity_snapshot(surface: Any) -> None:
    """Reject any mutated Surface state that no longer matches its exact ID."""

    payload = surface._identity_payload
    atoms = surface.to_ase()
    expected_geometry = payload["structure"]
    current_geometry = {
        "atomic_numbers": np.asarray(atoms.numbers, dtype=np.int64),
        "cell_ASE_rows_A": np.asarray(atoms.cell.array, dtype=np.float64),
        "cartesian_positions_A": np.asarray(atoms.positions, dtype=np.float64),
        "pbc": np.asarray(atoms.pbc, dtype=np.bool_),
    }
    for field_name, current in current_geometry.items():
        if not np.array_equal(np.asarray(expected_geometry[field_name]), current):
            raise ValueError(f"Surface {field_name} no longer matches its scientific ID.")
    if tuple(int(value) for value in np.asarray(payload["miller"])) != tuple(surface.miller):
        raise ValueError("Surface Miller state no longer matches its scientific ID.")
    if payload["material_scientific_id"] != surface.material.scientific_id:
        raise ValueError("Surface material no longer matches its scientific ID.")
    expected_termination = payload["termination"]
    if (
        _identity_tree_for_validation(expected_termination["top"])
        != _identity_tree_for_validation(surface.termination_top_identity)
        or _identity_tree_for_validation(expected_termination["bottom"])
        != _identity_tree_for_validation(surface.termination_bottom_identity)
        or _identity_tree_for_validation(expected_termination["pair"])
        != _identity_tree_for_validation(surface.termination_pair_identity)
    ):
        raise ValueError("Surface termination identities no longer match their scientific ID.")
    envelope = {
        "schema": "calm.scientific_snapshot",
        "version": 1,
        "kind": "surface",
        "payload": payload,
    }
    expected = "science:surface:v1:" + canonical_identity_digest_v2(
        envelope,
        domain=CanonicalIdentityDomain.SCIENTIFIC_IDENTITY,
    )
    if expected != surface.scientific_id:
        raise ValueError("Surface state was changed after its scientific identity was issued.")


def _identity_tree_for_validation(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _identity_tree_for_validation(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return tuple(_identity_tree_for_validation(item) for item in value)
    if isinstance(value, np.ndarray):
        return value
    if isinstance(value, np.generic):
        return value.item()
    return value


@dataclass(frozen=True, slots=True, eq=False)
class _CandidateSource:
    """One privately owned surface and its matching slab, checked as a pair."""

    surface: Surface
    slab: Slab

    def __post_init__(self) -> None:
        _validate_surface_identity_snapshot(self.surface)
        _validate_surface_slab_binding(self.surface, self.slab)


class InterfaceCandidate(Plottable, ObservableInput):
    """Immutable scientific view of one exact coupled correspondence.

    This object binds an ordered pair of actual surfaces and the exact coupled
    primitive recipe. Search score, retained rank, and full-population Pareto
    evidence are occurrence context and do not enter ``scientific_id``.
    Construction remains deferred to M03.
    """

    __slots__ = (
        "_surface_a", "_surface_b", "_map_a", "_map_b", "_rotation_a",
        "_rotation_b", "_pair_identity", "_source_provenance", "_metrics",
        "_scientific_id", "_occurrence_id", "_origin", "_rank", "_score",
        "_is_pareto", "_pareto_rank", "_n_atoms_estimate", "_principal_strains",
        "_strains_signed",
        "_miller_a", "_miller_b", "_k_a", "_k_b", "_pareto_key",
        "_d_cell", "_d_area", "_d_shape", "_d_size", "_rel_da", "_rel_db", "_d_gamma_deg",
        "_group_key", "_buildable", "_buildability_reason",
        "_pareto_policy", "_pareto_version", "_pareto_scope", "_pareto_population_size",
        "_sealed", "_occurrence_payload", "_identity_recipe",
        "_source_search_request_id",
        "_surface_a_identity", "_surface_b_identity",
        "_slab_a_atoms", "_slab_b_atoms", "_group_prototype_value",
    )

    def __init__(self, *_: Any, **__: Any) -> None:
        raise TypeError("Candidates are created by standalone search_interfaces().")

    def __setattr__(self, name: str, value: Any) -> None:
        if getattr(self, "_sealed", False):
            raise AttributeError("InterfaceCandidate is immutable.")
        object.__setattr__(self, name, value)

    def __delattr__(self, name: str) -> None:
        raise AttributeError("InterfaceCandidate is immutable.")

    def _bind_population_context(
        self,
        *,
        accepted_correspondences: int,
        retained_count: int,
        population_digest: str,
    ) -> None:
        if self._sealed:
            raise AttributeError("Candidate origin is already sealed.")
        self._origin["accepted_correspondences"] = int(accepted_correspondences)
        self._origin["retained_count"] = int(retained_count)
        self._origin["population_digest"] = str(population_digest)

    def _bind_search_id(self, search_id: str) -> None:
        if not isinstance(search_id, str) or not search_id.startswith("science:search:v1:"):
            raise ValueError("Occurrence identity requires a completed search ID.")
        occurrence = dict(self._occurrence_payload)
        occurrence["search_id"] = search_id
        envelope = {
            "schema": "calm.scientific_snapshot",
            "version": 1,
            "kind": "occurrence",
            "payload": occurrence,
        }
        self._occurrence_payload = occurrence
        self._occurrence_id = "science:occurrence:v1:" + canonical_identity_digest_v2(
            envelope, domain=CanonicalIdentityDomain.SCIENTIFIC_IDENTITY
        )
        self._origin["search_id"] = search_id
        self._source_search_request_id = str(occurrence["search_request_id"])
        self._sealed = True

    @classmethod
    def _create_from_prototype(
        cls,
        prototype: InterfacePrototype,
        *,
        source_a: _CandidateSource,
        source_b: _CandidateSource,
        rank: int,
        search_id: str,
        ordinal: int,
        settings: Mapping[str, Any],
        occurrence_witness: Mapping[str, Any],
        intrinsic_candidate_id: str | None = None,
    ) -> "InterfaceCandidate":
        if not isinstance(prototype, InterfacePrototype):
            raise TypeError("prototype must be an InterfacePrototype.")
        if prototype.slab_a is not source_a.slab or prototype.slab_b is not source_b.slab:
            raise ValueError("Candidate prototype does not use the checked ordered slabs.")
        surface_a, surface_b = source_a.surface, source_b.surface
        expected_witness = prototype.source_provenance.to_dict()
        if _canonical_identity_value(occurrence_witness) != _canonical_identity_value(expected_witness):
            raise ValueError("Candidate occurrence witness differs from prototype provenance.")
        n_a = np.asarray(prototype.supercell_a.N_tot, dtype=np.int64).copy()
        n_b = np.asarray(prototype.supercell_b.N_tot, dtype=np.int64).copy()
        r_a = np.asarray(prototype.supercell_a.R_sup, dtype=np.float64).copy()
        r_b = np.asarray(prototype.supercell_b.R_sup, dtype=np.float64).copy()
        for array in (n_a, n_b, r_a, r_b):
            array.setflags(write=False)
        pair = prototype.pair_identity.to_dict()
        source = deepcopy(prototype.source_provenance.to_dict())
        intrinsic = {
            "surface_a_scientific_id": surface_a.scientific_id,
            "surface_b_scientific_id": surface_b.scientific_id,
            "material_a_scientific_id": surface_a.material.scientific_id,
            "material_b_scientific_id": surface_b.material.scientific_id,
            "contact_roles": (
                surface_a.termination_top_identity,
                surface_b.termination_bottom_identity,
            ),
            "surface_a_miller": surface_a.miller,
            "surface_b_miller": surface_b.miller,
            "surface_a_transforms": _canonical_identity_value(surface_a.transforms),
            "surface_b_transforms": _canonical_identity_value(surface_b.transforms),
            "supercell_a": {"N_tot": n_a, "R_sup": r_a},
            "supercell_b": {"N_tot": n_b, "R_sup": r_b},
            "pair_identity": _canonical_identity_value(pair),
            "identity_algorithm": "primitive_coupled_pair_v2",
        }
        envelope = {
            "schema": "calm.scientific_snapshot",
            "version": 1,
            "kind": "candidate",
            "payload": intrinsic,
        }
        calculated_candidate_id = "science:candidate:v1:" + canonical_identity_digest_v2(
            envelope,
            domain=CanonicalIdentityDomain.SCIENTIFIC_IDENTITY,
        )
        if intrinsic_candidate_id is not None and intrinsic_candidate_id != calculated_candidate_id:
            raise ValueError("Candidate recipe changed between request and completed search.")
        candidate_id = calculated_candidate_id
        exact_rank = int(rank)
        if exact_rank < 0 or int(ordinal) < 0:
            raise ValueError("Candidate origin rank and ordinal must be nonnegative.")
        if np.linalg.matrix_rank(n_a) != 2:
            raise ValueError("Candidate A map must be full rank.")
        if abs(_determinant_2d(n_a)) != int(prototype.supercell_a.k):
            raise ValueError("Candidate A determinant disagrees with supercell index.")
        if abs(_determinant_2d(n_b)) != int(prototype.supercell_b.k):
            raise ValueError("Candidate B determinant disagrees with supercell index.")
        stacked_maps = np.vstack((n_a, n_b))
        if determinantal_divisor_rank2(stacked_maps) != 1:
            raise ValueError("Candidate coupled supercell maps are not primitive.")
        if not np.allclose(r_a.T @ r_a, np.eye(2), rtol=1e-10, atol=1e-10):
            raise ValueError("Candidate A Cartesian gauge must be orthogonal.")
        if not np.allclose(r_b.T @ r_b, np.eye(2), rtol=1e-10, atol=1e-10):
            raise ValueError("Candidate B Cartesian gauge must be orthogonal.")
        _validate_source_witness(source, stacked_maps)
        occurrence = {
            "search_request_id": search_id,
            "candidate_id": candidate_id,
            "ordinal": int(ordinal),
            "origin_rank": exact_rank,
            "source_witness": _canonical_identity_value(occurrence_witness),
        }
        result = object.__new__(cls)
        result._sealed = False
        result._surface_a = surface_a
        result._surface_b = surface_b
        result._slab_a_atoms = source_a.slab.atoms
        result._slab_b_atoms = source_b.slab.atoms
        # Only the checked slabs are shared. Keep each recipe independent and
        # detach the whole prototype, including its slabs, on public access.
        result._group_prototype_value = deepcopy(
            prototype, {id(source_a.slab): source_a.slab, id(source_b.slab): source_b.slab}
        )
        result._surface_a_identity = surface_a.scientific_id
        result._surface_b_identity = surface_b.scientific_id
        result._map_a = n_a
        result._map_b = n_b
        result._rotation_a = r_a
        result._rotation_b = r_b
        result._pair_identity = deepcopy(pair)
        result._source_provenance = source
        result._metrics = {
            "d_cell": float(prototype.d_cell),
            "d_area": float(prototype.d_area),
            "d_shape": float(prototype.d_shape),
            "d_size": float(prototype.d_size),
            "rel_da": float(prototype.rel_da),
            "rel_db": float(prototype.rel_db),
            "d_gamma_deg": float(prototype.d_gamma_deg),
        }
        result._d_cell = float(prototype.d_cell)
        result._d_area = float(prototype.d_area)
        result._d_shape = float(prototype.d_shape)
        result._d_size = float(prototype.d_size)
        result._rel_da = float(prototype.rel_da)
        result._rel_db = float(prototype.rel_db)
        result._d_gamma_deg = float(prototype.d_gamma_deg)
        result._scientific_id = candidate_id
        result._identity_recipe = _canonical_identity_value(intrinsic)
        result._occurrence_id = ""
        result._group_key = _prototype_group_key(prototype)
        result._occurrence_payload = occurrence
        result._source_search_request_id = ""
        result._origin = {
            "search_id": "",
            "settings": deepcopy(dict(settings)),
            "source_provenance": source,
            "rank": exact_rank,
            "ordinal": int(ordinal),
            "score": float(prototype.match_score),
            "is_pareto": bool(prototype.is_pareto),
            "pareto_rank": prototype.pareto_rank,
            "pareto_d_cell_key": prototype.pareto_d_cell_key,
            "population_size": int(prototype.pareto_population_size),
            "accepted_correspondences": 0,
            "retained_count": 0,
            "population_digest": "",
        }
        result._rank = int(rank)
        result._score = float(prototype.match_score)
        result._is_pareto = bool(prototype.is_pareto)
        result._pareto_rank = prototype.pareto_rank
        result._pareto_policy = prototype.pareto_policy
        result._pareto_version = prototype.pareto_policy_version
        result._pareto_scope = prototype.pareto_population_scope
        result._pareto_population_size = int(prototype.pareto_population_size)
        result._n_atoms_estimate = int(prototype.n_atoms_interface)
        result._miller_a = tuple(int(value) for value in prototype.miller_a)
        result._miller_b = tuple(int(value) for value in prototype.miller_b)
        result._k_a = int(prototype.supercell_a.k)
        result._k_b = int(prototype.supercell_b.k)
        result._pareto_key = prototype.pareto_d_cell_key
        result._buildable = True
        result._buildability_reason = None
        result._principal_strains = _principal_strains_from_prototype(prototype)
        result._principal_strains.setflags(write=False)
        result._strains_signed = result._principal_strains
        result._sealed = False
        return result

    @classmethod
    def from_prototype(
        cls,
        prototype: InterfacePrototype,
        *,
        surface_a: Any,
        surface_b: Any,
        rank: int,
        ordinal: int,
        search_request_id: str,
        settings: Mapping[str, Any],
        source_witness: Mapping[str, Any],
        intrinsic_candidate_id: str | None = None,
    ) -> "InterfaceCandidate":
        raise TypeError("Candidate construction is search-owned; use search_interfaces().")

    @property
    def _source_atoms_a(self):
        return self._surface_a.to_ase()

    @property
    def _source_atoms_b(self):
        return self._surface_b.to_ase()

    @property
    def _matching_slab_a_atoms(self):
        atoms = self._slab_a_atoms.copy()
        atoms.info = deepcopy(atoms.info)
        return atoms

    @property
    def _matching_slab_b_atoms(self):
        atoms = self._slab_b_atoms.copy()
        atoms.info = deepcopy(atoms.info)
        return atoms

    @property
    def _matching_supercell_a(self):
        return self._k_a

    @property
    def _matching_supercell_b(self):
        return self._k_b

    @property
    def surface_a(self):
        if self._surface_a.scientific_id != self._surface_a_identity:
            raise RuntimeError("Candidate surface A snapshot was mutated.")
        return self._surface_a.snapshot_copy()
    @property
    def surface_b(self):
        if self._surface_b.scientific_id != self._surface_b_identity:
            raise RuntimeError("Candidate surface B snapshot was mutated.")
        return self._surface_b.snapshot_copy()
    @property
    def supercell_a(self) -> np.ndarray: return self._map_a.copy()
    @property
    def supercell_b(self) -> np.ndarray: return self._map_b.copy()
    @property
    def rotation_a(self) -> np.ndarray: return self._rotation_a.copy()
    @property
    def rotation_b(self) -> np.ndarray: return self._rotation_b.copy()
    @property
    def pair_identity(self) -> dict[str, Any]: return deepcopy(self._pair_identity)
    @property
    def correspondence(self) -> dict[str, Any]:
        return {
            "pair_identity": self.pair_identity,
            "source_provenance": self.source_provenance,
            "rotation_a": self.rotation_a,
            "rotation_b": self.rotation_b,
        }
    @property
    def source_provenance(self) -> dict[str, Any]: return deepcopy(self._source_provenance)
    @property
    def mismatch_metrics(self) -> dict[str, float]: return self.metrics
    @property
    def metrics(self) -> dict[str, float]: return dict(self._metrics)
    @property
    def principal_strains(self) -> np.ndarray: return self._principal_strains.copy()
    @property
    def max_principal_strain(self) -> float:
        return float(np.max(np.abs(self._principal_strains)))
    @property
    def strain_norm(self) -> float: return float(np.linalg.norm(self._principal_strains))
    @property
    def d_cell(self) -> float: return self._d_cell
    @property
    def d_area(self) -> float: return self._d_area
    @property
    def d_shape(self) -> float: return self._d_shape
    @property
    def d_size(self) -> float: return self._d_size
    @property
    def rel_da(self) -> float: return self._rel_da
    @property
    def rel_db(self) -> float: return self._rel_db
    @property
    def d_gamma_deg(self) -> float: return self._d_gamma_deg
    @property
    def n_atoms_estimate(self) -> int: return self._n_atoms_estimate
    @property
    def scientific_id(self) -> str: return self._scientific_id
    @property
    def identity_recipe(self) -> dict[str, Any]:
        return deepcopy(self._identity_recipe)
    @property
    def prototype_group_key(self) -> str: return self._group_key
    @property
    def source_search_request_id(self) -> str: return self._source_search_request_id
    @property
    def occurrence_id(self) -> str: return self._occurrence_id
    @property
    def occurrence_identity_valid(self) -> bool:
        return self._occurrence_identity_valid(set())

    def _occurrence_identity_valid(self, validated_surfaces: set[Surface]) -> bool:
        """Check this occurrence, sharing surface checks only within one pass."""
        payload = self._occurrence_payload
        origin = self._origin
        if (
            payload.get("candidate_id") != self.scientific_id
            or payload.get("search_id") != origin.get("search_id")
            or self._surface_a.scientific_id != self._surface_a_identity
            or self._surface_b.scientific_id != self._surface_b_identity
            or payload.get("origin_rank") != origin.get("rank")
            or payload.get("ordinal") != origin.get("ordinal")
            or _canonical_identity_value(payload.get("source_witness"))
            != _canonical_identity_value(origin.get("source_provenance"))
            or origin.get("population_size") != self.pareto_population_size
            or origin.get("score") != self.score
            or origin.get("is_pareto") != self.is_pareto
            or origin.get("pareto_rank") != self.pareto_rank
            or origin.get("pareto_d_cell_key") != self.pareto_d_cell_key
        ):
            return False
        try:
            for surface in (self._surface_a, self._surface_b):
                if surface not in validated_surfaces:
                    _validate_surface_identity_snapshot(surface)
                    validated_surfaces.add(surface)
        except (KeyError, TypeError, ValueError):
            return False
        envelope = {
            "schema": "calm.scientific_snapshot",
            "version": 1,
            "kind": "occurrence",
            "payload": _canonical_identity_value(payload),
        }
        expected = "science:occurrence:v1:" + canonical_identity_digest_v2(
            envelope,
            domain=CanonicalIdentityDomain.SCIENTIFIC_IDENTITY,
        )
        return expected == self.occurrence_id

    @property
    def origin(self) -> dict[str, Any]: return deepcopy(self._origin)
    @property
    def rank(self) -> int: return self._rank
    @property
    def score(self) -> float: return self._score
    @property
    def is_pareto(self) -> bool: return self._is_pareto
    @property
    def pareto_rank(self) -> int | None: return self._pareto_rank
    @property
    def pareto_policy(self) -> str | None: return self._pareto_policy
    @property
    def pareto_policy_version(self) -> int | None: return self._pareto_version
    @property
    def pareto_population_scope(self) -> str | None: return self._pareto_scope
    @property
    def pareto_population_size(self) -> int: return self._pareto_population_size
    @property
    def pareto_d_cell_key(self) -> int | None: return self._pareto_key
    @property
    def miller_a(self) -> tuple[int, int, int]: return self._miller_a
    @property
    def miller_b(self) -> tuple[int, int, int]: return self._miller_b
    @property
    def k_a(self) -> int: return self._k_a
    @property
    def k_b(self) -> int: return self._k_b
    @property
    def buildable(self) -> bool: return self._buildable
    @property
    def buildability_reason(self) -> str | None: return self._buildability_reason

    @observed
    def build(self, *, settings: Any = None, **controls: Any):
        """Build this exact correspondence without repeating search or ranking."""

        from calm.interface.pipeline import construct_candidate_interface
        from calm.interface.settings import BuildSettings

        if not self.buildable:
            from calm.exceptions import UnsupportedOperationError

            raise UnsupportedOperationError(self.buildability_reason or "Candidate is not buildable.")
        if settings is not None and controls:
            raise TypeError("Use either settings or construction keyword controls, not both.")
        if settings is not None and not isinstance(settings, BuildSettings):
            raise TypeError("settings must be BuildSettings or None.")
        requested = settings if settings is not None else BuildSettings(**controls)
        return construct_candidate_interface(self, requested)

    @property
    def group_prototype(self) -> InterfacePrototype:
        return deepcopy(self._group_prototype_value)

    def to_dict(self) -> dict[str, Any]:
        return {
            "scientific_id": self.scientific_id,
            "prototype_group_key": self.prototype_group_key,
            "occurrence_id": self.occurrence_id,
            "rank": self.rank,
            "score": self.score,
            "is_pareto": self.is_pareto,
            "pareto_rank": self.pareto_rank,
            "n_atoms_estimate": self.n_atoms_estimate,
            "max_principal_strain": self.max_principal_strain,
            "strain_norm": self.strain_norm,
            **self.metrics,
            "supercell_a": self._map_a.tolist(),
            "supercell_b": self._map_b.tolist(),
            "pair_identity": self.pair_identity,
            "source_provenance": self.source_provenance,
            "miller_a": self.miller_a,
            "miller_b": self.miller_b,
            "k_a": self.k_a,
            "k_b": self.k_b,
            "pareto_d_cell_key": self.pareto_d_cell_key,
            "pareto_policy": self.pareto_policy,
            "pareto_policy_version": self.pareto_policy_version,
            "pareto_population_scope": self.pareto_population_scope,
            "pareto_population_size": self.pareto_population_size,
            "correspondence": {
                "rotation_a": self._rotation_a.tolist(),
                "rotation_b": self._rotation_b.tolist(),
                "source_provenance": self.source_provenance,
            },
            "buildable": self.buildable,
            "buildability_reason": self.buildability_reason,
        }

    def __repr__(self) -> str:
        return (
            f"InterfaceCandidate(A={self.miller_a}, {self.surface_a.termination_top!r}; "
            f"B={self.miller_b}, {self.surface_b.termination_bottom!r}; "
            f"strain_max={self.max_principal_strain:.4g}, atoms={self.n_atoms_estimate}, "
            f"d_cell={self.d_cell:.4g}, score={self.score:.4g}, rank={self.rank}, "
            f"pareto={self.is_pareto}, id={self.scientific_id.rsplit(':', 1)[-1][:10]!r})"
        )

    __str__ = __repr__


def _principal_strains_from_prototype(prototype: InterfacePrototype) -> np.ndarray:
    """Derive signed ascending Hencky strains from the exact coupled Gram pair."""

    from calm.math2d._core import sym2
    from calm.math2d.spd2x2 import invsqrt_spd
    from calm.math2d.sym2x2 import eigvals2_spd

    gram_a = np.asarray(prototype.supercell_a.G_red, dtype=np.float64)
    gram_b = np.asarray(prototype.supercell_b.G_red, dtype=np.float64)
    scale = max(float(np.max(np.abs(gram_a))), float(np.max(np.abs(gram_b))))
    if not math.isfinite(scale) or scale <= 0.0:
        raise ValueError("Candidate Gram tensors must have positive finite scale.")
    a = sym2(gram_a / scale)
    b = sym2(gram_b / scale)
    inverse_root = invsqrt_spd(a)
    metric = sym2(inverse_root @ b @ inverse_root)
    eigenvalues = eigvals2_spd(metric)
    if np.any(eigenvalues <= 0.0) or not np.all(np.isfinite(eigenvalues)):
        raise ValueError("Candidate relative metric must be positive definite.")
    return np.asarray(0.5 * np.log(eigenvalues), dtype=np.float64)


def _validate_source_witness(
    source: Mapping[str, Any],
    coupled_build_maps: np.ndarray,
) -> None:
    """Validate exact coupled/source reconstruction and repeat evidence."""

    source_a = np.asarray(source["representative_source_N_A"], dtype=np.int64)
    source_b = np.asarray(source["representative_source_N_B"], dtype=np.int64)
    correspondence = np.asarray(
        source["representative_correspondence_U_B"], dtype=np.int64
    )
    source_pair = np.asarray(
        source["representative_source_pair_matrix"], dtype=np.int64
    )
    source_factor = np.asarray(
        source["representative_source_right_factor"], dtype=np.int64
    )
    if source_pair.shape != (4, 2) or source_a.shape != (2, 2) or source_b.shape != (2, 2):
        raise ValueError("Candidate source witness contains malformed matrix shapes.")
    if abs(_determinant_2d(correspondence)) != 1:
        raise ValueError("Candidate source correspondence witness is not unimodular.")
    expected_source_pair = np.vstack((source_a, source_b @ correspondence))
    if not np.array_equal(source_pair, expected_source_pair):
        raise ValueError("Candidate source pair witness fails exact reconstruction.")
    if not np.array_equal(coupled_build_maps @ source_factor, source_pair):
        raise ValueError("Candidate coupled maps fail source-factor reconstruction.")
    if abs(_determinant_2d(source_factor)) not in set(map(int, source["repeat_indices"])):
        raise ValueError("Candidate source repeat witness omits the representative factor.")


def _validate_surface_slab_binding(surface: Any, slab: Any) -> None:
    """Prove that a Surface corresponds to the exact immutable matching slab."""

    if surface.scientific_id != getattr(slab, "source_surface_scientific_id", None):
        raise ValueError("Candidate source Surface identity does not match the searched slab.")
    source_atoms = surface.to_ase()
    slab_atoms = getattr(slab, "atoms", None)
    if slab_atoms is None:
        raise ValueError("Prototype source slab has no atomistic state.")
    if not np.array_equal(source_atoms.numbers, slab_atoms.numbers):
        raise ValueError("Candidate source species/order do not match the searched slab.")
    if not np.array_equal(source_atoms.cell.array, slab_atoms.cell.array):
        raise ValueError("Candidate source cell does not match the searched slab.")
    if not np.array_equal(source_atoms.positions, slab_atoms.positions):
        raise ValueError("Candidate source positions do not match the searched slab.")
    if not np.array_equal(source_atoms.pbc, slab_atoms.pbc):
        raise ValueError("Candidate source periodicity does not match the searched slab.")
    slab_seal = getattr(slab, "source_surface_identity_seal", None)
    if slab_seal is not None and slab_seal != surface.scientific_id:
        raise ValueError("Searched slab source identity seal does not match Surface.")


class CandidateCollection(Plottable, Sequence[InterfaceCandidate]):
    """Small ordered finite candidate sequence for initial matching results."""

    __slots__ = ("_candidates", "_sealed", "_selection_evidence", "_search_evidence")

    def __init__(
        self,
        candidates: Iterable[InterfaceCandidate] = (),
        *,
        _selection_evidence: Mapping[str, Any] | None = None,
        _search_evidence: Mapping[str, Any] | None = None,
    ) -> None:
        values = tuple(candidates)
        if any(not isinstance(item, InterfaceCandidate) for item in values):
            raise TypeError("CandidateCollection accepts InterfaceCandidate values only.")
        self._candidates = values
        self._selection_evidence = (
            None if _selection_evidence is None else deepcopy(dict(_selection_evidence))
        )
        self._search_evidence = (
            None if _search_evidence is None else deepcopy(dict(_search_evidence))
        )
        self._sealed = True

    def __setattr__(self, name: str, value: Any) -> None:
        if getattr(self, "_sealed", False):
            raise AttributeError("CandidateCollection is immutable.")
        object.__setattr__(self, name, value)

    def __delattr__(self, name: str) -> None:
        raise AttributeError("CandidateCollection is immutable.")

    def __len__(self) -> int: return len(self._candidates)
    def __iter__(self) -> Iterator[InterfaceCandidate]: return iter(self._candidates)
    def __getitem__(self, index: int | slice):
        value = self._candidates[index]
        return (
            CandidateCollection(
                value,
                _selection_evidence=self._selection_evidence,
                _search_evidence=self._search_evidence,
            )
            if isinstance(index, slice)
            else value
        )

    def __contains__(self, value: object) -> bool:
        return any(item is value for item in self._candidates)

    def by_scientific_id(self, scientific_id: str) -> tuple[InterfaceCandidate, ...]:
        """Return every matching intrinsic candidate without merging occurrences."""

        return tuple(item for item in self._candidates if item.scientific_id == scientific_id)

    def where(self, **filters: Any) -> "CandidateCollection":
        """Select candidates by exact scalar values or inclusive numeric ranges."""

        allowed = {
            "score", "rank", "n_atoms_estimate", "max_principal_strain", "strain_norm",
            "d_cell", "d_area", "d_shape", "d_size", "rel_da", "rel_db",
            "d_gamma_deg", "buildable", "is_pareto", "scientific_id", "occurrence_id",
            "prototype_group_key", "miller_a", "miller_b", "termination_top_a",
            "termination_bottom_b",
        }
        unknown = set(filters) - allowed
        if unknown:
            raise ValueError(f"Unknown candidate filter(s): {', '.join(sorted(unknown))}.")
        predicates = {name: _candidate_filter_predicate(name, value) for name, value in filters.items()}
        selected = tuple(
            candidate for candidate in self._candidates
            if all(predicate(_candidate_filter_value(candidate, name)) for name, predicate in predicates.items())
        )
        return CandidateCollection(
            selected,
            _selection_evidence=self._selection_evidence,
            _search_evidence=self._search_evidence,
        )

    def top(self, n: int = 1, *, by: str = "score") -> "CandidateCollection":
        if isinstance(n, bool) or not isinstance(n, Integral) or int(n) < 0:
            raise ValueError("n must be an exact nonnegative integer.")
        allowed = {"score", "n_atoms_estimate", "max_principal_strain", "strain_norm", "d_cell", "d_area", "d_shape", "rank"}
        if by not in allowed:
            raise ValueError(f"Unsupported ranking metric {by!r}.")
        if by in {"score", "rank"}:
            origins = {candidate.origin.get("search_id") for candidate in self._candidates}
            if len(origins) > 1:
                raise ValueError(f"Ranking by {by!r} requires candidates from one search origin.")
        values = []
        for candidate in self._candidates:
            value = getattr(candidate, by)
            if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(float(value)):
                raise ValueError(f"Candidate has invalid ranking metric {by!r}.")
            values.append(float(value))
        indexes = sorted(range(len(self._candidates)), key=lambda index: (values[index], index))
        return CandidateCollection(
            (self._candidates[index] for index in indexes[: int(n)]),
            _selection_evidence=self._selection_evidence,
            _search_evidence=self._search_evidence,
        )

    def pareto(self, *, scope: Literal["search", "collection"]) -> "CandidateCollection":
        if scope not in {"search", "collection"}:
            raise ValueError("scope must be 'search' or 'collection'.")
        if not self._candidates:
            return CandidateCollection()
        if scope == "search":
            origins = {candidate.origin.get("search_id") for candidate in self._candidates}
            if len(origins) != 1 or None in origins:
                raise ValueError("Search-scope Pareto selection requires one search origin.")
            origin = next(iter(origins))
            search_evidence = self._search_evidence
            if (
                not search_evidence
                or search_evidence.get("search_id") != origin
                or len(search_evidence.get("witness", ()))
                != search_evidence.get("population_size")
                or canonical_identity_digest_v2(
                    {
                        "schema": "calm.matching_population_witness",
                        "version": 1,
                        "entries": list(search_evidence["witness"]),
                    },
                    domain=CanonicalIdentityDomain.REGRESSION_SIGNATURE,
                ) != search_evidence.get("population_digest")
            ):
                raise ValueError("Authoritative search Pareto evidence is unavailable.")
            admitted_ids = {
                tuple(int(value) for value in row["primitive_pair_key"]): row
                for row in search_evidence["witness"]
            }
            observed = {
                tuple(int(value) for value in candidate.pair_identity["primitive_pair_key"]): candidate
                for candidate in self._candidates
            }
            if any(key not in admitted_ids for key in observed):
                raise ValueError("Candidate is not a member of its claimed search population.")
            selected_keys = {
                tuple(int(value) for value in row["primitive_pair_key"])
                for row in search_evidence["witness"]
                if bool(row["is_pareto"])
            }
            selection = {
                "scope": "search", "population_id": origin,
                "population_size": search_evidence["population_size"],
                "policy": search_evidence["policy"],
                "version": search_evidence["version"],
            }
            selected = tuple(
                candidate for candidate in self._candidates
                if tuple(int(value) for value in candidate.pair_identity["primitive_pair_key"])
                in selected_keys
            )
        else:
            result = strain_size_pareto(
                self._candidates,
                atom_count="n_atoms_estimate",
                d_cell="d_cell",
                ids="scientific_id",
            )
            selected = tuple(candidate for candidate, keep in zip(self._candidates, result.mask, strict=True) if keep)
            selection = {
                "scope": "collection",
                "population_id": canonical_identity_digest_v2(
                    tuple(candidate.occurrence_id for candidate in self._candidates),
                    domain=CanonicalIdentityDomain.REGRESSION_SIGNATURE,
                ),
                "population_size": len(self._candidates),
                "policy": result.policy,
                "version": result.version,
            }
        return CandidateCollection(
            selected,
            _selection_evidence=selection,
            _search_evidence=self._search_evidence,
        )

    def to_rows(self) -> list[dict[str, Any]]:
        rows = []
        for candidate in self._candidates:
            row = {
                "scientific_id": candidate.scientific_id,
                "occurrence_id": candidate.occurrence_id,
                "prototype_group_key": candidate.prototype_group_key,
                "rank": candidate.rank,
                "score": candidate.score,
                "is_pareto": candidate.is_pareto,
                "buildable": candidate.buildable,
                "miller_a": tuple(candidate.miller_a),
                "miller_b": tuple(candidate.miller_b),
                "termination_top_a": candidate.surface_a.termination_top,
                "termination_bottom_b": candidate.surface_b.termination_bottom,
                **candidate.metrics,
                "max_principal_strain": candidate.max_principal_strain,
                "strain_norm": candidate.strain_norm,
                "n_atoms_estimate": candidate.n_atoms_estimate,
            }
            if self._selection_evidence is not None:
                row["selection_scope"] = self._selection_evidence["scope"]
                row["selection_population_id"] = self._selection_evidence["population_id"]
                row["selection_population_size"] = self._selection_evidence["population_size"]
                row["selection_policy"] = self._selection_evidence["policy"]
                row["selection_policy_version"] = self._selection_evidence["version"]
            rows.append(row)
        return rows

    def write_table(self, path: str, *, overwrite: bool = False) -> None:
        import csv
        from pathlib import Path

        destination = Path(path)
        if destination.suffix.lower() != ".csv":
            raise ValueError("Candidate table path must have a .csv extension.")
        if destination.exists() and not overwrite:
            raise FileExistsError(destination)
        rows = self.to_rows()
        fields = list(rows[0]) if rows else [
            "scientific_id", "occurrence_id", "prototype_group_key", "rank", "score",
            "is_pareto", "buildable", "miller_a", "miller_b", "termination_top_a",
            "termination_bottom_b", "d_cell", "d_area", "d_shape", "d_size",
            "rel_da", "rel_db", "d_gamma_deg", "max_principal_strain", "strain_norm",
            "n_atoms_estimate", "selection_scope", "selection_population_id",
            "selection_population_size", "selection_policy", "selection_policy_version",
        ]
        with destination.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            for row in rows:
                writer.writerow({key: _csv_value(value) for key, value in row.items()})

    def __repr__(self) -> str:
        if not self._candidates:
            return "CandidateCollection(n=0)"
        scores = [candidate.score for candidate in self._candidates]
        atoms = [candidate.n_atoms_estimate for candidate in self._candidates]
        return (
            f"CandidateCollection(n={len(self)}, score=[{min(scores):.4g}, {max(scores):.4g}], "
            f"atoms=[{min(atoms)}, {max(atoms)}], pareto={sum(c.is_pareto for c in self._candidates)})"
        )

    __str__ = __repr__


_CANDIDATE_NUMERIC_FILTERS = {
    "score", "rank", "n_atoms_estimate", "max_principal_strain", "strain_norm",
    "d_cell", "d_area", "d_shape", "d_size", "rel_da", "rel_db", "d_gamma_deg",
}


def _candidate_filter_value(candidate: InterfaceCandidate, name: str) -> Any:
    if name == "termination_top_a":
        return candidate.surface_a.termination_top
    if name == "termination_bottom_b":
        return candidate.surface_b.termination_bottom
    return getattr(candidate, name)


def _candidate_filter_predicate(name: str, expected: Any):
    if name in _CANDIDATE_NUMERIC_FILTERS:
        if isinstance(expected, tuple):
            if len(expected) != 2:
                raise ValueError(f"Numeric range for {name!r} must have two bounds.")
            lower, upper = expected
            for bound in (lower, upper):
                if bound is not None and (
                    isinstance(bound, bool)
                    or not isinstance(bound, Real)
                    or not math.isfinite(float(bound))
                ):
                    raise TypeError(f"Numeric bounds for {name!r} must be finite numbers or None.")
            if lower is not None and upper is not None and lower > upper:
                raise ValueError(f"Numeric range for {name!r} is inverted.")
            return lambda value: (lower is None or value >= lower) and (upper is None or value <= upper)
        if isinstance(expected, bool) or not isinstance(expected, Real) or not math.isfinite(float(expected)):
            raise TypeError(f"Filter {name!r} requires a finite number or inclusive range.")
        return lambda value: value == expected
    if name in {"miller_a", "miller_b"}:
        if not isinstance(expected, (tuple, list)) or len(expected) != 3 or any(
            isinstance(value, bool) or not isinstance(value, Integral) for value in expected
        ):
            raise TypeError(f"{name} must be an exact Miller triple.")
        selector = tuple(int(value) for value in expected)
        return lambda value: tuple(value) == selector
    if name in {"buildable", "is_pareto"} and not isinstance(expected, bool):
        raise TypeError(f"Filter {name!r} requires bool.")
    if name in {"scientific_id", "occurrence_id", "prototype_group_key", "termination_top_a", "termination_bottom_b"} and not isinstance(expected, str):
        raise TypeError(f"Filter {name!r} requires str.")
    return lambda value: value == expected


def _csv_value(value: Any) -> Any:
    if isinstance(value, tuple):
        return ",".join(str(item) for item in value)
    return value




def _canonical_identity_value(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(key): _canonical_identity_value(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return tuple(_canonical_identity_value(item) for item in value)
    if isinstance(value, np.ndarray):
        return np.asarray(value)
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    raise TypeError(f"Unsupported candidate identity value: {type(value).__name__}.")


def _prototype_group_key(prototype: InterfacePrototype) -> str:
    """Return baseline coupled prototype equivalence evidence separately."""

    from calm.keys.uid import prototype_uid_v3

    identity = prototype.pair_identity
    slab_a_uid = getattr(prototype.slab_a, "slab_equivalence_uid", None)
    slab_b_uid = getattr(prototype.slab_b, "slab_equivalence_uid", None)
    if not isinstance(slab_a_uid, str) or not slab_a_uid:
        slab_a_uid = prototype.slab_a_uid
    if not isinstance(slab_b_uid, str) or not slab_b_uid:
        slab_b_uid = prototype.slab_b_uid
    return prototype_uid_v3(
        slab_uid_a=slab_a_uid,
        slab_uid_b=slab_b_uid,
        primitive_pair_key=identity.primitive_pair_key,
        pair_key_version=identity.key_version,
        pair_symmetry_policy=identity.pair_symmetry_policy,
        correspondence_orientation=identity.correspondence_orientation,
        material_exchange_identified=identity.material_exchange_identified,
    )


def _material_fingerprint_key(atoms: Any) -> dict[str, Any]:
    from calm.bulk.fingerprinting import atoms_fingerprint_to_dict

    return atoms_fingerprint_to_dict(atoms)[0]

    def signature(self, *, ndigits: int = 10) -> str:
        """Deterministic signature for evidence/regression.

        The signature is a SHA256 hash of a rounded, JSON-serialized payload
        derived from the prototype's stable façade fields.

        Notes
        -----
        This is **not** a mathematical invariant; it is a regression aid.
        """
        nd = int(ndigits)

        payload: dict[str, Any] = {
            "prototype_uid": self.prototype_uid,
            "hnf_key_a": list(map(int, self.hnf_key_a)),
            "hnf_key_b": list(map(int, self.hnf_key_b)),
            "miller_a": list(map(int, self.miller_a)),
            "miller_b": list(map(int, self.miller_b)),
            "k_a": int(self.supercell_a.k),
            "k_b": int(self.supercell_b.k),
            "score": round(float(self.match_score), nd),
            "d_cell": round(float(self.d_cell), nd),
            "d_area": round(float(self.d_area), nd),
            "d_shape": round(float(self.d_shape), nd),
            "d_size": round(float(self.d_size), nd),
            "rel_da": round(float(self.rel_da), nd),
            "rel_db": round(float(self.rel_db), nd),
            "d_gamma_deg": round(float(self.d_gamma_deg), nd),
            "n_atoms_interface": int(self.n_atoms_interface),
        }
        payload["pair_identity"] = self.pair_identity.to_dict()

        blob = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode(
            "utf-8"
        )
        return hashlib.sha256(blob).hexdigest()

    def fingerprint(
        self, *, ndigits: int = 10, rank: int | None = None
    ) -> dict[str, Any]:
        """Return a JSON-serializable *fingerprint payload* for evidence.

        This method intentionally returns a **payload** (not a hash), because
        some evidence scripts want to embed the payload directly.

        Notes
        -----
        - `rank` is included *only* in this payload for evidence tables.
        - Hash-based regression fingerprints should use :meth:`fingerprint_hash`,
          which intentionally ignores `rank`.
        """
        nd = int(ndigits)
        payload: dict[str, Any] = {
            "prototype_uid": str(self.prototype_uid),
            "hnf_key_a": list(map(int, self.hnf_key_a)),
            "hnf_key_b": list(map(int, self.hnf_key_b)),
            "k_a": int(self.supercell_a.k),
            "k_b": int(self.supercell_b.k),
            "miller_a": list(map(int, self.miller_a)),
            "miller_b": list(map(int, self.miller_b)),
            "score": round(float(self.match_score), nd),
            "d_cell": round(float(self.d_cell), nd),
            "d_area": round(float(self.d_area), nd),
            "d_shape": round(float(self.d_shape), nd),
            "d_size": round(float(self.d_size), nd),
            "rel_da": round(float(self.rel_da), nd),
            "rel_db": round(float(self.rel_db), nd),
            "d_gamma_deg": round(float(self.d_gamma_deg), nd),
            "n_atoms_interface": int(self.n_atoms_interface),
        }
        payload["pair_identity"] = self.pair_identity.to_dict()
        if rank is not None:
            payload["rank"] = int(rank)
        return payload

    def fingerprint_hash(self, *, ndigits: int = 10) -> str:
        """Deterministic SHA256 of :meth:`fingerprint` (rank-invariant)."""
        payload = self.fingerprint(ndigits=int(ndigits), rank=None)
        blob = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode(
            "utf-8"
        )
        return hashlib.sha256(blob).hexdigest()


class _CallableArea(float):
    """Float-valued area that preserves the transitional legacy ``area()`` call."""

    def __call__(self) -> float:
        return float(self)


class _LiveCallableArea:
    """Callable numeric area view for the mutable legacy Interface adapter."""

    def __init__(self, interface: "Interface") -> None:
        self._interface = interface

    def _value(self) -> float:
        cell = self._interface.atoms.cell.array
        return float(np.linalg.norm(np.cross(cell[0], cell[1])))

    def __call__(self) -> float:
        return self._value()

    def __float__(self) -> float:
        return self._value()

    def __repr__(self) -> str:
        return repr(self._value())

    def __eq__(self, other: Any) -> bool:
        return self._value() == other

    def __lt__(self, other: Any) -> bool:
        return self._value() < other

    def __gt__(self, other: Any) -> bool:
        return self._value() > other


def _identity_json_tree(value: Any, *, path: str = "Atoms.info") -> Any:
    if value is None or type(value) in {bool, int, str}:
        return value
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, (float, np.floating)):
        if not np.isfinite(value):
            raise ValueError(f"{path} must contain only finite values.")
        return float(value)
    if isinstance(value, np.ndarray):
        if value.dtype.kind not in "biuf":
            raise TypeError(f"{path} contains an unsupported array dtype.")
        if value.dtype.kind in "fiu" and value.dtype.kind != "b":
            numeric = value.astype(np.float64)
            if not np.all(np.isfinite(numeric)):
                raise ValueError(f"{path} must contain only finite values.")
        if value.dtype.kind == "b":
            return value.astype(bool).tolist()
        if value.dtype.kind in "iu":
            return value.tolist()
        if not np.all(np.isfinite(value)):
            raise ValueError(f"{path} must contain only finite values.")
        return _identity_json_tree(value.tolist(), path=path)
    if isinstance(value, Mapping):
        if any(not isinstance(key, str) for key in value):
            raise TypeError(f"{path} mapping keys must be strings.")
        return {key: _identity_json_tree(item, path=f"{path}.{key}") for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_identity_json_tree(item, path=path) for item in value]
    raise TypeError(f"{path} has unsupported value type {type(value).__name__}.")


def _interface_atom_info(atoms: Any) -> dict[str, Any]:
    """Check supported ASE state and normalize metadata without discarding raw types."""
    from ase import Atoms
    from calm.structure.validation import validate_atoms

    if not isinstance(atoms, Atoms):
        raise TypeError("Interface identity requires ASE Atoms.")
    extra_arrays = sorted(set(atoms.arrays) - {"numbers", "positions"})
    if extra_arrays:
        raise ValueError(
            "Interface v1 does not support ASE per-atom arrays: "
            + ", ".join(extra_arrays)
            + "."
        )
    if atoms.constraints:
        names = ", ".join(type(item).__name__ for item in atoms.constraints)
        raise ValueError(f"Interface v1 does not support ASE constraints: {names}.")
    validate_atoms(atoms, expected_pbc=(True, True, True))
    allowed_info = {
        "calm:slab_deformation_accounting",
        "calm:interface_construction",
        "calm:interface_relaxation_deformation",
        "calm:relaxation_calculator_uid",
    }
    unknown_info = set(atoms.info) - allowed_info
    if unknown_info:
        raise ValueError(
            "Interface v1 does not support ASE Atoms.info keys: "
            + ", ".join(sorted(str(key) for key in unknown_info))
            + "."
        )

    normalized_info = {}
    for info_key, info_value in atoms.info.items():
        if not isinstance(info_value, Mapping):
            raise TypeError(f"ASE Atoms.info[{info_key!r}] must be a mapping.")
        normalized_info[info_key] = _identity_json_tree(
            info_value, path=f"Atoms.info[{info_key!r}]"
        )
    if "calm:interface_relaxation_deformation" in normalized_info:
        from calm.slab.oriented.cell_contract import (
            INTERFACE_DEFORMATION_ACCOUNTING_INFO_KEY,
            INTERFACE_RELAXATION_DEFORMATION_INFO_KEY,
            canonical_interface_deformation_info,
        )

        canonical_relaxation_info = canonical_interface_deformation_info(
            {
                INTERFACE_DEFORMATION_ACCOUNTING_INFO_KEY: normalized_info.get(
                    INTERFACE_DEFORMATION_ACCOUNTING_INFO_KEY
                ),
                INTERFACE_RELAXATION_DEFORMATION_INFO_KEY: normalized_info[
                    INTERFACE_RELAXATION_DEFORMATION_INFO_KEY
                ],
            },
            current_cell=atoms.cell.array,
            require_source=True,
        )
        normalized_info["calm:interface_relaxation_deformation"] = (
            canonical_relaxation_info[INTERFACE_RELAXATION_DEFORMATION_INFO_KEY]
        )
    return normalized_info


def _require_identity_array(
    value: Any, *, name: str, shape: tuple[int, ...], kind: str, itemsize: int
) -> None:
    if isinstance(value, np.ndarray):
        if value.shape != shape or value.dtype.kind != kind or value.dtype.itemsize != itemsize:
            raise ValueError(
                f"{name} must have shape {shape} and dtype kind={kind}, itemsize={itemsize}."
            )
        if kind == "f" and not np.all(np.isfinite(value)):
            raise ValueError(f"{name} must contain only finite values.")
        return

    def check_nested(value: Any, dimensions: tuple[int, ...]) -> None:
        if not dimensions:
            if kind == "f":
                valid = isinstance(value, (float, np.floating)) and not isinstance(value, (bool, np.bool_))
            else:
                valid = isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_))
            if not valid:
                raise ValueError(f"{name} contains a scalar with the wrong exact type.")
            if kind == "f" and not np.isfinite(value):
                raise ValueError(f"{name} must contain only finite values.")
            if kind == "i" and not np.iinfo(np.int64).min <= value <= np.iinfo(np.int64).max:
                raise ValueError(f"{name} exceeds signed int64 range.")
            return
        if not isinstance(value, (list, tuple)) or len(value) != dimensions[0]:
            raise ValueError(f"{name} must have shape {shape}.")
        for child in value:
            check_nested(child, dimensions[1:])

    check_nested(value, shape)


def _validate_identity_accounting(value: Any, *, name: str) -> None:
    from calm.slab.oriented.cell_contract import (
        SLAB_DEFORMATION_ACCOUNTING_POLICY,
        SLAB_DEFORMATION_ACCOUNTING_VERSION,
    )

    if not isinstance(value, Mapping) or set(value) != {"policy", "version", "lower", "upper"}:
        raise ValueError(f"{name} must have exactly policy, version, lower, and upper fields.")
    if value["policy"] != SLAB_DEFORMATION_ACCOUNTING_POLICY:
        raise ValueError(f"{name}.policy is unsupported.")
    if type(value["version"]) is not int or value["version"] != SLAB_DEFORMATION_ACCOUNTING_VERSION:
        raise ValueError(f"{name}.version is unsupported or not an exact non-boolean integer.")
    for side in ("lower", "upper"):
        side_value = value[side]
        if not isinstance(side_value, Mapping) or set(side_value) != {
            "F_construction_slab", "F_interface_slab", "F_total_slab"
        }:
            raise ValueError(f"{name}.{side} has unsupported deformation fields.")
        for matrix_name, matrix in side_value.items():
            _require_identity_array(
                matrix,
                name=f"{name}.{side}.{matrix_name}",
                shape=(3, 3),
                kind="f",
                itemsize=8,
            )


def _validate_construction_types(raw_construction: Mapping[str, Any]) -> None:
    """Check exact scalar and array types before comparing normalized values."""
    for key in ("supercell_a_N_tot", "supercell_b_N_tot"):
        _require_identity_array(raw_construction.get(key), name=key, shape=(2, 2), kind="i", itemsize=8)
    for key in ("rotation_a", "rotation_b"):
        _require_identity_array(raw_construction.get(key), name=key, shape=(2, 2), kind="f", itemsize=8)
    raw_settings = raw_construction.get("settings")
    legacy_settings = isinstance(raw_settings, Mapping) and set(raw_settings) == {
        "strain_partition", "alpha", "gap", "vacuum", "translation"
    }
    if not isinstance(raw_settings, Mapping) or (
        not legacy_settings
        and set(raw_settings)
        != {"strain_partition", "alpha", "gap", "periodic_gap", "translation"}
    ):
        raise ValueError("ASE construction metadata settings have unsupported fields.")
    if raw_settings["strain_partition"] != "both":
        raise ValueError("ASE construction metadata partition must use 'both'.")
    contact_key = "vacuum" if legacy_settings else "periodic_gap"
    for key in ("alpha", "gap", contact_key):
        if not isinstance(raw_settings[key], (float, np.floating)) or isinstance(raw_settings[key], (bool, np.bool_)):
            raise ValueError(f"ASE construction metadata settings.{key} must be a float.")
    _require_identity_array(
        raw_settings["translation"],
        name="settings.translation",
        shape=(2,),
        kind="f",
        itemsize=8,
    )
    raw_strain = raw_construction.get("strain")
    if not isinstance(raw_strain, Mapping) or set(raw_strain) != {
        "alpha", "partition", "strain_model_uid", "F_tot", "F_A", "F_B",
        "E_A_rms", "E_B_rms",
    }:
        raise ValueError("ASE construction metadata strain has unsupported fields.")
    for key in ("F_tot", "F_A", "F_B"):
        _require_identity_array(raw_strain[key], name=f"strain.{key}", shape=(3, 3), kind="f", itemsize=8)
    for key in ("alpha", "E_A_rms", "E_B_rms"):
        if not isinstance(raw_strain[key], (float, np.floating)) or isinstance(raw_strain[key], (bool, np.bool_)):
            raise ValueError(f"ASE construction metadata strain.{key} must be a float.")
    if not isinstance(raw_strain["strain_model_uid"], str) or raw_strain["partition"] != "both":
        raise ValueError("ASE construction metadata strain model or partition is invalid.")
    if raw_construction.get("deformation_accounting") is not None:
        _validate_identity_accounting(
            raw_construction["deformation_accounting"],
            name="Atoms.info.calm:interface_construction.deformation_accounting",
        )


def _validate_contact_metadata(
    construction_info: Mapping[str, Any], settings: Mapping[str, Any],
) -> None:
    """Keep legacy vacuum and periodic two-contact settings distinct."""
    schema_version = construction_info.get("schema")
    construction_fields = {
        "schema",
        "candidate_id",
        "occurrence_id",
        "settings",
        "coupled_pair_key",
        "supercell_a_N_tot",
        "supercell_b_N_tot",
        "rotation_a",
        "rotation_b",
        "strain",
        "deformation_accounting",
    }
    if schema_version == "calm.interface_construction.v2":
        construction_fields.add("normal_contact_convention")
    if set(construction_info) != construction_fields:
        missing = sorted(construction_fields - set(construction_info))
        unknown = sorted(set(construction_info) - construction_fields)
        raise ValueError(
            "ASE construction metadata fields do not match Interface v1 policy; "
            f"missing={missing}, unknown={unknown}."
        )
    if construction_info["schema"] not in {
        "calm.interface_construction.v1",
        "calm.interface_construction.v2",
    }:
        raise ValueError("ASE construction metadata schema is unsupported.")
    if (
        construction_info["schema"] == "calm.interface_construction.v1"
        and "periodic_gap" in settings
    ):
        raise ValueError(
            "Interface construction v1 uses legacy vacuum settings; periodic_gap requires schema v2."
        )
    contact_convention = construction_info.get(
        "normal_contact_convention",
        "legacy_external_vacuum" if schema_version == "calm.interface_construction.v1" else "periodic_bicrystal_two_contacts",
    )
    if contact_convention not in {
        "periodic_bicrystal_two_contacts",
        "legacy_external_vacuum",
    }:
        raise ValueError("ASE construction normal-contact convention is unsupported.")
    if (
        construction_info["schema"] == "calm.interface_construction.v2"
        and contact_convention != "periodic_bicrystal_two_contacts"
    ):
        raise ValueError(
            "Interface construction v2 requires the two-contact periodic convention."
        )


def _validate_construction_settings(
    construction_info: Mapping[str, Any], settings: Mapping[str, Any],
) -> None:
    expected_settings = {
        "alpha": float(settings["alpha"]),
        "gap": float(settings["gap"]),
        ("vacuum" if "periodic_gap" not in settings else "periodic_gap"): float(
            settings.get("periodic_gap", settings.get("vacuum", settings["gap"]))
        ),
        "translation": [float(value) for value in settings["translation"]],
    }
    expected_settings_keys = {"strain_partition", *expected_settings}
    observed_settings = construction_info.get("settings")
    if not isinstance(observed_settings, Mapping) or set(observed_settings) != expected_settings_keys:
        raise ValueError("ASE construction metadata settings do not match the exact supported field set.")
    if observed_settings.get("strain_partition") != "both":
        raise ValueError("ASE construction metadata partition must use the effective 'both' alpha representation.")
    for name, expected_value in expected_settings.items():
        observed_value = observed_settings.get(name)
        if name == "translation":
            valid_value = (
                isinstance(observed_value, (tuple, list))
                and len(observed_value) == 2
                and all(type(value) is float for value in observed_value)
            )
        else:
            valid_value = isinstance(observed_value, (float, np.floating)) and not isinstance(observed_value, (bool, np.bool_))
        if not valid_value or observed_value != expected_value:
            raise ValueError(
                f"ASE construction metadata field 'settings.{name}' disagrees with Interface identity state."
            )
    if construction_info["schema"] == "calm.interface_construction.v2":
        if set(observed_settings) != {
            "strain_partition", "alpha", "gap", "periodic_gap", "translation"
        }:
            raise ValueError(
                "Interface construction v2 settings must use periodic_gap and cannot use vacuum."
            )


def _validate_construction_correspondence(
    construction_info: Mapping[str, Any], *, candidate_id: str,
    supercell_a: Any, supercell_b: Any, rotation_a: Any, rotation_b: Any,
) -> None:
    for key, expected_value in (
        ("candidate_id", candidate_id),
        ("supercell_a_N_tot", np.asarray(supercell_a, dtype=np.int64).tolist()),
        ("supercell_b_N_tot", np.asarray(supercell_b, dtype=np.int64).tolist()),
        ("rotation_a", np.asarray(rotation_a, dtype=np.float64)[:2, :2].tolist()),
        ("rotation_b", np.asarray(rotation_b, dtype=np.float64)[:2, :2].tolist()),
    ):
        observed = construction_info.get(key)
        if key.startswith("supercell_"):
            raw = np.asarray(observed)
            if raw.shape != (2, 2) or raw.dtype.kind != "i" or raw.dtype.itemsize != 8:
                raise ValueError(f"ASE construction metadata field {key!r} must be signed int64 2x2.")
            observed = np.asarray(observed).tolist()
        elif key.startswith("rotation_"):
            raw = np.asarray(observed)
            if raw.shape != (2, 2) or raw.dtype.kind != "f" or raw.dtype.itemsize != 8:
                raise ValueError(f"ASE construction metadata field {key!r} must be float64 2x2.")
        if observed != expected_value:
            raise ValueError(
                f"ASE construction metadata field {key!r} disagrees with Interface identity state."
            )


def _validate_construction_strain(
    construction_info: Mapping[str, Any], settings: Mapping[str, Any], strain: Mapping[str, Any],
) -> None:
    expected_strain = {
        "alpha": float(settings["alpha"]),
        "partition": str(strain.get("partition", "both")),
        "strain_model_uid": str(strain["strain_model_uid"]),
        "F_tot": np.asarray(strain["F_tot"], dtype=np.float64).tolist(),
        "F_A": np.asarray(strain["F_A"], dtype=np.float64).tolist(),
        "F_B": np.asarray(strain["F_B"], dtype=np.float64).tolist(),
        "E_A_rms": float(strain["E_A_rms"]),
        "E_B_rms": float(strain["E_B_rms"]),
    }
    observed_strain = construction_info.get("strain")
    expected_strain_fields = {
        "alpha", "partition", "strain_model_uid", "F_tot", "F_A", "F_B",
        "E_A_rms", "E_B_rms",
    }
    if not isinstance(observed_strain, Mapping) or set(observed_strain) != expected_strain_fields:
        raise ValueError("ASE construction metadata strain fields do not match the Interface v1 schema.")
    for strain_field, expected_value in expected_strain.items():
        observed = observed_strain.get(strain_field)
        if strain_field in {"F_tot", "F_A", "F_B"}:
            raw = np.asarray(observed)
            if raw.shape != (3, 3) or raw.dtype.kind != "f" or raw.dtype.itemsize != 8:
                raise ValueError(f"ASE construction strain matrix {strain_field!r} must be float64 3x3.")
            observed = np.asarray(observed, dtype=np.float64).tolist()
        elif strain_field == "strain_model_uid":
            if not isinstance(observed, str):
                raise ValueError("ASE construction strain model ID must be a string.")
        elif strain_field == "partition":
            if observed != "both":
                raise ValueError("ASE construction strain partition must be 'both'.")
        elif not isinstance(observed, (float, np.floating)) or isinstance(observed, (bool, np.bool_)):
            raise ValueError(f"ASE construction strain scalar {strain_field!r} must be float64-compatible scalar.")
        if observed != expected_value:
            raise ValueError(
                f"ASE construction metadata strain field {strain_field!r} disagrees with Interface identity state."
            )


def _finite_identity_array(name: str, value: Any, shape: tuple[int, ...]) -> np.ndarray:
    result = np.asarray(value, dtype=np.float64)
    if result.shape != shape or not np.all(np.isfinite(result)):
        raise ValueError(f"Interface identity {name} must be finite with shape {shape}.")
    return result


def _exact_identity_map(name: str, value: Any) -> np.ndarray:
    raw = np.asarray(value)
    if raw.shape != (2, 2) or raw.dtype.kind not in "iu":
        raise TypeError(f"Interface identity {name} must be an exact integer 2x2 map.")
    if raw.dtype.kind == "u" and np.any(raw > np.iinfo(np.int64).max):
        raise ValueError(f"Interface identity {name} exceeds signed int64 range.")
    if raw.dtype.kind == "i" and raw.dtype.itemsize > 8:
        if np.any(raw < np.iinfo(np.int64).min) or np.any(raw > np.iinfo(np.int64).max):
            raise ValueError(f"Interface identity {name} exceeds signed int64 range.")
    return np.asarray(raw, dtype=np.int64)


def _interface_identity_settings(settings: Mapping[str, Any]) -> dict[str, Any]:
    legacy_vacuum_identity = "periodic_gap" not in settings
    periodic_gap_value = settings.get(
        "periodic_gap", settings.get("vacuum", settings.get("gap"))
    )
    settings_payload = {
        "alpha": np.float64(settings["alpha"]),
        "gap_A": np.float64(settings["gap"]),
        ("vacuum_A" if legacy_vacuum_identity else "periodic_gap_A"): np.float64(periodic_gap_value),
        "translation_fractional_B": tuple(np.float64(value) for value in settings["translation"]),
    }
    if len(settings_payload["translation_fractional_B"]) != 2:
        raise ValueError("Interface identity translation must contain two fractions.")
    finite_settings = (
        settings_payload["alpha"],
        settings_payload["gap_A"],
        settings_payload[
            "vacuum_A" if legacy_vacuum_identity else "periodic_gap_A"
        ],
        *settings_payload["translation_fractional_B"],
    )
    if not np.all(np.isfinite(finite_settings)):
        raise ValueError("Interface identity construction settings must be finite.")
    if not 0.0 <= settings_payload["alpha"] <= 1.0:
        raise ValueError("Interface identity alpha must be in [0, 1].")
    if settings_payload["gap_A"] < 0.0 or settings_payload[
        "vacuum_A" if legacy_vacuum_identity else "periodic_gap_A"
    ] < 0.0:
        raise ValueError("Interface identity contact gaps must be nonnegative.")
    if any(not 0.0 <= value < 1.0 for value in settings_payload["translation_fractional_B"]):
        raise ValueError("Interface identity translation must be normalized to [0, 1).")
    return settings_payload


def _interface_identity_strain(strain: Mapping[str, Any]) -> dict[str, Any]:
    strain_payload = {
        "model_id": str(strain["strain_model_uid"]),
        "F_tot": _finite_identity_array("strain.F_tot", strain["F_tot"], (3, 3)),
        "F_A": _finite_identity_array("strain.F_A", strain["F_A"], (3, 3)),
        "F_B": _finite_identity_array("strain.F_B", strain["F_B"], (3, 3)),
        "E_A_rms": np.float64(strain["E_A_rms"]),
        "E_B_rms": np.float64(strain["E_B_rms"]),
    }
    if not np.all(np.isfinite((strain_payload["E_A_rms"], strain_payload["E_B_rms"]))):
        raise ValueError("Interface identity strain diagnostics must be finite.")
    if not strain_payload["model_id"]:
        raise ValueError("Interface identity strain model ID must be nonempty.")
    return strain_payload


def _interface_membership(
    side_a_indices: Any, side_b_indices: Any, atom_count: int,
) -> tuple[np.ndarray, np.ndarray]:
    a_indices = np.asarray(side_a_indices)
    b_indices = np.asarray(side_b_indices)
    if a_indices.ndim != 1 or b_indices.ndim != 1 or a_indices.dtype.kind not in "iu" or b_indices.dtype.kind not in "iu":
        raise TypeError("Interface identity side membership must be integer vectors.")
    for name, value in (("side_a_indices", a_indices), ("side_b_indices", b_indices)):
        if value.dtype.kind == "u" and np.any(value > np.iinfo(np.int64).max):
            raise ValueError(f"Interface identity {name} exceeds signed int64 range.")
        if value.dtype.kind == "i" and value.dtype.itemsize > 8:
            if np.any(value < np.iinfo(np.int64).min) or np.any(value > np.iinfo(np.int64).max):
                raise ValueError(f"Interface identity {name} exceeds signed int64 range.")
    a_indices = np.asarray(a_indices, dtype=np.int64)
    b_indices = np.asarray(b_indices, dtype=np.int64)
    if (
        len(set(a_indices.tolist()) & set(b_indices.tolist()))
        or sorted(np.concatenate((a_indices, b_indices)).tolist()) != list(range(atom_count))
    ):
        raise ValueError("Interface identity side membership must exhaustively partition atoms.")
    return a_indices, b_indices


def _interface_accounting_values(
    deformation_accounting: Mapping[str, Any], *, as_lists: bool,
) -> dict[str, Any]:
    """Project the two explicit slab maps for comparison with ASE metadata."""
    def matrix(value: Any) -> Any:
        array = np.asarray(value, dtype=np.float64)
        return array.tolist() if as_lists else array

    return {
        "policy": str(deformation_accounting["policy"]),
        "version": int(deformation_accounting["version"]),
        **{
            side: {
                field: matrix(deformation_accounting[side][field])
                for field in ("F_construction_slab", "F_interface_slab", "F_total_slab")
            }
            for side in ("lower", "upper")
        },
    }


def _interface_identity_envelope(
    *,
    candidate_id: str,
    surface_a_id: str,
    surface_b_id: str,
    settings: Mapping[str, Any],
    supercell_a: Any,
    supercell_b: Any,
    rotation_a: Any,
    rotation_b: Any,
    atoms: Any,
    side_a_indices: Any,
    side_b_indices: Any,
    strain: Mapping[str, Any],
    deformation_accounting: Mapping[str, Any] | None,
    relaxation_deformation: Mapping[str, Any] | None = None,
    relaxation_evidence: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Return the exact Interface v1 scientific identity envelope.

    Owner payload fields (canonical encoder v2, ``SCIENTIFIC_IDENTITY``):

    * ``candidate_id``, ``surface_a_id``, ``surface_b_id``: exact ordered source
      identities (UTF-8 strings); occurrence/search rank is not identity-bearing.
    * ``settings``: effective alpha (unitless), both contact gaps (Å), and the
      wrapped two-coordinate fractional B registry tuple.
    * ``correspondence.supercell_a/b``: signed int64 (2,2) coupled integer maps;
      ``rotation_a_cartesian/b_cartesian`` are float64 (3,3) Cartesian gauges.
    * ``geometry.atomic_numbers``: int64 (N,), ``cartesian_positions_A``:
      float64 (N,3, ASE Cartesian row positions), ``cell_ASE_rows_A``: float64
      (3,3), and ``pbc``: bool (3,).
    * ``membership.side_a_indices/side_b_indices``: exhaustive ordered int64
      vectors, referring to A/lower and B/upper respectively.
    * ``strain.model_id``: exact model identity; ``F_tot/F_A/F_B``: float64
      (3,3) Cartesian maps; ``E_A_rms/E_B_rms``: dimensionless scalars.
    * ``deformation_accounting.policy/version`` and ``lower/upper`` with
      float64 (3,3) ``F_construction_slab``, ``F_interface_slab``, and
      ``F_total_slab`` maps; lower is A and upper is B, or explicit None.
    * Built states record ``built`` and ``candidate.build``. A relaxation
      deformation selects ``relaxed`` and ``interface.relax`` instead.

    ASE snapshots support only the required ``numbers`` (int64, N,), ``positions``
    (float64, N x 3, Å) arrays, no constraints, finite fully periodic geometry,
    and finite JSON-like metadata for deformation, construction and
    relaxation. Slab accounting must agree with the explicit deformation.
    ``Atoms.info`` values are not independently hashed: construction settings,
    strain, correspondence and physical deformation are represented explicitly
    above. Candidate occurrence/search evidence is provenance, not scientific
    geometry identity.
    Extra arrays/constraints/unknown info keys are rejected rather than dropped;
    live calculators are never retained.
    """
    normalized_info = _interface_atom_info(atoms)
    construction_info = normalized_info.get("calm:interface_construction")
    if construction_info is not None:
        _validate_construction_types(atoms.info["calm:interface_construction"])

    expected_accounting = None
    if "calm:slab_deformation_accounting" in atoms.info:
        if deformation_accounting is None:
            raise ValueError(
                "ASE deformation metadata is present but Interface identity has no deformation state."
            )
        actual_accounting = normalized_info["calm:slab_deformation_accounting"]
        expected_accounting = _identity_json_tree(
            _interface_accounting_values(deformation_accounting, as_lists=False)
        )
        _validate_identity_accounting(
            atoms.info["calm:slab_deformation_accounting"],
            name="Atoms.info.calm:slab_deformation_accounting",
        )
        if actual_accounting != expected_accounting:
            raise ValueError("ASE deformation metadata disagrees with Interface identity state.")

    if construction_info is not None:
        _validate_contact_metadata(construction_info, settings)
        _validate_construction_settings(construction_info, settings)
        _validate_construction_correspondence(
            construction_info, candidate_id=candidate_id, supercell_a=supercell_a,
            supercell_b=supercell_b, rotation_a=rotation_a, rotation_b=rotation_b,
        )
        _validate_construction_strain(construction_info, settings, strain)
        if deformation_accounting is not None and expected_accounting is None:
            expected_accounting = _interface_accounting_values(deformation_accounting, as_lists=True)
        if construction_info.get("deformation_accounting") != expected_accounting:
            raise ValueError("ASE construction deformation evidence disagrees with Interface identity state.")

    if not all(isinstance(value, str) and value for value in (candidate_id, surface_a_id, surface_b_id)):
        raise ValueError("Interface identity source IDs must be nonempty strings.")
    settings_payload = _interface_identity_settings(settings)
    strain_payload = _interface_identity_strain(strain)
    a_indices, b_indices = _interface_membership(side_a_indices, side_b_indices, len(atoms))
    if deformation_accounting is not None:
        _validate_identity_accounting(deformation_accounting, name="Interface deformation_accounting")
    payload = {
        "candidate_id": candidate_id,
        "surface_a_id": surface_a_id,
        "surface_b_id": surface_b_id,
        "stage": "relaxed" if relaxation_deformation is not None else "built",
        "operation": "interface.relax" if relaxation_deformation is not None else "candidate.build",
        "settings": settings_payload,
        "correspondence": {
            "supercell_a": _exact_identity_map("supercell_a", supercell_a),
            "supercell_b": _exact_identity_map("supercell_b", supercell_b),
            "rotation_a_cartesian": _finite_identity_array("rotation_a", rotation_a, (3, 3)),
            "rotation_b_cartesian": _finite_identity_array("rotation_b", rotation_b, (3, 3)),
        },
        "geometry": {
            "atomic_numbers": np.asarray(atoms.numbers, dtype=np.int64),
            "cartesian_positions_A": _finite_identity_array("positions", atoms.positions, (len(atoms), 3)),
            "cell_ASE_rows_A": _finite_identity_array("ASE cell", atoms.cell.array, (3, 3)),
            "pbc": np.asarray(atoms.pbc, dtype=np.bool_),
        },
        "membership": {"side_a_indices": a_indices, "side_b_indices": b_indices},
        "strain": strain_payload,
        "deformation_accounting": (
            None if deformation_accounting is None else {
                "policy": str(deformation_accounting["policy"]),
                "version": int(deformation_accounting["version"]),
                **{
                    side: {
                        field: _finite_identity_array(f"{side}.{field}", deformation_accounting[side][field], (3, 3))
                        for field in ("F_construction_slab", "F_interface_slab", "F_total_slab")
                    }
                    for side in ("lower", "upper")
                },
            }
        ),
        **(
            {"relaxation_deformation": dict(relaxation_deformation)}
            if relaxation_deformation is not None
            else {}
        ),
        **(
            {"relaxation_evidence": dict(relaxation_evidence)}
            if relaxation_evidence is not None
            else {}
        ),
    }
    return {
        "schema": "calm.scientific_snapshot",
        "version": 1,
        "kind": "interface",
        "payload": payload,
    }


class Interface(Plottable, ObservableInput):
    """Immutable atomistic interface state from one exact candidate recipe."""

    __slots__ = (
        "_candidate", "_atoms", "_settings", "_side_a_indices", "_side_b_indices",
        "_strain_state", "_scientific_id", "_formula", "_area_A2", "_cell_columns",
        "_lower_indices", "_upper_indices", "_slab_a", "_slab_b", "_legacy_atoms",
        "_legacy_strain", "_legacy_build_config", "_prototype", "_legacy_prototype_uid",
        "_legacy_strained_uid", "_stage", "_history", "_sealed",
    )

    def __init__(self, *_: Any, **__: Any) -> None:
        raise TypeError("Interface values are created by InterfaceCandidate.build().")

    __match_args__ = ()

    @classmethod
    def _from_built(
        cls,
        *,
        candidate: InterfaceCandidate,
        atoms: Any,
        settings: Any,
        side_a_indices: Any,
        side_b_indices: Any,
        strain_state: Mapping[str, Any],
        scientific_id: str,
        slab_a: Any = None,
        slab_b: Any = None,
        legacy_strain: Any = None,
        legacy_build_config: Any = None,
        prototype: Any = None,
        prototype_uid: str | None = None,
        strained_uid: str | None = None,
        stage: str = "built",
        history: tuple[Mapping[str, Any], ...] = (),
    ) -> "Interface":
        from ase import Atoms as ASEAtoms
        from calm.structure.validation import validate_atoms

        if not isinstance(candidate, InterfaceCandidate):
            raise TypeError("candidate must be an InterfaceCandidate.")
        if not isinstance(atoms, ASEAtoms):
            raise TypeError("Built interface geometry must be ASE Atoms.")
        validate_atoms(atoms, expected_pbc=(True, True, True))
        if len(atoms) != candidate.n_atoms_estimate:
            raise ValueError(
                f"Constructed atom count {len(atoms)} disagrees with candidate estimate "
                f"{candidate.n_atoms_estimate}."
            )
        a_index = np.asarray(side_a_indices, dtype=np.int64).copy()
        b_index = np.asarray(side_b_indices, dtype=np.int64).copy()
        if (
            a_index.ndim != 1
            or b_index.ndim != 1
            or len(set(a_index.tolist()) & set(b_index.tolist())) != 0
            or sorted(np.concatenate((a_index, b_index)).tolist()) != list(range(len(atoms)))
        ):
            raise ValueError("Interface side indices must exhaustively partition its atoms.")
        a_index.setflags(write=False)
        b_index.setflags(write=False)
        owned = atoms.copy()
        owned.info = deepcopy(atoms.info)
        owned.calc = None
        for source, indices, map_2d, side_name in (
            (candidate._slab_a_atoms, a_index, candidate._map_a, "A"),
            (candidate._slab_b_atoms, b_index, candidate._map_b, "B"),
        ):
            expected_count = len(source) * abs(_determinant_2d(map_2d))
            if len(indices) != expected_count:
                raise ValueError(
                    f"Constructed {side_name}-side count differs from exact recipe."
                )
            actual_composition = np.bincount(owned.numbers[indices], minlength=119)
            source_composition = np.bincount(source.numbers, minlength=119)
            if not np.array_equal(
                actual_composition,
                source_composition * abs(_determinant_2d(map_2d)),
            ):
                raise ValueError(
                    f"Constructed {side_name}-side composition differs from exact recipe."
                )
        cross = np.cross(owned.cell.array[0], owned.cell.array[1])
        area = float(np.linalg.norm(cross))
        if not np.isfinite(area) or area <= 0.0:
            raise ValueError("Interface in-plane area must be finite and positive.")
        formula = owned.get_chemical_formula(mode="metal")
        result = object.__new__(cls)
        object.__setattr__(result, "_sealed", False)
        object.__setattr__(result, "_candidate", candidate)
        object.__setattr__(result, "_atoms", owned)
        object.__setattr__(result, "_settings", settings)
        object.__setattr__(result, "_side_a_indices", a_index)
        object.__setattr__(result, "_side_b_indices", b_index)
        object.__setattr__(result, "_lower_indices", a_index)
        object.__setattr__(result, "_upper_indices", b_index)
        def detached_slab(slab: Any) -> Any:
            if slab is None:
                return None
            source_atoms = getattr(slab, "atoms", None)
            if source_atoms is None:
                return deepcopy(slab)
            owned_slab = deepcopy(slab)
            owned_atoms = source_atoms.copy()
            owned_atoms.info = deepcopy(source_atoms.info)
            owned_atoms.calc = None
            owned_slab.atoms = owned_atoms
            return owned_slab

        object.__setattr__(result, "_slab_a", detached_slab(slab_a))
        object.__setattr__(result, "_slab_b", detached_slab(slab_b))
        legacy_owned = owned.copy()
        legacy_owned.info = deepcopy(owned.info)
        object.__setattr__(result, "_legacy_atoms", legacy_owned)
        object.__setattr__(result, "_legacy_strain", legacy_strain)
        object.__setattr__(result, "_legacy_build_config", legacy_build_config)
        object.__setattr__(result, "_prototype", deepcopy(prototype))
        object.__setattr__(result, "_legacy_prototype_uid", prototype_uid)
        object.__setattr__(result, "_legacy_strained_uid", strained_uid)
        object.__setattr__(result, "_stage", str(stage))
        object.__setattr__(
            result,
            "_history",
            tuple(_thaw_history_value(row) for row in history),
        )
        frozen_strain = {}
        for name, value in strain_state.items():
            if isinstance(value, np.ndarray):
                item = value.copy()
                item.setflags(write=False)
                frozen_strain[name] = item
            else:
                frozen_strain[name] = value
        frozen_strain.setdefault("prototype_uid", candidate.prototype_group_key)
        object.__setattr__(result, "_strain_state", frozen_strain)
        object.__setattr__(result, "_scientific_id", str(scientific_id))
        object.__setattr__(result, "_formula", str(formula))
        object.__setattr__(result, "_area_A2", area)
        cell_columns = owned.cell.array.T.copy()
        cell_columns.setflags(write=False)
        object.__setattr__(result, "_cell_columns", cell_columns)
        object.__setattr__(result, "_sealed", True)
        return result

    def __setattr__(self, name: str, value: Any) -> None:
        if getattr(self, "_sealed", False):
            raise AttributeError("Interface scientific snapshots are immutable.")
        object.__setattr__(self, name, value)

    def __delattr__(self, name: str) -> None:
        raise AttributeError("Interface scientific snapshots are immutable.")

    @property
    def candidate(self): return self._candidate
    @property
    def build_uid(self) -> str: return self._scientific_id
    @property
    def strained_uid(self) -> str: return self._legacy_strained_uid or self._scientific_id
    @property
    def prototype_uid(self) -> str:
        if self._candidate is None:
            return self._legacy_prototype_uid
        return self._candidate.prototype_group_key
    @property
    def slab_a_uid(self) -> str: return self._candidate.surface_a.scientific_id if self._candidate is not None else self._prototype.slab_a_uid
    @property
    def slab_b_uid(self) -> str: return self._candidate.surface_b.scientific_id if self._candidate is not None else self._prototype.slab_b_uid
    @property
    def miller_a(self) -> tuple[int, int, int]: return self._candidate.miller_a if self._candidate is not None else self._prototype.miller_a
    @property
    def miller_b(self) -> tuple[int, int, int]: return self._candidate.miller_b if self._candidate is not None else self._prototype.miller_b
    @property
    def atoms(self):
        return self._legacy_atoms if self._prototype is not None else self.to_ase()
    @property
    def lower_indices(self) -> np.ndarray: return self.side_a_indices
    @property
    def upper_indices(self) -> np.ndarray: return self.side_b_indices
    @property
    def surface_a(self): return self._candidate.surface_a if self._candidate is not None else None
    @property
    def surface_b(self): return self._candidate.surface_b if self._candidate is not None else None
    @property
    def settings(self):
        from calm.interface.settings import BuildSettings
        if self._settings is None:
            raise AttributeError("Legacy interface state has no standalone BuildSettings snapshot.")
        return BuildSettings(**self._settings.to_dict())
    @property
    def alpha(self) -> float: return float(self._settings.alpha) if self._settings is not None else float(self._legacy_strain.alpha)
    @property
    def gap(self) -> float: return float(self._settings.gap) if self._settings is not None else float(self._legacy_build_config.z_padding)
    @property
    def periodic_gap(self) -> float: return float(self._settings.periodic_gap) if self._settings is not None else float(self._legacy_build_config.periodic_gap if self._legacy_build_config.periodic_gap is not None else self._legacy_build_config.z_padding)
    @property
    def translation(self) -> tuple[float, float]: return tuple(float(x) for x in self._settings.translation) if self._settings is not None else tuple(self._legacy_build_config.translation_frac)
    @property
    def n_atoms(self) -> int: return len(self._atoms)
    @property
    def formula(self) -> str: return self._formula
    @property
    def area(self) -> float:
        if self._prototype is not None:
            return _LiveCallableArea(self)
        else:
            area = self._area_A2
        return _CallableArea(area)
    @property
    def area_A2(self) -> float:
        if self._prototype is not None:
            cell = self.atoms.cell.array
            return float(np.linalg.norm(np.cross(cell[0], cell[1])))
        return self._area_A2
    @property
    def cell(self) -> np.ndarray: return self._cell_columns.copy()
    @property
    def side_a_indices(self) -> np.ndarray: return self._side_a_indices.copy()
    @property
    def side_b_indices(self) -> np.ndarray: return self._side_b_indices.copy()
    @property
    def strain_state(self) -> dict[str, Any]:
        if self._candidate is None:
            return self._legacy_strain
        return {key: (value.copy() if isinstance(value, np.ndarray) else value) for key, value in self._strain_state.items()}
    @property
    def stage(self) -> str: return self._stage

    def characterize(self) -> dict[str, Any]:
        """Return actual periodic geometry, side compositions and ordered contacts.

        Gaps, fractional registry and strains describe construction, including
        on relaxed structures. The area and cell height use the current cell.
        """
        from calm.structure.descriptors import interface_data

        a, b = self.surface_a, self.surface_b
        if a is None or b is None:
            raise ValueError("Characterization requires the ordered source surfaces.")
        return interface_data(
            self._atoms, self.stage, self.settings.to_dict(), self._strain_state,
            self._side_a_indices, self._side_b_indices, a.termination_top,
            b.termination_bottom, b.termination_top, a.termination_bottom,
        )

    @property
    def history(self) -> tuple[dict[str, Any], ...]:
        if self._candidate is None:
            return ()
        history = self._history or (
            {
                "operation": "candidate.build",
                "candidate_id": self.candidate.scientific_id,
                "settings": _thaw_history_value(self.settings.to_dict()),
            },
        )
        return tuple(_freeze_history_value(row) for row in history)
    @property
    def scientific_id(self) -> str: return self._scientific_id
    @property
    def uid(self) -> str: return self._scientific_id
    @property
    def slab_a(self): return deepcopy(self._slab_a)
    @property
    def slab_b(self): return deepcopy(self._slab_b)
    @property
    def prototype(self): return self._prototype if self._candidate is None else self.candidate.group_prototype
    @property
    def build_config(self): return self._legacy_build_config
    def to_ase(self):
        source = self._legacy_atoms if self._prototype is not None else self._atoms
        atoms = source.copy()
        atoms.info = deepcopy(source.info)
        atoms.calc = None
        return atoms

    @classmethod
    def _from_legacy_build(
        cls,
        *,
        prototype,
        prototype_uid,
        strained_uid,
        strain_state,
        build_config,
        atoms,
        lower_indices,
        upper_indices,
    ):
        result = object.__new__(cls)
        object.__setattr__(result, "_sealed", False)
        object.__setattr__(result, "_candidate", None)
        try:
            detached_atoms = atoms.copy()
        except AttributeError:
            detached_atoms = atoms
        object.__setattr__(result, "_atoms", detached_atoms)
        if hasattr(detached_atoms, "info"):
            detached_atoms.info = deepcopy(detached_atoms.info)
        object.__setattr__(result, "_legacy_atoms", detached_atoms)
        object.__setattr__(result, "_settings", None)
        object.__setattr__(result, "_legacy_strain", strain_state)
        object.__setattr__(result, "_legacy_build_config", build_config)
        object.__setattr__(result, "_prototype", deepcopy(prototype))
        object.__setattr__(result, "_legacy_prototype_uid", prototype_uid)
        object.__setattr__(result, "_legacy_strained_uid", strained_uid)
        lower = np.asarray(lower_indices, dtype=np.int64).copy()
        upper = np.asarray(upper_indices, dtype=np.int64).copy()
        lower.setflags(write=False)
        upper.setflags(write=False)
        object.__setattr__(result, "_side_a_indices", lower)
        object.__setattr__(result, "_side_b_indices", upper)
        object.__setattr__(result, "_lower_indices", lower)
        object.__setattr__(result, "_upper_indices", upper)
        object.__setattr__(result, "_slab_a", result._prototype.slab_a)
        object.__setattr__(result, "_slab_b", result._prototype.slab_b)
        object.__setattr__(result, "_strain_state", strain_state)
        object.__setattr__(result, "_scientific_id", atoms.info.get("calm:build_uid", "legacy-build"))
        if hasattr(atoms, "get_chemical_formula"):
            formula = atoms.get_chemical_formula(mode="metal")
        else:
            formula = ""
        object.__setattr__(result, "_formula", formula)
        if hasattr(atoms, "cell") and hasattr(atoms.cell, "array"):
            area = float(np.linalg.norm(np.cross(atoms.cell.array[0], atoms.cell.array[1])))
            cell = atoms.cell.array.T.copy()
        else:
            area = 0.0
            cell = np.zeros((3, 3), dtype=float)
        object.__setattr__(result, "_area_A2", area)
        object.__setattr__(result, "_stage", "built")
        object.__setattr__(result, "_history", ())
        cell.setflags(write=False)
        object.__setattr__(result, "_cell_columns", cell)
        object.__setattr__(result, "_sealed", True)
        return result

    def __repr__(self) -> str:
        lineage = self.candidate.scientific_id if self._candidate is not None else self._prototype.prototype_uid
        stage = getattr(self, "_stage", "built")
        return f"Interface(stage={stage!r}, formula={self.formula!r}, atoms={self.n_atoms}, area_A2={self.area_A2:.6g}, alpha={self.alpha:g}, candidate_id={lineage!r})"

    __str__ = __repr__

    def to_dict(self) -> dict[str, Any]:
        if self._candidate is None:
            return {"uid": self.uid, "prototype_uid": self.prototype.prototype_uid, "build_uid": self.uid}
        return {
            "scientific_id": self.scientific_id,
            "candidate_id": self.candidate.scientific_id,
            "occurrence_id": self.candidate.occurrence_id,
            "settings": self.settings.to_dict(),
            "formula": self.formula,
            "n_atoms": self.n_atoms,
            "area_A2": self.area_A2,
            "cell_columns_A": self.cell.tolist(),
            "side_a_indices": self.side_a_indices.tolist(),
            "side_b_indices": self.side_b_indices.tolist(),
            "strain_state": {
                key: value.tolist() if isinstance(value, np.ndarray) else value
                for key, value in self.strain_state.items()
            },
        }
