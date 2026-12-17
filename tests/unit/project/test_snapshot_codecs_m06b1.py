"""Typed Material/Surface codec regression and Q06 golden vectors."""

from __future__ import annotations

import json
import subprocess
import sys

import numpy as np
import pytest
from ase.calculators.emt import EMT

pytest.importorskip("sqlalchemy")

from calm import Potential

from calm.bulk.material import Material
from calm.bulk.optimization import optimize_bulk
from calm.keys._canonical_v2 import CanonicalIdentityDomain, canonical_identity_digest_v2
from calm.project.storage.codecs import (
    decode_stored_record,
    encode_material,
    encode_surface,
    encode_surface_collection,
    encode_candidate,
    encode_interface,
)
from calm.project.storage.store import StoredSnapshot, _normalize, open_snapshot_store
from calm.slab.surface import SurfaceCollection, generate_surfaces
from calm.structure.tutorials import tutorial_structure


@pytest.fixture(scope="module")
def material_pair():
    source = Material.from_ase(tutorial_structure("cu"))
    result = optimize_bulk(source, calculator=EMT(), relax_cell=False, steps=50)
    assert result.converged and result.material is not None
    return source, result.material


@pytest.fixture(scope="module")
def surfaces(material_pair):
    source, _optimized = material_pair
    return generate_surfaces(source, miller=(1, 0, 0), layers=2, vacuum=7.0)


def _assert_atoms_equal(left, right):
    np.testing.assert_array_equal(left.numbers, right.numbers)
    np.testing.assert_array_equal(left.cell.array, right.cell.array)
    np.testing.assert_array_equal(left.positions, right.positions)
    np.testing.assert_array_equal(left.pbc, right.pbc)
    assert left.info == right.info


def test_material_round_trip_unoptimized_and_emt_evidence(material_pair):
    source, optimized = material_pair
    source_codec = encode_material(source)
    restored_source = decode_stored_record(
        {"content_id": "in-memory", "graph": {"in-memory": {
            "kind": source_codec.kind, "codec_version": source_codec.codec_version,
            "scientific_id": source_codec.scientific_id, "payload": source_codec.payload,
            "dependencies": source_codec.dependencies,
        }}}
    )
    assert restored_source.scientific_id == source.scientific_id
    _assert_atoms_equal(restored_source.to_ase(), source.to_ase())

    optimized_codec = encode_material(
        optimized, input_material=source,
        input_material_content_id=_normalize(source_codec)[2],
    )
    restored = decode_stored_record({
        "content_id": "optimized", "graph": {
            "optimized": {
                "kind": optimized_codec.kind,
                "codec_version": optimized_codec.codec_version,
                "scientific_id": optimized_codec.scientific_id,
                "payload": optimized_codec.payload,
                "dependencies": optimized_codec.dependencies,
            },
            optimized_codec.dependencies[0][2]: {
                "kind": source_codec.kind,
                "codec_version": source_codec.codec_version,
                "scientific_id": source_codec.scientific_id,
                "payload": source_codec.payload,
                "dependencies": source_codec.dependencies,
            },
        },
    })
    assert restored.scientific_id == optimized.scientific_id
    assert restored.state == "optimized_bulk"
    assert restored.input_material.scientific_id == source.scientific_id
    assert restored.optimization == optimized.optimization
    _assert_atoms_equal(restored.to_ase(), optimized.to_ase())


def test_optimized_material_encoding_uses_retained_input(material_pair):
    source, optimized = material_pair
    encoded = encode_material(optimized)
    assert encoded.dependencies[0][:2] == ("input_material", 0)
    assert encoded.dependencies[0][2] == _normalize(encode_material(source))[2]
    assert optimized.input_material.scientific_id == source.scientific_id
    assert optimized.scientific_id == source.scientific_id
    _assert_atoms_equal(optimized.to_ase(), source.to_ase())
    atoms_input = optimize_bulk(source.to_ase(), calculator=EMT(), relax_cell=False, steps=50).material
    assert atoms_input.input_material.scientific_id == source.scientific_id


def test_equal_surface_ids_preserve_distinct_material_provenance(tmp_path, material_pair):
    from calm import open_project

    source, optimized = (
        generate_surfaces(material, miller=(1, 0, 0), layers=2, vacuum=7.0).one()
        for material in material_pair
    )
    assert source.scientific_id == optimized.scientific_id
    with open_project(tmp_path / "surfaces.calm", potential=Potential("ase", "EMT")) as project:
        project.save(SurfaceCollection((source, optimized, source)), name="surfaces")
        restored = project.load("surfaces")
        assert [item.material.state for item in restored] == [
            "unoptimized", "optimized_bulk", "unoptimized"
        ]
        assert restored[1].material.input_material.scientific_id == source.material.scientific_id


