"""M06B3a codecs for calculator-backed optimization result evidence."""

from __future__ import annotations

import json
import subprocess
import sys

import numpy as np
import pytest
from ase.calculators.calculator import Calculator, all_changes
from ase.calculators.emt import EMT

pytest.importorskip("sqlalchemy")

from calm import Potential

from calm.bulk.material import Material
from calm.bulk.optimization import optimize_bulk
from calm.interface.search import search_interfaces
from calm.interface.refinement.relaxation import relax_interface
from calm.project.storage.codecs import (
    decode_stored_record,
    encode_bulk_optimization_result,
    encode_interface,
    encode_material,
    encode_relaxation_result,
)
from calm.project.storage.store import StoredSnapshot, _normalize, open_snapshot_store
from calm.interface.settings import BuildSettings, SearchSettings
from calm.slab.surface import generate_surfaces
from calm.structure.tutorials import tutorial_structure
from tests.unit.project.test_snapshot_content_vectors import replay_archived_interface_images


class ZeroForce(Calculator):
    implemented_properties = ["energy", "forces", "stress"]

    def __init__(self):
        super().__init__()
        self.calm_spec = {
            "schema_version": 1, "family": "test", "model": "zero-force",
            "version": "1", "source": "M06B3a", "device": None,
            "dtype": None, "options": {},
        }

    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        work = self.atoms.copy()
        work.calc = EMT()
        self.results["energy"] = float(work.get_potential_energy())
        self.results["forces"] = np.zeros((len(self.atoms), 3))
        self.results["stress"] = np.zeros(6)


@pytest.fixture(scope="module")
def cu_bulk_results():
    source = Material.from_ase(tutorial_structure("cu"))
    converged = optimize_bulk(
        source, calculator=EMT(), relax_cell=False, fmax=0.2, steps=20
    )
    assert converged.converged and converged.material is not None
    displaced_atoms = source.to_ase()
    displaced_atoms.positions[0] += [0.04, -0.025, 0.015]
    displaced = Material.from_ase(displaced_atoms)
    nonconverged = optimize_bulk(
        displaced, calculator=EMT(), relax_cell=False, fmax=1e-12, steps=1
    )
    assert not nonconverged.converged and nonconverged.material is None
    return source, converged, displaced, nonconverged


@pytest.fixture(scope="module")
def cu_ni_interface():
    materials = []
    for name in ("cu", "ni"):
        result = optimize_bulk(
            Material.from_ase(tutorial_structure(name)),
            calculator=EMT(), relax_cell=False, fmax=0.2, steps=30,
        )
        assert result.converged and result.material is not None
        materials.append(result.material)
    surfaces = [
        generate_surfaces(material, miller=(1, 0, 0), layers=2, vacuum=8.0).one()
        for material in materials
    ]
    found = search_interfaces(
        *surfaces,
        settings=SearchSettings(
            max_principal_strain=0.05, max_atoms=100, max_supercell_index=2,
            max_candidates=1, surface_symmetry_mode="identity_only",
        ),
    )
    assert found.best is not None
    return found.best.build(
        settings=BuildSettings(gap=2.4, periodic_gap=2.4, translation=(0.5, 0.5))
    )


