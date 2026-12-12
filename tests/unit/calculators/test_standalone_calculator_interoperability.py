"""M04a standalone calculator borrowing and Potential resolution tests."""

from __future__ import annotations

import numpy as np
import pytest
from dataclasses import replace
from ase.calculators.calculator import Calculator, all_changes
from ase.calculators.emt import EMT

from calm.bulk.material import Material
from calm.calculators.exceptions import CalculatorFingerprintError
from calm.calculators.identity import calculator_identity_evidence, resolved_spec_identity_evidence
from calm.calculators.runtime import resolve_calculator, resolve_calculator_inputs
from calm.calculators.runtime import operation_calculator_identity
from calm.calculators.spec import CalculatorSpec
from calm.public.inputs.potentials import Potential
from calm.structure.tutorials import tutorial_structure


class DeterministicForceCalculator(Calculator):
    implemented_properties = ["energy", "forces"]

    def __init__(self):
        super().__init__()
        self.calls = 0
        self.parameters.update({"spring_constant": 2.0})

    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        self.calls += 1
        positions = np.asarray(self.atoms.positions, dtype=np.float64)
        if "energy" in properties:
            self.results["energy"] = float(np.sum(positions**2))
        if "forces" in properties:
            self.results["forces"] = -2.0 * positions


class DeclaredDeterministicCalculator(DeterministicForceCalculator):
    def __init__(self):
        super().__init__()
        self.calm_spec = {
            "schema_version": 1,
            "family": "test",
            "model": "deterministic-harmonic",
            "version": "1",
            "source": "unit-test",
            "device": None,
            "dtype": None,
            "options": {"spring_constant": 2.0},
        }


class OpaqueCalculator(Calculator):
    implemented_properties = ["energy"]

    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        self.results["energy"] = 0.0


class UIDCalculator(OpaqueCalculator):
    calm_uid = "calc:test-opaque"


class UnknownDeterministicCalculator(Calculator):
    implemented_properties = ["energy", "forces"]

    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        if "energy" in properties:
            self.results["energy"] = 0.0
        if "forces" in properties:
            self.results["forces"] = np.zeros_like(self.atoms.positions)


@pytest.fixture
def material():
    return Material.from_ase(tutorial_structure("cu"))


def _evaluate(calculator, material):
    atoms = material.to_ase()
    atoms.calc = calculator
    return atoms.get_potential_energy(), atoms.get_forces()


def test_direct_emt_and_potential_emt_energy_and_force_agree(material):
    direct = EMT()
    direct_energy, direct_forces = _evaluate(direct, material)
    potential = Potential(family="ase", model="EMT")
    with resolve_calculator(potential=potential) as resolved:
        assert resolved.ownership == "owned"
        spec_energy, spec_forces = _evaluate(resolved.calculator, material)
        assert resolved.evidence["status"] == "identified"
        assert resolved.evidence["family"] == "ase"
        assert resolved.evidence["model"] == "EMT"
        assert resolved.evidence["options"] == {}
    assert spec_energy == pytest.approx(direct_energy, abs=1e-13)
    np.testing.assert_allclose(spec_forces, direct_forces, atol=1e-13, rtol=0)


def test_direct_calculator_is_borrowed_and_material_remains_detached(material):
    calculator = DeclaredDeterministicCalculator()
    before = material.to_ase()
    resolved = resolve_calculator_inputs(calculator=calculator)
    assert resolved.ownership == "borrowed"
    assert resolved.calculator is calculator
    assert resolved.evidence["status"] == "identified"
    results = material.single_point(calculator=calculator)
    assert np.isfinite(results["properties"]["energy"])
    assert results["properties"]["forces"].shape == (len(before), 3)
    assert results["units"] == {"energy": "eV", "forces": "eV/angstrom"}
    assert results["calculator"]["options"]["spring_constant"] == 2.0
    assert calculator.calls > 0
    assert material.to_ase().calc is None
    np.testing.assert_array_equal(material.to_ase().positions, before.positions)


def test_direct_emt_uid_agrees_with_its_reconstructible_spec():
    calculator = EMT(asap_cutoff=True)
    evidence = calculator_identity_evidence(calculator)
    assert evidence["calculator_uid"] == operation_calculator_identity(
        calculator=calculator
    )["calculator_uid"]
    assert evidence["options"] == dict(calculator.parameters)

    calculator.calm_uid = "calc:unrelated-instance-id"
    # Configuration identity remains anchored to the resolved physical settings;
    # the caller-supplied label cannot contradict that reconstruction record.
    assert calculator_identity_evidence(calculator)["calculator_uid"] != calculator.calm_uid


def test_unknown_direct_calculator_can_run_but_is_not_identified(material, monkeypatch):
    calculator = UnknownDeterministicCalculator()
    resolved = resolve_calculator_inputs(calculator=calculator)
    assert resolved.ownership == "borrowed"
    assert resolved.evidence["status"] == "unknown"
    assert resolved.evidence["calculator_uid"] is None
    result = material.single_point(calculator=calculator, properties=("energy",))
    assert result["calculator"]["status"] == "unknown"
    assert "limitation" in result["calculator"]
    from calm.calculators import identity
    monkeypatch.setattr(identity, "get_calculator_uid", lambda _calculator: "calc:test-raw")
    known_attributed = UnknownDeterministicCalculator()
    known_attributed.calm_uid = "calc:test-raw"
    with pytest.raises(CalculatorFingerprintError):
        resolve_calculator_inputs(calculator=known_attributed, require_identified=True)
    opaque = OpaqueCalculator()
    assert calculator_identity_evidence(opaque)["status"] == "unknown"
    with pytest.raises(CalculatorFingerprintError):
        resolve_calculator_inputs(calculator=opaque, require_identified=True)
    assert resolve_calculator_inputs(calculator=UIDCalculator()).evidence["calculator_uid"] == "calc:test-opaque"


