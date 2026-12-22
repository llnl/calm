"""Standalone interface relaxation and exact-state raw energy evaluation."""

from __future__ import annotations

from dataclasses import InitVar, dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

from calm.exceptions import UnsupportedOperationError
from calm.operations.plotting import Plottable
from calm.operations.observation import ObservableInput, observed
from calm.operations.retention import Capture, Retained, final_values
from calm.calculators._output import calculator_execution, scalar_energy_eV
from calm.calculators.exceptions import CalculatorExecutionError
from calm.calculators.identity import require_consistent_resources
from calm.calculators.runtime import attach_calculator, resolve_calculator
from calm.interface.building._kernel import _embed_2x2_in_3x3
from calm.bulk.relaxation_contract import (
    max_vector_norm,
    validate_relaxation_result,
    validate_relaxed_structure_transition,
)
from calm.interface.settings import EnergySettings, RelaxSettings
from calm.slab.oriented.cell_contract import (
    record_interface_relaxation_deformation,
    validate_interface_deformation_provenance,
)

if TYPE_CHECKING:
    from calm.interface.model import Interface


def _freeze_evidence(value: Any) -> Any:
    """Recursively detach result evidence into read-only mappings and tuples."""
    from collections.abc import Mapping
    from types import MappingProxyType

    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze_evidence(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_evidence(item) for item in value)
    return value


@dataclass(frozen=True, slots=True)
class RelaxationResult(Plottable, ObservableInput):
    """Calculator-backed interface relaxation evidence and terminal geometry."""

    input_interface: Any
    interface: Any | None
    terminal_interface: Any
    converged: bool
    settings: RelaxSettings
    calculator_evidence: dict[str, Any]
    n_steps: int
    max_force_eV_per_A: float
    optimizer_residual_eV_per_A: float
    optimizer_reported_converged: bool
    termination_reason: str
    constraints: dict[str, Any]
    status: str
    optimizer_protocol: dict[str, Any]
    retained: Retained | None = None

    def __post_init__(self) -> None:
        if self.converged and self.interface is None:
            raise ValueError("A converged RelaxationResult requires an Interface output.")
        if not self.converged and self.interface is not None:
            raise ValueError("A nonconverged RelaxationResult cannot expose a converged Interface.")
        if self.status not in {"completed", "nonconverged"}:
            raise ValueError("RelaxationResult status must be completed or nonconverged.")
        object.__setattr__(self, "calculator_evidence", _freeze_evidence(self.calculator_evidence))
        object.__setattr__(self, "constraints", _freeze_evidence(self.constraints))
        object.__setattr__(self, "optimizer_protocol", _freeze_evidence(self.optimizer_protocol))

    def require_source(self, interface: Interface, *, settings: RelaxSettings | None = None,
                       calculator_uid: str | None = None) -> RelaxationResult:
        """Require the same geometry and occurrence, optionally settings and calculator ID."""
        self.input_interface._require_source(
            interface, settings=settings, calculator_uid=calculator_uid,
            actual_settings=self.settings, calculator=self.calculator_evidence,
        )
        return self

    def require_converged(self) -> Interface:
        """Return the converged Interface or raise UnsupportedOperationError with the stopping reason."""
        if not self.converged:
            raise UnsupportedOperationError(
                f"Interface relaxation did not converge after {self.n_steps} steps "
                f"({self.termination_reason}). Inspect terminal_interface and the optimizer residual."
            )
        return self.interface

    def __repr__(self) -> str:
        return (
            f"RelaxationResult(status={self.status!r}, converged={self.converged}, "
            f"steps={self.n_steps}/{self.settings.steps}, "
            f"max_force={self.max_force_eV_per_A:.5g} eV/A, "
            f"optimizer_residual={self.optimizer_residual_eV_per_A:.5g} eV/A)"
        )


