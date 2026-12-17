"""Detached, deterministic dataset bundles and exclusive publication."""

import hashlib
import json
import os
from dataclasses import replace

import numpy as np
import pytest
from ase.calculators.emt import EMT
from ase.io import read

import calm
from calm.interface.energy.standalone import derive_interfacial_energy, evaluate_reference_energies
from calm.interface.refinement.relaxation import relax_interface
from calm.project import snapshot_dataset_export as exporter
from calm.project.dataset_settings import DatasetSettings, DatasetSplitSettings
from calm.interface.settings import EnergyConvention, RelaxSettings
from calm.serialization.json import json_native
from tests.unit.project import test_snapshot_learning_m07b2a as learning


@pytest.fixture(scope="module")
def joined_sample():
    return learning.sample.__wrapped__()


def _bundle_bytes(path):
    return {p.relative_to(path).as_posix(): p.read_bytes() for p in path.rglob("*") if p.is_file()}


@pytest.mark.parametrize("schema", ["interface", "raw_energy", "thermodynamic", "interface_learning"])
def test_export_exact_evidence_and_deterministic_bytes(tmp_path, joined_sample, schema, monkeypatch):
    sample = learning.with_thermodynamic(joined_sample) if schema in {"thermodynamic", "interface_learning"} else joined_sample
    interface = sample.raw_energy.interface
    source = {"interface": interface, "raw_energy": sample.raw_energy,
              "thermodynamic": sample.thermodynamic, "interface_learning": sample}[schema]
    identifier = f"calm.{schema}.v1"
    settings = (learning.settings(split=DatasetSplitSettings(1, 0, 0), duplicate_policy="skip")
                if schema == "interface_learning" else DatasetSettings(identifier, duplicate_policy="skip"))
    db = tmp_path / "project"
    with calm.open_project(db, potential=calm.Potential("ase", "EMT")) as project:
        dataset = project.create_dataset("study", [source, source], settings=settings)
        source_id = project.lineage(source).root_content_id
        expected_graph = {node["content_id"] for node in project.lineage("study").nodes} - {dataset.content_id}
    with calm.open_project(db) as project:
        reopened = project.load("study")

    def forbidden(*args, **kwargs):
        pytest.fail("Export called a calculator")

    monkeypatch.setattr(EMT, "__init__", forbidden)
    monkeypatch.setattr(EMT, "calculate", forbidden)
    first, second, third = (tmp_path / part for part in ("first", "second", "reopened"))
    dataset.export(first, include_structures=True)
    dataset.export(second, include_structures=True)
    reopened.export(third, include_structures=True)
    blob = _bundle_bytes(first)
    assert blob == _bundle_bytes(second) == _bundle_bytes(third)
    assert set(blob) == {"manifest.json", "checksums.sha256", "structures/000000.xyz"}
    assert blob["checksums.sha256"].decode().splitlines() == [
        f"{hashlib.sha256(blob[path]).hexdigest()}  {path}" for path in ("manifest.json", "structures/000000.xyz")
    ]
    manifest = json.loads(blob["manifest.json"])
    assert manifest["schema_version"] == identifier
    assert manifest["projection_version"] == "calm.dataset_projection.v1"
    assert manifest["settings"] == settings.to_dict()
    assert manifest["declaration_content_id"] == manifest["validation"]["content_fingerprint"] == dataset.content_id
    assert manifest["declared_count"] == 2 and manifest["validation"]["n_duplicates"] == 1
    assert manifest["validation"]["issues"][0]["item_uid_full"] == source_id
    assert {node["content_id"] for node in manifest["source_graph"]} == expected_graph
    item, = manifest["items"]
    assert item["source_content_id"] == source_id
    assert item["interface.scientific_id"] == interface.scientific_id
    assert item["provenance"]["interface"]["construction_settings"] == json_native(interface.settings.to_dict())
    history = [entry for entry in interface.history if entry["operation"] == "interface.relax"]
    assert item["provenance"]["interface"]["relaxation_history"] == json_native(history)
    if schema == "interface":
        assert "relaxation" not in item["provenance"]
    assert item["structure_file"] == "structures/000000.xyz"
    if schema != "interface":
        assert item["raw_energy.total_energy_eV"] == sample.raw_energy.total_energy_eV
        assert manifest["units"]["raw_energy.total_energy_eV"] == "eV"
        assert item["provenance"]["raw_energy"]["calculator"]["calculator_uid"] == sample.raw_energy.calculator_evidence["calculator_uid"]
    if sample.thermodynamic is not None:
        assert item["thermodynamic.quantity"] == sample.thermodynamic.quantity
        assert item["thermodynamic.value_J_per_m2"] == sample.thermodynamic.value_J_per_m2
        assert [r["side"] for r in item["provenance"]["thermodynamic"]["references"]] == ["a", "b"]
        for exported, actual in zip(item["provenance"]["thermodynamic"]["references"],
                                    sample.thermodynamic.references.references, strict=True):
            assert exported["deformation_gradient_conventional"] == json_native(actual.deformation_gradient_conventional)
            deformation = dict(actual.deformation_evidence)
            deformation["source_bulk_formula"] = sorted(deformation["source_bulk_formula"].items())
            assert exported["deformation_evidence"] == json_native(deformation)
    if schema == "interface_learning":
        assert manifest["settings"]["targets"][1]["units"] == "J/m^2"
        assert manifest["ml_validation"]["split_counts"] == {"train": 1, "test": 0, "validation": 0}
        assert item["split"] == "train" and item["split_provenance"]["policy_version"] == 2
        assert item["provenance"]["relaxation"]["converged"] is True
    restored = read(first / item["structure_file"], format="extxyz")
    original = interface.to_ase()
    np.testing.assert_array_equal(restored.numbers, original.numbers)
    np.testing.assert_array_equal(restored.pbc, original.pbc)
    np.testing.assert_allclose(restored.positions, original.positions, rtol=0, atol=5.1e-9)
    np.testing.assert_allclose(restored.cell, original.cell, rtol=0, atol=1e-12)
    assert restored.calc is None


