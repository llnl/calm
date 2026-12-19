"""Plan finite cuts by their Cartesian atom span before adding vacuum."""

from __future__ import annotations

from dataclasses import dataclass, replace
from math import ceil, gcd, isfinite
from numbers import Integral
from typing import Iterable

import numpy as np

from calm.slab.oriented._lattice import _check_signed_range

SLAB_TARGET_WIDTH_POLICY = "minimum_cartesian_atom_span"
SLAB_TARGET_WIDTH_POLICY_VERSION = 1
_WIDTH_TOLERANCE_A = 1e-4
_MAX_WIDTH_LAYERS = 10


class SlabThicknessLimitError(ValueError):
    """A requested slab exceeds a declared size limit."""


def _positive_integer(name: str, value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, Integral):
        raise TypeError(f"{name} must be an integer.")
    result = int(value)
    if result < 1:
        raise ValueError(f"{name} must be at least 1.")
    return result


def _finite_positive(name: str, value: object) -> float:
    result = float(value)
    if not isfinite(result) or result <= 0.0:
        raise ValueError(f"{name} must be finite and positive.")
    return result


def _finite_nonnegative(name: str, value: object) -> float:
    result = float(value)
    if not isfinite(result) or result < 0.0:
        raise ValueError(f"{name} must be finite and nonnegative.")
    return result


