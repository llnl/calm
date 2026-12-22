"""Standalone calculator-backed strain-partition scans."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

import numpy as np

from calm.operations.plotting import Plottable
from calm.operations.observation import observed
from calm.operations.reporting import current
from calm.exceptions import UnsupportedOperationError

from calm.interface.refinement.contract import (
    canonical_strain_metric,
    select_strain_point,
)
from calm.interface.settings import BuildSettings, StrainPartitionSettings


if TYPE_CHECKING:
    from calm.interface.model import Interface


@dataclass(frozen=True, slots=True)
class StrainPartitionSample:
    """One sampled interface and its raw-energy or reference-derived objective."""

    alpha: float
    interface: Any | None
    status: str
    total_energy_eV: float | None
    area_A2: float | None
    objective_value: float | None
    objective_units: str | None
    _scientific_state: Any = None
    failure: str | None = None
    references: Any = None
    interfacial_energy: Any = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "_scientific_state", _freeze(self._scientific_state))

    @property
    def scientific_state(self) -> Any:
        """Detached immutable deformation evidence for this sampled state."""
        return _freeze(self._scientific_state)


@dataclass(frozen=True, slots=True)
class StrainPartitionScan(Plottable):
    """Completed or partial standalone scan over strain-partition states."""

    source_interface: Any
    settings: StrainPartitionSettings
    points: tuple[StrainPartitionSample, ...]
    best_point: StrainPartitionSample | None
    calculator: dict[str, Any]
    status: str = "completed"
    convention: Any = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "points", tuple(self.points))
        object.__setattr__(self, "calculator", _freeze(self.calculator))

    def require_source(self, interface: Interface, *, settings: StrainPartitionSettings | None = None,
                       calculator_uid: str | None = None) -> StrainPartitionScan:
        """Require matching input geometry, occurrence and any specified controls."""
        self.source_interface._require_source(
            interface, settings=settings, calculator_uid=calculator_uid,
            actual_settings=self.settings, calculator=self.calculator,
        )
        return self

    def to_rows(self) -> list[dict[str, Any]]:
        """Return all sampled partitions, including failures and the selected point."""
        return [dict(alpha=point.alpha, status=point.status, failure=point.failure,
                     objective=self.objective, objective_value=point.objective_value,
                     objective_units=point.objective_units, total_energy_eV=point.total_energy_eV,
                     area_A2=point.area_A2, is_selected=point is self.best_point,
                     interface_uid=None if point.interface is None else point.interface.scientific_id)
                for point in self.points]

    def require_best_interface(self) -> Interface:
        """Return the selected interface only after all requested evaluations succeeded."""
        if self.status != "completed" or self.best_interface is None:
            valid = sum(sample.status == "completed" for sample in self.samples)
            first = next((i for i, sample in enumerate(self.samples) if sample.status == "failed"), None)
            hint = f"Inspect samples[{first}].failure." if first is not None else "Inspect samples."
            raise UnsupportedOperationError(
                f"Strain scan {self.status}. {valid} of {len(self.samples)} samples usable. "
                f"{hint}"
            )
        return self.best_interface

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


@observed
def scan_strain_partition(
    interface: Any,
    *,
    calculator: Any = None,
    potential: Any = None,
    convention: Any = None,
    settings: StrainPartitionSettings | None = None,
    **controls: Any,
) -> StrainPartitionScan:
    """Evaluate raw density or strained-bulk excess over exact alpha states.

    Each sample rebuilds the selected immutable candidate recipe, retaining the
    input gap, periodic gap, and fractional registry. The gamma objective is the
    strained-bulk excess from compatible per-alpha references under an explicit
    two-contact convention; it is not inferred from raw energy. Unlike the
    legacy managed gamma scan, this standalone path samples periodic bicrystal
    geometry with both input gaps retained and divides the formula excess by
    ``2 * actual_interface_area``; the legacy vacuum target and baseline gamma
    normalization are not reproduced.
    Both source bulks must carry converged, identified optimization evidence from
    the same calculator used by the scan. Failed alpha points are retained with
    available terminal state and diagnostics; they are excluded from selection.
    """
    from calm.calculators._output import calculator_execution, scalar_energy_eV
    from calm.calculators.exceptions import CalculatorExecutionError
    from calm.calculators.identity import require_consistent_resources
    from calm.calculators.runtime import attach_calculator, resolve_calculator
    from calm.interface.model import Interface

    if not isinstance(interface, Interface):
        raise TypeError("interface must be a calm Interface.")
    if interface.candidate is None:
        raise UnsupportedOperationError(
            "Standalone strain scans require a candidate-built Interface with "
            "its exact crystallographic correspondence."
        )
    if interface.stage != "built" or any(
        row.get("operation") == "interface.relax" for row in interface.history
    ):
        raise UnsupportedOperationError(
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
    if metric == "potential_energy_density_eV_per_A2":
        if convention is not None:
            raise ValueError("A raw potential-energy-density scan rejects convention=.")
    else:
        if convention is None:
            raise ValueError("gamma_eV_per_A2 requires an explicit EnergyConvention.")
        from calm.interface.settings import EnergyConvention

        if not isinstance(convention, EnergyConvention):
            raise TypeError("convention must be an EnergyConvention instance.")
        convention.validate()
        if convention.formula != "interface_excess_strained_bulk":
            raise ValueError(
                "Strain-partition gamma requires formula="
                "'interface_excess_strained_bulk'."
            )
        if convention.area_source != "authoritative_interface_area":
            raise ValueError("Standalone gamma scans require authoritative interface area.")
        if convention.n_interfaces != 2:
            raise ValueError("The corrected two-contact periodic bicrystal requires n_interfaces=2.")
    if (calculator is None) == (potential is None):
        raise ValueError("Provide exactly one of calculator= or potential=.")

    original_settings = interface.settings
    input_materials = (interface.surface_a.material, interface.surface_b.material)
    sources = {}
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
        sources[f"Source bulk {side}"] = evidence
    samples: list[StrainPartitionSample] = []
    with resolve_calculator(calculator=calculator, potential=potential) as resolved:
        scan_calculator_uid = resolved.evidence.get("calculator_uid")
        if (
            resolved.evidence.get("status") != "identified"
            or any(source["calculator_uid"] != scan_calculator_uid for source in sources.values())
        ):
            raise ValueError(
                "Strain-partition scan calculator must match the identified "
                "calculator used to optimize both source bulks."
            )
        require_consistent_resources(resolved.evidence, sources)
        report = current("scan_strain_partition")
        alphas = settings.resolve_alphas()
        for alpha in alphas:
            if report is not None:
                report.checkpoint("Strain scan · {}/{} finished · sampling alpha={}",
                                  len(samples), len(alphas), alpha)
            sample_settings = BuildSettings(
                alpha=alpha,
                gap=original_settings.gap,
                periodic_gap=original_settings.periodic_gap,
                translation=original_settings.translation,
            )
            sample = interface.candidate.build(settings=sample_settings)
            stage = "energy"
            atoms = sample.to_ase()
            area = float(sample.area_A2)
            if not isfinite(area) or area <= 0.0:
                raise ValueError("Sample interface area must be finite and positive.")
            attach_calculator(atoms, resolved.calculator)
            energy = None
            references = None
            interfacial_energy = None
            try:
                with calculator_execution("Strain sample energy evaluation failed"):
                    energy = scalar_energy_eV(
                        atoms.get_potential_energy(),
                        nonfinite_message="Calculator returned non-finite interface energy.",
                    )
                if metric == "potential_energy_density_eV_per_A2":
                    objective = energy / area
                else:
                    from calm.interface.refinement.relaxation import EnergyResult
                    from calm.operations.retention import final_values
                    from calm.interface.settings import EnergySettings
                    from calm.interface.energy.standalone import (
                        derive_interfacial_energy,
                        evaluate_reference_energies,
                    )

                    raw_energy = EnergyResult(
                        interface=sample,
                        total_energy_eV=energy,
                        _measurement=final_values(atoms, energy),
                        settings=EnergySettings(),
                        calculator_evidence=dict(resolved.evidence),
                    )
                    stage = "references"
                    references = evaluate_reference_energies(
                        sample,
                        convention=convention,
                        _resolved_calculator=resolved,
                    )
                    stage = "derivation"
                    interfacial_energy = derive_interfacial_energy(
                        raw_energy, references, convention=convention
                    )
                    objective = interfacial_energy.value_eV_per_A2
                if not isfinite(objective):
                    raise CalculatorExecutionError("Strain-partition objective is non-finite.")
            except CalculatorExecutionError as error:
                # Keep the original provider diagnostic for per-sample evidence.
                exc = error.__cause__ if stage == "energy" and error.__cause__ is not None else error
                samples.append(
                    StrainPartitionSample(
                        alpha=float(alpha),
                        interface=sample,
                        status="failed",
                        total_energy_eV=energy,
                        area_A2=area,
                        objective_value=None,
                        objective_units=None,
                        _scientific_state=sample.strain_state,
                        failure=f"{type(exc).__name__}: {exc}",
                        references=references,
                        interfacial_energy=interfacial_energy,
                    )
                )
                if report is not None:
                    report.problem(stage, f"points[{len(samples) - 1}] alpha={alpha}", exc)
                continue
            samples.append(
                StrainPartitionSample(
                    alpha=float(alpha),
                    interface=sample,
                    status="completed",
                    total_energy_eV=energy,
                    area_A2=area,
                    objective_value=objective,
                    objective_units=(
                        "eV/angstrom^2"
                        if metric == "potential_energy_density_eV_per_A2"
                        else "eV/angstrom^2 interface excess per interface"
                    ),
                    _scientific_state=sample.strain_state,
                    references=references,
                    interfacial_energy=interfacial_energy,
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
        convention=convention,
    )


__all__ = ["StrainPartitionSample", "StrainPartitionScan", "scan_strain_partition"]
