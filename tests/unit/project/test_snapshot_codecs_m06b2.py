"""M06B2 matching, occurrence, Interface and dependency closure codecs."""

from __future__ import annotations

import json
import subprocess
import sys

import numpy as np
import pytest

pytest.importorskip("sqlalchemy")

from calm.interface.search import search_interfaces
from calm.project.storage.codecs import (
    decode_stored_record,
    encode_candidate,
    encode_candidate_collection,
    encode_interface,
    encode_search_result,
)
from calm.project.storage.store import StoredSnapshot, _normalize, open_snapshot_store
from calm.public.inputs.settings import BuildSettings, SearchSettings
from calm.slab.surface import generate_surfaces
from calm.structure.tutorials import tutorial_structure


@pytest.fixture(scope="module")
def source_surfaces():
    surface_a = generate_surfaces(
        tutorial_structure("lif"), miller=(1, 0, 0), layers=4, vacuum=15.0
    ).one(termination_top="LiF", termination_shift=0)
    surface_b = generate_surfaces(
        tutorial_structure("li2o"), miller=(1, 0, 0), layers=4, vacuum=15.0
    ).one(termination_bottom="O", termination_shift=1)
    return surface_a, surface_b


@pytest.fixture(scope="module")
def search_result(source_surfaces):
    return search_interfaces(
        *source_surfaces,
        settings=SearchSettings(
            max_principal_strain=0.15, max_atoms=1000,
            max_supercell_index=12, max_candidates=8,
        ),
    )


def _material_dependencies(store, surfaces):
    from calm.project.storage.codecs import encode_material

    ids = []
    for surface in surfaces:
        ids.append(store.write_snapshot(encode_material(surface.material)))
    return tuple(ids)


def _surface_dependencies(store, surfaces):
    from calm.project.storage.codecs import encode_surface

    material_ids = _material_dependencies(store, surfaces)
    return tuple(
        store.write_snapshot(encode_surface(surface, material_content_id=material_id))
        for surface, material_id in zip(surfaces, material_ids, strict=True)
    )


def test_candidate_collection_search_graph_roundtrip_order_and_fresh_process(
    tmp_path, source_surfaces, search_result
):
    store = open_snapshot_store(tmp_path / "matching.sqlite")
    surface_ids = _surface_dependencies(store, source_surfaces)
    candidate_records = tuple(
        encode_candidate(
            candidate,
            surface_a_content_id=surface_ids[0],
            surface_b_content_id=surface_ids[1],
        )
        for candidate in search_result.candidates
    )
    candidate_ids = tuple(_normalize(record)[2] for record in candidate_records)
    collection_record = encode_candidate_collection(
        search_result.candidates, member_content_ids=candidate_ids
    )
    collection_id = _normalize(collection_record)[2]
    search_record = encode_search_result(
        search_result,
        surface_a_content_id=surface_ids[0],
        surface_b_content_id=surface_ids[1],
        candidate_collection_content_id=collection_id,
    )
    root_id = _normalize(search_record)[2]
    graph = [*candidate_records, collection_record, search_record]
    # add source surfaces/material snapshots from the already-populated store
    # using the read-only record projection for these roots
    source_graph = {}
    for surface_id in surface_ids:
        source_graph.update(store.read_snapshot(surface_id)["graph"])
    all_rows = {cid: row for cid, row in source_graph.items()}
    for record in graph:
        cid = _normalize(record)[2]
        all_rows[cid] = {
            "kind": record.kind,
            "codec_version": record.codec_version,
            "scientific_id": record.scientific_id,
            "payload": record.payload,
            "dependencies": record.dependencies,
        }
    # M06A graph writer consumes a closure list; synthesize StoredSnapshot from rows.
    closure = tuple(
        StoredSnapshot(
            kind=row["kind"], codec_version=row["codec_version"],
            scientific_id=row["scientific_id"], payload=row["payload"],
            dependencies=tuple(row["dependencies"]),
        )
        for row in all_rows.values()
    )
    store.write_snapshot_graph(closure, root_content_id=root_id, name="search")
    decoded = decode_stored_record(store.read_snapshot("search"))
    assert decoded.verify_identity()
    assert decoded.scientific_id == search_result.scientific_id
    assert tuple(c.scientific_id for c in decoded.candidates) == tuple(
        c.scientific_id for c in search_result.candidates
    )
    assert tuple(c.occurrence_id for c in decoded.candidates) == tuple(
        c.occurrence_id for c in search_result.candidates
    )
    assert any(not candidate.is_pareto for candidate in decoded.candidates)
    store.close()
    reopened = open_snapshot_store(tmp_path / "matching.sqlite")
    child = subprocess.run(
        [sys.executable, "-c",
         "import sys,json; from calm.project.storage.store import open_snapshot_store; "
         "from calm.project.storage.codecs import decode_stored_record; "
         "s=open_snapshot_store(sys.argv[1]);r=decode_stored_record(s.read_snapshot('search')); "
         "print(json.dumps({'id':r.scientific_id,'n':len(r),'verify':r.verify_identity()}));s.close()",
         str(tmp_path / "matching.sqlite")],
        check=True, capture_output=True, text=True,
    )
    assert json.loads(child.stdout) == {
        "id": search_result.scientific_id, "n": len(search_result), "verify": True
    }
    assert decoded[0].build(settings=BuildSettings(gap=2.4, periodic_gap=2.4)).n_atoms == decoded[0].n_atoms_estimate
    assert decoded.where(rank=(0, 3))[0].rank in range(4)
    reopened.close()


