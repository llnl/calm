"""Explicit, detached snapshot dataset populations."""

from dataclasses import replace

import pytest
from ase.calculators.emt import EMT

import calm
from calm.interface.energy.standalone import derive_interfacial_energy, evaluate_reference_energies
from calm.interface.refinement.relaxation import evaluate_energy, relax_interface
from calm.exceptions import ProjectPersistenceError
from calm.interface.settings import BuildSettings, EnergyConvention, RelaxSettings
from calm.project.dataset_settings import DatasetSettings
from tests.unit.project import test_snapshot_codecs_m06b3b as energy_fixtures


@pytest.fixture(scope="module")
def interface_fixture():
    return energy_fixtures.cu_ni_interface.__wrapped__()


def _thermodynamic(raw, formula):
    convention = EnergyConvention(formula, 2)
    refs = evaluate_reference_energies(raw.interface, convention=convention, calculator=EMT())
    return derive_interfacial_energy(raw, refs, convention=convention)


@pytest.mark.parametrize("schema", ["interface", "raw_energy", "thermodynamic"])
def test_snapshot_dataset_exact_population_and_detached_reopen(tmp_path, interface_fixture, monkeypatch, schema):
    interface = interface_fixture
    other = interface.candidate.build(settings=BuildSettings(alpha=.9))
    sources = (interface, other)
    if schema != "interface":
        sources = tuple(evaluate_energy(item, calculator=EMT()) for item in sources)
        if schema == "thermodynamic":
            sources = tuple(_thermodynamic(item, "interface_excess_strained_bulk") for item in sources)

    def forbidden(*args, **kwargs):
        pytest.fail("Dataset creation or validation invoked the calculator")

    monkeypatch.setattr(EMT, "calculate", forbidden)
    monkeypatch.setattr(EMT, "__init__", forbidden)
    settings = DatasetSettings(schema_version=f"calm.{schema}.v1")
    path = tmp_path / "project"
    with calm.open_project(path, potential=calm.Potential("ase", "EMT")) as project:
        dataset = project.create_dataset("explicit", iter(sources), settings=settings)
        assert project.names() == ("explicit",)
        lineage = project.lineage("explicit")
        assert lineage.root_content_id == dataset.content_id
        assert len(dataset.members) == dataset.declared_count == 2
        for ordinal, (source, member, row) in enumerate(zip(sources, dataset.members, dataset.to_rows(), strict=True)):
            assert type(member) is type(source)
            assert row["source_index"] == ordinal
            assert row["source_content_id"] == project.lineage(source).root_content_id
            state = (interface, other)[ordinal]
            assert row["interface.scientific_id"] == state.scientific_id
            assert row["interface.area_A2"] == state.area_A2
            assert row["lineage.prototype"] == state.candidate.prototype_group_key
            assert row["lineage.occurrence"] == state.candidate.occurrence_id
            if schema == "raw_energy":
                assert row["raw_energy.total_energy_eV"] == member.total_energy_eV == source.total_energy_eV
                assert row["raw_energy.calculator_id"] == source.calculator_evidence["calculator_uid"]
            if schema == "thermodynamic":
                assert row["thermodynamic.value_eV_per_A2"] == member.value_eV_per_A2 == source.value_eV_per_A2
                assert row["thermodynamic.value_J_per_m2"] == source.value_J_per_m2
                assert row["raw_energy.total_energy_eV"] == source.energy.total_energy_eV
                assert row["thermodynamic.denominator_A2"] == source.denominator_A2
                kinds = {node["kind"] for node in lineage.nodes}
                assert {"reference_energy_set", "energy_result", "energetic_reference"} <= kinds
    with calm.open_project(path) as project:
        reopened = project.load("explicit")
    assert reopened.name == dataset.name == "explicit"
    assert reopened.settings == dataset.settings == settings
    assert reopened.content_id == dataset.content_id
    assert reopened.to_rows() == dataset.to_rows()
    assert reopened.validate() == dataset.validate()
    reopened.validate().raise_for_errors()
    assert reopened.validate().n_valid == 2
    detached = reopened.to_rows()
    detached[0]["status"] = "changed"
    assert reopened.to_rows()[0]["status"] == "completed"
    assert len(reopened.members[0].to_ase() if schema == "interface" else (
        reopened.members[0].energy if schema == "thermodynamic" else reopened.members[0]
    ).interface.to_ase()) == interface.n_atoms


