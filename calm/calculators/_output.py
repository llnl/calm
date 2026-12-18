"""Numeric contracts for values returned by ASE calculations."""

from __future__ import annotations

from typing import Any

import numpy as np


def real_array(value: Any, shapes: tuple[tuple[int, ...], ...]) -> np.ndarray:
    """Check the *original* shape and dtype before applying numeric coercion."""
    if np.ma.is_masked(value):
        raise ValueError("Expected real numeric output without masked values.")
    array = np.asarray(value)
    if array.shape not in shapes or array.dtype.kind not in "iuf":
        raise ValueError(
            f"Expected real numeric shape in {shapes}, got {array.shape} ({array.dtype})."
        )
    with np.errstate(over="raise", invalid="raise"):
        return array.astype(np.float64, copy=True)


def scalar_energy_eV(
    value: Any, *, nonfinite_message: str = "Calculator returned a non-finite energy.",
) -> float:
    """Require one finite real scalar without accepting bool, text or vectors."""
    result = float(real_array(value, ((),)))
    if not np.isfinite(result):
        raise ValueError(nonfinite_message)
    return result
