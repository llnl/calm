"""Standalone optimized-bulk state and ASE parity tests (M04b)."""

from __future__ import annotations

import numpy as np
import pytest
from ase.calculators.calculator import Calculator, all_changes
from ase.calculators.emt import EMT

from calm.bulk.material import Material
from calm.bulk.optimization import BulkOptimizationResult, BulkOptimizationSettings, optimize_bulk
from calm.calculators.potential import Potential
from calm.slab.surface import generate_surfaces
from calm.structure.tutorials import tutorial_structure


def _reference_emt(atoms, *, relax_cell: bool, fmax: float, steps: int):
    from ase.filters import FrechetCellFilter
    from ase.optimize import BFGS

    reference = atoms.copy()
    reference.calc = EMT()
    initial_energy = float(reference.get_potential_energy())
    target = FrechetCellFilter(reference, exp_cell_factor=float(len(reference))) if relax_cell else reference
    optimizer = BFGS(target, logfile=None)
    converged = bool(optimizer.run(fmax=fmax, steps=steps))
    final_energy = float(reference.get_potential_energy())
    forces = np.asarray(reference.get_forces(), dtype=np.float64)
    residual = np.asarray(target.get_forces(), dtype=np.float64)
    return {
        "initial_energy": initial_energy,
        "final_energy": final_energy,
        "cell": reference.cell.array.copy(),
        "stress": reference.get_stress(voigt=False).copy() if relax_cell else None,
        "max_force": float(np.max(np.linalg.norm(forces, axis=1))),
        "residual": float(np.max(np.linalg.norm(residual, axis=1))),
        "converged": converged,
        "steps": optimizer.nsteps,
    }


class ConstantForceCalculator(Calculator):
    implemented_properties = ["energy", "forces", "stress"]

    def __init__(self, force: float = 1.0):
        super().__init__()
        self.parameters.update({"force": float(force)})
        self.calm_spec = {
            "schema_version": 1,
            "family": "test",
            "model": "constant-force",
            "version": "1",
            "source": "M04b-test",
            "device": None,
            "dtype": None,
            "options": {"force": float(force)},
        }

    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        self.results["energy"] = float(np.sum(self.atoms.positions[:, 0]))
        self.results["forces"] = np.tile(
            [float(self.parameters["force"]), 0.0, 0.0], (len(self.atoms), 1)
        )
        self.results["stress"] = np.zeros(6)


class ShearStressCalculator(Calculator):
    implemented_properties = ["energy", "forces", "stress"]

    def __init__(self):
        super().__init__()
        self.calm_spec = {
            "schema_version": 1,
            "family": "test",
            "model": "shear-stress",
            "version": "1",
            "source": "M04b-test",
            "device": None,
            "dtype": None,
            "options": {},
        }

    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        self.results["energy"] = 0.0
        self.results["forces"] = np.zeros((len(self.atoms), 3))
        # ASE Voigt ordering is xx, yy, zz, yz, xz, xy.
        self.results["stress"] = np.asarray([0.0, 0.0, 0.0, 0.0, 0.01, 0.0])


@pytest.fixture
def cu_material():
    return Material.from_ase(tutorial_structure("cu"))