@dataclass(frozen=True, slots=True)
class EnergyResult(Plottable, ObservableInput):
    """One raw total potential energy tied to an exact Interface snapshot."""

    interface: Any
    total_energy_eV: float
    settings: EnergySettings
    calculator_evidence: dict[str, Any]
    status: str = "completed"
    # A manually constructed or replaced scalar cannot claim calculator
    # arrays from a different state. Only execution and reconstruction supply them.
    _measurement: InitVar[Retained | None] = None
    retained: Retained | None = field(init=False, default=None)

    def require_source(self, interface: Interface, *, settings: EnergySettings | None = None,
                       calculator_uid: str | None = None) -> EnergyResult:
        """Require the exact measured state, optionally checking settings and calculator."""
        self.interface._require_source(interface, settings=settings, calculator_uid=calculator_uid,
                                       actual_settings=self.settings, calculator=self.calculator_evidence)
        return self

    def __post_init__(self, _measurement: Retained | None) -> None:
        object.__setattr__(self, "retained", _measurement)
        scalar_energy_eV(self.total_energy_eV, nonfinite_message="EnergyResult total_energy_eV must be finite.")
        if self.status != "completed":
            raise ValueError("EnergyResult status must be completed.")
        object.__setattr__(self, "calculator_evidence", _freeze_evidence(self.calculator_evidence))

    def __repr__(self) -> str:
        return (
            f"EnergyResult(status={self.status!r}, total_energy="
            f"{self.total_energy_eV:.9g} eV, interface={self.interface.scientific_id!r})"
        )


def _optimized_calculators(interface: Any) -> dict[str, Any]:
    sources = {}
    for side, surface in (("A", interface.surface_a), ("B", interface.surface_b)):
        material = surface.material
        optimization = material.optimization
        if material.state != "optimized_bulk" or optimization is None:
            continue
        calculator = optimization.get("calculator", {})
        uid = calculator.get("calculator_uid")
        if calculator.get("status") == "identified" and isinstance(uid, str):
            sources[f"Source bulk {side}"] = calculator
    return sources


def _resolved_settings(settings: RelaxSettings | None, controls: dict[str, Any]) -> RelaxSettings:
    if settings is not None and controls:
        raise TypeError("Use either settings= or relaxation controls, not both.")
    if settings is None:
        settings = RelaxSettings(**controls)
    elif not isinstance(settings, RelaxSettings):
        raise TypeError("settings must be a RelaxSettings instance.")
    settings.validate()
    return RelaxSettings(**settings.to_dict())