def test_candidate_load_preserves_distinct_sources_with_equal_ids(tmp_path, material_pair):
    from calm import CandidateCollection, SearchSettings, open_project, search_interfaces

    source, optimized = (
        generate_surfaces(material, miller=(1, 0, 0), layers=2, vacuum=7.0).one()
        for material in material_pair
    )
    settings = SearchSettings(max_supercell_index=1, max_candidates=1)
    candidates = CandidateCollection(
        search_interfaces(left, source, settings=settings)[0] for left in (source, optimized)
    )
    assert candidates[0].occurrence_id == candidates[1].occurrence_id
    with open_project(tmp_path / "candidates.calm", potential=Potential("ase", "EMT")) as project:
        project.save(candidates, name="candidates")
        first, second = project.load("candidates")
    assert first.surface_a.material.state == second.surface_b.material.state == "unoptimized"
    assert second.surface_a.material.state == "optimized_bulk"
    assert second.surface_a.material.input_material.scientific_id == source.material.scientific_id
    prototype = first.group_prototype
    assert prototype.slab_a is not prototype.slab_b


def test_surface_and_interface_encode_from_retained_optimized_bulk_dependencies():
    materials = []
    for element in ("cu", "ni"):
        source = Material.from_ase(tutorial_structure(element))
        optimized = optimize_bulk(source, calculator=EMT(), relax_cell=False, steps=50)
        assert optimized.converged and optimized.material is not None
        materials.append(optimized.material)
    surfaces = [generate_surfaces(material, miller=(1, 0, 0), layers=2, vacuum=7.0).one()
                for material in materials]
    assert all(surface.material.input_material is not None for surface in surfaces)
    material_snapshots = tuple(encode_material(surface.material) for surface in surfaces)
    material_ids = tuple(_normalize(record)[2] for record in material_snapshots)
    surface_records = tuple(encode_surface(surface, material_content_id=content_id)
                            for surface, content_id in zip(surfaces, material_ids, strict=True))
    from calm.interface.search import search_interfaces
    from calm.interface.settings import BuildSettings, SearchSettings
    candidate = search_interfaces(*surfaces, settings=SearchSettings(
        max_principal_strain=.05, max_atoms=100, max_supercell_index=2,
        max_candidates=1, surface_symmetry_mode="identity_only",
    )).best
    interface = candidate.build(settings=BuildSettings(gap=2.4, periodic_gap=2.4))
    surface_ids = tuple(_normalize(record)[2] for record in surface_records)
    candidate_record = encode_candidate(candidate, surface_a_content_id=surface_ids[0],
                                        surface_b_content_id=surface_ids[1])
    candidate_id = _normalize(candidate_record)[2]
    interface_record = encode_interface(interface, candidate_content_id=candidate_id,
                                        candidate_content_ids=(candidate_id, *surface_ids))
    assert interface_record.scientific_id == interface.scientific_id


def test_surface_and_collection_round_trip_store_dedup_and_detached_close(tmp_path, surfaces):
    material = surfaces[0].material
    material_record = encode_material(material)
    store = open_snapshot_store(tmp_path / "project.sqlite")
    material_id = store.write_snapshot(material_record)
    surface_records = tuple(encode_surface(surface, material_content_id=material_id) for surface in surfaces)
    for record in surface_records:
        assert record.dependencies == (("material", 0, material_id),)
    surface_ids = tuple(store.write_snapshot(record) for record in surface_records)
    collection_record = encode_surface_collection(
        SurfaceCollection(tuple(surfaces)), member_content_ids=surface_ids
    )
    collection_id = store.write_snapshot(collection_record, name="ordered-surfaces")
    assert store.write_snapshot(material_record) == material_id
    restored = decode_stored_record(store.read_snapshot(collection_id))
    assert isinstance(restored, SurfaceCollection)
    assert tuple(item.scientific_id for item in restored) == tuple(
        item.scientific_id for item in surfaces
    )
    for expected, actual in zip(surfaces, restored, strict=True):
        assert actual.termination_identity == expected.termination_identity
        assert actual.termination_top_identity == expected.termination_top_identity
        assert actual.termination_bottom_identity == expected.termination_bottom_identity
        assert actual.generation == expected.generation
        _assert_atoms_equal(actual.to_ase(), expected.to_ase())
    store.close()
    reopened = open_snapshot_store(tmp_path / "project.sqlite")
    fresh = subprocess.run(
        [
            sys.executable, "-c",
            "import json,sys; from calm.project.storage.store import open_snapshot_store; "
            "from calm.project.storage.codecs import decode_stored_record; "
            "s=open_snapshot_store(sys.argv[1]); o=decode_stored_record(s.read_snapshot(sys.argv[2])); "
            "print(json.dumps([x.scientific_id for x in o])); s.close()",
            str(tmp_path / "project.sqlite"), collection_id,
        ],
        check=True, capture_output=True, text=True,
    )
    assert json.loads(fresh.stdout) == [surface.scientific_id for surface in surfaces]
    reopened.close()
    assert restored[0].material.formula == material.formula
    assert restored[0].to_ase().get_chemical_formula() == surfaces[0].to_ase().get_chemical_formula()


