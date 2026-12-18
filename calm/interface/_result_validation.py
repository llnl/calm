"""Primitive checks shared by persisted interface scientific-result records.

Callers own schema versions, field sets, and scientific projections. These
helpers enforce the shared storage shape and normalize accepted scalars and
sequences to JSON-native types.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from math import isfinite
from numbers import Integral, Real
from typing import Any


def _nonempty_string(name: str, value: Any) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise TypeError(f"{name} must be a non-empty, whitespace-trimmed string.")
    return value


def _finite_real(name: str, value: Any, *, nonnegative: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"{name} must be a finite real number.")
    result = float(value)
    if not isfinite(result):
        raise ValueError(f"{name} must be finite.")
    if nonnegative and result < 0.0:
        raise ValueError(f"{name} must be non-negative.")
    return result


def _optional_finite(name: str, value: Any) -> float | None:
    if value is None:
        return None
    return _finite_real(name, value)


def _nonnegative_int(name: str, value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, Integral):
        raise TypeError(f"{name} must be a non-negative integer.")
    result = int(value)
    if result < 0:
        raise ValueError(f"{name} must be a non-negative integer.")
    return result


def _optional_nonnegative_int(name: str, value: Any) -> int | None:
    if value is None:
        return None
    return _nonnegative_int(name, value)


def _require_exact_fields(
    name: str,
    value: Mapping[str, Any],
    fields: frozenset[str],
) -> dict[str, Any]:
    stored = dict(value)
    missing = sorted(fields - stored.keys())
    if missing:
        raise ValueError(
            f"{name} is missing required current field(s): " + ", ".join(missing) + "."
        )
    unsupported = sorted(stored.keys() - fields)
    if unsupported:
        raise ValueError(
            f"{name} contains unsupported or historical field(s): "
            + ", ".join(unsupported)
            + "."
        )
    return stored


def _canonical_json_value(name: str, value: Any) -> Any:
    if value is None or isinstance(value, (str, bool)):
        return value
    if isinstance(value, Integral) and not isinstance(value, bool):
        return int(value)
    if isinstance(value, Real) and not isinstance(value, bool):
        return _finite_real(name, value)
    if isinstance(value, Mapping):
        out: dict[str, Any] = {}
        for key, item in value.items():
            canonical_key = _nonempty_string(f"{name} key", key)
            out[canonical_key] = _canonical_json_value(
                f"{name}.{canonical_key}",
                item,
            )
        return out
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        return [
            _canonical_json_value(f"{name}[{index}]", item)
            for index, item in enumerate(value)
        ]
    raise TypeError(f"{name} must contain only JSON-native values.")
