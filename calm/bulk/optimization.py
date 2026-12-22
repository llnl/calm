"""Standalone bulk optimization with calculator-backed terminal evidence."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

from calm.exceptions import UnsupportedOperationError
from calm.operations.plotting import Plottable
from calm.operations.observation import observed
from calm.operations.retention import Capture, Retained


if TYPE_CHECKING:
    from calm.bulk.material import Material


@dataclass(frozen=True, slots=True)
class BulkOptimizationSettings:
    """Choose the convergence threshold and allowed bulk degrees of freedom.

    Attributes:
        fmax: Positive optimizer residual threshold in eV/Å. At fixed cell
            this limits the maximum force norm. With cell relaxation it also
            includes scaled cell gradients. Default is ``0.03``.
        steps: Maximum number of optimizer steps. Default is ``500``.
        relax_cell: Allow the bulk cell to change as well as the positions.
            Requires stress from the calculator. Default is ``True``.
        optimizer: ASE optimizer name. Choose ``"BFGS"``, ``"LBFGS"`` or
            ``"FIRE"``. The default is ``"BFGS"``.
    """

    fmax: float = 0.03
    steps: int = 500
    relax_cell: bool = True
    optimizer: str = "BFGS"

    def __repr__(self) -> str:
        return (
            f"BulkOptimizationSettings(fmax={self.fmax:g}, steps={self.steps}, "
            f"relax_cell={self.relax_cell}, optimizer={self.optimizer!r})"
        )

    def __post_init__(self) -> None:
        from calm.bulk.relaxation_contract import (
            canonical_optimizer_name,
            exact_bool,
            exact_positive_integer,
            finite_positive_real,
        )

        object.__setattr__(self, "fmax", finite_positive_real("fmax", self.fmax))
        object.__setattr__(self, "steps", exact_positive_integer("steps", self.steps))
        object.__setattr__(self, "relax_cell", exact_bool("relax_cell", self.relax_cell))
        object.__setattr__(self, "optimizer", canonical_optimizer_name(self.optimizer))

    def to_dict(self) -> dict[str, Any]:
        return {
            "fmax": self.fmax,
            "steps": self.steps,
            "relax_cell": self.relax_cell,
            "optimizer": self.optimizer,
            "cell_filter": "FrechetCellFilter" if self.relax_cell else None,
            "cell_factor_mode": "n_atoms" if self.relax_cell else None,
        }


@dataclass(frozen=True, slots=True)
class BulkOptimizationResult(Plottable):
    """Terminal diagnostics for one standalone bulk optimization attempt.

    ``material`` exists only when the optimizer-space residual meets ``fmax``.
    In variable-cell mode that residual is ASE's maximum row norm over
    transformed ionic forces and scaled logarithmic cell-gradient rows; it is
    not a Cartesian force limit or a stress tolerance. The separate stress
    tensor is in eV/angstrom^3 and is absent for fixed-cell optimization.
    ``terminal_atoms`` preserves nonconverged geometry. A stopping certificate
    does not establish mechanical stability or a global minimum.
    Exceptions during calculator/optimizer execution are raised, not relabeled
    as nonconvergence.
    """

    input_material: Any
    material: Any | None
    terminal_atoms: Any | None
    converged: bool
    settings: BulkOptimizationSettings
    calculator: dict[str, Any]
    final_energy_eV: float
    n_steps: int
    max_atomic_force_eV_per_A: float
    max_optimizer_residual: float
    termination_reason: str
    geometry_transition: dict[str, Any]
    terminal_stress_eV_per_A3: Any | None = None
    optimizer_reported_converged: bool = False
    retained: Retained | None = None

    def __post_init__(self) -> None:
        from copy import deepcopy

        if self.converged and self.material is None:
            raise ValueError("A converged bulk optimization requires a Material result.")
        if not self.converged and self.material is not None:
            raise ValueError("A nonconverged bulk optimization cannot expose equilibrium Material.")
        object.__setattr__(self, "calculator", deepcopy(self.calculator))
        object.__setattr__(self, "geometry_transition", deepcopy(self.geometry_transition))
        if self.terminal_stress_eV_per_A3 is not None:
            stress = np.asarray(self.terminal_stress_eV_per_A3, dtype=np.float64).copy()
            stress.setflags(write=False)
            object.__setattr__(self, "terminal_stress_eV_per_A3", stress)
        if self.terminal_atoms is not None:
            atoms = self.terminal_atoms.copy()
            atoms.info = deepcopy(self.terminal_atoms.info)
            atoms.calc = None
            object.__setattr__(self, "terminal_atoms", atoms)

    @property
    def status(self) -> str:
        return "converged" if self.converged else "nonconverged"

    def require_converged(self) -> Material:
        """Return the converged Material or raise UnsupportedOperationError with the stopping reason."""
        if not self.converged:
            raise UnsupportedOperationError(
                f"Bulk optimization did not converge after {self.n_steps} steps "
                f"({self.termination_reason}). Inspect terminal_atoms and the optimizer residual."
            )
        return self.material

    def __repr__(self) -> str:
        formula = getattr(self.input_material, "formula", "bulk")
        return (
            f"BulkOptimizationResult(status={self.status!r}, formula={formula!r}, "
            f"steps={self.n_steps}/{self.settings.steps}, "
            f"optimizer_residual={self.max_optimizer_residual:.4g}/"
            f"{self.settings.fmax:.4g} eV/A, "
            f"max_atomic_force={self.max_atomic_force_eV_per_A:.4g} eV/A)"
        )


@observed
def optimize_bulk(
    material: Any,
    *,
    calculator: Any = None,
    potential: Any = None,
    settings: BulkOptimizationSettings | None = None,
    retention: str | None = None,
    trajectory: str | Path | None = None,
    **controls: Any,
) -> BulkOptimizationResult:
    """Optimize a periodic bulk with an ASE calculator or Potential.

    Optimization runs on a detached working copy; neither caller geometry nor an
    ASE calculator attached to an Atoms input is changed. Converged output is a
    new immutable Material carrying its actual input Material dependency,
    calculator and optimization evidence. A finite but
    unconverged terminal structure is returned separately; it is never marked as
    an optimized Material. Providers and optimizers are existing ASE/CALM paths.
    Choose final (default), history or trajectory retention. Supply a new
    trajectory path for external ASE frames. No extra properties are requested.
    """
    import numpy as np
    from ase import Atoms

    from calm.calculators.exceptions import (
        CalculatorExecutionError,
        CalculatorFingerprintError,
    )
    from calm.calculators._output import calculator_execution, scalar_energy_eV
    from calm.calculators.runtime import attach_calculator, resolve_calculator
    from calm.bulk.relaxation_contract import (
        max_vector_norm,
        validate_relaxation_result,
        validate_relaxed_structure_transition,
    )
    from calm.bulk.material import Material
    from calm.structure.validation import validate_atoms
    from calm.exceptions import OptionalDependencyError

    if settings is not None and controls:
        raise TypeError("Use either settings= or bulk optimization keyword controls, not both.")
    if settings is not None and not isinstance(settings, BulkOptimizationSettings):
        raise TypeError("settings must be a BulkOptimizationSettings instance.")
    effective = (
        settings
        if settings is not None
        else BulkOptimizationSettings(**controls)
    )
    if (calculator is None) == (potential is None):
        raise ValueError("Provide exactly one of calculator= or potential=.")
    if isinstance(material, Material):
        input_material = material
        source_atoms = material.to_ase()
    elif isinstance(material, Atoms):
        validate_atoms(material, expected_pbc=(True, True, True))
        input_material = Material.from_ase(material)
        source_atoms = input_material.to_ase()
    else:
        raise TypeError("material must be a calm Material or ase.Atoms bulk structure.")
    validate_atoms(source_atoms, expected_pbc=(True, True, True))
    if source_atoms.pbc.tolist() != [True, True, True]:
        raise ValueError("BulkOptimization v1 currently requires full 3D periodicity.")
    if len(source_atoms) < 1:
        raise ValueError("Bulk optimization requires at least one atom.")

    try:
        if effective.optimizer == "BFGS":
            from ase.optimize import BFGS as Optimizer
        elif effective.optimizer == "LBFGS":
            from ase.optimize import LBFGS as Optimizer
        else:
            from ase.optimize import FIRE as Optimizer
        if effective.relax_cell:
            from ase.filters import FrechetCellFilter
        else:
            FrechetCellFilter = None
    except ImportError as exc:
        raise OptionalDependencyError(
            f"Bulk optimization requires ASE {effective.optimizer}"
            + (" and FrechetCellFilter" if effective.relax_cell else "")
            + ". Check the active Python environment and reinstall CALM "
            "from the checkout or wheel."
        ) from exc

    def perform(resolved):
        nonlocal final_energy, max_atomic_force, optimizer_residual, certificate
        nonlocal transition, stress, terminal, retained
        calculator_evidence = dict(resolved.evidence)
        if calculator_evidence.get("status") == "unknown":
            raise CalculatorFingerprintError(
                "Bulk optimization requires identified calculator evidence."
            )
        terminal = source_atoms.copy()
        initial_positions = terminal.get_positions()
        initial_cell = terminal.get_cell()
        initial_numbers = terminal.get_atomic_numbers()
        initial_pbc = terminal.get_pbc()
        attach_calculator(terminal, resolved.calculator)
        with calculator_execution("Bulk optimization failed during ASE execution"):
            target = terminal
            cell_factor = None
            if effective.relax_cell:
                cell_factor = float(len(terminal))
                target = FrechetCellFilter(terminal, exp_cell_factor=cell_factor)
            dynamics = Optimizer(target, logfile=None)
            capture.attach(dynamics, terminal)
            optimizer_reported = bool(dynamics.run(fmax=effective.fmax, steps=effective.steps))
            capture.remember(terminal)
            final_energy = scalar_energy_eV(terminal.get_potential_energy())
            capture.remember(terminal)
            atomic_forces = np.asarray(terminal.get_forces(), dtype=np.float64)
            if effective.relax_cell or terminal.constraints:
                capture.remember(terminal)
            optimizer_forces = np.asarray(
                target.get_forces() if effective.relax_cell else atomic_forces,
                dtype=np.float64,
            )
        try:
            max_atomic_force = max_vector_norm(
                "Bulk optimization atomic forces", atomic_forces, rows=len(terminal)
            )
            optimizer_residual = max_vector_norm(
                "Bulk optimization optimizer residual", optimizer_forces
            )
            optimizer_step_count = getattr(dynamics, "nsteps", None)
            if optimizer_step_count is None:
                raise CalculatorExecutionError(
                    "ASE optimizer did not provide a terminal step count."
                )
            certificate = validate_relaxation_result(
                final_energy_eV=final_energy,
                n_steps=int(optimizer_step_count),
                max_steps=effective.steps,
                converged=optimizer_reported,
                max_atomic_force_eV_per_A=max_atomic_force,
                max_optimizer_residual=optimizer_residual,
                force_tolerance_eV_per_A=effective.fmax,
            )
            if certificate["converged"]:
                certificate["termination_reason"] = (
                    "converged"
                    if certificate["optimizer_reported_converged"]
                    else "residual_satisfied_after_optimizer_stop"
                )
            elif certificate["n_steps"] >= effective.steps:
                certificate["termination_reason"] = "maximum_steps_reached"
            else:
                certificate["termination_reason"] = "optimizer_stopped_without_convergence"
            transition = validate_relaxed_structure_transition(
                initial_positions=initial_positions,
                final_positions=terminal.get_positions(),
                initial_cell=initial_cell,
                final_cell=terminal.get_cell(),
                initial_numbers=initial_numbers,
                final_numbers=terminal.get_atomic_numbers(),
                initial_pbc=initial_pbc,
                final_pbc=terminal.get_pbc(),
                cell_mode="full" if effective.relax_cell else "fixed",
            )
            if bool(effective.relax_cell) is False and not np.array_equal(
                terminal.cell.array, initial_cell.array
            ):
                raise ValueError("Fixed-cell bulk optimization changed the input cell.")
        except (TypeError, ValueError, ArithmeticError) as exc:
            raise CalculatorExecutionError(f"Invalid terminal bulk optimization evidence: {exc}") from exc
        with calculator_execution("Bulk optimizer stress evaluation failed"):
            if effective.relax_cell:
                atomic_stress = np.asarray(terminal.get_stress(voigt=False), dtype=np.float64)
                if atomic_stress.shape != (3, 3) or not np.all(np.isfinite(atomic_stress)):
                    raise CalculatorExecutionError("Bulk optimizer returned invalid stress diagnostics.")
            stress = (
                np.asarray(terminal.get_stress(voigt=False), dtype=np.float64)
                if effective.relax_cell
                else None
            )
        retained = capture.finish(
            terminal, int(optimizer_step_count), final_energy,
            None if terminal.constraints else atomic_forces, stress,
        )
        return calculator_evidence

    calculator_evidence: dict[str, Any]
    final_energy = max_atomic_force = optimizer_residual = 0.0
    certificate: dict[str, Any]
    transition: dict[str, Any]
    stress = None
    retained = None
    terminal = source_atoms.copy()

    with Capture(retention, trajectory) as capture:
        with resolve_calculator(potential=potential, calculator=calculator) as resolved:
            try:
                calculator_evidence = perform(resolved)
            finally:
                terminal.calc = None

        settings_record = effective.to_dict()

        optimization_evidence = {
            "settings": settings_record,
            "calculator": calculator_evidence,
            "convergence_certificate": certificate,
            "geometry_transition": transition,
            "terminal_stress_eV_per_A3": None if stress is None else stress.tolist(),
        }
        optimized_material = (
            Material._from_ase(
                terminal,
                parent=input_material,
                optimization=optimization_evidence,
            )
            if certificate["converged"]
            else None
        )
        return BulkOptimizationResult(
            input_material=input_material,
            material=optimized_material,
            terminal_atoms=terminal.copy(),
            converged=bool(certificate["converged"]),
            settings=effective,
            calculator=calculator_evidence,
            final_energy_eV=float(final_energy),
            n_steps=int(certificate["n_steps"]),
            max_atomic_force_eV_per_A=float(certificate["max_atomic_force_eV_per_A"]),
            max_optimizer_residual=float(certificate["max_optimizer_residual"]),
            termination_reason=str(certificate["termination_reason"]),
            geometry_transition=transition,
            terminal_stress_eV_per_A3=stress,
            retained=retained,
            optimizer_reported_converged=bool(certificate["optimizer_reported_converged"]),
        )