def test_export_validates_before_writing_and_supports_manifest_only(tmp_path, joined_sample):
    with calm.open_project(tmp_path / "project", potential=calm.Potential("ase", "EMT")) as project:
        learning_data = project.create_dataset("learning", [joined_sample], settings=learning.settings())
        interface_data = project.create_dataset("interface", [joined_sample.raw_energy.interface], settings=DatasetSettings())
    invalid = replace(interface_data, _validation=replace(interface_data.validate(), valid=False, errors=("fixture invalid",)))
    with pytest.raises(ValueError, match="fixture invalid"):
        invalid.export(tmp_path / "invalid")
    assert learning_data.validate().valid
    with pytest.raises(ValueError, match="Insufficient independent groups"):
        learning_data.export(tmp_path / "not-ready")
    with pytest.raises(ValueError, match="only extxyz"):
        interface_data.export(tmp_path / "format", include_structures=True, structure_format="xyz")
    with pytest.raises(FileNotFoundError):
        interface_data.export(tmp_path / "missing" / "out")
    assert {p.name for p in tmp_path.iterdir()} == {"project"}
    out = tmp_path / "manifest-only"
    interface_data.export(out)
    assert set(_bundle_bytes(out)) == {"manifest.json", "checksums.sha256"}


def test_export_preserves_existing_and_concurrently_created_destination(tmp_path, joined_sample, monkeypatch):
    with calm.open_project(tmp_path / "project", potential=calm.Potential("ase", "EMT")) as project:
        dataset = project.create_dataset("interface", [joined_sample.raw_energy.interface], settings=DatasetSettings())
    existing = tmp_path / "existing"
    existing.mkdir()
    (existing / "sentinel").write_bytes(b"untouched")
    with pytest.raises(FileExistsError):
        dataset.export(existing)
    assert _bundle_bytes(existing) == {"sentinel": b"untouched"}
    publish = exporter._publish
    before = []

    def race(parent_fd, temporary, destination):
        # An empty directory is the case conventional rename would replace.
        os.mkdir(destination, dir_fd=parent_fd)
        before.append(os.stat(destination, dir_fd=parent_fd).st_ino)
        publish(parent_fd, temporary, destination)

    monkeypatch.setattr(exporter, "_publish", race)
    raced = tmp_path / "raced"
    with pytest.raises(FileExistsError):
        dataset.export(raced)
    assert raced.stat().st_ino == before[0] and not list(raced.iterdir())
    assert not list(tmp_path.glob(".raced.tmp-*"))


