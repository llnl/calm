"""Standalone interface relaxation/raw-energy evidence (M05B)."""

from __future__ import annotations

import warnings

import numpy as np
import pytest
from ase.calculators.calculator import Calculator, all_changes
from ase.calculators.emt import EMT
from ase.filters import FrechetCellFilter
from ase.optimize import BFGS

from calm.bulk.material import Material
from calm.bulk.optimization import optimize_bulk
from calm.interface.search import search_interfaces
from calm.interface.settings import BuildSettings, SearchSettings
from calm.slab.surface import generate_surfaces
from calm.structure.tutorials import tutorial_structure


class _EmtEvidence(Calculator):
    implemented_properties = ["energy", "forces", "stress"]

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._emt = EMT()
        self.calm_spec = {
            "schema_version": 1,
            "family": "ase",
            "model": "EMT",
            "version": None,
            "source": None,
            "device": None,
            "dtype": None,
            "options": {},
        }

    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        working = self.atoms.copy()
        working.calc = self._emt
        self.results["energy"] = float(working.get_potential_energy())
        self.results["forces"] = np.asarray(working.get_forces(), dtype=float)
        self.results["stress"] = np.asarray(working.get_stress(), dtype=float)


@pytest.fixture(scope="module")
def candidate():
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message="Set OLD_ERROR_HANDLING to false and catch the errors directly\\.",
            category=DeprecationWarning,
        )
        materials = []
        for name in ("cu", "ni"):
            optimized = optimize_bulk(
                Material.from_ase(tutorial_structure(name)),
                calculator=_EmtEvidence(),
                relax_cell=False,
                steps=100,
            )
            assert optimized.converged and optimized.material is not None
            materials.append(optimized.material)
        surfaces = [
            generate_surfaces(material, miller=(1, 0, 0), layers=2, vacuum=8.0).one()
            for material in materials
        ]
        result = search_interfaces(
            *surfaces,
            settings=SearchSettings(
                max_principal_strain=0.05,
                max_atoms=100,
                max_supercell_index=2,
                max_candidates=1,
                surface_symmetry_mode="identity_only",
            ),
        )
    assert result.best is not None
    return result.best


def _interface(candidate):
    return candidate.build(
        settings=BuildSettings(
            alpha=0.4, gap=2.4, periodic_gap=9.0, translation=(0.2, 0.35)
        )
    )


