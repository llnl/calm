"""Standalone calculator-backed strain-partition scans."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from types import MappingProxyType
from typing import Any

import numpy as np

from calm.interface.refinement.contract import (
    canonical_strain_metric,
    select_strain_point,
)
from calm.public.inputs.settings import BuildSettings, StrainPartitionSettings


@dataclass(frozen=True, slots=True)
class StrainPartitionSample:
    """One sampled interface and its raw-energy objective evidence."""

    alpha: float
    interface: Any | None
    status: str
    total_energy_eV: float | None
    area_A2: float | None
    objective_value: float | None
    objective_units: str | None
    _scientific_state: Any = None
    failure: str | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "_scientific_state", _freeze(self._scientific_state))

    @property
    def scientific_state(self) -> Any:
        """Detached immutable deformation evidence for this sampled state."""
        return _freeze(self._scientific_state)


@dataclass(frozen=True, slots=True)
class StrainPartitionScan:
    """Completed or partial standalone scan over strain-partition states."""

    source_interface: Any
    settings: StrainPartitionSettings
    points: tuple[StrainPartitionSample, ...]
    best_point: StrainPartitionSample | None
    calculator: dict[str, Any]
    status: str = "completed"

    def __post_init__(self) -> None:
        object.__setattr__(self, "points", tuple(self.points))
        object.__setattr__(self, "calculator", _freeze(self.calculator))

    @property
    def best_interface(self) -> Any:
        """Interface state associated with the lowest finite objective."""
        return None if self.best_point is None else self.best_point.interface

    @property
    def objective(self) -> str:
        return self.settings.resolve_metric()

    @property
    def samples(self) -> tuple[StrainPartitionSample, ...]:
        """Alias for the ordered sampled points."""
        return self.points

    def __repr__(self) -> str:
        best_alpha = "None" if self.best_point is None else f"{self.best_point.alpha:g}"
        best_value = (
            "None"
            if self.best_point is None
            else f"{self.best_point.objective_value:.8g} {self.best_point.objective_units}"
        )
        return (
            f"StrainPartitionScan(status={self.status!r}, objective={self.objective!r}, "
            f"samples={len(self.points)}, best_alpha={best_alpha}, "
            f"best_value={best_value})"
        )


def _freeze(value: Any) -> Any:
    """Detach trace mappings and arrays into read-only values."""
    from collections.abc import Mapping

    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    if isinstance(value, np.ndarray):
        array = np.ascontiguousarray(value)
        immutable = np.frombuffer(array.tobytes(), dtype=array.dtype).reshape(array.shape)
        immutable.setflags(write=False)
        return immutable.view(_ImmutableArray)
    return value


class _ImmutableArray(np.ndarray):
    """Array view that prevents mutation of its metadata as well as bytes."""

    def __setattr__(self, name: str, value: Any) -> None:
        if name in {"shape", "dtype", "strides", "data"}:
            raise ValueError("Scientific trace arrays are immutable.")
        super().__setattr__(name, value)

    def setflags(self, write: bool | None = None, align: bool | None = None, uic: bool | None = None) -> None:
        if write:
            raise ValueError("Scientific trace arrays are immutable.")
        super().setflags(write=write, align=align, uic=uic)


def scan_strain_partition(
    interface: Any,
    *,
    calculator: Any = None,
    potential: Any = None,
    convention: Any = None,
    settings: StrainPartitionSettings | None = None,
    **controls: Any,
) -> StrainPartitionScan:
    """Evaluate raw potential-energy density over exact geodesic alpha states.

    Each sample rebuilds the selected immutable candidate recipe, retaining the
    input gap, periodic gap, and fractional registry. ``gamma_eV_per_A2`` is blocked
    pending Q03's approved and independently qualified compatible reference
    construction and multiplicity; it is never approximated from raw energy.
    Both source bulks must carry converged, identified optimization evidence from
    the same calculator used by the scan. Failed alpha points are retained with
    available terminal state and diagnostics; they are excluded from selection.
    """
    from calm.calculators.runtime import resolve_calculator
    from calm.interface.model import Interface

    if not isinstance(interface, Interface):
        raise TypeError("interface must be a calm Interface.")
    if interface.candidate is None:
        raise ValueError(
            "Standalone strain scans require a candidate-built Interface with "
            "its exact crystallographic correspondence."
        )
    if interface.stage != "built" or any(
        row.get("operation") == "interface.relax" for row in interface.history
    ):
        raise ValueError(
            "Strain-partition scans reconstruct candidate geometry and do not "
            "accept relaxed or terminal interfaces."
        )
    if settings is not None and controls:
        raise TypeError("Use either settings= or strain-partition controls, not both.")
    if settings is None:
        settings = StrainPartitionSettings(**controls)
    elif not isinstance(settings, StrainPartitionSettings):
        raise TypeError("settings must be a StrainPartitionSettings instance.")
    settings.validate()
    metric = canonical_strain_metric(settings.resolve_metric())
    if convention is not None:
        if metric == "potential_energy_density_eV_per_A2":
            raise ValueError("A raw potential-energy-density scan rejects convention=.")
        from calm.public.inputs.settings import EnergyConvention

        if not isinstance(convention, EnergyConvention):
            raise TypeError("convention must be an EnergyConvention instance.")
        convention.validate()
        if convention.formula != "interface_excess_strained_bulk":
            raise ValueError(
                "Strain-partition gamma requires formula="
                "'interface_excess_strained_bulk'."
            )
        raise NotImplementedError(
            "Q03 blocks gamma_eV_per_A2 scans: a compatible explicit reference "
            "calculation, interface multiplicity, and Cu/Ni topology have not "
            "been independently qualified."
        )
    if metric == "gamma_eV_per_A2":
        raise NotImplementedError(
            "Q03 blocks gamma_eV_per_A2 scans: the strained-bulk reference "
            "geometry and interface multiplicity require an approved, qualified "
            "EnergyConvention. Use potential_energy_density_eV_per_A2 instead."
        )
    if (calculator is None) == (potential is None):
        raise ValueError("Provide exactly one of calculator= or potential=.")

    original_settings = interface.settings
    input_materials = (interface.surface_a.material, interface.surface_b.material)
    source_calculator_ids: set[str] = set()
    for side, material in zip(("A", "B"), input_materials, strict=True):
        optimization = material.optimization
        if material.state != "optimized_bulk" or optimization is None:
            raise ValueError(
                f"Strain-partition scan requires calculator-optimized source bulk {side}."
            )
        evidence = optimization.get("calculator", {})
        calculator_uid = evidence.get("calculator_uid")
        if evidence.get("status") != "identified" or not isinstance(
            calculator_uid, str
        ) or not calculator_uid:
            raise ValueError(
                f"Source bulk {side} lacks identified calculator optimization evidence."
            )
        source_calculator_ids.add(calculator_uid)
    samples: list[StrainPartitionSample] = []
    with resolve_calculator(calculator=calculator, potential=potential) as resolved:
        scan_calculator_uid = resolved.evidence.get("calculator_uid")
        if (
            resolved.evidence.get("status") != "identified"
            or source_calculator_ids != {scan_calculator_uid}
        ):
            raise ValueError(
                "Strain-partition scan calculator must match the identified "
                "calculator used to optimize both source bulks."
            )
        for alpha in settings.resolve_alphas():
            sample = None
            energy = None
            area = None
            try:
                sample_settings = BuildSettings(
                    alpha=alpha,
                    gap=original_settings.gap,
                    periodic_gap=original_settings.periodic_gap,
                    translation=original_settings.translation,
                )
                sample = interface.candidate.build(settings=sample_settings)
                atoms = sample.to_ase()
                area = float(sample.area_A2)
                if not isfinite(area) or area <= 0.0:
                    raise ValueError("Sample interface area must be finite and positive.")
                atoms.calc = resolved.calculator
                energy = float(atoms.get_potential_energy())
                objective = energy / area
                if not isfinite(energy):
                    raise ValueError("Calculator returned non-finite interface energy.")
                if not isfinite(objective):
                    raise ValueError("Raw energy-density objective is non-finite.")
            except Exception as exc:
                samples.append(
                    StrainPartitionSample(
                        alpha=float(alpha),
                        interface=sample,
                        status="failed",
                        total_energy_eV=energy,
                        area_A2=area,
                        objective_value=None,
                        objective_units=None,
                            _scientific_state=(
                            sample.strain_state if sample is not None else None
                        ),
                        failure=f"{type(exc).__name__}: {exc}",
                    )
                )
                continue
            samples.append(
                StrainPartitionSample(
                    alpha=float(alpha),
                    interface=sample,
                    status="completed",
                    total_energy_eV=energy,
                    area_A2=area,
                    objective_value=objective,
                    objective_units="eV/angstrom^2",
                    _scientific_state=sample.strain_state,
                )
            )
        calculator_evidence = dict(resolved.evidence)

    valid_samples = [sample for sample in samples if sample.status == "completed"]
    selected = select_strain_point(
        [
            {
                "alpha": sample.alpha,
                metric: sample.objective_value,
                "sample": sample,
            }
            for sample in valid_samples
        ],
        metric,
    ) if valid_samples else None
    return StrainPartitionScan(
        source_interface=interface,
        settings=StrainPartitionSettings(
            target_metric=metric,
            alphas=settings.resolve_alphas(),
        ),
        points=tuple(samples),
        best_point=None if selected is None else selected["sample"],
        calculator=calculator_evidence,
        status="completed" if len(valid_samples) == len(samples) else "partial",
    )


__all__ = ["StrainPartitionSample", "StrainPartitionScan", "scan_strain_partition"]
