"""Energy derivation must bind the files used for each calculation."""

from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
from ase import Atoms
from ase.calculators.calculator import Calculator, all_changes

import calm
from calm.calculators import registry


class Volume(Calculator):
    implemented_properties = ["energy", "forces"]

    def __init__(self, slope):
        super().__init__()
        self.slope = slope

    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        self.results = {
            "energy": self.slope * self.atoms.get_volume(),
            "forces": np.zeros((len(self.atoms), 3)),
        }


class VolumeProvider(registry.CalculatorProvider):
    family = "volume"

    def create(self, spec):
        return Volume(float(Path(spec.model).read_text()))


@pytest.fixture(scope="module")
def interface():
    surfaces = []
    for symbols, length in (("LiON", 3), ("MgFC", 4.5)):
        atoms = Atoms(symbols, cell=[length, 5, 6], pbc=True, scaled_positions=[
            (.17, .41, .09), (.72, .34, .43), (.51, .86, .73),
        ])
        surfaces.append(calm.generate_surfaces(
            atoms, miller=(0, 0, 1), layers=2, vacuum=6
        ).one(termination_shift=0))
    search = calm.search_interfaces(*surfaces, settings=calm.SearchSettings(
        max_supercell_index=1, max_principal_strain=.42, surface_symmetry_mode="identity_only",
    ))
    return search[0].build(alpha=0, gap=1.8)


@pytest.fixture
def model(tmp_path, monkeypatch):
    providers = registry.CalculatorRegistry()
    providers.register(VolumeProvider())
    monkeypatch.setattr(registry, "_DEFAULT_REGISTRY", providers)
    path = tmp_path / "slope"
    path.write_text(".01")
    return path, calm.Potential("volume", str(path))


BULK = calm.EnergyConvention("interface_excess_strained_bulk", n_interfaces=2)
SURFACE = calm.EnergyConvention("work_of_separation_unrelaxed_surfaces", n_interfaces=2)


@pytest.mark.parametrize(
    ("convention", "controls", "padding"),
    [(BULK, {}, None), (SURFACE, {}, 10.0), (SURFACE, {"reference_vacuum": 6.0}, 6.0)],
)
def test_resource_change_at_one_path(interface, model, convention, controls, padding):
    path, potential = model
    first = calm.evaluate_energy(interface, potential=potential)
    refs = calm.evaluate_reference_energies(
        interface, potential=potential, convention=convention, **controls
    )
    path.write_text(".02")
    second = calm.evaluate_energy(interface, potential=potential)
    changed = calm.evaluate_reference_energies(
        interface, potential=potential, convention=convention, **controls
    )
    path.unlink()  # All further comparisons must be offline.

    def derive(raw, reference):
        return calm.derive_interfacial_energy(raw, reference, convention=convention).value_eV_per_A2

    assert first.calculator_evidence["calculator_uid"] == second.calculator_evidence["calculator_uid"]
    assert first.calculator_evidence["resource_sha256"] != second.calculator_evidence["resource_sha256"]
    if convention == BULK:
        # V = 15 × 23.52, four formula units at 90 Å³ each, two contacts.
        for p, energy, reference in ((.01, first, refs), (.02, second, changed)):
            assert derive(energy, reference) == pytest.approx(p * (352.8 - 360) / 30, abs=1e-12)
    else:
        # Four isolated faces replace two 1.8 Å contacts. Divide the
        # volume change by the area of both interfaces.
        length = (4 * padding - 2 * 1.8) / 2
        assert derive(first, refs) == pytest.approx(.01 * length, abs=1e-12)
        assert derive(second, changed) == pytest.approx(.02 * length, abs=1e-12)
    for raw, reference in ((first, changed), (second, refs)):
        with pytest.raises(calm.IncompatibleReferenceError, match="resource"):
            derive(raw, reference)
    with pytest.raises(ValueError, match="resource"):
        mixed = replace(refs, references=(refs.reference_a, changed.reference_b))
        derive(first, mixed)


@pytest.mark.parametrize("family", ["volume", "ase"])
def test_borrowed_model_cannot_attest_loaded_bytes(interface, model, family):
    path, potential = model
    borrowed = Volume(.01)
    borrowed.calm_spec = {**potential.to_spec(), "family": family}
    energy = calm.evaluate_energy(interface, calculator=borrowed)
    path.unlink()
    with pytest.raises(ValueError, match="resource"):
        refs = calm.evaluate_reference_energies(interface, calculator=borrowed, convention=BULK)
        calm.derive_interfacial_energy(energy, refs, convention=BULK)


def test_relaxed_target_requires_same_resources(interface, model):
    path, potential = model
    relaxed = calm.relax_interface(interface, potential=potential, steps=1)
    assert relaxed.converged
    path.write_text(".02")
    with pytest.raises(ValueError, match="resource"):
        calm.evaluate_reference_energies(relaxed, potential=potential, convention=BULK)


def test_project_keeps_original_resource_evidence(tmp_path, interface, model):
    pytest.importorskip("sqlalchemy")
    path, potential = model
    directory = tmp_path / "project"
    with calm.open_project(directory, potential=potential) as project:
        first = calm.evaluate_energy(interface, potential=potential)
        refs = calm.evaluate_reference_energies(interface, potential=potential, convention=BULK)
        project.save(first, name="raw")
        project.save(refs, name="refs")
        path.write_text(".02")
        changed = calm.evaluate_energy(interface, potential=potential)
        with pytest.raises(calm.ProjectPersistenceError):
            project.save(changed, name="wrong")
    with pytest.raises(calm.ProjectPersistenceError, match="resources"):
        calm.open_project(directory, potential=potential)
    with calm.open_project(directory, read_only=True) as project:
        assert project.names() == ("raw", "refs")
        result = calm.derive_interfacial_energy(project.load("raw"), project.load("refs"), convention=BULK)
        assert result.value_eV_per_A2 == pytest.approx(-.0024)

def test_auxiliary_file_cannot_stand_in_for_a_missing_model(interface, model, monkeypatch):
    path, _ = model
    monkeypatch.chdir(path.parent)
    Path("aux").write_bytes(b"auxiliary data")
    potential = calm.Potential("volume", path.name, options={"weights_path": "aux"})
    raw = calm.evaluate_energy(interface, potential=potential)
    refs = calm.evaluate_reference_energies(interface, potential=potential, convention=BULK)
    evidence = dict(raw.calculator_evidence)
    evidence["resource_sha256"] = {"aux": evidence["resource_sha256"]["aux"]}
    raw = replace(raw, calculator_evidence=evidence)
    sides = tuple(replace(side, calculator_evidence=evidence) for side in refs.references)
    with pytest.raises(ValueError, match="resource"):
        incomplete = replace(refs, calculator_evidence=evidence, references=sides)
        calm.derive_interfacial_energy(raw, incomplete, convention=BULK)


def test_uid_only_target_cannot_derive_energy(interface):
    potential = calm.Potential("ase", "LJ")
    raw = calm.evaluate_energy(interface, potential=potential)
    refs = calm.evaluate_reference_energies(interface, potential=potential, convention=BULK)
    partial = replace(raw, calculator_evidence={
        "status": "identified", "calculator_uid": raw.calculator_evidence["calculator_uid"],
    })
    with pytest.raises(calm.IncompatibleReferenceError, match="resource"):
        calm.derive_interfacial_energy(partial, refs, convention=BULK)