def test_filtered_reordered_collection_preserves_selection_context(tmp_path, search_result, source_surfaces):
    store = open_snapshot_store(tmp_path / "collection.sqlite")
    surface_ids = _surface_dependencies(store, source_surfaces)
    selected = search_result.candidates.where(rank=(0, 4)).top(3, by="d_cell")
    records = [encode_candidate(c, surface_a_content_id=surface_ids[0], surface_b_content_id=surface_ids[1]) for c in selected]
    ids = tuple(_normalize(record)[2] for record in records)
    collection = encode_candidate_collection(selected, member_content_ids=ids)
    root_id = _normalize(collection)[2]
    all_rows = {}
    for surface_id in surface_ids:
        all_rows.update(store.read_snapshot(surface_id)["graph"])
    for record in records + [collection]:
        all_rows[_normalize(record)[2]] = {
            "kind": record.kind, "codec_version": record.codec_version,
            "scientific_id": record.scientific_id, "payload": record.payload,
            "dependencies": record.dependencies,
        }
    closure = tuple(StoredSnapshot(
        kind=row["kind"], codec_version=row["codec_version"], scientific_id=row["scientific_id"],
        payload=row["payload"], dependencies=tuple(row["dependencies"]),
    ) for row in all_rows.values())
    store.write_snapshot_graph(closure, root_content_id=root_id, name="selected")
    actual = decode_stored_record(store.read_snapshot("selected"))
    assert tuple(item.occurrence_id for item in actual) == tuple(item.occurrence_id for item in selected)
    assert actual._search_evidence == selected._search_evidence
    assert actual._selection_evidence == selected._selection_evidence
    store.close()


def test_interface_built_and_relaxed_state_roundtrips_without_reconstruction(tmp_path, search_result):
    from ase.calculators.calculator import Calculator, all_changes
    from calm.interface.refinement.relaxation import relax_interface

    candidate = search_result.candidates[0]
    built = candidate.build(settings=BuildSettings(gap=2.4, periodic_gap=2.4, translation=(0.5, 0.5)))
    built_record = encode_interface(
        built, candidate_content_id="snapshot:v1:" + "a" * 64,
        candidate_content_ids=("snapshot:v1:" + "a" * 64,
                               "snapshot:v1:" + "b" * 64,
                               "snapshot:v1:" + "c" * 64),
    )
    assert built_record.payload["atoms_info"]["calm:interface_construction"]["schema"] == "calm.interface_construction.v2"
    store = open_snapshot_store(tmp_path / "interface.sqlite")
    from calm.project.storage.codecs import encode_candidate
    source_ids = _surface_dependencies(store, (candidate.surface_a, candidate.surface_b))
    candidate_record = encode_candidate(candidate, surface_a_content_id=source_ids[0], surface_b_content_id=source_ids[1])
    candidate_id = store.write_snapshot(candidate_record)
    built_record = encode_interface(
        built, candidate_content_id=candidate_id,
        candidate_content_ids=(candidate_id, *source_ids),
    )
    full_rows = {}
    for surface_id in source_ids:
        full_rows.update(store.read_snapshot(surface_id)["graph"])
    closure = [
        StoredSnapshot(
            kind=row["kind"], codec_version=row["codec_version"],
            scientific_id=row["scientific_id"], payload=row["payload"],
            dependencies=tuple(row["dependencies"]),
        )
        for row in full_rows.values()
    ]
    closure.extend((candidate_record, built_record))
    root_id = store.write_snapshot_graph(
        tuple(closure), root_content_id=_normalize(built_record)[2], name="built"
    )
    restored = decode_stored_record(store.read_snapshot(root_id))
    assert restored.scientific_id == built.scientific_id
    assert restored.gap == built.gap and restored.periodic_gap == built.periodic_gap
    np.testing.assert_array_equal(restored.to_ase().positions, built.to_ase().positions)
    class ZeroForce(Calculator):
        implemented_properties = ["energy", "forces"]
        def __init__(self):
            super().__init__()
            self.calm_spec = {
                "schema_version": 1, "family": "test", "model": "zero-force",
                "version": "1", "source": "M06B2", "device": None,
                "dtype": None, "options": {},
            }
        def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
            super().calculate(atoms, properties, system_changes)
            self.results["energy"] = 0.0
            self.results["forces"] = np.zeros((len(self.atoms), 3))
    relaxed = relax_interface(built, calculator=ZeroForce(), fmax=0.5, steps=2)
    assert relaxed.interface.stage == "relaxed"
    relaxed_record = encode_interface(
        relaxed.interface, candidate_content_id=candidate_id,
        candidate_content_ids=(candidate_id, *source_ids),
    )
    closure = [
        StoredSnapshot(
            kind=row["kind"], codec_version=row["codec_version"],
            scientific_id=row["scientific_id"], payload=row["payload"],
            dependencies=tuple(row["dependencies"]),
        )
        for row in full_rows.values()
    ]
    closure.extend((candidate_record, relaxed_record))
    relaxed_root = store.write_snapshot_graph(
        tuple(closure), root_content_id=_normalize(relaxed_record)[2], name="relaxed"
    )
    restored_relaxed = decode_stored_record(store.read_snapshot(relaxed_root))
    assert restored_relaxed.stage == "relaxed"
    assert restored_relaxed.scientific_id == relaxed.interface.scientific_id
    assert restored_relaxed.history == relaxed.interface.history
    store.close()