@pytest.mark.parametrize("relax_cell", [False, True])
def test_relaxation_matches_independent_ase_and_preserves_lineage(candidate, relax_cell):
    from calm.interface.refinement.relaxation import relax_interface

    interface = _interface(candidate)
    original = interface.to_ase()
    original_id = interface.scientific_id
    original_numbers = original.numbers.copy()
    original_a = interface.side_a_indices
    original_b = interface.side_b_indices

    reference = original.copy()
    reference.calc = EMT()
    cell_factor = float(len(reference))
    target = (
        FrechetCellFilter(
            reference,
            mask=[True, True, False, False, False, True],
            exp_cell_factor=cell_factor,
        )
        if relax_cell
        else reference
    )
    optimizer = BFGS(target, logfile=None)
    expected_reported = bool(optimizer.run(fmax=0.02, steps=35))
    expected_energy = float(reference.get_potential_energy())
    expected_forces = float(np.linalg.norm(reference.get_forces(), axis=1).max())
    expected_residual = float(
        np.linalg.norm(
            target.get_forces() if relax_cell else reference.get_forces(), axis=1
        ).max()
    )
    expected_cell = reference.cell.array.copy()
    expected_positions = reference.positions.copy()

    result = relax_interface(
        interface,
        calculator=_EmtEvidence(),
        fmax=0.02,
        steps=35,
        relax_cell=relax_cell,
    )

    assert result.status == ("completed" if result.converged else "nonconverged")
    assert result.optimizer_reported_converged is expected_reported
    assert result.terminal_interface.candidate is interface.candidate
    assert result.terminal_interface.candidate.scientific_id == interface.candidate.scientific_id
    assert result.terminal_interface.scientific_id != interface.scientific_id
    assert result.terminal_interface.stage == "relaxed"
    assert result.terminal_interface.history[-1]["operation"] == "interface.relax"
    assert result.terminal_interface.to_ase().info["calm:interface_relaxation_deformation"]
    terminal = result.terminal_interface.to_ase()
    np.testing.assert_array_equal(terminal.numbers, original_numbers)
    np.testing.assert_array_equal(result.terminal_interface.side_a_indices, original_a)
    np.testing.assert_array_equal(result.terminal_interface.side_b_indices, original_b)
    assert result.terminal_interface.settings.gap == interface.gap
    assert result.terminal_interface.settings.periodic_gap == interface.periodic_gap
    assert result.terminal_interface.settings.translation == interface.translation
    terminal.calc = EMT()
    assert float(terminal.get_potential_energy()) == pytest.approx(expected_energy, abs=2e-12)
    np.testing.assert_allclose(terminal.positions, expected_positions, atol=2e-10, rtol=0)
    np.testing.assert_allclose(terminal.cell.array, expected_cell, atol=2e-10, rtol=0)
    assert result.max_force_eV_per_A == pytest.approx(expected_forces, abs=2e-12)
    assert result.optimizer_residual_eV_per_A == pytest.approx(
        expected_residual, abs=2e-12
    )
    assert result.constraints["effective_fmax_eV_per_A"] == 0.02
    assert result.constraints["effective_steps"] == 35
    assert result.optimizer_protocol["optimizer"] == "ASE.BFGS"
    assert result.optimizer_protocol["cell_filter"] == (
        "ASE.FrechetCellFilter" if relax_cell else None
    )
    if relax_cell:
        assert result.constraints["mask_voigt_xx_yy_zz_yz_xz_xy"] == (
            True, True, False, False, False, True
        )
        np.testing.assert_allclose(terminal.cell.array[2], original.cell.array[2], atol=1e-10, rtol=0)
        np.testing.assert_allclose(terminal.cell.array[:2, 2], original.cell.array[:2, 2], atol=1e-10, rtol=0)
    else:
        assert result.constraints["cell_fixed"] is True
        np.testing.assert_array_equal(terminal.cell.array, original.cell.array)
    np.testing.assert_array_equal(interface.to_ase().positions, original.positions)
    np.testing.assert_array_equal(interface.to_ase().cell.array, original.cell.array)
    assert interface.scientific_id == original_id
    assert result.calculator_evidence["status"] == "identified"
    with pytest.raises(TypeError):
        result.constraints["geometry_transition"]["final_volume_A3"] = -1.0
    assert (result.interface is result.terminal_interface) if result.converged else result.interface is None
    assert result.terminal_interface.settings.periodic_gap == interface.periodic_gap


def test_raw_energy_matches_ase_on_unchanged_exact_interface(candidate):
    from calm.interface.refinement.relaxation import evaluate_energy

    interface = _interface(candidate)
    atoms = interface.to_ase()
    atoms.calc = EMT()
    expected = float(atoms.get_potential_energy())
    result = evaluate_energy(interface, calculator=EMT())
    assert result.total_energy_eV == pytest.approx(expected, abs=2e-12)
    assert result.interface is interface
    assert result.settings.to_dict() == {"mode": "single_point"}
    assert result.calculator_evidence["status"] == "identified"
    assert not hasattr(result, "gamma_eV_per_A2")
    with pytest.raises(TypeError):
        result.calculator_evidence["calculator_uid"] = "tampered"
    with pytest.raises(TypeError):
        result.calculator_evidence["spec"]["model"] = "tampered"


def test_periodic_bicrystal_has_two_measured_contacts_no_external_vacuum(candidate):
    interface = _interface(candidate)
    atoms = interface.to_ase()
    normal = np.cross(atoms.cell.array[0], atoms.cell.array[1])
    normal /= np.linalg.norm(normal)
    z_a = atoms.positions[interface.side_a_indices] @ normal
    z_b = atoms.positions[interface.side_b_indices] @ normal
    h_a = float(z_a.max() - z_a.min())
    h_b = float(z_b.max() - z_b.min())
    cell_normal_length = abs(float(atoms.cell.array[2] @ normal))
    internal_gap = float(z_b.min() - z_a.max())
    periodic_gap = cell_normal_length - (float(z_b.max()) - float(z_a.min()))
    assert internal_gap == pytest.approx(interface.gap, abs=1e-10)
    assert periodic_gap == pytest.approx(interface.periodic_gap, abs=1e-10)
    assert cell_normal_length == pytest.approx(
        h_a + h_b + interface.gap + interface.periodic_gap, abs=1e-10
    )
    assert atoms.pbc.tolist() == [True, True, True]
    assert candidate.surface_a.vacuum > 0.0
    assert candidate.surface_b.vacuum > 0.0


