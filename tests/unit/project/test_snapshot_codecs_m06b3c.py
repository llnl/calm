"""Round-trip tests for standalone strain and registry scientific results."""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import replace

import pytest
from ase.calculators.emt import EMT
from ase.calculators.calculator import Calculator, all_changes

pytest.importorskip("sqlalchemy")

from calm import Potential
from calm.calculators.spec import CalculatorSpec

from calm.interface.refinement.scan import scan_strain_partition
from calm.project.snapshot_project import open_snapshot_project
from calm.exceptions import ProjectPersistenceError
from calm.interface.refinement.registry_search import search_registry
from calm.project.storage.codecs import (
    _normalize,
    decode_stored_record,
    encode_energy_result,
    encode_interfacial_energy_result,
    encode_reference_energy_set,
    encode_reference_snapshots,
    encode_registry_search_result,
    encode_strain_partition_scan,
)
from calm.project.storage.store import StoredSnapshot, open_snapshot_store

from tests.unit.project.test_snapshot_codecs_m06b3b import _interface_closure


@pytest.fixture(scope="module")
def cu_ni_interface():
    from calm.bulk.material import Material
    from calm.bulk.optimization import optimize_bulk
    from calm.interface.search import search_interfaces
    from calm.interface.settings import BuildSettings, SearchSettings
    from calm.slab.surface import generate_surfaces
    from calm.structure.tutorials import tutorial_structure

    materials = [optimize_bulk(
        Material.from_ase(tutorial_structure(element)), calculator=EMT(),
        relax_cell=False, fmax=0.2, steps=100,
    ).material for element in ("cu", "ni")]
    surfaces = [generate_surfaces(material, miller=(1, 0, 0), layers=2, vacuum=8.).one()
                for material in materials]
    candidates = search_interfaces(*surfaces, settings=SearchSettings(
        max_principal_strain=.05, max_atoms=100, max_supercell_index=2,
        max_candidates=1, surface_symmetry_mode="identity_only",
    ))
    return candidates.best.build(settings=BuildSettings(
        gap=2.4, periodic_gap=2.4, translation=(.5, .5),
    ))


def _records(graph):
    return [StoredSnapshot(
        kind=row["kind"], codec_version=row["codec_version"],
        scientific_id=row["scientific_id"], payload=row["payload"],
        dependencies=tuple(row["dependencies"]),
    ) for row in graph.values()]


def test_raw_strain_scan_roundtrip_and_content_vector(tmp_path, request):
    source = request.getfixturevalue("cu_ni_interface")
    scan = scan_strain_partition(
        source, calculator=EMT(), target_metric="potential_energy_density_eV_per_A2",
        alphas=(0.0, 0.5, 1.0),
    )
    store = open_snapshot_store(tmp_path / "strain.sqlite", potential=Potential("ase", "EMT"))
    source_id, _source_record, graph = _interface_closure(store, source)
    point_records = [_interface_closure(store, point.interface) for point in scan.points]
    ids = tuple(item[0] for item in point_records)
    scan_record = encode_strain_partition_scan(scan, dependency_content_ids=(source_id, *ids))
    root_id = _normalize(scan_record)[2]
    assert root_id == "snapshot:v1:6a4a7b190a2fe5c0e65cf86cbdcbdbaded846ba08a3f76985c507dafb06b63ff"
    closure = {record.content_id if hasattr(record, "content_id") else _normalize(record)[2]: record
               for record in _records(graph)}
    for _cid, _record, point_graph in point_records:
        closure.update({_normalize(record)[2]: record for record in _records(point_graph)})
    closure[root_id] = scan_record
    store.write_snapshot_graph(tuple(closure.values()), root_content_id=root_id, name="scan")
    restored = decode_stored_record(store.read_snapshot("scan"))
    assert restored.settings.to_dict() == scan.settings.to_dict()
    assert restored.status == scan.status
    assert tuple(point.alpha for point in restored.points) == tuple(point.alpha for point in scan.points)
    assert tuple(point.interface.scientific_id for point in restored.points) == tuple(
        point.interface.scientific_id for point in scan.points
    )
    assert restored.best_point is restored.points[scan.points.index(scan.best_point)]
    assert dict(restored.calculator) == dict(scan.calculator)
    assert all(point.objective_units == "eV/angstrom^2" for point in restored.points)
    store.close()
    script = (
        "import json,sys; from calm.project.storage.store import open_snapshot_store; "
        "from calm.project.storage.codecs import decode_stored_record; "
        "s=open_snapshot_store(sys.argv[1]);r=decode_stored_record(s.read_snapshot('scan')); "
        "print(json.dumps([p.interface.scientific_id for p in r.points]));s.close()"
    )
    output = subprocess.run([sys.executable, "-c", script, str(tmp_path / "strain.sqlite")],
                            capture_output=True, text=True, check=True)
    assert json.loads(output.stdout) == [point.interface.scientific_id for point in scan.points]