def test_export_failure_cleans_only_its_staging_directory(tmp_path, joined_sample, monkeypatch):
    import ase.io

    with calm.open_project(tmp_path / "project", potential=calm.Potential("ase", "EMT")) as project:
        dataset = project.create_dataset("interface", [joined_sample.raw_energy.interface], settings=DatasetSettings())
    unrelated = tmp_path / ".failed.tmp-unrelated"
    unrelated.mkdir()

    def fail(stream, *args, **kwargs):
        stream.write("partial")
        raise OSError("injected writer failure")

    monkeypatch.setattr(ase.io, "write", fail)
    with pytest.raises(OSError, match="injected writer failure"):
        dataset.export(tmp_path / "failed", include_structures=True)
    assert {p.name for p in tmp_path.iterdir()} == {"project", unrelated.name}


def test_export_diagnostic_row_without_structure(tmp_path, joined_sample):
    failed = relax_interface(joined_sample.relaxation.input_interface, calculator=EMT(),
                             settings=RelaxSettings(fmax=1e-12, steps=1))
    assert not failed.converged
    with calm.open_project(tmp_path / "project", potential=calm.Potential("ase", "EMT")) as project:
        dataset = project.create_dataset("diagnostic", [failed, joined_sample.raw_energy.interface],
                                         settings=DatasetSettings(failure_policy="include"))
    out = tmp_path / "out"
    dataset.export(out, include_structures=True)
    first, second = json.loads((out / "manifest.json").read_bytes())["items"]
    assert first["structure_file"] is None and not first["provenance"]["relaxation"]["converged"]
    assert second["structure_file"] == "structures/000001.xyz"


def test_export_retains_calculated_adhesion_target_evidence(tmp_path, joined_sample):
    convention = EnergyConvention("work_of_adhesion_relaxed_surfaces", 2)
    references = evaluate_reference_energies(joined_sample.relaxation, calculator=EMT(), convention=convention,
                                             surface_relaxation=RelaxSettings(fmax=.5, steps=100))
    derived = derive_interfacial_energy(joined_sample.raw_energy, references, convention=convention)
    with calm.open_project(tmp_path / "project", potential=calm.Potential("ase", "EMT")) as project:
        project.create_dataset("adhesion", [derived], settings=DatasetSettings("calm.thermodynamic.v1"))
    with calm.open_project(tmp_path / "project") as project:
        dataset = project.load("adhesion")
    out = tmp_path / "out"
    dataset.export(out)
    item, = json.loads((out / "manifest.json").read_bytes())["items"]
    assert item["provenance"]["thermodynamic"]["target_relaxation"] == json_native(
        references.compatibility["target_relaxation"])


@pytest.mark.parametrize("parent_change", ["rename", "retarget"])
@pytest.mark.parametrize("writer_fails", [False, True])
def test_export_parent_identity_change_cannot_redirect_writes_or_cleanup(
        tmp_path, joined_sample, monkeypatch, parent_change, writer_fails):
    import ase.io

    with calm.open_project(tmp_path / "project", potential=calm.Potential("ase", "EMT")) as project:
        dataset = project.create_dataset("interface", [joined_sample.raw_energy.interface], settings=DatasetSettings())
    original = tmp_path / "original"
    original.mkdir()
    parent = tmp_path / "parent"
    moved = tmp_path / "moved"
    if parent_change == "rename":
        original.rename(parent)
        original = parent
    else:
        parent.symlink_to(original, target_is_directory=True)
        moved.mkdir()
    write = ase.io.write

    def swap_parent(stream, *args, **kwargs):
        stage, = original.glob(".out.tmp-*")
        if parent_change == "rename":
            parent.rename(moved)
            parent.mkdir()
        else:
            parent.unlink()
            parent.symlink_to(moved, target_is_directory=True)
        unrelated = parent / stage.name
        unrelated.mkdir()
        (unrelated / "sentinel").write_bytes(b"untouched")
        if writer_fails:
            stream.write("partial")
            raise OSError("injected writer failure after parent change")
        write(stream, *args, **kwargs)

    monkeypatch.setattr(ase.io, "write", swap_parent)
    message = "injected writer failure" if writer_fails else "parent changed during export"
    with pytest.raises(OSError, match=message):
        dataset.export(parent / "out", include_structures=True)
    anchored_parent = moved if parent_change == "rename" else original
    assert not list(anchored_parent.iterdir())
    assert not (parent / "out").exists()
    unrelated, = parent.iterdir()
    assert _bundle_bytes(unrelated) == {"sentinel": b"untouched"}