def test_corrupt_payload_dependencies_and_codec_versions_rejected(material_pair, surfaces):
    source, _optimized = material_pair
    encoded = encode_material(source)
    bad_version = StoredSnapshot(
        kind=encoded.kind, codec_version=99, scientific_id=encoded.scientific_id,
        payload=encoded.payload,
    )
    from calm.project.storage.codecs import decode_material

    with pytest.raises(ValueError, match="codec version"):
        decode_material(bad_version)
    corrupted = dict(encoded.payload)
    corrupted["structure"] = dict(corrupted["structure"])
    corrupted["structure"]["atomic_numbers"] = {
        "dtype": "<i8", "shape": [1], "values": ["Cu"]
    }
    with pytest.raises((ValueError, TypeError)):
        decode_material(StoredSnapshot(
            kind="material", scientific_id=encoded.scientific_id, payload=corrupted
        ))
    good_surface = encode_surface(surfaces[0], material_content_id="snapshot:v1:" + "1" * 64)
    wrong_dependency = StoredSnapshot(
        kind=good_surface.kind, scientific_id=good_surface.scientific_id,
        payload=good_surface.payload, dependencies=(("other", 0, "snapshot:v1:" + "1" * 64),),
    )
    from calm.project.storage.codecs import decode_surface

    with pytest.raises(ValueError, match="dependency"):
        decode_surface(wrong_dependency, source)


def test_material_codec_content_id_golden_vector(material_pair):
    source, _optimized = material_pair
    snapshot = encode_material(source)
    deps = snapshot.dependencies
    envelope = {
        "schema": "calm.stored_snapshot", "version": 1,
        "kind": snapshot.kind, "codec_version": snapshot.codec_version,
        "scientific_id": snapshot.scientific_id,
        "payload": snapshot.payload, "dependencies": deps,
    }
    actual = "snapshot:v1:" + canonical_identity_digest_v2(
        envelope, domain=CanonicalIdentityDomain.CONTENT_FINGERPRINT
    )
    assert actual == "snapshot:v1:3353e52200f007ef2f96d318d98886a6a41a8c450ef179514817d651298f97d9"


def test_surface_codec_golden_vector(surfaces, material_pair):
    from calm.project.storage.store import _normalize

    source, _optimized = material_pair
    material_id = _normalize(encode_material(source))[2]
    surface = surfaces[0]
    snapshot = encode_surface(surface, material_content_id=material_id)
    payload, dependencies, content_id = _normalize(snapshot)
    assert dependencies == (("material", 0, material_id),)
    assert content_id == "snapshot:v1:84cadd4909c457be59ae2da1526256b8995d732049352734be1ec231c3dcf0f8"


def test_surface_collection_membership_and_order_corruption_rejected(surfaces):
    from calm.project.storage.codecs import decode_surface_collection

    content_ids = tuple(f"snapshot:v1:{index:064x}" for index in range(len(surfaces)))
    encoded = encode_surface_collection(
        SurfaceCollection(tuple(surfaces)), member_content_ids=content_ids
    )
    assert tuple(edge[1] for edge in encoded.dependencies) == tuple(range(len(surfaces)))
    malformed = StoredSnapshot(
        kind="surface_collection", codec_version=encoded.codec_version,
        scientific_id=None, payload=encoded.payload,
        dependencies=tuple((role, ordinal + 1, content_id)
                           for role, ordinal, content_id in encoded.dependencies),
    )
    with pytest.raises(ValueError, match="ordering"):
        decode_surface_collection(malformed, tuple(surfaces))


def test_optimized_material_dependency_round_trip_through_sqlite(tmp_path, material_pair):
    source, optimized = material_pair
    source_record = encode_material(source)
    store = open_snapshot_store(tmp_path / "optimized.sqlite", potential=Potential("ase", "EMT"))
    source_id = store.write_snapshot(source_record)
    optimized_record = encode_material(
        optimized, input_material=source, input_material_content_id=source_id
    )
    optimized_id = store.write_snapshot_graph(
        (source_record, optimized_record), root_content_id=_normalize(optimized_record)[2],
        name="optimized-cu",
    )
    assert optimized_id == _normalize(optimized_record)[2]
    restored = decode_stored_record(store.read_snapshot("optimized-cu"))
    assert restored.scientific_id == optimized.scientific_id
    assert restored.optimization == optimized.optimization
    store.close()