@pytest.mark.parametrize("relax_cell", [False, True])
def test_emt_bulk_optimization_agrees_with_independent_ase(relax_cell, cu_material):
    source_atoms = cu_material.to_ase()
    source_atoms.positions[0] += [0.04, -0.025, 0.015]
    source_material = Material.from_ase(source_atoms)
    np.testing.assert_array_equal(source_material.to_ase().positions, source_atoms.positions)
    reference = _reference_emt(source_atoms, relax_cell=relax_cell, fmax=0.03, steps=500)
    direct = optimize_bulk(
        source_material,
        calculator=EMT(),
        fmax=0.03,
        steps=500,
        relax_cell=relax_cell,
        optimizer="BFGS",
    )
    typed = optimize_bulk(
        source_atoms,
        potential=Potential(family="ase", model="EMT"),
        fmax=0.03,
        steps=500,
        relax_cell=relax_cell,
        optimizer="BFGS",
    )
    assert reference["converged"]
    assert direct.status == typed.status == "converged"
    assert direct.material is not None and typed.material is not None
    assert direct.require_converged() is direct.material
    assert direct.input_material is source_material
    assert typed.input_material.state == "unoptimized"
    assert source_material.to_ase().positions[0, 0] == pytest.approx(source_atoms.positions[0, 0])
    energy_tolerance = 2e-12 if not relax_cell else 1e-10
    assert direct.final_energy_eV == pytest.approx(reference["final_energy"], abs=energy_tolerance)
    assert typed.final_energy_eV == pytest.approx(reference["final_energy"], abs=energy_tolerance)
    assert direct.final_energy_eV <= reference["initial_energy"]
    cell_tolerance = 1e-8 if relax_cell else 2e-12
    np.testing.assert_allclose(direct.material.to_ase().cell.array, reference["cell"], atol=cell_tolerance, rtol=0)
    np.testing.assert_allclose(typed.material.to_ase().cell.array, reference["cell"], atol=cell_tolerance, rtol=0)
    assert direct.max_atomic_force_eV_per_A == pytest.approx(reference["max_force"], abs=1e-10 if relax_cell else 1e-12)
    assert direct.max_optimizer_residual == pytest.approx(reference["residual"], abs=1e-10 if relax_cell else 1e-12)
    assert direct.optimizer_reported_converged == reference["converged"]
    assert typed.optimizer_reported_converged == reference["converged"]
    if relax_cell:
        assert direct.n_steps == reference["steps"]
    assert direct.max_optimizer_residual <= direct.settings.fmax * (1.0 + 1.0e-12)
    if relax_cell:
        np.testing.assert_allclose(direct.terminal_stress_eV_per_A3, reference["stress"], atol=1e-10, rtol=0)
    else:
        assert direct.terminal_stress_eV_per_A3 is None
        np.testing.assert_array_equal(direct.material.to_ase().cell.array, source_atoms.cell.array)
    assert direct.calculator["spec"]["model"] == typed.calculator["spec"]["model"] == "EMT"
    assert direct.calculator["calculator_uid"] == direct.material.optimization["calculator"]["calculator_uid"]
    assert typed.calculator["calculator_uid"] == typed.material.optimization["calculator"]["calculator_uid"]
    direct_options = direct.calculator["spec"]["options"]
    typed_options = typed.calculator["spec"]["options"]
    assert typed_options == {}
    assert direct_options.get("asap_cutoff", False) is False
    assert np.asarray(direct.material.to_ase().cell.lengths()).mean() == pytest.approx(
        np.linalg.norm(reference["cell"], axis=1).mean(), abs=1e-12
    )
    assert direct.material.optimization["calculator"]["calculator_uid"] == direct.calculator["calculator_uid"]


def test_optimization_preserves_both_input_ownership_forms():
    source_atoms = tutorial_structure("cu")
    source_material = Material.from_ase(source_atoms)
    positions, cell = source_atoms.positions.copy(), source_atoms.cell.array.copy()
    source_atoms.calc = EMT()
    optimizer_calculator = EMT()
    optimizer_calculator.calm_spec = {
        "schema_version": 1, "family": "ase", "model": "EMT",
        "version": None, "source": None, "device": None,
        "dtype": None, "options": dict(optimizer_calculator.parameters),
    }
    original_id = source_material.scientific_id
    result = optimize_bulk(source_atoms, calculator=optimizer_calculator, relax_cell=False)
    assert result.input_material.scientific_id == source_material.scientific_id
    np.testing.assert_array_equal(source_atoms.positions, positions)
    np.testing.assert_array_equal(source_atoms.cell.array, cell)
    assert source_atoms.calc is not None
    assert source_material.scientific_id == original_id
    assert source_material.optimization is None
    assert result.material is not source_material
    assert result.material.scientific_id == source_material.scientific_id
    assert result.material.state == "optimized_bulk"
    assert result.material.optimization["input_material_scientific_id"] == source_material.scientific_id