def _store_interface(store, interface, name):
    from calm.project.storage.codecs import encode_candidate, encode_surface
    from calm.project.storage.store import _normalize

    surface_ids = []
    for surface in (interface.candidate.surface_a, interface.candidate.surface_b):
        material = surface.material
        material_id = None
        if material.state == "optimized_bulk":
            parent_source = material.input_material
            assert parent_source is not None
            parent_record = encode_material(parent_source)
            parent_id = store.write_snapshot(parent_record)
            optimized_record = encode_material(
                material, input_material=parent_source,
                input_material_content_id=parent_id,
            )
            material_id = store.write_snapshot(optimized_record)
        else:
            material_id = store.write_snapshot(encode_material(material))
        surface_id = store.write_snapshot(encode_surface(surface, material_content_id=material_id))
        surface_ids.append(surface_id)
    candidate_record = encode_candidate(
        interface.candidate,
        surface_a_content_id=surface_ids[0], surface_b_content_id=surface_ids[1],
    )
    candidate_id = store.write_snapshot(candidate_record)
    interface_record = encode_interface(
        interface, candidate_content_id=candidate_id,
        candidate_content_ids=(candidate_id, *surface_ids),
    )
    root_id = _normalize(interface_record)[2]
    graph = {}
    for surface_id in surface_ids:
        graph.update(store.read_snapshot(surface_id)["graph"])
    graph[root_id] = {
        "kind": interface_record.kind,
        "codec_version": interface_record.codec_version,
        "scientific_id": interface_record.scientific_id,
        "payload": interface_record.payload,
        "dependencies": interface_record.dependencies,
    }
    # The candidate row and its edges are included with the surface closure.
    graph[candidate_id] = {
        "kind": candidate_record.kind,
        "codec_version": candidate_record.codec_version,
        "scientific_id": candidate_record.scientific_id,
        "payload": candidate_record.payload,
        "dependencies": candidate_record.dependencies,
    }
    closure = tuple(
        StoredSnapshot(
            kind=row["kind"], codec_version=row["codec_version"],
            scientific_id=row["scientific_id"], payload=row["payload"],
            dependencies=tuple(row["dependencies"]),
        ) for row in graph.values()
    )
    store.write_snapshot_graph(closure, root_content_id=root_id, name=name)
    return root_id


def test_converged_and_nonconverged_bulk_results_roundtrip(tmp_path, cu_bulk_results):
    source, converged, displaced, nonconverged = cu_bulk_results
    store = open_snapshot_store(tmp_path / "bulk-results.sqlite", potential=Potential("ase", "EMT"))
    for label, result, input_state in (
        ("converged", converged, source),
        ("nonconverged", nonconverged, displaced),
    ):
        input_id = store.write_snapshot(encode_material(input_state))
        output_id = None
        graph = [encode_material(input_state)]
        if result.material is not None:
            output_record = encode_material(
                result.material, input_material=input_state,
                input_material_content_id=input_id,
            )
            output_id = _normalize(output_record)[2]
            graph.append(output_record)
        record = encode_bulk_optimization_result(
            result, input_material_content_id=input_id,
            output_material_content_id=output_id,
        )
        root_id = _normalize(record)[2]
        graph.append(record)
        store.write_snapshot_graph(tuple(graph), root_content_id=root_id, name=label)
        restored = decode_stored_record(store.read_snapshot(label))
        assert restored.converged is result.converged
        assert restored.status == result.status
        assert restored.settings.to_dict() == result.settings.to_dict()
        assert restored.calculator == result.calculator
        assert restored.termination_reason == result.termination_reason
        assert restored.n_steps == result.n_steps
        assert restored.material is None if result.material is None else (
            restored.material.scientific_id == result.material.scientific_id
        )
        np.testing.assert_array_equal(restored.terminal_atoms.positions, result.terminal_atoms.positions)
    store.close()