def test_snapshot_dataset_duplicate_and_failure_policies(tmp_path, interface_fixture):
    interface = interface_fixture
    failed = relax_interface(interface, calculator=EMT(), settings=RelaxSettings(fmax=1e-12, steps=1))
    assert not failed.converged
    with calm.open_project(tmp_path / "project", potential=calm.Potential("ase", "EMT")) as project:
        with pytest.raises(ValueError, match="Duplicate dataset source"):
            project.create_dataset("dupe", (interface, interface), settings=DatasetSettings())
        with pytest.raises(ValueError, match="Nonconverged dataset source"):
            project.create_dataset("failure", (interface, failed), settings=DatasetSettings())
        assert project.names() == ()
        for policy in ("exclude", "include"):
            dataset = project.create_dataset(policy, (interface, failed, interface), settings=DatasetSettings(
                duplicate_policy="skip", failure_policy=policy))
            assert dataset.declared_count == 3
            assert dataset.validate().ok and dataset.validate().n_valid == 1
            assert [(item.code, item.dataset_index) for item in dataset.validate().issues] == [
                ("failure_excluded" if policy == "exclude" else "failure_included", 1), ("duplicate_skipped", 2)]
            if policy == "include":
                assert isinstance(dataset.members[1], type(failed))
                row = dataset.to_rows()[1]
                assert row["status"] == "nonconverged" and row["interface.scientific_id"] is None
                assert row["interface.area_A2"] is None and row["relaxation.converged"] is False
                assert row["relaxation.n_steps"] == failed.n_steps
            else:
                assert len(dataset.to_rows()) == 1
            assert project.load(policy).to_rows() == dataset.to_rows()


def test_snapshot_dataset_incompatible_population_and_transaction(tmp_path, interface_fixture):
    interface = interface_fixture
    raw = evaluate_energy(interface, calculator=EMT())
    excess = _thermodynamic(raw, "interface_excess_strained_bulk")
    separation = _thermodynamic(raw, "work_of_separation_unrelaxed_surfaces")
    settings = DatasetSettings()
    with calm.open_project(tmp_path / "project", potential=calm.Potential("ase", "EMT")) as project:
        with pytest.raises(TypeError, match="Unsupported dataset source EnergyResult"):
            project.create_dataset("invalid", (interface, raw), settings=settings)
        with pytest.raises(ValueError, match="Incompatible thermodynamic"):
            project.create_dataset("mixed", (excess, separation), settings=DatasetSettings("calm.thermodynamic.v1"))
        with pytest.raises(KeyError):
            project.lineage(raw)
        assert project.names() == ()
        accepted = project.create_dataset("named", (interface,), settings=settings)
        other = interface.candidate.build(settings=BuildSettings(alpha=.8))
        with pytest.raises(ProjectPersistenceError, match="already bound"):
            project.create_dataset("named", (other,), settings=settings)
        with pytest.raises(KeyError):
            project.lineage(other)
        assert project.load("named").to_rows() == accepted.to_rows()


def test_snapshot_dataset_complete_provenance_policy(tmp_path, interface_fixture):
    raw = evaluate_energy(interface_fixture, calculator=EMT())
    unknown = replace(raw, calculator_evidence={"status": "unknown", "calculator_uid": None,
                                                "limitation": "Unidentified test calculator"})
    settings = DatasetSettings("calm.raw_energy.v1")
    with calm.open_project(tmp_path / "project", potential=calm.Potential("ase", "EMT")) as project:
        with pytest.raises(ValueError, match="Incomplete dataset provenance"):
            project.create_dataset("strict", (unknown,), settings=settings)
        permissive = replace(settings, require_complete_provenance=False)
        with pytest.raises(ProjectPersistenceError, match="calculator identity"):
            project.create_dataset("permissive", (unknown,), settings=permissive)
        assert project.names() == ()
        dataset = project.create_dataset("permissive", (raw,), settings=permissive)
        assert dataset.to_rows()[0]["raw_energy.calculator_id"] == raw.calculator_evidence["calculator_uid"]
        assert dataset.validate().ok
        assert project.load("permissive").validate() == dataset.validate()
