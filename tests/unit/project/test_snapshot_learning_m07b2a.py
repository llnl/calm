"""Typed snapshot joins and projections, before group/split assignment."""

from dataclasses import replace

import pytest
from ase.calculators.emt import EMT

import calm
from calm.interface.energy.standalone import derive_interfacial_energy, evaluate_reference_energies
from calm.interface.refinement.relaxation import evaluate_energy, relax_interface
from calm.public.inputs.settings import (
    DatasetFeature, DatasetSettings, DatasetSplitSettings, DatasetTarget, EnergyConvention, RelaxSettings,
)
from calm.types import LearningSample
from tests.unit.project import test_snapshot_codecs_m06b3b as fixtures


@pytest.fixture(scope="module")
def sample():
    interface = fixtures.cu_ni_interface.__wrapped__()
    result = relax_interface(interface, calculator=EMT(), settings=RelaxSettings(fmax=.5, steps=5))
    assert result.converged
    raw = evaluate_energy(result.interface, calculator=EMT())
    return LearningSample(result, raw)


def settings(**overrides):
    return DatasetSettings(**{
        "schema_version": "calm.interface_learning.v1",
        "features": (DatasetFeature("atoms", "interface.n_atoms", "int"),
                     DatasetFeature("converged", "relaxation.converged", "bool"),
                     DatasetFeature("phase", "lineage.material_a", "str"),
                     DatasetFeature("contact", "interface.periodic_gap_A", units="angstrom")),
        "targets": (DatasetTarget("energy", "raw_energy.total_energy_eV", units="eV"),
                    DatasetTarget("excess", "thermodynamic.value_J_per_m2", required=False, units="J/m^2")),
        "group_by": ("lineage.prototype",), "split": DatasetSplitSettings(seed=-2),
        **overrides,
    })


def with_thermodynamic(sample):
    convention = EnergyConvention("interface_excess_strained_bulk", 2)
    references = evaluate_reference_energies(sample.relaxation, convention=convention, calculator=EMT())
    return replace(sample, thermodynamic=derive_interfacial_energy(sample.raw_energy, references,
                                                                  convention=convention))


@pytest.mark.parametrize("derived", [False, True])
def test_learning_projection_and_reopen(tmp_path, sample, derived, monkeypatch):
    if derived:
        sample = with_thermodynamic(sample)

    def forbidden(*args, **kwargs):
        pytest.fail("Dataset processing called the calculator")

    monkeypatch.setattr(EMT, "__init__", forbidden)
    monkeypatch.setattr(EMT, "calculate", forbidden)
    path = tmp_path / "project"
    with calm.open_project(path) as project:
        dataset = project.create_dataset("learning", [sample], settings=settings())
        row, = dataset.to_rows()
        assert row["source_content_id"] == project.lineage(sample).root_content_id
        assert row["lineage.relaxation_result"] == project.lineage(sample.relaxation).root_content_id
        assert row["lineage.raw_energy_result"] == project.lineage(sample.raw_energy).root_content_id
        assert row["features"] == {"atoms": sample.raw_energy.interface.n_atoms, "converged": True,
            "phase": sample.raw_energy.interface.surface_a.material.scientific_id,
            "contact": sample.raw_energy.interface.periodic_gap}
        assert row["targets"] == {"energy": sample.raw_energy.total_energy_eV,
                                  "excess": sample.thermodynamic.value_J_per_m2 if derived else None}
        assert "split" not in row and "group_id" not in row and "interface.vacuum_A" not in row
        assert dataset.validate().ok
        assert [issue.code for issue in dataset.validate().issues] == ([] if derived else ["optional_value_missing"])
    with calm.open_project(path) as project:
        reopened = project.load("learning")
    assert reopened.settings == dataset.settings and reopened.content_id == dataset.content_id
    assert reopened.to_rows() == dataset.to_rows()
    assert reopened.validate() == dataset.validate()
    member, = reopened.members
    assert member.raw_energy.interface is member.relaxation.interface
    assert (member.thermodynamic is not None) == derived
    if derived:
        assert member.thermodynamic.energy is member.raw_energy
    row["features"]["atoms"] = -1
    assert reopened.to_rows()[0]["features"]["atoms"] == sample.raw_energy.interface.n_atoms


