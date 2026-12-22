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


@pytest.mark.parametrize("changed", ["A", "B", "AB"])
@pytest.mark.parametrize("resource", ["slope", "aux"])
def test_refinement_rejects_changed_preparation_resources_before_evaluation(
    model, monkeypatch, changed, resource,
):
    path, _ = model
    aux = path.with_name("aux")
    aux.write_text(".01")
    potential = calm.Potential("volume", str(path), options={"weights_path": str(aux)})
    target = path.with_name(resource)
    surfaces = []
    for side, symbol in zip("AB", ("cu", "ni"), strict=True):
        target.write_text(".01" if side in changed else ".02")
        bulk = calm.optimize_bulk(
            calm.Material.from_ase(calm.tutorial_structure(symbol)),
            potential=potential, relax_cell=False, steps=5,
        ).require_converged()
        surfaces.append(calm.generate_surfaces(bulk, miller=(1, 0, 0), layers=3).one())
    built = calm.search_interfaces(
        *surfaces, max_supercell_index=2, max_principal_strain=.1, max_atoms=50,
    ).require_best().build(gap=2)
    operations = (
        (calm.scan_strain_partition, dict(
            alphas=(0., .5, 1.), target_metric="potential_energy_density_eV_per_A2",
        )),
        (calm.search_registry, dict(steps=2, seed=0)),
        (calm.relax_interface, dict(steps=5)),
    )
    if changed == "AB":
        target.write_text(".01")
        borrowed = Volume(.01)
        borrowed.calm_spec = potential.to_spec()
        for operation, options in operations:
            result = operation(built, potential=potential, **options)
            assert result.status == "completed"
            if operation is not calm.relax_interface:
                assert result.best_point.objective_value == pytest.approx(.1113)
            assert operation(built, calculator=borrowed, **options).status == "completed"
    target.write_text(".02")
    current = potential.identity()
    for side, surface in zip("AB", surfaces, strict=True):
        prepared = surface.material.optimization["calculator"]
        assert current["calculator_uid"] == prepared["calculator_uid"]
        assert (current["resource_sha256"] != prepared["resource_sha256"]) == (side in changed)
    calls = []
    original = Volume.calculate

    def counted(self, *args, **kwargs):
        calls.append(self)
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Volume, "calculate", counted)
    for operation, options in operations:
        with pytest.raises(ValueError, match=rf"bulk {changed[0]}.*{resource}.*[Rr]estore"):
            operation(built, potential=potential, **options)
        assert not calls
        if changed != "AB":
            borrowed = Volume(.01)
            borrowed.calm_spec = potential.to_spec()
            with pytest.raises(ValueError, match=rf"bulk B.*{resource}.*[Rr]estore"):
                operation(built, calculator=borrowed, **options)
            assert not calls


@pytest.mark.parametrize("model, options", [
    ("LJ", {"eps": 2}), ("LJ", {"smooth": "False"}), ("LJ", {"sigma": True}),
    ("LJ", {"smooth": True, "ro": 3., "rc": 2.}), ("EMT", {"asap_cutoff": "False"}),
    ("EMT", {"asap_cutoffs": True}), ("Morse", {"rcut2": 1}), ("Morse", {"rho0": "6"}),
    ("Morse", {"epsilon": False}), ("LJ", {"restart": "state"}),
    ("EMT", {"parameters": "file"}), ("Morse", {"parameters": "file"}),
])
def test_unsupported_ase_settings_do_not_issue_identity(model, options):
    potential = calm.Potential("ase", model, options=options)
    for action in (potential.check, potential.identity, potential.calculator):
        with pytest.raises(ValueError, match=next(iter(options)) + "|ro|rcut"):
            action()


@pytest.mark.parametrize("model, options", [
    ("EMT", {"asap_cutoff": True}),
    ("LJ", {"epsilon": np.float64(2.), "sigma": 1.1, "smooth": True, "ro": 2.7, "rc": 4.}),
    ("Morse", {"epsilon": 1.3, "rho0": 5, "r0": 2., "rcut1": 1.7, "rcut2": 2.6}),
])
def test_inline_ase_parameters_match_direct_results(model, options):
    from ase.calculators.emt import EMT
    from ase.calculators.lj import LennardJones
    from ase.calculators.morse import MorsePotential

    atoms = calm.tutorial_structure("cu")
    material = calm.Material.from_ase(atoms)
    atoms.calc = {"EMT": EMT, "LJ": LennardJones, "Morse": MorsePotential}[model](**options)
    potential = calm.Potential("ase", model, options=options)
    assert potential.check()
    point = material.single_point(potential=potential)
    assert point["properties"]["energy"] == pytest.approx(atoms.get_potential_energy())


def test_unattested_historical_ase_record_is_inspectable_only(interface, tmp_path, monkeypatch):
    from ase.calculators.calculator import Parameters

    path = tmp_path / "parameters"
    Parameters(epsilon=.5).write(path)
    pot = calm.Potential("ase", "LJ", options={"parameters": str(path)})
    project_path = tmp_path / "legacy"
    manifest = tmp_path / "saved.jsonl"
    # Simulate the former provider accepting a path as part of its inline options.
    with monkeypatch.context() as old:
        old.setattr(registry, "validate_ase_options", lambda *args: None)
        with calm.open_project(project_path, potential=pot) as project:
            project.save(interface, name="built")
            raw = project.calculate(interface, name="joined")
            project.export_manifest(manifest, result="joined")
        Parameters(epsilon=1.5).write(path)
        refs = calm.evaluate_reference_energies(interface, potential=pot, convention=SURFACE)
    for missing in (False, True):
        if missing:
            path.unlink()
        assert calm.verify_manifest(manifest, potential=pot)["status"] == "unverifiable"
        with pytest.raises(ValueError, match="parameters"):
            pot.calculator()
        with calm.open_project(project_path, create=False) as project:
            saved = project.load("joined")
            assert saved.total_energy_eV == raw.total_energy_eV
            with pytest.raises(calm.UnsupportedOperationError, match="parameters"):
                saved.require_source(interface, calculator_uid=raw.calculator_evidence["calculator_uid"])
            with pytest.raises(calm.ProjectPersistenceError, match="parameters"):
                project.check_reuse(interface, operation="evaluate_energy", name="joined")
            with pytest.raises(calm.ProjectPersistenceError, match="parameters"):
                project.calculate(interface, name="joined", reuse=True)
            with pytest.raises(calm.IncompatibleReferenceError, match="resource"):
                calm.derive_interfacial_energy(saved, refs, convention=SURFACE)