def test_live_calculator_resources_are_unchanged_and_not_closed(material):
    class TrackedCalculator(DeclaredDeterministicCalculator):
        def __init__(self):
            super().__init__()
            self.closed = False

        def close(self):
            self.closed = True

    calculator = TrackedCalculator()
    parameters = dict(calculator.parameters)
    before = material.to_ase()
    material.single_point(calculator=calculator)
    assert not calculator.closed
    assert dict(calculator.parameters) == parameters
    assert material.to_ase().calc is None
    np.testing.assert_array_equal(material.to_ase().positions, before.positions)


def test_provider_spec_provenance_does_not_depend_on_runtime_annotations(monkeypatch):
    from calm.calculators import runtime

    unannotated_runtime = UnknownDeterministicCalculator()
    unannotated_runtime.clean = lambda: None
    monkeypatch.setattr(
        runtime, "construct_calculator", lambda _spec, quiet=False: unannotated_runtime
    )
    potential = Potential(family="ase", model="EMT")
    resolved = resolve_calculator_inputs(potential=potential)
    assert resolved.calculator is unannotated_runtime
    assert resolved.evidence["spec"] == potential.to_spec()
    assert resolved.evidence["calculator_uid"] == resolved_spec_identity_evidence(
        CalculatorSpec.from_dict(potential.to_spec())
    )["calculator_uid"]


def test_potential_snapshots_constructor_options():
    options = {"device_option": {"precision": 32}}
    potential = Potential(family="test", model="model", options=options)
    initial_fingerprint = potential.fingerprint()
    options["device_option"]["precision"] = 64
    assert potential.fingerprint() == initial_fingerprint
    with pytest.raises(TypeError):
        potential.options["new"] = True
    spec = CalculatorSpec(family="test", model="model", options={"nested": {"x": 1}})
    from_spec = Potential(family="test", model="model", options=spec.options)
    assert from_spec.to_spec()["options"] == {"nested": {"x": 1}}
    replaced = replace(from_spec, quiet=True)
    assert replaced.to_spec()["options"] == {"nested": {"x": 1}}


def test_reusable_potential_does_not_keep_runtime_or_require_persistence():
    potential = Potential(family="ase", model="EMT")
    first = resolve_calculator_inputs(potential=potential)
    second = resolve_calculator_inputs(potential=potential)
    assert first.calculator is not second.calculator
    assert not any(isinstance(value, Calculator) for value in vars(potential).values())
    assert first.evidence["spec"]["family"] == "ase"
    assert first.evidence["spec"]["model"] == "EMT"


def test_potential_nested_options_are_deeply_snapshotted():
    source = {"nested": {"precision": 32}}
    potential = Potential(family="test", model="deterministic", options=source)
    source["nested"]["precision"] = 64
    assert potential.to_spec()["options"] == {"nested": {"precision": 32}}
    with pytest.raises(TypeError):
        potential.options["nested"]["precision"] = 64


@pytest.mark.parametrize(
    "kwargs,exception",
    [
        ({}, ValueError),
        ({"calculator": EMT(), "potential": Potential("ase", "EMT")}, ValueError),
        ({"calculator": object()}, TypeError),
        ({"potential": object()}, TypeError),
    ],
)
def test_resolution_validates_exclusive_inputs(kwargs, exception):
    with pytest.raises(exception):
        resolve_calculator_inputs(**kwargs)


def test_invalid_material_property_requests_fail_before_execution(material):
    calculator = DeterministicForceCalculator()
    for props in ((), ("unknown",), ("energy", "energy"), ["energy"]):
        with pytest.raises((TypeError, ValueError)):
            material.single_point(calculator=calculator, properties=props)
    assert calculator.calls == 0


def test_potential_runtime_is_not_cached_or_attached_to_snapshot(material):
    potential = Potential(family="ase", model="EMT")
    with resolve_calculator(potential=potential) as first:
        first_runtime = first.calculator
    with resolve_calculator(potential=potential) as second:
        assert first_runtime is not second.calculator
    assert not any(isinstance(value, Calculator) for value in vars(potential).values())
    assert material.to_ase().calc is None


def test_calculator_context_closes_only_owned_runtime(monkeypatch):
    class Releasable(DeclaredDeterministicCalculator):
        def __init__(self):
            super().__init__()
            self.close_calls = 0

        def close(self):
            self.close_calls += 1

    from calm.calculators import runtime
    owned = Releasable()
    releases = []
    monkeypatch.setattr(runtime, "construct_calculator", lambda _spec, quiet=False: owned)
    owned.calm_release_method = "clean"
    owned.clean = lambda: releases.append(True)
    with resolve_calculator(potential=Potential(family="ase", model="EMT")) as resolved:
        assert resolved.calculator is owned
    assert releases == [True]

    borrowed = Releasable()
    with resolve_calculator(calculator=borrowed) as resolved:
        assert resolved.calculator is borrowed
    assert borrowed.close_calls == 0


def test_unavailable_provider_fails_without_fallback(monkeypatch):
    from calm.calculators import api as calculator_api
    from calm.calculators.exceptions import OptionalDependencyError

    def unavailable(spec):
        raise OptionalDependencyError(f"provider unavailable for {spec.model}")

    monkeypatch.setattr(calculator_api, "make_calculator", unavailable)
    with pytest.raises(OptionalDependencyError, match="provider unavailable"):
        resolve_calculator_inputs(potential=Potential(family="ase", model="EMT"))