def test_candidate_occurrence_and_interface_dependency_fail_closed(search_result):
    from calm.project.storage.codecs import decode_candidate

    candidate = search_result[0]
    surface_a_id = "snapshot:v1:" + "1" * 64
    surface_b_id = "snapshot:v1:" + "2" * 64
    encoded = encode_candidate(candidate, surface_a_content_id=surface_a_id, surface_b_content_id=surface_b_id)
    altered = dict(encoded.payload)
    altered["occurrence"] = dict(altered["occurrence"], candidate_id="science:candidate:v1:bad")
    bad = StoredSnapshot(
        kind=encoded.kind, codec_version=encoded.codec_version, scientific_id=encoded.scientific_id,
        payload=altered, dependencies=encoded.dependencies,
    )
    with pytest.raises(ValueError, match="occurrence"):
        decode_candidate(bad, (candidate.surface_a, candidate.surface_b))
    interface = candidate.build()
    legacy = interface.to_ase()
    legacy.info["calm:interface_construction"]["schema"] = "calm.interface_construction.v1"
    from calm.interface.model import Interface
    tampered = Interface._from_built(
        candidate=interface.candidate, atoms=legacy, settings=interface.settings,
        side_a_indices=interface.side_a_indices, side_b_indices=interface.side_b_indices,
        strain_state=interface.strain_state, scientific_id=interface.scientific_id,
    )
    with pytest.raises(ValueError, match="Legacy vacuum"):
        encode_interface(
            tampered, candidate_content_id="snapshot:v1:" + "3" * 64,
            candidate_content_ids=("snapshot:v1:" + "3" * 64,
                                   "snapshot:v1:" + "4" * 64,
                                   "snapshot:v1:" + "5" * 64),
        )


def test_candidate_content_identity_and_search_content_golden_vectors(search_result, source_surfaces):
    # Stable fixture member contains the scientific ID and search occurrence
    # simultaneously, while its dependency edges remain content IDs.
    from calm.project.storage.codecs import encode_candidate_collection

    ids = ("snapshot:v1:" + "a" * 64, "snapshot:v1:" + "b" * 64)
    candidate = search_result.candidates[0]
    record = encode_candidate(
        candidate, surface_a_content_id=ids[0], surface_b_content_id=ids[1]
    )
    assert record.scientific_id == candidate.scientific_id
    assert record.payload["occurrence_id"] == candidate.occurrence_id
    assert _normalize(record)[2] == "snapshot:v1:f03a6619b5187321d231482094cc7d2002a7cc97e2c7a02f6bf0ec74f5c3d90b"

    collection = encode_candidate_collection(
        search_result.candidates[:2],
        member_content_ids=("snapshot:v1:" + "c" * 64, "snapshot:v1:" + "d" * 64),
    )
    assert _normalize(collection)[2] == "snapshot:v1:5223cbc128df6247ca4da01d65d7adcfcda886bcf4b8e21d7047d09514054460"