def test_nonconvergence_retains_terminal_geometry_not_optimized_material():
    atoms = tutorial_structure("cu")
    atoms.positions[0] += [0.04, -0.025, 0.015]
    initial_positions = atoms.positions.copy()
    result = optimize_bulk(atoms, calculator=EMT(), fmax=0.001, steps=1, relax_cell=False)
    assert isinstance(result, BulkOptimizationResult)
    assert not result.converged and result.status == "nonconverged"
    assert result.material is None
    assert result.terminal_atoms is not None
    assert result.max_atomic_force_eV_per_A > result.settings.fmax
    assert not np.array_equal(result.terminal_atoms.positions, initial_positions)
    np.testing.assert_array_equal(atoms.positions, initial_positions)
    assert result.termination_reason != "converged"
    with pytest.raises(ValueError, match="terminal_atoms"):
        result.require_converged()


def test_optimizer_step_limit_preserves_unconverged_geometry():
    atoms = tutorial_structure("cu")
    atoms.positions[0] += [0.04, -0.025, 0.015]
    calculator = EMT()
    result = optimize_bulk(
        atoms,
        calculator=calculator,
        fmax=0.001,
        steps=1,
        relax_cell=False,
    )
    assert not result.converged
    assert result.material is None
    assert result.n_steps == 1
    assert result.max_atomic_force_eV_per_A > result.settings.fmax
    assert result.termination_reason == "maximum_steps_reached"
    assert not result.optimizer_reported_converged


def test_full_cell_residual_detects_shear_when_atomic_forces_are_zero(monkeypatch):
    from ase.filters import FrechetCellFilter
    from ase.optimize import BFGS

    expected_fmax = 0.01
    seen = {}

    def stop_after_initial_evaluation(self, *, fmax, steps):
        seen["fmax"] = fmax
        seen["steps"] = steps
        self.nsteps = 0
        return False

    monkeypatch.setattr(BFGS, "run", stop_after_initial_evaluation)
    atoms = tutorial_structure("cu")
    variable_cell = optimize_bulk(
        atoms,
        calculator=ShearStressCalculator(),
        fmax=expected_fmax,
        steps=5,
        relax_cell=True,
    )
    fixed_cell = optimize_bulk(
        atoms,
        calculator=ShearStressCalculator(),
        fmax=expected_fmax,
        steps=5,
        relax_cell=False,
    )

    expected_cell_gradient = (
        atoms.get_volume() * 0.01 / FrechetCellFilter(atoms.copy()).cell_factor
    )
    assert seen == {"fmax": expected_fmax, "steps": 5}
    assert variable_cell.max_atomic_force_eV_per_A == 0.0
    assert variable_cell.max_optimizer_residual == pytest.approx(
        expected_cell_gradient, rel=1e-12
    )
    assert variable_cell.max_optimizer_residual > expected_fmax
    assert not variable_cell.converged and variable_cell.material is None
    assert fixed_cell.max_atomic_force_eV_per_A == 0.0
    assert fixed_cell.max_optimizer_residual == 0.0
    assert fixed_cell.converged and fixed_cell.material is not None


@pytest.mark.parametrize(
    "controls,error",
    [
        ({"fmax": 0.0}, ValueError),
        ({"fmax": True}, TypeError),
        ({"steps": 0}, ValueError),
        ({"steps": 1.5}, TypeError),
        ({"relax_cell": 1}, TypeError),
        ({"optimizer": "fire"}, ValueError),
    ],
)
def test_settings_validation(controls, error):
    with pytest.raises(error):
        BulkOptimizationSettings(**controls)