def _terminal_interface(source: Any, atoms: Any) -> Any:
    """Create a new immutable state from the actual terminal Atoms, not a rebuild."""
    from calm.interface.model import _interface_identity_envelope
    from calm.keys._canonical_v2 import (
        CanonicalIdentityDomain,
        canonical_identity_digest_v2,
    )

    candidate = source.candidate
    metadata = atoms.info["calm:interface_construction"]
    envelope = _interface_identity_envelope(
        candidate_id=candidate.scientific_id,
        surface_a_id=candidate.surface_a.scientific_id,
        surface_b_id=candidate.surface_b.scientific_id,
        settings=source.settings.to_dict(),
        supercell_a=candidate._map_a,
        supercell_b=candidate._map_b,
        rotation_a=_embed_2x2_in_3x3(metadata["rotation_a"], dtype="float"),
        rotation_b=_embed_2x2_in_3x3(metadata["rotation_b"], dtype="float"),
        atoms=atoms,
        side_a_indices=source.side_a_indices,
        side_b_indices=source.side_b_indices,
        strain=source.strain_state,
        deformation_accounting=metadata["deformation_accounting"],
        relaxation_deformation=atoms.info.get(
            "calm:interface_relaxation_deformation"
        ),
        relaxation_evidence=atoms.info.get("calm:relaxation_calculator_uid"),
    )
    identity = "science:interface:v1:" + canonical_identity_digest_v2(
        envelope, domain=CanonicalIdentityDomain.SCIENTIFIC_IDENTITY
    )
    from calm.interface.model import Interface

    return Interface._from_built(
        candidate=candidate,
        atoms=atoms,
        settings=source.settings,
        side_a_indices=source.side_a_indices,
        side_b_indices=source.side_b_indices,
        strain_state=source.strain_state,
        scientific_id=identity,
        slab_a=source.slab_a,
        slab_b=source.slab_b,
        stage="relaxed",
        history=source.history
        + (
            {
                "operation": "interface.relax",
                "input_interface_id": source.scientific_id,
                "settings": atoms.info.get(
                    "calm:relaxation_calculator_uid", {}
                ).get("settings"),
                "optimizer_protocol": {
                    key: atoms.info.get("calm:relaxation_calculator_uid", {}).get(key)
                    for key in (
                        "optimizer",
                        "cell_filter",
                        "cell_mask_voigt_xx_yy_zz_yz_xz_xy",
                        "cell_factor",
                    )
                },
                "converged": atoms.info.get(
                    "calm:relaxation_calculator_uid", {}
                ).get("converged"),
                "n_steps": atoms.info.get(
                    "calm:relaxation_calculator_uid", {}
                ).get("n_steps"),
                "max_force_eV_per_A": atoms.info.get(
                    "calm:relaxation_calculator_uid", {}
                ).get("max_force_eV_per_A"),
                "optimizer_residual_eV_per_A": atoms.info.get(
                    "calm:relaxation_calculator_uid", {}
                ).get("optimizer_residual_eV_per_A"),
                "termination_reason": atoms.info.get(
                    "calm:relaxation_calculator_uid", {}
                ).get("termination_reason"),
                "calculator_uid": atoms.info.get(
                    "calm:relaxation_calculator_uid", {}
                ).get("calculator_uid"),
                "relaxation_deformation": atoms.info.get(
                    "calm:interface_relaxation_deformation"
                ),
            },
        ),
    )


