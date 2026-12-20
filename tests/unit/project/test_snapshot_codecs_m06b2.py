"""M06B2 matching, occurrence, Interface and dependency closure codecs."""

from __future__ import annotations

import json
import subprocess
import sys
from collections import Counter
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("sqlalchemy")

from calm.calculators.spec import CalculatorSpec

from calm.interface.search import search_interfaces
from calm.project.storage.codecs import (
    decode_candidate,
    decode_candidate_collection,
    decode_stored_record,
    encode_candidate,
    encode_candidate_collection,
    encode_interface,
    encode_search_result,
)
from calm.project.storage.store import StoredSnapshot, _normalize, open_snapshot_store
from calm.interface.settings import BuildSettings, SearchSettings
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


@pytest.fixture
def saved_search(tmp_path, search_result):
    from calm import open_project

    with open_project(tmp_path / "search.calm") as project:
        project.save(search_result, name="search")
        yield project


def test_search_save_encodes_shared_dependencies_once_per_save(
    tmp_path, search_result, monkeypatch
):
    from calm import open_project
    from calm.project.storage import codecs

    calls = Counter()

    def count(encode):
        def wrapped(*args, **kwargs):
            snapshot = encode(*args, **kwargs)
            calls[snapshot.kind] += 1
            return snapshot
        return wrapped

    for kind in ("material", "surface", "candidate", "candidate_collection", "search_result"):
        attr = f"encode_{kind}"
        monkeypatch.setattr(codecs, attr, count(getattr(codecs, attr)))
    with open_project(tmp_path / "search.calm") as project:
        for name in ("first", "second"):
            calls.clear()
            project.save(search_result, name=name)
            assert calls == {
                "material": 2, "surface": 2, "interface_candidate": 8,
                "candidate_collection": 1, "interface_search_result": 1,
            }
        assert project.lineage("first").root_content_id == project.lineage("second").root_content_id
        assert project.load("second").to_dict() == search_result.to_dict()


def test_repeated_candidates_preserve_order_and_distinct_occurrences(
    tmp_path, search_result, source_surfaces
):
    from calm import CandidateCollection, open_project

    first = search_result[0]
    other = search_interfaces(
        *source_surfaces,
        settings=SearchSettings(max_supercell_index=12, max_candidates=1),
    )[0]
    assert first.scientific_id == other.scientific_id
    assert first.occurrence_id != other.occurrence_id
    selected = CandidateCollection((first, other, first))
    with open_project(tmp_path / "candidates.calm") as project:
        project.save(selected, name="selected")
        restored = project.load("selected")
        assert [item.occurrence_id for item in restored] == [
            item.occurrence_id for item in selected
        ]
        kinds = Counter(row["kind"] for row in project.lineage("selected").nodes)
        assert kinds["interface_candidate"] == 2


def test_shared_surface_id_cannot_hide_invalid_metadata(tmp_path, search_result, monkeypatch):
    from calm import open_project

    with open_project(tmp_path / "invalid.calm") as project:
        monkeypatch.setitem(search_result[-1]._surface_a._atoms.info, "unsupported", 1)
        with pytest.raises(ValueError, match="unsupported Atoms.info"):
            project.save(search_result, name="invalid")
        assert project.names() == ()


def test_search_load_decodes_each_unique_dependency_once_and_detaches(saved_search, monkeypatch):
    from calm.interface import search
    from calm.project.storage import codecs

    record = saved_search._store.read_snapshot("search")
    expected = Counter(row["kind"] for row in record["graph"].values())
    assert expected["interface_candidate"] == 8
    assert expected["material"] == expected["surface"] == 2
    calls = Counter()
    slabs = []
    matching_slab = search._matching_slab

    def track_slab(surface):
        slab = matching_slab(surface)
        slabs.append(slab)
        return slab

    monkeypatch.setattr(search, "_matching_slab", track_slab)

    def count(decode):
        def wrapped(snapshot, *args, **kwargs):
            calls[snapshot.kind] += 1
            return decode(snapshot, *args, **kwargs)
        return wrapped

    for name in ("material", "surface", "candidate", "candidate_collection", "search_result"):
        attr = f"decode_{name}"
        monkeypatch.setattr(codecs, attr, count(getattr(codecs, attr)))
    first = saved_search.load("search")
    assert calls == expected
    assert len(slabs) == 2
    calls.clear()
    second = saved_search.load("search")
    assert calls == expected
    assert len(slabs) == 4
    assert first[0]._surface_a is not second[0]._surface_a
    assert first[0]._slab_a_atoms is not second[0]._slab_a_atoms
    assert first is not second and first[0] is not second[0]
    before = second.to_dict()
    atoms = first[0].surface_a.to_ase()
    original_positions = atoms.positions.copy()
    atoms.positions[:] += 1
    np.testing.assert_array_equal(first[0].surface_a.to_ase().positions, original_positions)
    first[0]._origin["rank"] = -1  # Simulate mutation of private scientific state.
    assert not first.verify_identity()
    assert second.verify_identity() and second.to_dict() == before


