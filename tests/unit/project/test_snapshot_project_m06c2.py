"""Public facade tests for transactional scientific snapshot projects."""

from __future__ import annotations

import json
import subprocess
import sys

import pytest
from ase.calculators.emt import EMT

pytest.importorskip("sqlalchemy")

import calm
from calm.exceptions import ProjectPersistenceError
from calm.project.snapshot_project import SnapshotProject
from calm.interface.refinement.scan import scan_strain_partition
from calm.interface.refinement.registry_search import search_registry
from calm.interface.settings import EnergyConvention


def test_public_project_api_is_distinct_from_legacy_class():
    assert calm.Project is SnapshotProject
    project = calm.open_project
    assert project.__module__ == "calm.project.snapshot_project"
    assert SnapshotProject.__name__ == "SnapshotProject"


def test_auto_closure_gamma_scan_registry_and_fresh_process(tmp_path):
    from tests.unit.project.test_snapshot_codecs_m06b3c import cu_ni_interface as fixture
    interface = fixture.__wrapped__()
    scan = scan_strain_partition(
        interface, calculator=EMT(),
        convention=EnergyConvention("interface_excess_strained_bulk", n_interfaces=2),
        target_metric="gamma_eV_per_A2", alphas=(0.0, 0.5, 1.0),
    )
    registry = search_registry(interface, calculator=EMT(), steps=3, seed=9)
    path = tmp_path / "scientific.calm"
    with calm.open_project(path, potential=calm.Potential("ase", "EMT")) as project:
        project.save(scan, name="gamma")
        project.save(registry, name="registry")
        assert project.load("gamma").points[0].interfacial_energy is not None
        assert project.load("registry").effective_seed == registry.effective_seed
        assert project.lineage("gamma").edges
        assert project.names() == ("gamma", "registry")
        with pytest.raises(TypeError):
            project.save(object(), name="unsupported")
    script = (
        "import sys,json,calm; p=calm.open_project(sys.argv[1]); "
        "r=p.load('registry'); print(json.dumps([len(r.samples),r.effective_seed,r.best_translation])); p.close()"
    )
    child = subprocess.run([sys.executable, "-c", script, str(path)], check=True, capture_output=True, text=True)
    assert json.loads(child.stdout)[0] == len(registry.samples)


def test_name_conflict_rollback_and_legacy_file_protection(tmp_path, monkeypatch):
    from calm.structure.tutorials import tutorial_structure
    from calm.bulk.material import Material

    project = calm.open_project(tmp_path / "rollback.calm")
    first = Material.from_ase(tutorial_structure("cu"))
    second = Material.from_ase(tutorial_structure("ni"))
    project.save(first, name="one")
    with pytest.raises(ProjectPersistenceError):
        project.save(second, name="one")
    assert project.names() == ("one",)
    project.close()
    legacy = tmp_path / "legacy.calm"
    legacy.mkdir()
    db = legacy / "calm.sqlite"
    db.write_bytes(b"legacy database data")
    before = db.read_bytes()
    with pytest.raises(ProjectPersistenceError):
        calm.open_project(legacy)
    assert db.read_bytes() == before


def test_dependency_write_failure_rolls_back_name_and_snapshots(tmp_path, monkeypatch):
    from calm.structure.tutorials import tutorial_structure
    from calm.bulk.material import Material
    from calm.project.storage.store import SnapshotStore

    project = calm.open_project(tmp_path / "atomic.calm")
    material = Material.from_ase(tutorial_structure("ni"))
    original = SnapshotStore._write_snapshot_row

    def fail_insert(*_args, **_kwargs):
        raise RuntimeError("injected row insert failure")

    monkeypatch.setattr(SnapshotStore, "_write_snapshot_row", staticmethod(fail_insert))
    with pytest.raises(ProjectPersistenceError, match="injected"):
        project.save(material, name="rolled-back")
    assert project.names() == ()
    monkeypatch.setattr(SnapshotStore, "_write_snapshot_row", staticmethod(original))
    project.save(material, name="committed")
    assert project.names() == ("committed",)
    project.close()


def test_context_close_detached_material_and_no_sqlalchemy_import_in_science(tmp_path):
    from calm.structure.tutorials import tutorial_structure
    from calm.bulk.material import Material

    material = Material.from_ase(tutorial_structure("cu"))
    with calm.open_project(tmp_path / "material.calm") as project:
        project.save(material, name="cu")
        loaded = project.load("cu")
    assert loaded.scientific_id == material.scientific_id
    with pytest.raises(ProjectPersistenceError):
        project.load("cu")
    code = (
        "import builtins; original=builtins.__import__; "
        "builtins.__import__=lambda name,*a,**k: (_ for _ in ()).throw(ImportError(name)) if name.startswith('sqlalchemy') else original(name,*a,**k); "
        "import calm; from calm.structure.tutorials import tutorial_structure; "
        "from calm.bulk.material import Material; Material.from_ase(tutorial_structure('cu')); print('ok')"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode == 0 and result.stdout.strip() == "ok"