def test_invalid_inputs_and_missing_provider_fail_without_fallback(cu_material, monkeypatch):
    with pytest.raises(TypeError, match="ase.Atoms bulk structure"):
        optimize_bulk(object(), calculator=EMT())
    with pytest.raises(ValueError, match="exactly one"):
        optimize_bulk(cu_material)
    with pytest.raises(ValueError, match="exactly one"):
        optimize_bulk(cu_material, calculator=EMT(), potential=Potential("ase", "EMT"))

    from calm.calculators import api
    from calm.calculators.exceptions import OptionalDependencyError

    def unavailable(spec):
        raise OptionalDependencyError(f"provider unavailable for {spec.family}:{spec.model}")

    monkeypatch.setattr(api, "make_calculator", unavailable)
    with pytest.raises(OptionalDependencyError, match="provider unavailable"):
        optimize_bulk(cu_material, potential=Potential("mace", "medium-mpa-0"))


def test_execution_failure_does_not_change_input(cu_material):
    class Failing(Calculator):
        implemented_properties = ["energy", "forces"]
        parameters = {"failure": "deterministic"}
        __module__ = "ase.calculators.test"

        calm_spec = {
            "schema_version": 1, "family": "test", "model": "fail",
            "version": "1", "source": "test", "device": None,
            "dtype": None, "options": {"failure": "deterministic"},
        }

        def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
            raise RuntimeError("deterministic optimizer calculation failure")

    from calm.calculators.exceptions import CalculatorExecutionError

    original = cu_material.to_ase()
    failing = Failing()
    failing.calm_spec = {
        "schema_version": 1, "family": "test", "model": "fail",
        "version": "1", "source": "test", "device": None,
        "dtype": None, "options": {"failure": "deterministic"},
    }
    with pytest.raises(CalculatorExecutionError, match="deterministic optimizer"):
        optimize_bulk(cu_material, calculator=failing, relax_cell=False)
    assert cu_material.to_ase().calc is None
    np.testing.assert_array_equal(cu_material.to_ase().positions, original.positions)


def test_ase_input_calculator_attachment_is_preserved_on_success():
    source = tutorial_structure("cu")
    source.calc = EMT()
    calculator = EMT()
    calculator.calm_spec = {
        "schema_version": 1, "family": "ase", "model": "EMT",
        "version": None, "source": None, "device": None,
        "dtype": None, "options": dict(calculator.parameters),
    }
    result = optimize_bulk(source, calculator=calculator, relax_cell=False)
    assert result.converged
    assert result.material.input_material is result.input_material
    assert result.material.input_material.scientific_id == result.input_material.scientific_id
    assert isinstance(source.calc, EMT)


def test_input_ase_original_calculator_attachment_is_preserved():
    atoms = tutorial_structure("cu")
    original_calculator = EMT()
    atoms.calc = original_calculator
    calculator = EMT()
    calculator.calm_spec = {
        "schema_version": 1, "family": "ase", "model": "EMT",
        "version": None, "source": None, "device": None,
        "dtype": None, "options": dict(calculator.parameters),
    }
    result = optimize_bulk(atoms, calculator=calculator, relax_cell=False)
    assert result.converged
    assert atoms.calc is original_calculator


def test_result_material_generates_surface_directly(cu_material):
    result = optimize_bulk(cu_material, potential=Potential("ase", "EMT"), relax_cell=True)
    assert result.converged and result.material is not None
    collection = generate_surfaces(result.material, miller=(1, 0, 0), layers=3, vacuum=10.0)
    assert len(collection) > 0


def test_resulting_material_works_through_public_calm_export():
    from calm import Material as PublicMaterial

    assert PublicMaterial is Material
    original = Material.from_ase(tutorial_structure("cu"))
    optimized = optimize_bulk(
        original,
        potential=Potential("ase", "EMT"),
        relax_cell=True,
    )
    assert optimized.material is not None
    assert len(generate_surfaces(optimized.material, miller=(1, 0, 0), layers=3, vacuum=10)) == 1