def test_learning_rejects_invalid_joins(tmp_path, sample):
    raw = sample.raw_energy
    mismatched = evaluate_energy(sample.relaxation.input_interface, calculator=EMT())
    nonconverged = relax_interface(sample.relaxation.input_interface, calculator=EMT(),
                                  settings=RelaxSettings(fmax=1e-12, steps=1))
    assert not nonconverged.converged
    bad_calc = replace(raw, calculator_evidence={**raw.calculator_evidence, "calculator_uid": "other"})
    unknown = replace(raw, calculator_evidence={"status": "unknown"})
    altered = replace(sample.relaxation, optimizer_residual_eV_per_A=sample.relaxation.settings.fmax * 2)
    derived = with_thermodynamic(sample)
    with calm.open_project(tmp_path / "project") as project:
        for source, error, message in (
            (raw, TypeError, "explicit LearningSample"),
            (derived.thermodynamic, TypeError, "explicit LearningSample"),
            (replace(sample, raw_energy=mismatched), ValueError, "same exact Interface"),
            (replace(sample, raw_energy=bad_calc), ValueError, "matching identified calculator"),
            (replace(sample, raw_energy=unknown), ValueError, "calculator identity evidence"),
            (replace(sample, relaxation=nonconverged), ValueError, "converged relaxation"),
            (replace(sample, relaxation=altered), ValueError, "residual exceeds"),
            (replace(derived, raw_energy=replace(raw, total_energy_eV=raw.total_energy_eV + 1)),
             ValueError, "exact selected raw energy"),
        ):
            with pytest.raises(error, match=message):
                project.create_dataset("invalid", [source], settings=settings())
        assert project.names() == ()


def test_learning_duplicates_and_conflicting_evidence(tmp_path, sample):
    raw = sample.raw_energy
    equivalent = replace(sample, raw_energy=replace(raw, calculator_evidence={**raw.calculator_evidence,
                                                                              "limitation": "extra note"}))
    assert equivalent.raw_energy.calculator_evidence != raw.calculator_evidence
    conflict = with_thermodynamic(sample)
    with calm.open_project(tmp_path / "project") as project:
        for second in (sample, equivalent):
            with pytest.raises(ValueError, match="Duplicate dataset source"):
                project.create_dataset("invalid", [sample, second], settings=settings())
        with pytest.raises(ValueError, match="Conflicting joined evidence"):
            project.create_dataset("conflict", [sample, conflict], settings=settings(duplicate_policy="skip"))
        dataset = project.create_dataset("skip", [sample, sample, equivalent], settings=settings(duplicate_policy="skip"))
        assert len(dataset.members) == 1 and dataset.declared_count == 3
        assert [issue.dataset_index for issue in dataset.validate().issues if issue.code == "duplicate_skipped"] == [1, 2]


@pytest.mark.parametrize(("overrides", "message"), [
    ({"features": (DatasetFeature("bad", "interface.nonsense", required=False),)}, "Unknown learning projection"),
    ({"features": (DatasetFeature("bad", "interface.area_A2", units="m^2", required=False),)}, "Incompatible units"),
    ({"features": (DatasetFeature("bad", "interface.area_A2", "int"),)}, "Incompatible dtype"),
    ({"features": (DatasetFeature("bad", "interface.n_atoms", "str"),)}, "Incompatible dtype"),
    ({"targets": (DatasetTarget("missing", "thermodynamic.value_J_per_m2"),)}, "Missing required learning value"),
    ({"group_by": ("interface.nonsense",)}, "Unknown learning grouping path"),
    ({"group_by": ("thermodynamic.formula",)}, "Missing required learning grouping value"),
    ({"split": DatasetSplitSettings(train_fraction=.9)}, r"sum to 1\.0"),
])
def test_learning_rejects_invalid_projection(tmp_path, sample, overrides, message):
    with calm.open_project(tmp_path / "project") as project:
        with pytest.raises(ValueError, match=message):
            project.create_dataset("invalid", [sample], settings=settings(**overrides))
        assert not project.names()
