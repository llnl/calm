"""Numeric contracts for values returned by ASE calculations."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import numpy as np

from calm.calculators.exceptions import CalculatorExecutionError
from calm.exceptions import CALMError, WorkflowError


@contextmanager
def calculator_execution(
    stage: str, error_type: type[CalculatorExecutionError] = CalculatorExecutionError,
) -> Iterator[None]:
    """Translate provider calls and numeric output conversion at the point of use."""
    try:
        yield
    except CalculatorExecutionError as exc:
        if isinstance(exc, error_type):
            raise
        # An isolated provider may already have translated its own error.
        # Surface calculations must also retain their historical ValueError catch.
        raise error_type(f"{stage}: {exc}") from exc
    except (AssertionError, MemoryError, RecursionError, CALMError, WorkflowError):
        # Never turn an internal defect, resource failure or persistence error
        # into a rejected sample that a scan may skip.
        raise
    except Exception as exc:
        raise error_type(f"{stage}: {type(exc).__name__}: {exc}") from exc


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