def reduce_miller_index(hkl: Iterable[object]) -> tuple[int, int, int]:
    values = tuple(hkl)
    if len(values) != 3:
        raise ValueError("hkl must contain exactly three Miller indices.")
    if any(
        isinstance(value, bool) or not isinstance(value, Integral) for value in values
    ):
        raise TypeError("hkl must contain exact integers.")
    h, k, miller_l = (int(value) for value in values)
    if (h, k, miller_l) == (0, 0, 0):
        raise ValueError("hkl=(0, 0, 0) is invalid.")
    divisor = gcd(gcd(abs(h), abs(k)), abs(miller_l)) or 1
    reduced = (h // divisor, k // divisor, miller_l // divisor)
    _check_signed_range("Reduced hkl", reduced)
    for value in reduced:
        if value:
            if value < 0:
                reduced = tuple(-item for item in reduced)
            break
    return reduced


def interplanar_spacing_A(
    cell_rows_A: object,
    hkl: Iterable[object],
) -> float:
    """Return crystallographic ``d_hkl`` for an ASE-style row lattice."""

    cell = np.asarray(cell_rows_A, dtype=float)
    if cell.shape != (3, 3):
        raise ValueError(f"cell_rows_A must have shape (3, 3); got {cell.shape}.")
    if not np.all(np.isfinite(cell)):
        raise ValueError("cell_rows_A must contain only finite values.")
    hkl_reduced = np.asarray(reduce_miller_index(hkl), dtype=float)
    try:
        # ASE stores direct lattice vectors as rows.  The reciprocal normal
        # column therefore solves A g = h, so g = A^{-1} h.
        normal = np.linalg.solve(cell, hkl_reduced)
    except np.linalg.LinAlgError as exc:
        raise ValueError("cell_rows_A must be nonsingular.") from exc
    normal_norm = float(np.linalg.norm(normal))
    if not isfinite(normal_norm) or normal_norm <= 0.0:
        raise ValueError("The reciprocal surface normal must be finite and nonzero.")
    spacing = 1.0 / normal_norm
    if not isfinite(spacing) or spacing <= 0.0:
        raise ValueError("The interplanar spacing must be finite and positive.")
    return spacing


@dataclass(frozen=True)
class TargetWidthLayerPlan:
    """Deterministic reciprocal-lattice estimate for target-width construction."""

    policy: str
    policy_version: int
    hkl_reduced: tuple[int, int, int]
    interplanar_spacing_A: float
    target_width_A: float
    width_tolerance_A: float
    required_layers: int
    max_n_layers: int
    nominal_plane_span_A: float


def target_width_policy_metadata() -> dict[str, object]:
    """Return identity/provenance metadata for the target-width rule."""

    return {
        "target_width_policy": SLAB_TARGET_WIDTH_POLICY,
        "target_width_policy_version": SLAB_TARGET_WIDTH_POLICY_VERSION,
    }


def _conventional_floor(target: float, tolerance: float, spacing: float, cap: int) -> int:
    """Initial count for the shared width policy, before enforcing its cap."""
    estimate = max(target - tolerance, 0.0) / spacing
    if not isfinite(estimate):
        raise SlabThicknessLimitError(f"target_width exceeds max_n_layers={cap}.")
    return max(1, ceil(estimate) + 1)


def plan_target_width_layers(
    cell_rows_A: object,
    hkl: Iterable[object],
    *,
    target_width_A: object,
    width_tolerance_A: object,
    max_n_layers: object,
) -> TargetWidthLayerPlan:
    """Return the minimal initial layer estimate under the declared tolerance.

    The reciprocal-lattice estimate treats ``n`` stacking planes as having a
    nominal endpoint-to-endpoint span ``(n - 1) d_hkl``.  The tolerance permits
    an undershoot no larger than ``width_tolerance_A``.  The final atomistic
    span is checked independently after construction.
    """

    target = _finite_positive("target_width_A", target_width_A)
    tolerance = _finite_nonnegative("width_tolerance_A", width_tolerance_A)
    cap = _positive_integer("max_n_layers", max_n_layers)
    hkl_reduced = reduce_miller_index(hkl)
    spacing = interplanar_spacing_A(cell_rows_A, hkl_reduced)
    required = _conventional_floor(target, tolerance, spacing, cap)
    if required > cap:
        raise SlabThicknessLimitError(
            "target_width requires at least "
            f"{required} layers from d_hkl={spacing:.12g} angstrom, but "
            f"max_n_layers={cap}."
        )
    return TargetWidthLayerPlan(
        policy=SLAB_TARGET_WIDTH_POLICY,
        policy_version=SLAB_TARGET_WIDTH_POLICY_VERSION,
        hkl_reduced=hkl_reduced,
        interplanar_spacing_A=spacing,
        target_width_A=target,
        width_tolerance_A=tolerance,
        required_layers=required,
        max_n_layers=cap,
        nominal_plane_span_A=float((required - 1) * spacing),
    )


def target_width_is_satisfied(
    actual_atom_span_A: object,
    *,
    target_width_A: object,
    width_tolerance_A: object,
) -> bool:
    """Return whether the measured Cartesian atom span meets the request."""

    actual = _finite_nonnegative("actual_atom_span_A", actual_atom_span_A)
    target = _finite_positive("target_width_A", target_width_A)
    tolerance = _finite_nonnegative("width_tolerance_A", width_tolerance_A)
    return actual + tolerance >= target


@dataclass(frozen=True)
class _CutSize:
    layers: int
    span_A: float
    atom_count: int
    overshoot_A: float


@dataclass(frozen=True)
class _SlabSizing:
    """Private sizing inputs. The supported width policy keeps a common count."""

    layers: int | None = None
    target_width_A: float | None = None
    width_tolerance_A: float = _WIDTH_TOLERANCE_A
    minimum_layers: int = 1
    max_n_layers: int = _MAX_WIDTH_LAYERS
    exact_closure: bool = False
    max_span_A: float | None = None
    max_atoms: int | None = None

    @classmethod
    def for_target_width(
        cls,
        cell_rows_A: np.ndarray,
        hkl: Iterable[int],
        *,
        target_width_A: float,
        width_tolerance_A: float = _WIDTH_TOLERANCE_A,
        max_n_layers: int = _MAX_WIDTH_LAYERS,
    ) -> _SlabSizing:
        """Preserve the conventional estimate as the version-1 count floor."""
        plan = plan_target_width_layers(
            cell_rows_A,
            hkl,
            target_width_A=target_width_A,
            width_tolerance_A=width_tolerance_A,
            max_n_layers=max_n_layers,
        )
        return cls(
            target_width_A=plan.target_width_A,
            width_tolerance_A=plan.width_tolerance_A,
            minimum_layers=plan.required_layers,
            max_n_layers=plan.max_n_layers,
        )

    def accepts(self, size: _CutSize, measured_A: float, *, shift: int) -> bool:
        """Use the actual span for both limits, including rounding at a tie."""
        if not isfinite(measured_A) or abs(measured_A - size.span_A) > 2e-8:
            raise ValueError("The selected cut disagrees with its planned atom span.")
        if self.max_span_A is not None and measured_A > self.max_span_A:
            raise SlabThicknessLimitError(
                f"Shift {shift} spans {measured_A:.12g} Å, exceeding max_span_A={self.max_span_A}."
            )
        return self.target_width_A is None or target_width_is_satisfied(
            measured_A,
            target_width_A=self.target_width_A,
            width_tolerance_A=self.width_tolerance_A,
        )

    def after_undershoot(self, layers: int) -> _SlabSizing:
        """Advance past a borderline count, retaining every cap and closure rule."""
        return replace(self, minimum_layers=layers + 1)

    def plan(
        self,
        spans_A: dict[int, float],
        *,
        step_A: float,
        atoms_per_step: int,
        normal_order: int | None = None,
    ) -> dict[int, _CutSize]:
        """Resolve all registered shifts before allocating a repeated block.

        For a fixed cut, each additional step adds exactly one primitive
        normal height to the atom span. Only the private exact-closure
        policy rounds a minimum to a multiple of the certified order.
        """
        if (self.layers is None) == (self.target_width_A is None):
            raise ValueError("Supply exactly one of layers or target_width_A.")
        if not spans_A:
            raise ValueError("At least one cut is required.")
        step = _finite_positive("step_A", step_A)
        atoms = _positive_integer("atoms_per_step", atoms_per_step)
        spans = {k: _finite_nonnegative("span_A", w) for k, w in spans_A.items()}
        limit = (
            None
            if self.max_span_A is None
            else _finite_nonnegative("max_span_A", self.max_span_A)
        )
        budget = (
            None
            if self.max_atoms is None
            else _positive_integer("max_atoms", self.max_atoms)
        )
        q = _positive_integer("normal_order", normal_order) if self.exact_closure else 1
        target = self.target_width_A
        if target is None:
            count = _positive_integer("layers", self.layers)
            if count % q:
                lower = count - count % q
                adjacent = (lower, lower + q) if lower else (q,)
                raise ValueError(
                    f"layers={count} must be a multiple of normal order {q}. "
                    f"Adjacent compatible counts are {adjacent}."
                )
            counts = dict.fromkeys(spans, count)
        else:
            target = _finite_positive("target_width_A", target)
            tol = _finite_nonnegative("width_tolerance_A", self.width_tolerance_A)
            cap = _positive_integer("max_n_layers", self.max_n_layers)
            floor = _positive_integer("minimum_layers", self.minimum_layers)
            # The builder rounds scaled positions to 12 decimals. Within
            # that uncertainty, measure the smaller count first. Never
            # extend the tolerance on the final materialized slab.
            uncertainty = _span_roundoff(cap, step)
            counts = {}
            for shift, span in spans.items():
                needed = _minimum_steps(span, step, target, tol + uncertainty)
                count = _closing_count(max(needed, floor), q)
                if count > cap:
                    raise SlabThicknessLimitError(
                        f"Shift {shift} requires {count} steps ({count * atoms} atoms), "
                        f"exceeding max_n_layers={cap}."
                    )
                counts[shift] = count
            if not self.exact_closure:
                counts = dict.fromkeys(spans, max(counts.values()))

        sizes = {}
        for shift, count in counts.items():
            span = spans[shift] + (count - 1) * step
            if limit is not None and span > limit + _span_roundoff(count, step):
                raise SlabThicknessLimitError(
                    f"Shift {shift} needs {count} steps spanning {span:.9g} Å, "
                    f"exceeding max_span_A={limit}."
                )
            if budget is not None and count * atoms > budget:
                raise SlabThicknessLimitError(
                    f"Shift {shift} needs {count} steps ({count * atoms} atoms), "
                    f"exceeding max_atoms={budget}."
                )
            excess = 0.0 if target is None else max(0.0, span - target)
            sizes[shift] = _CutSize(count, span, count * atoms, excess)
        return sizes


def _closing_count(minimum: int, order: int) -> int:
    """Round up in integer arithmetic even for long formal lattice repeats."""
    return ((minimum + order - 1) // order) * order


def _span_roundoff(count: int, step: float) -> float:
    """Allow for both endpoints of the one-step and repeated blocks in Å."""
    return min(2e-8, 2e-12 * count * step)


def _minimum_steps(span: float, step: float, target: float, tolerance: float) -> int:
    """Check the inclusive endpoint directly to avoid a rounded-up quotient."""
    quotient = (target - tolerance - span) / step
    if not isfinite(quotient):
        raise SlabThicknessLimitError(
            "The requested span exceeds the supported step count."
        )
    count = 1 + max(0, ceil(quotient))
    if count > 1 and span + (count - 2) * step + tolerance >= target:
        return count - 1
    if span + (count - 1) * step + tolerance < target:
        return count + 1
    return count


__all__ = [
    "SLAB_TARGET_WIDTH_POLICY",
    "SLAB_TARGET_WIDTH_POLICY_VERSION",
    "SlabThicknessLimitError",
    "TargetWidthLayerPlan",
    "interplanar_spacing_A",
    "plan_target_width_layers",
    "reduce_miller_index",
    "target_width_is_satisfied",
    "target_width_policy_metadata",
]