@observed
def relax_interface(
    interface: Any,
    *,
    calculator: Any = None,
    potential: Any = None,
    settings: RelaxSettings | None = None,
    retention: str | None = None,
    trajectory: str | Path | None = None,
    **controls: Any,
) -> RelaxationResult:
    """Relax a detached Interface with a fixed cell or an in-plane cell mask.

    Choose final (default), history or trajectory retention. Supply a new
    trajectory path for external ASE frames. No extra properties are requested.
    """
    from ase.optimize import BFGS

    from calm.interface.model import Interface

    if not isinstance(interface, Interface) or interface.candidate is None:
        raise TypeError("interface must be a candidate-built calm Interface.")
    effective = _resolved_settings(settings, controls)
    if (calculator is None) == (potential is None):
        raise ValueError("Provide exactly one of calculator= or potential=.")
    with Capture(retention, trajectory) as capture, resolve_calculator(
        calculator=calculator, potential=potential
    ) as resolved:
        sources = _optimized_calculators(interface)
        uid = resolved.evidence.get("calculator_uid")
        if resolved.evidence.get("status") != "identified":
            raise ValueError("Interface relaxation requires identified calculator evidence.")
        if any(source["calculator_uid"] != uid for source in sources.values()):
            raise ValueError("Relaxation calculator is incompatible with optimized source bulks.")
        require_consistent_resources(resolved.evidence, sources)
        atoms = interface.to_ase()
        from calm.slab.oriented.cell_contract import INTERFACE_DEFORMATION_ACCOUNTING_INFO_KEY

        if INTERFACE_DEFORMATION_ACCOUNTING_INFO_KEY not in atoms.info:
            raise ValueError(
                "Interface relaxation requires authoritative construction deformation accounting."
            )
        original = atoms.copy()
        initial_provenance = validate_interface_deformation_provenance(atoms)
        source_deformation = initial_provenance.get(
            INTERFACE_DEFORMATION_ACCOUNTING_INFO_KEY
        )
        previous_relaxation_deformation = initial_provenance.get(
            "calm:interface_relaxation_deformation"
        )
        attach_calculator(atoms, resolved.calculator)
        if effective.relax_cell:
            from ase.filters import FrechetCellFilter

            filter_mask = (True, True, False, False, False, True)
            cell_factor = float(len(atoms))
            target = FrechetCellFilter(
                atoms, mask=filter_mask, exp_cell_factor=cell_factor
            )
            constraints = {
                "protocol": "in_plane_cell",
                "mask_voigt_xx_yy_zz_yz_xz_xy": list(filter_mask),
                "cell_factor": cell_factor,
                "interface_normal_vector_fixed": True,
                "atomic_constraints": [],
            }
            cell_mode = "interface_in_plane"
        else:
            target = atoms
            constraints = {
                "protocol": "fixed_cell_atomic_positions",
                "cell_fixed": True,
                "atomic_constraints": [],
            }
            cell_mode = "fixed"
        atoms.info["calm:relaxation_calculator_uid"] = {
            "calculator_uid": str(uid or "unknown"),
            "protocol": effective.protocol,
            "optimizer": "ASE.BFGS",
            "cell_filter": "ASE.FrechetCellFilter" if effective.relax_cell else None,
            "cell_mask_voigt_xx_yy_zz_yz_xz_xy": (
                tuple(filter_mask) if effective.relax_cell else None
            ),
            "cell_factor": cell_factor if effective.relax_cell else None,
            "input_interface_id": interface.scientific_id,
            "settings": effective.to_dict(),
        }
        with calculator_execution("Interface relaxation failed"):
            optimizer = BFGS(target, logfile=None)
            capture.attach(optimizer, atoms)
            reported = bool(optimizer.run(fmax=effective.fmax, steps=effective.steps))
            capture.remember(atoms)
            energy = scalar_energy_eV(atoms.get_potential_energy())
            capture.remember(atoms)
            atomic_forces = np.asarray(atoms.get_forces(), dtype=np.float64)
            generalized_forces = np.asarray(
                target.get_forces() if effective.relax_cell else atomic_forces,
                dtype=np.float64,
            )
        try:
            force = max_vector_norm("Relaxation atomic forces", atomic_forces, rows=len(atoms))
            residual = max_vector_norm("Relaxation optimizer residual", generalized_forces)
            n_steps = int(optimizer.nsteps)
            certificate = validate_relaxation_result(
                final_energy_eV=energy,
                n_steps=n_steps,
                max_steps=effective.steps,
                converged=reported,
                max_atomic_force_eV_per_A=force,
                max_optimizer_residual=residual,
                force_tolerance_eV_per_A=effective.fmax,
            )
            if not certificate["converged"]:
                certificate["termination_reason"] = (
                    "maximum_steps_reached"
                    if n_steps >= effective.steps
                    else "optimizer_stopped_without_convergence"
                )
            transition = validate_relaxed_structure_transition(
                initial_positions=original.positions,
                final_positions=atoms.positions,
                initial_cell=original.cell.array,
                final_cell=atoms.cell.array,
                initial_numbers=original.numbers,
                final_numbers=atoms.numbers,
                initial_pbc=original.pbc,
                final_pbc=atoms.pbc,
                cell_mode=cell_mode,
            )
            relaxation_deformation = record_interface_relaxation_deformation(
                atoms,
                initial_cell=original.cell.array,
                final_cell=atoms.cell.array,
                cell_mode=cell_mode,
            )
            terminal_atoms = atoms.copy()
            terminal_atoms.info["calm:relaxation_calculator_uid"] = {
                "calculator_uid": str(uid),
                "spec": resolved.evidence.get("spec"),
                **({"resource_sha256": resolved.evidence["resource_sha256"]}
                   if "resource_sha256" in resolved.evidence else {}),
                "protocol": effective.protocol,
                "optimizer": "ASE.BFGS",
                "cell_filter": "ASE.FrechetCellFilter" if effective.relax_cell else None,
                "cell_mask_voigt_xx_yy_zz_yz_xz_xy": (
                    tuple(filter_mask) if effective.relax_cell else None
                ),
                "cell_factor": cell_factor if effective.relax_cell else None,
                "input_interface_id": interface.scientific_id,
                "settings": effective.to_dict(),
                "converged": bool(certificate["converged"]),
                "n_steps": n_steps,
                "max_force_eV_per_A": force,
                "optimizer_residual_eV_per_A": residual,
                "termination_reason": str(certificate["termination_reason"]),
                "parent_relaxation": previous_relaxation_deformation,
            }
            terminal_provenance = validate_interface_deformation_provenance(atoms)
            if source_deformation != terminal_provenance.get(
                INTERFACE_DEFORMATION_ACCOUNTING_INFO_KEY
            ):
                raise ValueError("Relaxation changed candidate deformation provenance.")
            terminal = _terminal_interface(interface, terminal_atoms)
        except (TypeError, ValueError, ArithmeticError) as exc:
            raise CalculatorExecutionError(
                f"Invalid terminal interface relaxation evidence: {type(exc).__name__}: {exc}"
            ) from exc
        completed = bool(certificate["converged"])
        return RelaxationResult(
            input_interface=interface,
            interface=terminal if completed else None,
            terminal_interface=terminal,
            retained=capture.finish(atoms, n_steps, energy, atomic_forces),
            converged=completed,
            settings=effective,
            calculator_evidence=dict(resolved.evidence),
            n_steps=n_steps,
            max_force_eV_per_A=force,
            optimizer_residual_eV_per_A=residual,
            optimizer_reported_converged=reported,
            termination_reason=certificate["termination_reason"],
            constraints={
                **constraints,
                "effective_fmax_eV_per_A": effective.fmax,
                "effective_steps": effective.steps,
                "geometry_transition": transition,
                "relaxation_deformation": relaxation_deformation,
            },
            status="completed" if completed else "nonconverged",
            optimizer_protocol={
                "optimizer": "ASE.BFGS",
                "cell_filter": "ASE.FrechetCellFilter" if effective.relax_cell else None,
                "cell_mask_voigt_xx_yy_zz_yz_xz_xy": (
                    tuple(filter_mask) if effective.relax_cell else None
                ),
                "cell_factor": cell_factor if effective.relax_cell else None,
                "effective_settings": effective.to_dict(),
                "termination_reason": certificate["termination_reason"],
            },
        )