@pytest.mark.parametrize(("damage", "message"), [
    ("occurrence", "occurrence"),
    ("candidate_role", "ordered surface_a and surface_b"),
    ("candidate_source", "surface dependencies disagree"),
    ("collection_ordinal", "dependency order"),
    ("collection_order", "identity disagrees"),
    ("search_role", "dependencies must be ordered"),
    ("search_source", "Search request ID"),
])
def test_search_graph_rejects_malformed_bindings(saved_search, damage, message):
    # Mutate the validated graph projection to exercise scientific decoding
    # independently of the store's content-fingerprint guard.
    record = saved_search._store.read_snapshot("search")
    graph = record["graph"]
    root = graph[record["content_id"]]
    (_, _, collection_id), a, b = root["dependencies"]
    collection = graph[collection_id]
    members = list(collection["dependencies"])
    candidate = graph[members[0][2]]
    if damage == "occurrence":
        candidate["payload"]["occurrence_id"] = "science:occurrence:v1:" + "0" * 64
    elif damage == "candidate_role":
        candidate["dependencies"] = (("wrong", 0, a[2]), b)
    elif damage == "candidate_source":
        candidate["dependencies"] = ((a[0], 0, b[2]), (b[0], 0, a[2]))
    elif damage == "collection_ordinal":
        members[0] = ("candidate", len(members), members[0][2])
        collection["dependencies"] = tuple(members)
    elif damage == "collection_order":
        first, second = members[:2]
        members[:2] = [("candidate", 0, second[2]), ("candidate", 1, first[2])]
        collection["dependencies"] = tuple(members)
    elif damage == "search_role":
        root["dependencies"] = (("wrong", 0, collection_id), a, b)
    elif damage == "search_source":
        root["dependencies"] = (("candidate_collection", 0, collection_id),
                                (a[0], 0, b[2]), (b[0], 0, a[2]))
    with pytest.raises(ValueError, match=message):
        decode_stored_record(record)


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
    store = open_snapshot_store(tmp_path / "interface.sqlite", potential=CalculatorSpec(family="test", model="zero-force", version="1", source="M06B2"))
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


# test_snapshot_content_vectors covers normalization of all historical
# envelopes. Here we exercise their decoders and the original member order.
FIXTURES = Path(__file__).resolve().parents[2] / "fixtures/project"
VECTORS = json.loads((FIXTURES / "snapshot-content-v1.json").read_text(encoding="utf-8"))["vectors"]
CANDIDATE = (
    "snapshot:v1:f03a6619b5187321d231482094cc7d2002a7cc97e2c7a02f6bf0ec74f5c3d90b"
)
COLLECTION = (
    "snapshot:v1:5223cbc128df6247ca4da01d65d7adcfcda886bcf4b8e21d7047d09514054460"
)


def _fixed(content_id):
    envelope = VECTORS[content_id]
    return StoredSnapshot(
        **{
            **envelope,
            "payload": deepcopy(envelope["payload"]),
            "dependencies": tuple(map(tuple, envelope["dependencies"])),
        }
    )


def _encode(candidate):
    a, b = _fixed(CANDIDATE).dependencies
    return encode_candidate(
        candidate, surface_a_content_id=a[2], surface_b_content_id=b[2]
    )


def test_historical_candidate_reencodes_without_new_search(source_surfaces):
    original = _fixed(CANDIDATE)
    candidate = decode_candidate(original, source_surfaces)
    assert candidate.occurrence_identity_valid
    assert _encode(candidate) == _fixed(CANDIDATE)
    assert _normalize(_encode(candidate))[2] == CANDIDATE