def test_manifest_cannot_match_boolean_energy_or_different_inline_settings(tmp_path, interface):
    manifest = tmp_path / "inline.jsonl"
    potential = calm.Potential("ase", "LJ", options={"epsilon": 1.})
    with calm.open_project(tmp_path / "inline", potential=potential) as project:
        project.save(interface, name="built")
        project.export_manifest(manifest)
    assert calm.verify_manifest(manifest, potential=potential)["status"] == "match"
    for invalid in (True, 2.):
        other = calm.Potential("ase", "LJ", options={"epsilon": invalid})
        assert calm.verify_manifest(manifest, potential=other)["status"] != "match"


def test_live_morse_neighbor_policy_and_reopening(interface, tmp_path):
    from ase.calculators.morse import MorsePotential
    from ase.neighborlist import neighbor_list
    from calm.calculators.identity import get_calculator_uid

    calls = []

    def capped(quantities, atoms, cutoff):
        calls.append(cutoff)
        return neighbor_list(quantities, atoms, min(cutoff, 2.5))

    pot = calm.Potential("ase", "Morse", options={"r0": 2.0})
    standard = pot.calculator()
    altered = MorsePotential(r0=2.0, neighbor_list=capped)
    altered.calm_uid = get_calculator_uid(standard)
    altered.calm_spec = pot.to_spec()
    raw = calm.evaluate_energy(interface, calculator=standard)
    custom = calm.evaluate_energy(interface, calculator=altered)
    assert custom.calculator_evidence["status"] == "unknown"
    assert custom.calculator_evidence["calculator_uid"] is None
    with pytest.raises(calm.UnsupportedOperationError, match="identity"):
        custom.require_source(interface, calculator_uid=altered.calm_uid)
    assert custom.total_energy_eV == altered.get_potential_energy(interface.to_ase())
    assert custom.total_energy_eV != raw.total_energy_eV
    assert raw.total_energy_eV == MorsePotential(r0=2.0).get_potential_energy(interface.to_ase())
    refs = calm.evaluate_reference_energies(interface, calculator=standard, convention=SURFACE)
    result = calm.derive_interfacial_energy(raw, refs, convention=SURFACE)
    calls.clear()
    with pytest.raises(ValueError, match="neighbor_list"):
        get_calculator_uid(altered)
    with pytest.raises(ValueError, match="identified"):
        calm.evaluate_reference_energies(interface, calculator=altered, convention=SURFACE)
    with pytest.raises(ValueError, match="identified"):
        calm.derive_interfacial_energy(custom, refs, convention=SURFACE)
    with calm.open_project(tmp_path / "study", potential=pot) as project:
        project.save(interface, name="built")
        with pytest.raises(calm.ProjectPersistenceError, match="neighbor_list"), project.record():
            calm.evaluate_energy(interface, calculator=altered)
        project.save(result, name="standard")
        project.calculate(interface, name="declared")
        manifest = project.export_manifest(tmp_path / "study.jsonl", result="declared")
    assert not calls
    assert calm.verify_manifest(manifest, potential=pot)["status"] == "match"
    with calm.open_project(tmp_path / "study", create=False) as project:
        assert project.load("standard").value_J_per_m2 == result.value_J_per_m2
        assert project.calculate(interface, name="declared", reuse=True).total_energy_eV == raw.total_energy_eV


def test_old_morse_parameters_are_inspectable_only(interface, tmp_path, monkeypatch):
    pot = calm.Potential("ase", "Morse")
    current = pot.to_spec()
    with monkeypatch.context() as old:
        old.setattr(calm.Potential, "to_spec", lambda self: {**current, "source": None})
        old.setattr(registry, "_validate_ase_spec", lambda spec: None)
        with calm.open_project(tmp_path / "old", potential=pot) as project:
            project.save(interface, name="built")
            raw = project.calculate(interface, name="joined")
            manifest = project.export_manifest(tmp_path / "old.jsonl")
        refs = calm.evaluate_reference_energies(interface, potential=pot, convention=SURFACE)
    assert calm.verify_manifest(manifest, potential=pot)["status"] == "unverifiable"
    with calm.open_project(tmp_path / "old", create=False) as project:
        saved = project.load("joined")
        assert saved.total_energy_eV == raw.total_energy_eV
        with pytest.raises(calm.ProjectPersistenceError, match="neighbor_list"):
            _ = project.potential
        with pytest.raises(calm.ProjectPersistenceError, match="neighbor_list"):
            project.calculate(interface, name="joined", reuse=True)
        with pytest.raises(calm.UnsupportedOperationError, match="neighbor_list"):
            saved.require_source(interface, calculator_uid=raw.calculator_evidence["calculator_uid"])
        with pytest.raises(calm.IncompatibleReferenceError, match="resource"):
            calm.derive_interfacial_energy(saved, refs, convention=SURFACE)