@pytest.mark.parametrize("periodic_gap", [0.0, 1e-10])
def test_zero_and_near_zero_periodic_gap_preserve_exact_contact_geometry(
    candidate, periodic_gap
):
    interface = candidate.build(
        settings=BuildSettings(gap=1.5, periodic_gap=periodic_gap)
    )
    atoms = interface.to_ase()
    normal = np.cross(atoms.cell.array[0], atoms.cell.array[1])
    normal /= np.linalg.norm(normal)
    za = atoms.positions[interface.side_a_indices] @ normal
    zb = atoms.positions[interface.side_b_indices] @ normal
    expected_a_extent = float(
        np.ptp(candidate._matching_slab_a_atoms.positions @ normal)
    )
    expected_b_extent = float(
        np.ptp(candidate._matching_slab_b_atoms.positions @ normal)
    )
    assert float(za.max() - za.min()) == pytest.approx(expected_a_extent, abs=1e-10)
    assert float(zb.max() - zb.min()) == pytest.approx(expected_b_extent, abs=1e-10)
    assert float(zb.min() - za.max()) == pytest.approx(1.5, abs=1e-11)
    pbc_length = abs(float(atoms.cell.array[2] @ normal))
    observed_periodic_gap = pbc_length - float(zb.max() - za.min())
    assert observed_periodic_gap == pytest.approx(periodic_gap, abs=1e-11)
    assert pbc_length == pytest.approx(
        expected_a_extent + expected_b_extent + 1.5 + periodic_gap,
        abs=1e-10,
    )


def test_borrowed_calculator_remains_caller_owned(candidate):
    from calm.interface.refinement.relaxation import evaluate_energy, relax_interface

    class Borrowed(_EmtEvidence):
        closed = False

        def close(self):
            self.closed = True

    interface = _interface(candidate)
    calculator = Borrowed()
    relax_interface(interface, calculator=calculator, fmax=100.0, steps=2)
    evaluate_energy(interface, calculator=calculator)
    assert calculator.closed is False
    assert interface.to_ase().calc is None


def test_owned_potential_calculator_is_released(candidate, monkeypatch):
    from calm.calculators.runtime import ResolvedCalculator
    from calm.interface.refinement.relaxation import evaluate_energy
    from calm.calculators.potential import Potential

    released = []
    evidence = _interface(candidate).surface_a.material.optimization["calculator"]
    calculator_instance = _EmtEvidence()
    from calm.calculators import runtime

    monkeypatch.setattr(
        runtime,
        "create_calculator_from_potential",
        lambda potential: ResolvedCalculator(
            calculator=calculator_instance,
            ownership="owned",
            evidence=evidence,
            _release=lambda: released.append(True),
        ),
    )
    result = evaluate_energy(
        _interface(candidate), potential=Potential("test", "emulated")
    )
    assert result.status == "completed"
    assert released == [True]


def test_deliberate_nonconvergence_returns_terminal_only(candidate):
    import calm
    from calm.interface.refinement.relaxation import relax_interface

    interface = _interface(candidate)
    result = relax_interface(
        interface,
        calculator=_EmtEvidence(),
        fmax=1e-12,
        steps=1,
        relax_cell=False,
    )
    with pytest.raises(calm.UnsupportedOperationError, match="maximum_steps_reached.*terminal_interface"):
        result.require_converged()
    assert result.status == "nonconverged"
    assert result.converged is False
    assert result.interface is None
    assert result.terminal_interface is not None
    assert result.n_steps == 1
    assert result.optimizer_residual_eV_per_A > result.settings.fmax
    assert result.termination_reason == "maximum_steps_reached"
    assert result.terminal_interface.history[-1]["termination_reason"] == (
        "maximum_steps_reached"
    )