def test_relaxation_result_roundtrip_fixed_and_inplane_with_nonconvergence(tmp_path, cu_ni_interface):
    store = open_snapshot_store(tmp_path / "relax-results.sqlite", potential=Potential("ase", "EMT"))
    input_id = _store_interface(store, cu_ni_interface, "input-interface")
    restored_input = decode_stored_record(store.read_snapshot(input_id))
    outputs = [
        relax_interface(restored_input, calculator=EMT(), relax_cell=False, fmax=0.5, steps=2),
        relax_interface(restored_input, calculator=EMT(), relax_cell=True, fmax=0.5, steps=2),
        relax_interface(restored_input, calculator=EMT(), relax_cell=False, fmax=1e-12, steps=1),
    ]
    for ordinal, result in enumerate(outputs):
        assert result.terminal_interface is not None
        assert result.converged == (result.interface is not None)
        if ordinal == 1:
            deformation = result.terminal_interface.to_ase().info[
                "calm:interface_relaxation_deformation"
            ]["F_relaxation_interface"]
            assert not np.allclose(deformation, np.eye(3))
        # Reuse the exact dependency content IDs bound in the parent interface.
        parent_record = store.read_snapshot(input_id)
        candidate_edge_id = next(
            cid for role, _ordinal, cid in parent_record["dependencies"]
            if role == "candidate"
        )
        candidate_record_row = parent_record["graph"][candidate_edge_id]
        candidate_surface_ids = tuple(cid for role, _ordinal, cid in candidate_record_row["dependencies"])
        terminal_record = encode_interface(
            result.terminal_interface, candidate_content_id=candidate_edge_id,
            candidate_content_ids=(candidate_edge_id, *candidate_surface_ids),
        )
        # Use the direct terminal Interface dependency. It is already a complete
        # immutable state in memory; graph write follows its declared edges.
        terminal_id = store.write_snapshot(terminal_record)
        record = encode_relaxation_result(
            result, input_interface_content_id=input_id,
            terminal_interface_content_id=terminal_id,
        )
        root_id = _normalize(record)[2]
        input_graph = store.read_snapshot(input_id)["graph"]
        closure = [
            StoredSnapshot(
                kind=row["kind"], codec_version=row["codec_version"],
                scientific_id=row["scientific_id"], payload=row["payload"],
                dependencies=tuple(row["dependencies"]),
            ) for row in input_graph.values()
        ]
        closure.extend((terminal_record, record))
        store.write_snapshot_graph(tuple(closure), root_content_id=root_id, name=f"relax-{ordinal}")
        restored = decode_stored_record(store.read_snapshot(f"relax-{ordinal}"))
        assert restored.status == result.status
        assert restored.converged == result.converged
        assert restored.n_steps == result.n_steps
        assert restored.constraints == result.constraints
        assert restored.optimizer_protocol == result.optimizer_protocol
        assert restored.terminal_interface.scientific_id == result.terminal_interface.scientific_id
    store.close()


def test_result_codec_corrupt_convergence_flags_rejected(cu_bulk_results):
    _source, converged, _displaced, _nonconverged = cu_bulk_results
    input_id = "snapshot:v1:" + "a" * 64
    output_id = "snapshot:v1:" + "b" * 64
    bad = encode_bulk_optimization_result(
        converged, input_material_content_id=input_id,
        output_material_content_id=output_id,
    )
    payload = dict(bad.payload)
    payload["converged"] = False
    corrupted = StoredSnapshot(
        kind=bad.kind, codec_version=bad.codec_version, scientific_id=None,
        payload=payload, dependencies=bad.dependencies,
    )
    from calm.project.storage.codecs import decode_bulk_optimization_result

    with pytest.raises(ValueError, match="inconsistent with convergence"):
        decode_bulk_optimization_result(corrupted, converged.input_material, converged.material)


def test_bulk_result_content_fingerprint_golden_vector(cu_bulk_results):
    source, result, _, _ = cu_bulk_results
    record = encode_bulk_optimization_result(
        result,
        input_material_content_id="snapshot:v1:" + "a" * 64,
        output_material_content_id="snapshot:v1:" + "b" * 64,
    )
    assert _normalize(record)[2] == "snapshot:v1:ce1ee8e2b6a093ac48049d3a98252254008ea34e41e61451b66a865fb1ff578b"


def test_relaxation_result_content_fingerprint_golden_vector(cu_ni_interface):
    with replay_archived_interface_images():
        archived = cu_ni_interface.candidate.build(settings=cu_ni_interface.settings)
    result = relax_interface(archived, calculator=EMT(), fmax=0.5, steps=2)
    record = encode_relaxation_result(
        result, input_interface_content_id="snapshot:v1:" + "a" * 64,
        terminal_interface_content_id="snapshot:v1:" + "b" * 64,
    )
    assert _normalize(record)[2] == "snapshot:v1:89241fb438899184a7290c553169ede769af04e1f66380b4455d049a9a5d19a7"