def test_public_snapshot_project_roundtrip_scan_interface_material(tmp_path, request):
    interface = request.getfixturevalue("cu_ni_interface")
    project = open_snapshot_project(tmp_path / "public.calm", potential=Potential("ase", "EMT"))
    project.save(interface, name="interface")
    project.save(interface, name="interface-again")
    loaded = project.load("interface")
    assert loaded.scientific_id == interface.scientific_id
    assert project.names() == ("interface", "interface-again")
    assert project.lineage(interface).root_content_id
    with pytest.raises(TypeError):
        project.save(object(), name="bad")
    project.close()
    with pytest.raises(ProjectPersistenceError):
        project.names()


def test_gamma_strain_scan_roundtrip_with_per_sample_evidence(tmp_path, request):
    source = request.getfixturevalue("cu_ni_interface")
    from calm.interface.settings import EnergyConvention
    convention = EnergyConvention("interface_excess_strained_bulk", n_interfaces=2)
    scan = scan_strain_partition(
        source, calculator=EMT(), convention=convention,
        target_metric="gamma_eV_per_A2", alphas=(0.0, 0.5, 1.0),
    )
    store = open_snapshot_store(tmp_path / "gamma-scan.sqlite", potential=Potential("ase", "EMT"))
    source_id, _source_record, source_graph = _interface_closure(store, source)
    sample_graphs = []
    sample_ids = []
    energetic_records = []
    gamma_ids = []
    wrappers = []
    for point in scan.points:
        iid, _irecord, graph = _interface_closure(store, point.interface)
        sample_ids.append(iid)
        sample_graphs.append(graph)
        raw_record = encode_energy_result(point.interfacial_energy.energy, interface_content_id=iid)
        raw_wrapper = StoredSnapshot(
            kind="strain_scan_raw_energy", codec_version=raw_record.codec_version,
            scientific_id=None, payload=raw_record.payload,
            dependencies=(("interface", 0, iid),),
        )
        wrapped_raw_id = _normalize(raw_wrapper)[2]
        reference_nodes = encode_reference_snapshots(point.references)
        reference_ids = tuple(_normalize(node)[2] for node in reference_nodes)
        reference_record = encode_reference_energy_set(
            point.references, dependency_content_ids=(iid, *reference_ids)
        )
        reference_id = _normalize(reference_record)[2]
        derived_record = encode_interfacial_energy_result(
            point.interfacial_energy, energy_content_id=wrapped_raw_id, reference_content_id=reference_id
        )
        derived_id = _normalize(derived_record)[2]
        energetic_records.extend((*reference_nodes, reference_record, raw_record, derived_record))
        gamma_ids.append((reference_id, wrapped_raw_id, derived_id))
        wrappers.append(raw_wrapper)
    scan_record = encode_strain_partition_scan(
        scan, dependency_content_ids=(source_id, *sample_ids, *(cid for triple in gamma_ids for cid in triple))
    )
    root_id = _normalize(scan_record)[2]
    assert root_id == "snapshot:v1:da13c52bf9993f036dcec2c661f089ece5e18d63a2f9179636cee93151f72ef8"
    closure = {_normalize(row)[2]: row for row in _records(source_graph)}
    for graph in sample_graphs:
        closure.update({_normalize(row)[2]: row for row in _records(graph)})
    for row in (*energetic_records, *wrappers):
        closure[_normalize(row)[2]] = row
    closure[root_id] = scan_record
    store.write_snapshot_graph(tuple(closure.values()), root_content_id=root_id, name="gamma-scan")
    restored = decode_stored_record(store.read_snapshot("gamma-scan"))
    assert restored.convention.to_dict() == convention.to_dict()
    assert tuple(point.alpha for point in restored.points) == tuple(point.alpha for point in scan.points)
    assert all(point.references is not None and point.interfacial_energy is not None for point in restored.points)
    assert all(point.interfacial_energy.value_eV_per_A2 == pytest.approx(original.interfacial_energy.value_eV_per_A2)
               for point, original in zip(restored.points, scan.points, strict=True))
    assert all(point.references.target_interface_id == point.interface.scientific_id
               for point in restored.points)
    with pytest.raises(ValueError, match="Gamma strain scan requires"):
        bad_payload = dict(scan_record.payload)
        bad_payload["convention"] = None
        decode_stored_record({
            "content_id": root_id,
            "graph": {**store.read_snapshot("gamma-scan")["graph"], root_id: {
                "kind": scan_record.kind, "codec_version": scan_record.codec_version,
                "scientific_id": scan_record.scientific_id, "payload": bad_payload,
                "dependencies": scan_record.dependencies,
            }},
        })
    store.close()