def test_standalone_relaxation_and_energy_have_no_project_dependency(candidate):
    from calm.interface.refinement.relaxation import evaluate_energy, relax_interface

    interface = _interface(candidate)
    assert relax_interface(
        interface, calculator=_EmtEvidence(), steps=2, fmax=100.0
    ).status == "completed"
    assert evaluate_energy(interface, calculator=EMT()).status == "completed"
    assert not hasattr(interface, "project")


def test_relaxed_interface_cannot_be_reconstructed_by_refinement(candidate):
    from unittest.mock import PropertyMock, patch

    from calm import UnsupportedOperationError
    from calm.interface.refinement.relaxation import relax_interface
    from calm.interface.refinement.scan import scan_strain_partition
    from calm.interface.refinement.registry_search import search_registry

    relaxed = relax_interface(
        _interface(candidate),
        calculator=_EmtEvidence(),
        fmax=100.0,
        steps=2,
    ).terminal_interface
    assert relaxed.stage == "relaxed"
    with pytest.raises(UnsupportedOperationError, match="do not accept relaxed") as error:
        scan_strain_partition(
            relaxed,
            calculator=_EmtEvidence(),
            target_metric="potential_energy_density_eV_per_A2",
            alphas=(0.5,),
        )
    assert isinstance(error.value, ValueError)
    with pytest.raises(UnsupportedOperationError, match="does not accept relaxed"):
        search_registry(relaxed, calculator=_EmtEvidence(), steps=1, seed=1)
    with patch.object(type(relaxed), "candidate", new_callable=PropertyMock, return_value=None):
        with pytest.raises(UnsupportedOperationError, match="require a candidate-built Interface"):
            scan_strain_partition(relaxed, calculator=_EmtEvidence())


def test_second_relaxation_composes_cell_deformation_and_protects_history(candidate):
    from calm.interface.refinement.relaxation import relax_interface

    source = _interface(candidate)
    first = relax_interface(
        source,
        calculator=_EmtEvidence(),
        fmax=0.02,
        steps=8,
        relax_cell=True,
    ).terminal_interface
    first_info = first.to_ase().info["calm:interface_relaxation_deformation"]
    second = relax_interface(
        first,
        calculator=_EmtEvidence(),
        fmax=0.02,
        steps=8,
        relax_cell=True,
    ).terminal_interface
    second_info = second.to_ase().info["calm:interface_relaxation_deformation"]
    assert second.history[-1]["input_interface_id"] == first.scientific_id
    assert second.history[-1]["converged"] is second.to_ase().info[
        "calm:relaxation_calculator_uid"
    ]["converged"]
    with pytest.raises(TypeError):
        second.history[-1]["settings"]["steps"] = 1
    assert second.history[-1]["settings"] == {
        "fmax": 0.02,
        "steps": 8,
        "relax_cell": True,
    }
    assert second_info["composition_count"] == first_info["composition_count"] + 1
    assert second.scientific_id != first.scientific_id
    np.testing.assert_allclose(
        second.to_ase().cell.array[2], first.to_ase().cell.array[2], atol=1e-10, rtol=0
    )
    history = second.history
    with pytest.raises(TypeError):
        history[-1]["input_interface_id"] = "tampered"
    assert second.history[-1]["input_interface_id"] == first.scientific_id


def test_relaxation_controls_change_identity_without_geometry_change(candidate):
    from calm.interface.refinement.relaxation import relax_interface

    source = _interface(candidate)
    loose = relax_interface(
        source,
        calculator=_EmtEvidence(),
        fmax=100.0,
        steps=1,
        relax_cell=False,
    ).terminal_interface
    stricter = relax_interface(
        source,
        calculator=_EmtEvidence(),
        fmax=100.0,
        steps=2,
        relax_cell=False,
    ).terminal_interface
    np.testing.assert_array_equal(loose.to_ase().positions, stricter.to_ase().positions)
    assert loose.scientific_id != stricter.scientific_id
    assert loose.history[-1]["settings"]["steps"] == 1
    assert stricter.history[-1]["settings"]["steps"] == 2


