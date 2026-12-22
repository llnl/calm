"""Pure filters and table projection for an in-memory candidate collection."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from numbers import Integral, Real
from typing import Any, TypeVar

import numpy as np

_Candidate = TypeVar("_Candidate")

_CANDIDATE_NUMERIC_FILTERS = {
    "score",
    "k_a",
    "k_b",
    "rank",
    "n_atoms",
    "n_atoms_estimate",
    "max_principal_strain",
    "strain_norm",
    "d_cell",
    "d_area",
    "d_shape",
    "d_size",
    "rel_da",
    "rel_db",
    "d_gamma_deg",
}
_MAPS = {"supercell_a", "supercell_b"}
_MILLER_FILTERS = {"miller_a", "miller_b"}
_BOOLEAN_FILTERS = {"buildable", "is_pareto"}
_STRING_FILTERS = {
    "scientific_id",
    "occurrence_id",
    "prototype_group_key",
    "termination_top_a",
    "termination_bottom_b",
}
_ALLOWED_FILTERS = (
    _CANDIDATE_NUMERIC_FILTERS | _MILLER_FILTERS | _BOOLEAN_FILTERS | _STRING_FILTERS | _MAPS
)


def strain_norm(principal_strains: Sequence[float] | np.ndarray) -> float:
    """Return the dimensionless Euclidean norm with identical rounding in all views."""
    return float(np.linalg.norm(principal_strains))


def select_candidates(
    candidates: Sequence[_Candidate], filters: Mapping[str, Any]
) -> tuple[_Candidate, ...]:
    """Select current occurrences in input order without creating new evidence."""
    unknown = set(filters) - _ALLOWED_FILTERS
    if unknown:
        raise ValueError(f"Unknown candidate filter(s): {', '.join(sorted(unknown))}.")
    if "n_atoms" in filters and "n_atoms_estimate" in filters:
        raise ValueError("Specify the atom count only once, using n_atoms.")
    predicates = {
        name: _candidate_filter_predicate(name, value)
        for name, value in filters.items()
    }
    return tuple(
        candidate
        for candidate in candidates
        if all(
            predicate(_candidate_filter_value(candidate, name))
            for name, predicate in predicates.items()
        )
    )


def _candidate_filter_value(candidate: Any, name: str) -> Any:
    if name == "termination_top_a":
        return candidate.surface_a.termination_top
    if name == "termination_bottom_b":
        return candidate.surface_b.termination_bottom
    return getattr(candidate, name)


def exact_map(value: Any) -> tuple[tuple[int, ...], ...]:
    """Check signed correspondence entries before array coercion can hide booleans."""
    import numpy as np

    raw = np.asarray(value, dtype=object)
    if raw.shape != (2, 2) or any(not isinstance(v, Integral) or isinstance(v, bool) for v in raw.flat):
        raise ValueError("Use a 2x2 supercell map of exact integers.")
    return tuple(tuple(int(v) for v in row) for row in raw)


def _candidate_filter_predicate(name: str, expected: Any):
    if name in _MAPS:
        matrix = exact_map(expected)
        return lambda value: tuple(map(tuple, value)) == matrix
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
                    raise TypeError(
                        f"Numeric bounds for {name!r} must be finite numbers or None."
                    )
            if lower is not None and upper is not None and lower > upper:
                raise ValueError(f"Numeric range for {name!r} is inverted.")
            return lambda value: (
                (lower is None or value >= lower) and (upper is None or value <= upper)
            )
        if (
            isinstance(expected, bool)
            or not isinstance(expected, Real)
            or not math.isfinite(float(expected))
        ):
            raise TypeError(
                f"Filter {name!r} requires a finite number or inclusive range."
            )
        return lambda value: value == expected
    if name in _MILLER_FILTERS:
        if (
            not isinstance(expected, (tuple, list))
            or len(expected) != 3
            or any(
                isinstance(value, bool) or not isinstance(value, Integral)
                for value in expected
            )
        ):
            raise TypeError(f"{name} must be an exact Miller triple.")
        selector = tuple(int(value) for value in expected)
        return lambda value: tuple(value) == selector
    if name in _BOOLEAN_FILTERS and not isinstance(expected, bool):
        raise TypeError(f"Filter {name!r} requires bool.")
    if name in _STRING_FILTERS and not isinstance(expected, str):
        raise TypeError(f"Filter {name!r} requires str.")
    return lambda value: value == expected


def table_rows(
    candidates: Sequence[Any],
    selection_evidence: Mapping[str, Any] | None,
) -> list[dict[str, Any]]:
    """Project ordered occurrences and optional selection evidence for display."""
    rows = []
    for candidate in candidates:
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
            "n_atoms_estimate": candidate.n_atoms,
        }
        if selection_evidence is not None:
            row["selection_scope"] = selection_evidence["scope"]
            row["selection_population_id"] = selection_evidence["population_id"]
            row["selection_population_size"] = selection_evidence["population_size"]
            row["selection_policy"] = selection_evidence["policy"]
            row["selection_policy_version"] = selection_evidence["version"]
        rows.append(row)
    return rows


def csv_fields(rows: Sequence[Mapping[str, Any]]) -> list[str]:
    """Keep the full legacy header for an empty candidate table."""
    return (
        list(rows[0])
        if rows
        else [
            "scientific_id",
            "occurrence_id",
            "prototype_group_key",
            "rank",
            "score",
            "is_pareto",
            "buildable",
            "miller_a",
            "miller_b",
            "termination_top_a",
            "termination_bottom_b",
            "d_cell",
            "d_area",
            "d_shape",
            "d_size",
            "rel_da",
            "rel_db",
            "d_gamma_deg",
            "max_principal_strain",
            "strain_norm",
            "n_atoms_estimate",
            "selection_scope",
            "selection_population_id",
            "selection_population_size",
            "selection_policy",
            "selection_policy_version",
        ]
    )


def csv_row(row: Mapping[str, Any]) -> dict[str, Any]:
    return {
        key: ",".join(str(item) for item in value)
        if isinstance(value, tuple)
        else value
        for key, value in row.items()
    }