def test_historical_collection_reencodes_without_new_search(source_surfaces):
    first = _fixed(CANDIDATE)
    payload = json.loads(
        (FIXTURES / "m06b2-second-member.json").read_text(encoding="utf-8")
    )["second_member_payload"]
    second = replace(first, payload=payload, scientific_id=payload["scientific_id"])
    members = tuple(decode_candidate(record, source_surfaces) for record in (first, second))
    original = _fixed(COLLECTION)
    evidence = original.payload["search_evidence"]
    for rank, member in enumerate(members):
        assert member.rank == rank
        assert member.occurrence_identity_valid
        assert member.origin["search_id"] == evidence["search_id"]
        assert member.origin["population_digest"] == evidence["population_digest"]
    restored = decode_candidate_collection(original, members)
    assert [c.occurrence_id for c in restored] == [c.occurrence_id for c in members]
    encoded = encode_candidate_collection(
        restored, member_content_ids=tuple(edge[2] for edge in original.dependencies)
    )
    assert encoded == _fixed(COLLECTION)
    assert _normalize(encoded)[2] == COLLECTION


def test_historical_wrong_witness_is_refused(source_surfaces):
    bad = _fixed(CANDIDATE)
    bad.payload["occurrence"]["source_witness"]["representative_correspondence_U_B"] = [
        [1, 0],
        [0, 1],
    ]
    with pytest.raises(ValueError, match="occurrence witness differs"):
        decode_candidate(bad, source_surfaces)


def test_live_m06b2_candidate_and_collection(search_result, source_surfaces):
    subset = search_result.candidates[:2]
    decoded = []
    for candidate in subset:
        record = _encode(candidate)
        assert record.scientific_id == candidate.scientific_id
        assert record.payload["occurrence_id"] == candidate.occurrence_id
        assert record.payload["origin"]["search_id"] == search_result.scientific_id
        assert (
            record.payload["origin"]["population_digest"]
            == search_result.admitted_population_digest
        )
        restored = decode_candidate(record, source_surfaces)
        assert restored.occurrence_identity_valid
        assert restored.occurrence_id == candidate.occurrence_id
        assert _encode(restored) == record
        decoded.append(restored)
    member_ids = tuple(edge[2] for edge in _fixed(COLLECTION).dependencies)
    encoded = encode_candidate_collection(subset, member_content_ids=member_ids)
    assert encoded.dependencies == _fixed(COLLECTION).dependencies
    evidence = encoded.payload["search_evidence"]
    assert evidence["search_id"] == search_result.scientific_id
    assert evidence["population_digest"] == search_result.admitted_population_digest
    assert encoded.payload["member_count"] == len(subset)
    restored = decode_candidate_collection(encoded, tuple(decoded))
    assert [c.occurrence_id for c in restored] == [c.occurrence_id for c in subset]
    assert (
        encode_candidate_collection(restored, member_content_ids=member_ids) == encoded
    )
    assert encoded.payload["search_evidence"]["witness"] == list(
        search_result.admitted_population_witness
    )


def test_saved_search_and_exact_build_reopen_without_recomputation(tmp_path, search_result, monkeypatch):
    import calm
    from calm.interface.model import InterfaceCandidate
    from calm.interface import search

    chosen = search_result[3]
    built = chosen.build()
    directory = tmp_path / "selected"
    with calm.open_project(directory) as project:
        project.save(search_result, name="matches")
        project.save(built, name="built")
        roots = [project.lineage(n).root_content_id for n in ("matches", "built")]

    def unexpected(*args, **kwargs):
        pytest.fail("Loading a persisted occurrence must not repeat search or construction")

    monkeypatch.setattr(search, "find_prototypes", unexpected)
    monkeypatch.setattr(InterfaceCandidate, "build", unexpected)
    with calm.open_project(directory, read_only=True) as project:
        reopened = project.load("matches")
        exact = project.load("built")
        assert [project.lineage(n).root_content_id for n in ("matches", "built")] == roots
        assert reopened.verify_identity()
        assert reopened.scientific_id == search_result.scientific_id
        assert reopened.admitted_population_witness == search_result.admitted_population_witness
        assert [c.occurrence_id for c in reopened] == [c.occurrence_id for c in search_result]
        assert exact.scientific_id == built.scientific_id
        assert exact.candidate.occurrence_id == reopened[3].occurrence_id == chosen.occurrence_id
        assert np.array_equal(exact.lower_indices, built.lower_indices)
        assert np.array_equal(exact.upper_indices, built.upper_indices)
        actual, expected = exact.to_ase(), built.to_ase()
        for field in ("cell", "positions", "numbers", "pbc"):
            assert np.array_equal(getattr(actual, field), getattr(expected, field))