def test_interface_identity_changes_when_only_periodic_contact_gap_changes(candidate):
    first = candidate.build(gap=2.4, periodic_gap=2.4)
    second = candidate.build(gap=2.4, periodic_gap=2.7)
    assert first.scientific_id != second.scientific_id


def test_legacy_interface_string_representation_is_preserved():
    from calm.interface.model import Interface

    atoms = tutorial_structure("cu")
    legacy = Interface._from_legacy_build(
        prototype=type("Prototype", (), {"slab_a": None, "slab_b": None, "prototype_uid": "legacy"})(),
        prototype_uid="legacy",
        strained_uid="legacy",
        strain_state=type("Strain", (), {"alpha": 0.5})(),
        build_config=type(
            "Build", (),
            {"z_padding": 1.0, "vacuum_padding": 5.0, "translation_frac": (0.0, 0.0)},
        )(),
        atoms=atoms,
        lower_indices=np.arange(len(atoms) // 2),
        upper_indices=np.arange(len(atoms) // 2, len(atoms)),
    )
    assert "Interface(stage='built'" in repr(legacy)


class _EnergyPayload(_EmtEvidence):
    """Return controlled energy without changing ASE's real force/stress path."""

    def __init__(self, response):
        super().__init__()
        self.response = response
        self.executions = 0

    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        self.executions += 1
        self.results["energy"] = self.response(atoms, self.executions)


@pytest.mark.parametrize("bad", [True, "1.25", np.array([1.25]), np.nan, np.inf, np.ma.array(-5000.0, mask=True)])
def test_public_interface_energy_rejects_malformed_calculator_scalar(candidate, bad):
    import calm

    calculator = _EnergyPayload(lambda atoms, count: bad)
    with pytest.raises(calm.CalculationError, match="(real numeric|non-finite)"):
        calm.evaluate_energy(_interface(candidate), calculator=calculator)
    assert calculator.executions == 1


@pytest.mark.parametrize("valid", [2, 1.25, np.float64(1.25), np.array(1.25)])
def test_public_interface_energy_accepts_numeric_zero_dimensional_scalars(candidate, valid):
    import calm

    calculator = _EnergyPayload(lambda atoms, count: valid)
    result = calm.evaluate_energy(_interface(candidate), calculator=calculator)
    assert result.total_energy_eV == float(valid)
    assert calculator.executions == 1


@pytest.mark.parametrize("bad", ["-5000", np.array([-5000]), np.ma.array(-5000.0, mask=True)])
def test_malformed_energy_does_not_win_strain_scan_or_registry_search(candidate, bad):
    import calm

    scan_calculator = _EnergyPayload(
        lambda atoms, count: -500 if count != 2 else bad,
    )
    scan = calm.scan_strain_partition(
        _interface(candidate), calculator=scan_calculator, alphas=(0.0, 0.5, 1.0),
        target_metric="potential_energy_density_eV_per_A2",
    )
    assert scan.status == "partial"
    assert [item.status for item in scan.points] == ["completed", "failed", "completed"]
    assert scan.points[1].objective_value is None
    assert "real numeric" in scan.points[1].failure
    assert scan_calculator.executions == 3

    registry_calculator = _EnergyPayload(
        lambda atoms, count: -500 if count != 2 else bad,
    )
    registry = calm.search_registry(
        _interface(candidate), calculator=registry_calculator, steps=3,
        translation_step=1e-12, seed=4,
    )
    assert registry.status == "partial"
    assert [item.status for item in registry.samples[:3]] == ["completed", "failed", "completed"]
    assert registry.best_point.total_energy_eV == -500
    assert "real numeric" in registry.samples[1].failure
    assert not registry.proposal_trace[0].accepted
    assert registry_calculator.executions >= 3


@pytest.mark.parametrize(("formula", "previously_calculation_error"), [
    ("interface_excess_strained_bulk", True),
    ("work_of_separation_unrelaxed_surfaces", False),
])
def test_calculated_references_reject_malformed_ase_energy(candidate, formula, previously_calculation_error):
    import calm

    calculator = _EnergyPayload(lambda atoms, count: "1.25")
    convention = calm.EnergyConvention(formula=formula, n_interfaces=2)
    error = calm.CalculationError if previously_calculation_error else ValueError
    with pytest.raises(error, match="real numeric") as caught:
        calm.evaluate_reference_energies(
            _interface(candidate), convention=convention, calculator=calculator,
        )
    assert isinstance(caught.value, calm.CalculationError)
    assert calculator.executions == 1


@pytest.mark.parametrize(("formula", "previously_calculation_error"), [
    (None, True),
    ("interface_excess_strained_bulk", True),
    ("work_of_separation_unrelaxed_surfaces", False),
])
def test_bad_array_adapter_stays_chained_at_public_energy_boundaries(
    candidate, formula, previously_calculation_error,
):
    import calm

    class _BrokenArray:
        def __array__(self, dtype=None, copy=None):
            raise RuntimeError("adapter failed to expose energy")

    calculator = _EnergyPayload(lambda atoms, count: _BrokenArray())
    error = calm.CalculationError if previously_calculation_error else ValueError
    with pytest.raises(error, match="adapter failed to expose energy") as exc:
        if formula is None:
            calm.evaluate_energy(_interface(candidate), calculator=calculator)
        else:
            convention = calm.EnergyConvention(formula=formula, n_interfaces=2)
            calm.evaluate_reference_energies(
                _interface(candidate), convention=convention, calculator=calculator,
            )
    assert isinstance(exc.value, calm.CalculationError)
    assert isinstance(exc.value.__cause__, RuntimeError)
    assert calculator.executions == 1


def test_optimizers_do_not_certify_invalid_terminal_energy(candidate):
    import calm

    interface = _interface(candidate)
    # ASE formats the objective before CALM validates the terminal result.
    # Boolean values reach that boundary without tripping ASE's own formatter.
    calculator = _EnergyPayload(lambda atoms, count: True)
    with pytest.raises(calm.CalculationError, match="real numeric"):
        calm.relax_interface(
            interface, calculator=calculator, steps=1, fmax=10.0, relax_cell=False,
        )
    assert calculator.executions >= 1
    calculator = _EnergyPayload(lambda atoms, count: True)
    with pytest.raises(calm.CalculationError, match="real numeric"):
        calm.optimize_bulk(
            interface.surface_a.material, calculator=calculator,
            steps=1, fmax=10.0, relax_cell=False,
        )
    assert calculator.executions >= 1


def test_relaxed_adhesion_rejects_masked_energy_from_side_b(candidate):
    import calm

    evaluated_masked_nickel = False

    def response(atoms, count):
        nonlocal evaluated_masked_nickel
        if set(atoms.get_chemical_symbols()) == {"Ni"}:
            evaluated_masked_nickel = True
            return np.ma.array(-5000.0, mask=True)
        return -500.0

    calculator = _EnergyPayload(response)
    settings = calm.RelaxSettings(fmax=100.0, steps=2, relax_cell=False)
    target = calm.relax_interface(
        _interface(candidate), calculator=calculator, settings=settings
    )
    assert target.converged
    convention = calm.EnergyConvention(
        formula="work_of_adhesion_relaxed_surfaces", n_interfaces=2
    )
    assert target.require_converged() is target.interface
    with pytest.raises(ValueError, match="Isolated surface relaxation failed.*masked") as caught:
        calm.evaluate_reference_energies(
            target, convention=convention, calculator=calculator,
            surface_relaxation=settings,
        )
    assert isinstance(caught.value, calm.CalculationError)
    assert "side B" in str(caught.value)
    assert evaluated_masked_nickel


def test_surface_execution_preserves_both_catches_for_already_typed_provider_errors(candidate):
    import calm

    failure = calm.CalculationError("provider could not evaluate the slab")

    def fail(atoms, count):
        raise failure

    calculator = _EnergyPayload(fail)
    convention = calm.EnergyConvention(formula="work_of_separation_unrelaxed_surfaces", n_interfaces=2)
    with pytest.raises(calm.CalculationError, match="surface A") as caught:
        calm.evaluate_reference_energies(_interface(candidate), convention=convention, calculator=calculator)
    assert isinstance(caught.value, ValueError)
    assert caught.value.__cause__ is failure
    assert calculator.executions == 1