def test_registry_save_reuses_the_candidate_and_its_surfaces(tmp_path, cu_ni_interface):
    from unittest.mock import patch

    from calm.project.storage import codecs

    registry = search_registry(cu_ni_interface, calculator=EMT(), steps=3, seed=17)
    with open_snapshot_project(tmp_path / "registry.calm", potential=Potential("ase", "EMT")) as project:
        with (
            patch.object(codecs, "encode_candidate", wraps=codecs.encode_candidate) as candidate,
            patch.object(codecs, "encode_surface", wraps=codecs.encode_surface) as surface,
            patch.object(codecs, "encode_material", wraps=codecs.encode_material) as material,
        ):
            project.save(registry, name="registry")
            assert candidate.call_count == 1
            assert surface.call_count == 2
            assert material.call_count == 4  # Both optimized materials and their original inputs.
        assert project.load("registry").to_rows() == registry.to_rows()


def _historical_registry(source, monkeypatch):
    """Replay the 740f445 sampling declaration through the unchanged PCG64 kernel."""
    from calm.interface.refinement import registry_search

    declaration = "science:operation:v1:34a1ab1e837b0c6084d0db6f86548ee5ed208c4b232c2552f0cef8df5e96bf6c"
    with monkeypatch.context() as patch:
        patch.setattr(registry_search, "_registry_seed_base", lambda *_: declaration + ":registry")
        old = search_registry(source, calculator=EMT(), steps=3, seed=17)
    assert old.effective_seed == 2059022262
    return replace(
        old, seed_base_policy="calm.registry.scientific_operation.v1",
        operation_id="science:operation:v1:1b63cb9bbc5edb23b2e1b45f69d850a515fd04160db695cd626ec77c5231b587",
    )


@pytest.mark.parametrize("historical", [True, False], ids=["seed-v1", "seed-v2"])
def test_seeded_registry_trace_and_all_failed_strain_roundtrip(tmp_path, request, historical, monkeypatch):
    source = request.getfixturevalue("cu_ni_interface")
    registry = (_historical_registry(source, monkeypatch) if historical else
                search_registry(source, calculator=EMT(), steps=3, seed=17))
    from tests.unit.interface.test_standalone_strain_partition_m05a1 import candidate as alpha_candidate
    alpha_source = alpha_candidate.__wrapped__().build()
    scan = scan_strain_partition(alpha_source, calculator=_AlwaysFailAlpha(),
        target_metric="potential_energy_density_eV_per_A2", alphas=(0.0, 0.5, 1.0))
    store = open_snapshot_store(tmp_path / "registry.sqlite", potential=Potential("ase", "EMT"))
    source_id, _record, source_graph = _interface_closure(store, source)
    registry_states = [_interface_closure(store, sample.interface) for sample in registry.samples]
    registry_ids = tuple(state[0] for state in registry_states)
    registry_record = encode_registry_search_result(
        registry, dependency_content_ids=(source_id, *registry_ids)
    )
    registry_id = _normalize(registry_record)[2]
    if historical:
        assert registry_id == "snapshot:v1:9f0e76f1b56f2574cd20cc8563a177d25f81b6c65bc61a8e743c9641a5d1505e"
    else:
        assert registry_id == "snapshot:v1:eda4aaa9463e4b4676f1b5811c80639661dc2ccb6eea24e810e71a0b97c64bc3"
    failed_states = [_interface_closure(store, sample.interface) if sample.interface is not None else None
                     for sample in scan.points]
    failed_ids = tuple(None if state is None else state[0] for state in failed_states)
    scan_record = encode_strain_partition_scan(scan, dependency_content_ids=(source_id, *failed_ids))
    scan_id = _normalize(scan_record)[2]
    closure = {_normalize(record)[2]: record for record in _records(source_graph)}
    for states in (registry_states, [state for state in failed_states if state is not None]):
        for _state_id, _record, state_graph in states:
            closure.update({_normalize(record)[2]: record for record in _records(state_graph)})
    closure[registry_id] = registry_record
    closure[scan_id] = scan_record
    store.write_snapshot_graph(tuple(closure.values()), root_content_id=registry_id, name="registry")
    store.write_snapshot_graph(tuple(closure.values()), root_content_id=scan_id, name="failed-scan")
    restored = decode_stored_record(store.read_snapshot("registry"))
    assert restored.settings.to_dict() == registry.settings.to_dict()
    assert restored.requested_seed == registry.requested_seed
    assert restored.effective_seed == registry.effective_seed
    assert restored.seed_base_policy == registry.seed_base_policy
    if not historical:
        rerun = search_registry(restored.source_interface, calculator=EMT(), settings=restored.settings)
        assert rerun.declaration_id == restored.declaration_id == registry.declaration_id
        assert rerun.operation_id == restored.operation_id == registry.operation_id
        assert rerun.effective_seed == restored.effective_seed
        assert rerun.to_rows() == restored.to_rows()
    assert tuple(record.to_dict() for record in restored.proposal_trace) == tuple(
        record.to_dict() for record in registry.proposal_trace
    )
    assert restored.best_translation == registry.best_translation
    failed = decode_stored_record(store.read_snapshot("failed-scan"))
    assert failed.status == "partial" and failed.best_point is None
    assert all(point.status == "failed" and point.failure for point in failed.points)
    store.close()