@observed
def evaluate_energy(
    interface: Any,
    *,
    calculator: Any = None,
    potential: Any = None,
    settings: EnergySettings | None = None,
    **controls: Any,
) -> EnergyResult:
    """Calculate one raw total potential energy without reference interpretation."""
    from calm.interface.model import Interface

    if not isinstance(interface, Interface) or interface.candidate is None:
        raise TypeError(
            "interface must be a candidate-built immutable calm Interface snapshot."
        )
    if settings is not None and controls:
        raise TypeError("Use either settings= or energy controls, not both.")
    if settings is None:
        settings = EnergySettings(**controls)
    elif not isinstance(settings, EnergySettings):
        raise TypeError("settings must be an EnergySettings instance.")
    settings.validate()
    if (calculator is None) == (potential is None):
        raise ValueError("Provide exactly one of calculator= or potential=.")
    with resolve_calculator(calculator=calculator, potential=potential) as resolved:
        atoms = interface.to_ase()
        attach_calculator(atoms, resolved.calculator)
        with calculator_execution("Raw interface energy evaluation failed"):
            energy = scalar_energy_eV(
                atoms.get_potential_energy(),
                nonfinite_message="Calculator returned a non-finite raw energy.",
            )
        return EnergyResult(
            interface=interface,
            total_energy_eV=energy,
            _measurement=final_values(atoms, energy),
            settings=settings,
            calculator_evidence=dict(resolved.evidence),
        )


__all__ = ["EnergyResult", "RelaxationResult", "evaluate_energy", "relax_interface"]