def test_result_fresh_process_reopen_and_detached_material(tmp_path, cu_bulk_results):
    source, result, _displaced, _nonconverged = cu_bulk_results
    store = open_snapshot_store(tmp_path / "fresh.sqlite", potential=Potential("ase", "EMT"))
    input_record = encode_material(source)
    input_id = store.write_snapshot(input_record)
    output_record = encode_material(
        result.material, input_material=source, input_material_content_id=input_id
    )
    output_id = _normalize(output_record)[2]
    result_record = encode_bulk_optimization_result(
        result, input_material_content_id=input_id,
        output_material_content_id=output_id,
    )
    root_id = _normalize(result_record)[2]
    store.write_snapshot_graph(
        (input_record, output_record, result_record), root_content_id=root_id,
        name="bulk-result",
    )
    store.close()
    code = (
        "import sys,json; from calm.project.storage.store import open_snapshot_store; "
        "from calm.project.storage.codecs import decode_stored_record; "
        "s=open_snapshot_store(sys.argv[1]);r=decode_stored_record(s.read_snapshot('bulk-result')); "
        "print(json.dumps({'id':r.material.scientific_id,'state':r.material.state,'status':r.status}));s.close()"
    )
    child = subprocess.run(
        [sys.executable, "-c", code, str(tmp_path / "fresh.sqlite")],
        check=True, capture_output=True, text=True,
    )
    decoded = json.loads(child.stdout)
    assert decoded == {"id": result.material.scientific_id, "state": "optimized_bulk", "status": "converged"}
    reopened = open_snapshot_store(tmp_path / "fresh.sqlite")
    restored = decode_stored_record(reopened.read_snapshot("bulk-result"))
    reopened.close()
    assert restored.material.conventional_atoms().get_chemical_formula() == "Cu4"


def test_relaxation_result_fresh_process_reopen_and_detached_interface(tmp_path, cu_ni_interface):
    result = relax_interface(cu_ni_interface, calculator=EMT(), relax_cell=False, fmax=0.5, steps=2)
    store = open_snapshot_store(tmp_path / "relax-fresh.sqlite", potential=Potential("ase", "EMT"))
    input_id = _store_interface(store, cu_ni_interface, "input")
    parent = store.read_snapshot(input_id)
    candidate_id = next(cid for role, _ordinal, cid in parent["dependencies"] if role == "candidate")
    candidate_row = parent["graph"][candidate_id]
    source_ids = tuple(cid for role, _ordinal, cid in candidate_row["dependencies"])
    terminal_record = encode_interface(
        result.terminal_interface, candidate_content_id=candidate_id,
        candidate_content_ids=(candidate_id, *source_ids),
    )
    terminal_id = _normalize(terminal_record)[2]
    relaxation_record = encode_relaxation_result(
        result, input_interface_content_id=input_id,
        terminal_interface_content_id=terminal_id,
    )
    root_id = _normalize(relaxation_record)[2]
    closure = [
        StoredSnapshot(
            kind=row["kind"], codec_version=row["codec_version"],
            scientific_id=row["scientific_id"], payload=row["payload"],
            dependencies=tuple(row["dependencies"]),
        ) for row in parent["graph"].values()
    ]
    closure.extend((terminal_record, relaxation_record))
    store.write_snapshot_graph(tuple(closure), root_content_id=root_id, name="relax")
    store.close()
    script = (
        "import json,sys; from calm.project.storage.store import open_snapshot_store; "
        "from calm.project.storage.codecs import decode_stored_record; "
        "s=open_snapshot_store(sys.argv[1]);r=decode_stored_record(s.read_snapshot('relax')); "
        "print(json.dumps({'id':r.terminal_interface.scientific_id,'status':r.status,'formula':r.terminal_interface.formula}));s.close()"
    )
    child = subprocess.run(
        [sys.executable, "-c", script, str(tmp_path / "relax-fresh.sqlite")],
        check=True, capture_output=True, text=True,
    )
    observed = json.loads(child.stdout)
    assert observed == {
        "id": result.terminal_interface.scientific_id,
        "status": result.status,
        "formula": result.terminal_interface.formula,
    }
    assert result.terminal_interface.to_ase().get_chemical_formula(mode="metal") == "Cu2Ni2"