def test_failed_registry_initial_calculation_roundtrip(tmp_path, request):
    from tests.unit.interface.test_standalone_registry_search_m05a2 import (
        candidate as registry_candidate,
        _input,
    )
    source = _input(registry_candidate.__wrapped__())

    from tests.unit.interface.test_standalone_registry_search_m05a2 import _RegistryTestCalculator
    class FailInitial(_RegistryTestCalculator):
        def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
            super().calculate(atoms, properties, system_changes)
            raise RuntimeError("initial state failure")

    result = search_registry(source, calculator=FailInitial(), steps=3, seed=1)
    assert result.status == "failed" and result.best_point is None
    assert len(result.samples) == 1
    store = open_snapshot_store(tmp_path / "failed-registry.sqlite", potential=CalculatorSpec.from_dict(result.calculator["spec"]))
    source_id, _record, graph = _interface_closure(store, source)
    state = _interface_closure(store, result.samples[0].interface)
    snapshot = encode_registry_search_result(result, dependency_content_ids=(source_id, state[0]))
    root = _normalize(snapshot)[2]
    closure = {_normalize(row)[2]: row for row in _records(graph)}
    closure.update({_normalize(row)[2]: row for row in _records(state[2])})
    closure[root] = snapshot
    store.write_snapshot_graph(tuple(closure.values()), root_content_id=root, name="failed")
    restored = decode_stored_record(store.read_snapshot("failed"))
    assert restored.status == "failed" and restored.best_point is None
    assert restored.samples[0].failure == result.samples[0].failure
    store.close()


class _AlwaysFailAlpha(Calculator):
    implemented_properties = ["energy", "forces"]

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.calm_spec = {
            "schema_version": 1, "family": "ase", "model": "EMT", "version": None,
            "source": None, "device": None, "dtype": None, "options": {},
        }

    def calculate(self, atoms=None, properties=("energy",), system_changes=None):
        super().calculate(atoms, properties, system_changes or all_changes)
        raise RuntimeError("deliberate codec fixture failure")


def test_registry_v4_reopens_with_exact_source_and_rejects_tampering(tmp_path, cu_ni_interface):
    from calm.interface.refinement.registry_search import _validate_registry_binding

    result = search_registry(cu_ni_interface, calculator=EMT(), steps=3, seed=17, seed_policy="v4")
    assert result.seed_base_policy == "calm.registry.scientific_operation.v4"
    with pytest.raises(ValueError, match="declaration"):
        _validate_registry_binding(replace(result, seed_base_policy="calm.registry.scientific_operation.v2"))
    with pytest.raises(ValueError, match="seed"):
        _validate_registry_binding(replace(result, effective_seed=result.effective_seed + 1))

    path = tmp_path / "registry-v4.calm"
    with open_snapshot_project(path, potential=Potential("ase", "EMT")) as project:
        project.save(result, name="registry")
    with open_snapshot_project(path, potential=Potential("ase", "EMT")) as project:
        restored = project.load("registry")
        assert restored.source_interface.scientific_id == cu_ni_interface.scientific_id
        assert restored.seed_base_policy == result.seed_base_policy
        assert restored.operation_id == result.operation_id
        replay = search_registry(
            restored.source_interface, calculator=EMT(), settings=restored.settings, seed_policy="v4"
        )
        assert replay.effective_seed == restored.effective_seed == result.effective_seed
        assert replay.to_rows() == restored.to_rows() == result.to_rows()
    reader = """
import sys
import calm
with calm.open_project(sys.argv[1], potential=calm.Potential('ase', 'EMT')) as project:
    restored = project.load('registry')
    assert restored.operation_id == sys.argv[2]
    assert restored.seed_base_policy == sys.argv[3]
    assert restored.effective_seed == int(sys.argv[4])
"""
    subprocess.run(
        [sys.executable, "-c", reader, str(path), result.operation_id,
         result.seed_base_policy, str(result.effective_seed)],
        check=True,
    )
