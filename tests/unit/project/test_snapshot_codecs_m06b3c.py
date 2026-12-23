"""Round-trip tests for standalone strain and registry scientific results."""

from __future__ import annotations

from copy import deepcopy
import json
import subprocess
import sys
from dataclasses import replace

import numpy as np
import pytest
from ase.calculators.emt import EMT
from ase.calculators.calculator import Calculator, all_changes
from ase.geometry import find_mic

pytest.importorskip("sqlalchemy")

from calm import Potential
from calm.calculators.spec import CalculatorSpec

from calm.interface.refinement.scan import scan_strain_partition
from calm.interface.settings import EnergyConvention
from calm.project.snapshot_project import open_snapshot_project
from calm.exceptions import ProjectPersistenceError, UnsupportedOperationError
from calm.interface.refinement.registry_search import search_registry
from calm.project.storage.codecs import (
    _normalize,
    decode_strain_partition_scan,
    decode_stored_record,
    encode_energy_result,
    encode_interfacial_energy_result,
    encode_reference_energy_set,
    encode_reference_snapshots,
    encode_registry_search_result,
    encode_strain_partition_scan,
)
from calm.project.storage.store import StoredSnapshot, open_snapshot_store

from tests.unit.project.test_snapshot_content_vectors import replay_archived_interface_images
from tests.unit.project.test_snapshot_codecs_m06b3b import (
    VECTORS,
    _RAW_VECTOR,
    _REFERENCE_VECTOR,
    _REFERENCE_TOLERANCES,
    _DENSITY_ABS_EV_PER_A2,
    _ENERGY_ABS_EV,
    _assert_live_vector,
    _assert_cu_ni_excess,
    _checked_reference_targets,
    _assert_payload,
    _assert_saved_graph,
    _interface_closure,
    _write_twice,
)


_GAMMA_VECTOR = "snapshot:v1:da13c52bf9993f036dcec2c661f089ece5e18d63a2f9179636cee93151f72ef8"
_SAMPLE_TOLERANCES = {
    ("samples", "*", "total_energy_eV"): _ENERGY_ABS_EV,
    ("samples", "*", "objective_value"): _DENSITY_ABS_EV_PER_A2,
}
_REGISTRY_VECTOR = {
    True: "snapshot:v1:9f0e76f1b56f2574cd20cc8563a177d25f81b6c65bc61a8e743c9641a5d1505e",
    False: "snapshot:v1:eda4aaa9463e4b4676f1b5811c80639661dc2ccb6eea24e810e71a0b97c64bc3",
}
_TUPLE = "__calm_identity_tuple_v1__"
_REGISTRY_TOLERANCES = {
    **_SAMPLE_TOLERANCES,
    **{
        ("proposal_trace", "*", field): _DENSITY_ABS_EV_PER_A2
        for field in ("best_score", "current_score", "evaluated_score", "proposed_score")
    },
    # Metropolis uses a difference of two density scores at 0.03 eV/Å².
    ("proposal_trace", "*", "log_acceptance_ratio"): 2 * _DENSITY_ABS_EV_PER_A2 / 0.03,
    **{
        ("score_trace", _TUPLE, i, _TUPLE, field): _DENSITY_ABS_EV_PER_A2
        for i in range(3) for field in (1, 2)
    },
}


@pytest.mark.parametrize("field", ["accepted", "proposed_translation", "objective_value"])
def test_registry_known_answer_rejects_changed_decision_path_and_objective(field):
    historical_id = _REGISTRY_VECTOR[False]
    archived = VECTORS[historical_id]
    payload = deepcopy(archived["payload"])
    if field == "accepted":
        payload["proposal_trace"][0][field] = not payload["proposal_trace"][0][field]
    elif field == "proposed_translation":
        payload["proposal_trace"][0][field][0] += 1e-6
    else:
        payload["samples"][0][field] += 1e-8  # eV/Å²
    mutant = StoredSnapshot(
        kind=archived["kind"], codec_version=archived["codec_version"],
        scientific_id=archived["scientific_id"], payload=payload,
        dependencies=tuple(map(tuple, archived["dependencies"])),
    )
    with pytest.raises(AssertionError, match=field):
        _assert_live_vector(mutant, historical_id, tolerances=_REGISTRY_TOLERANCES)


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


@pytest.fixture(scope="module", params=["ranking-v1", "ranking-v2"])
def vector_source(request, cu_ni_interface, tmp_path_factory):
    """Reconstruct the v1 origin only for this unchanged four-way exact tie.

    The archived scans pin every interface edge but omit the candidate record.
    Derive its old identity from the full population and validate it through
    the decoder. The v2 run separately checks the live graph and same physics.
    """
    from calm.interface.search import _derive_search_request_identity, search_interfaces
    from calm.keys._canonical_v2 import CanonicalIdentityDomain, canonical_identity_digest_v2
    from calm.project.storage.codecs import decode_candidate

    if request.param == "ranking-v2":
        return cu_ni_interface, True

    def identity(kind, payload):
        digest = canonical_identity_digest_v2(
            {"schema": "calm.scientific_snapshot", "version": 1, "kind": kind, "payload": payload},
            domain=CanonicalIdentityDomain.SCIENTIFIC_IDENTITY,
        )
        return f"science:{kind}:v1:{digest}"

    candidate = cu_ni_interface.candidate
    result = search_interfaces(candidate.surface_a, candidate.surface_b, **candidate.origin["settings"])
    assert result.best.occurrence_id == candidate.occurrence_id
    rows = result.admitted_population_witness
    assert len(rows) == 4 and len(result) == 1 and result.verify_identity()
    assert len({(r["score"], r["d_cell"], r["n_atoms_interface"], r["d_size"]) for r in rows}) == 1
    assert list(rows) == sorted(rows, key=lambda r: r["primitive_pair_key"])
    request_id, _ = _derive_search_request_identity(
        result.surface_a, result.surface_b, result.requested_settings,
        ranking_policy="baseline_weighted_cell_size_score_v1",
    )
    assert request_id != result.search_request_id
    search = dict(result._identity_payload, search_request_id=request_id)
    assert search.pop("ranking_policy") == "anchored_weighted_cell_size_score_v2"
    search_id = identity("search", search)
    store = open_snapshot_store(
        tmp_path_factory.mktemp("origin") / "source.sqlite", potential=Potential("ase", "EMT")
    )
    try:
        _, _, graph = _interface_closure(store, cu_ni_interface)
    finally:
        store.close()
    record, = (r for r in _records(graph) if r.kind == "interface_candidate")
    payload = deepcopy(record.payload)
    payload["search_request_id"] = request_id
    payload["origin"]["search_id"] = search_id
    payload["occurrence"].update(search_request_id=request_id, search_id=search_id)
    occurrence = dict(result.best._occurrence_payload, search_request_id=request_id, search_id=search_id)
    payload["occurrence_id"] = identity("occurrence", occurrence)
    old = decode_candidate(replace(record, payload=payload), (result.surface_a, result.surface_b))
    assert old.occurrence_id != result.best.occurrence_id
    assert old.scientific_id == result.best.scientific_id
    assert old.origin["population_digest"] == result.admitted_population_digest
    assert old.rank == result.best.rank == 0
    assert old.supercell_a.tolist() == result.best.supercell_a.tolist()
    assert old.supercell_b.tolist() == result.best.supercell_b.tolist()
    source = old.build(gap=2.4, periodic_gap=2.4, translation=(.5, .5))
    assert source.scientific_id == cu_ni_interface.scientific_id
    return source, False


@pytest.fixture
def archived_vector_source(vector_source):
    """Reproduce stored geometry for assertions against the original IDs."""
    source, live_ranking = vector_source
    with replay_archived_interface_images():
        return source.candidate.build(settings=source.settings), live_ranking


def _interface_targets(live, source_id, sample_ids):
    if not live:
        return {}  # Keep every historical edge pinned to the original content ID.
    targets = {("sample_interface", i): cid for i, cid in enumerate(sample_ids)}
    targets["source_interface", 0] = source_id
    return targets


def _records(graph):
    return [StoredSnapshot(
        kind=row["kind"], codec_version=row["codec_version"],
        scientific_id=row["scientific_id"], payload=row["payload"],
        dependencies=tuple(row["dependencies"]),
    ) for row in graph.values()]


def test_raw_strain_scan_roundtrip_and_known_answer(tmp_path, archived_vector_source):
    source, live = archived_vector_source
    with replay_archived_interface_images():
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
    _assert_live_vector(
        scan_record, "snapshot:v1:6a4a7b190a2fe5c0e65cf86cbdcbdbaded846ba08a3f76985c507dafb06b63ff",
        tolerances=_SAMPLE_TOLERANCES,
        live_targets=_interface_targets(live, source_id, ids),
    )
    closure = {record.content_id if hasattr(record, "content_id") else _normalize(record)[2]: record
               for record in _records(graph)}
    for _cid, _record, point_graph in point_records:
        closure.update({_normalize(record)[2]: record for record in _records(point_graph)})
    closure[root_id] = scan_record
    _write_twice(store, closure.values(), "scan", root_id)
    store.close()
    store = open_snapshot_store(tmp_path / "strain.sqlite", read_only=True)
    _assert_saved_graph(store, "scan-copy", root_id, closure.values())
    restored = decode_stored_record(_assert_saved_graph(store, "scan", root_id, closure.values()))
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


def test_total_strain_codec_checks_metrics_and_preserves_order(tmp_path, cu_ni_interface):
    source = cu_ni_interface
    scan = scan_strain_partition(source, calculator=EMT(), target_metric="total_energy_eV", alphas=(1.0, 0.0))
    path = tmp_path / "total.calm"
    with open_snapshot_project(path, potential=Potential("ase", "EMT")) as project:
        project.save(scan, name="total")
        interfaces = (source, *(point.interface for point in scan.points))
        ids = tuple(project.lineage(sample).root_content_id for sample in interfaces)
        record = encode_strain_partition_scan(scan, dependency_content_ids=ids)
        content_id = project.lineage("total").root_content_id
        assert content_id == _normalize(record)[2]
    script = (
        "import calm,json,sys; "
        "p=calm.open_project(sys.argv[1],read_only=True); r=p.load('total'); "
        "print(json.dumps([p.lineage('total').root_content_id,r.to_rows(),r.best_point.alpha])); p.close()"
    )
    output = subprocess.run([sys.executable, "-c", script, str(path)],
                            capture_output=True, text=True, check=True)
    assert json.loads(output.stdout) == [content_id, scan.to_rows(), scan.best_point.alpha]
    # Dependency order is canonical edge order, not the construction order.
    inputs = dict(zip(ids, interfaces, strict=True))
    dependencies = tuple(inputs[cid] for _, _, cid in record.dependencies)
    for field, value, message in (
        ("objective_units", "eV/angstrom^2", "must equal its raw total energy in eV"),
        ("objective_value", scan.points[0].objective_value + 1.0, "must equal its raw total energy in eV"),
        ("total_energy_eV", None, "raw energy"),
        ("area_A2", scan.points[0].area_A2 + 0.01, "area differs from the sampled Interface"),
    ):
        payload = deepcopy(record.payload)
        payload["samples"][0][field] = value
        with pytest.raises((ValueError, TypeError), match=message):
            decode_strain_partition_scan(replace(record, payload=payload), dependencies)
    for original_metric, replacement_metric in (
        ("total_energy_eV", "potential_energy_density_eV_per_A2"),
        ("potential_energy_density_eV_per_A2", "total_energy_eV"),
    ):
        original = scan_strain_partition(source, calculator=EMT(), target_metric=original_metric, alphas=(0.0, 1.0))
        original_record = encode_strain_partition_scan(original, dependency_content_ids=ids)
        payload = deepcopy(original_record.payload)
        payload["settings"]["target_metric"] = replacement_metric
        with pytest.raises(ValueError, match="objective must equal its raw"):
            decode_strain_partition_scan(replace(original_record, payload=payload), dependencies)
        relabeled = replace(original, settings=replace(original.settings, target_metric=replacement_metric))
        with pytest.raises(ValueError, match="objective must equal its raw"):
            encode_strain_partition_scan(relabeled, dependency_content_ids=ids)
    payload = deepcopy(record.payload)
    payload["samples"][0]["scientific_state"]["alpha"] = 0.75
    with pytest.raises(ValueError, match="strain evidence differs"):
        decode_strain_partition_scan(replace(record, payload=payload), dependencies)
    wrong_sample = source.candidate.build(alpha=0., gap=source.settings.gap, translation=(.22, .1))
    with pytest.raises(ValueError, match="retain its sampled strain, occurrence, composition and build controls"):
        substituted = tuple(wrong_sample if role == "sample_interface" and index == 0 else inputs[cid]
                            for role, index, cid in record.dependencies)
        decode_strain_partition_scan(record, substituted)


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


def test_gamma_strain_scan_roundtrip_with_per_sample_evidence(tmp_path, archived_vector_source):
    source, live = archived_vector_source
    convention = EnergyConvention("interface_excess_strained_bulk", n_interfaces=2)
    with replay_archived_interface_images():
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
    historical_samples = VECTORS[_GAMMA_VECTOR]["payload"]["samples"]
    assert tuple(p.alpha for p in scan.points) == (0.0, 0.5, 1.0)
    assert scan.best_point is scan.points[2]
    for point, historical_sample in zip(scan.points, historical_samples, strict=True):
        assert point.interface.candidate.occurrence_id == source.candidate.occurrence_id
        assert point.interface.alpha == point.alpha and point.area_A2 == point.interface.area_A2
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
        expected_raw = dict(
            VECTORS[_RAW_VECTOR]["payload"], total_energy_eV=historical_sample["total_energy_eV"],
        )
        payload, edges, _ = _normalize(raw_wrapper)
        assert edges == (("interface", 0, iid),)
        _assert_payload(payload, expected_raw, {("total_energy_eV",): _ENERGY_ABS_EV})
        reference_nodes = encode_reference_snapshots(point.references)
        reference_ids = tuple(_normalize(node)[2] for node in reference_nodes)
        reference_record = encode_reference_energy_set(
            point.references, dependency_content_ids=(iid, *reference_ids)
        )
        reference_id = _normalize(reference_record)[2]
        targets = _checked_reference_targets(point.interface, point.references, reference_nodes, reference_record)
        _assert_cu_ni_excess(point.interface, point.total_energy_eV, point.references, point.interfacial_energy)
        assert point.objective_value == point.interfacial_energy.value_eV_per_A2
        assert _normalize(reference_record)[1] == (
            ("interface", 0, iid),
            ("reference_a", 0, reference_ids[0]),
            ("reference_b", 0, reference_ids[1]),
        )
        if point.alpha == 0.5:
            _assert_live_vector(
                reference_record, _REFERENCE_VECTOR, tolerances=_REFERENCE_TOLERANCES,
                live_targets={("interface", 0): iid, **targets},
            )
        derived_record = encode_interfacial_energy_result(
            point.interfacial_energy, energy_content_id=wrapped_raw_id, reference_content_id=reference_id
        )
        _, derived_edges, derived_id = _normalize(derived_record)
        assert derived_edges == (
            ("energy", 0, wrapped_raw_id), ("references", 0, reference_id),
        )
        energetic_records.extend((*reference_nodes, reference_record, raw_record, derived_record))
        gamma_ids.append((reference_id, wrapped_raw_id, derived_id))
        wrappers.append(raw_wrapper)
    scan_record = encode_strain_partition_scan(
        scan, dependency_content_ids=(source_id, *sample_ids, *(cid for triple in gamma_ids for cid in triple))
    )
    root_id = _normalize(scan_record)[2]
    _assert_live_vector(
        scan_record, _GAMMA_VECTOR,
        tolerances=_SAMPLE_TOLERANCES,
        live_targets=_interface_targets(live, source_id, sample_ids) | {
            (role, i): cid
            for i, triple in enumerate(gamma_ids)
            for role, cid in zip(
                ("sample_reference_set", "sample_raw_energy", "sample_interfacial_energy"),
                triple, strict=True,
            )
        },
    )
    closure = {_normalize(row)[2]: row for row in _records(source_graph)}
    for graph in sample_graphs:
        closure.update({_normalize(row)[2]: row for row in _records(graph)})
    for row in (*energetic_records, *wrappers):
        closure[_normalize(row)[2]] = row
    closure[root_id] = scan_record
    _write_twice(store, closure.values(), "gamma-scan", root_id)
    store.close()
    store = open_snapshot_store(tmp_path / "gamma-scan.sqlite", read_only=True)
    _assert_saved_graph(store, "gamma-scan-copy", root_id, closure.values())
    restored = decode_stored_record(_assert_saved_graph(store, "gamma-scan", root_id, closure.values()))
    assert restored.convention.to_dict() == convention.to_dict()
    assert tuple(point.alpha for point in restored.points) == tuple(point.alpha for point in scan.points)
    assert all(point.references is not None and point.interfacial_energy is not None for point in restored.points)
    assert all(point.interfacial_energy.value_eV_per_A2 == original.interfacial_energy.value_eV_per_A2
               for point, original in zip(restored.points, scan.points, strict=True))
    assert all(point.references.target_interface_id == point.interface.scientific_id
               for point in restored.points)
    for point in restored.points:
        reference_terms = []
        for ref in point.references.references:
            atoms = ref.atoms
            atoms.calc = EMT()
            energy_eV = atoms.get_potential_energy()
            assert ref.total_energy_eV == pytest.approx(energy_eV, rel=0, abs=_ENERGY_ABS_EV)
            assert ref.reference_formula_units == len(atoms)
            assert ref.energy_eV_per_formula_unit == ref.total_energy_eV / len(atoms)
            reference_terms.append(energy_eV * ref.n_formula_units / len(atoms))
        expected_gamma = (point.total_energy_eV - sum(reference_terms)) / (2 * point.area_A2)
        assert point.objective_value == pytest.approx(expected_gamma, rel=0, abs=_DENSITY_ABS_EV_PER_A2)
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


def test_canonical_images_preserve_refinement_and_keep_exact_sources(tmp_path, cu_ni_interface):
    convention = EnergyConvention("interface_excess_strained_bulk", n_interfaces=2)

    def evaluate(source):
        return (
            scan_strain_partition(
                source, calculator=EMT(), convention=convention,
                target_metric="gamma_eV_per_A2", alphas=(0.0, 0.5, 1.0),
            ),
            search_registry(source, calculator=EMT(), steps=3, seed=17),
        )

    with replay_archived_interface_images():
        archived = cu_ni_interface.candidate.build(settings=cu_ni_interface.settings)
        old_scan, old_registry = evaluate(archived)
    scan, registry = evaluate(cu_ni_interface)
    assert archived.candidate.occurrence_id == cu_ni_interface.candidate.occurrence_id
    assert archived.scientific_id != cu_ni_interface.scientific_id
    assert registry.declaration_id == old_registry.declaration_id
    assert registry.effective_seed == old_registry.effective_seed
    assert registry.operation_id != old_registry.operation_id
    _assert_payload(
        {"proposal_trace": [item.to_dict() for item in registry.proposal_trace]},
        {"proposal_trace": [item.to_dict() for item in old_registry.proposal_trace]},
        _REGISTRY_TOLERANCES,
    )
    assert registry.best_translation == old_registry.best_translation
    assert scan.best_point.alpha == old_scan.best_point.alpha
    for fresh, prior in (
        *zip(scan.points, old_scan.points, strict=True),
        *zip(registry.samples, old_registry.samples, strict=True),
    ):
        assert fresh.status == prior.status == "completed"
        assert fresh.total_energy_eV == pytest.approx(prior.total_energy_eV, abs=_ENERGY_ABS_EV, rel=0)
        assert fresh.objective_value == pytest.approx(prior.objective_value, abs=_DENSITY_ABS_EV_PER_A2, rel=0)
        a, b = fresh.interface.to_ase(), prior.interface.to_ase()
        np.testing.assert_array_equal(a.numbers, b.numbers)
        np.testing.assert_array_equal(a.cell, b.cell)
        _, distances = find_mic(a.positions - b.positions, a.cell, a.pbc)
        np.testing.assert_allclose(distances, 0, atol=1e-10, rtol=0)

    names = {
        "old-scan": (old_scan, cu_ni_interface),
        "old-registry": (old_registry, cu_ni_interface),
        "scan": (scan, archived),
        "registry": (registry, archived),
    }
    path = tmp_path / "images.calm"
    with open_snapshot_project(path, potential=Potential("ase", "EMT")) as project:
        for name, (result, _) in names.items():
            project.save(result, name=name)
        ids = {name: project.lineage(name).root_content_id for name in names}
        assert len(set(ids.values())) == len(ids)
    with open_snapshot_project(path, read_only=True) as project:
        for name, (result, wrong_source) in names.items():
            reopened = project.load(name)
            assert reopened.require_source(result.source_interface) is reopened
            with pytest.raises(UnsupportedOperationError, match="geometry or occurrence differs"):
                reopened.require_source(wrong_source)
            assert reopened.to_rows() == result.to_rows()
            assert project.lineage(name).root_content_id == ids[name]


@pytest.mark.parametrize("historical", [True, False], ids=["seed-v1", "seed-v2"])
def test_seeded_registry_trace_and_all_failed_strain_roundtrip(tmp_path, archived_vector_source, historical, monkeypatch):
    source, live = archived_vector_source
    with replay_archived_interface_images():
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
    _assert_live_vector(
        registry_record, _REGISTRY_VECTOR[historical], tolerances=_REGISTRY_TOLERANCES,
        live_targets=_interface_targets(live, source_id, registry_ids),
    )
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
    _write_twice(store, closure.values(), "registry", registry_id)
    _write_twice(store, closure.values(), "failed-scan", scan_id)
    store.close()
    store = open_snapshot_store(tmp_path / "registry.sqlite", read_only=True)
    _assert_saved_graph(store, "failed-scan-copy", scan_id, closure.values())
    _assert_saved_graph(store, "registry-copy", registry_id, closure.values())
    restored = decode_stored_record(_assert_saved_graph(store, "registry", registry_id, closure.values()))
    assert restored.settings.to_dict() == registry.settings.to_dict()
    assert restored.requested_seed == registry.requested_seed
    assert restored.effective_seed == registry.effective_seed
    assert restored.seed_base_policy == registry.seed_base_policy
    if not historical:
        with replay_archived_interface_images():
            rerun = search_registry(restored.source_interface, calculator=EMT(), settings=restored.settings)
        assert rerun.declaration_id == restored.declaration_id == registry.declaration_id
        assert rerun.operation_id == restored.operation_id == registry.operation_id
        assert rerun.effective_seed == restored.effective_seed
        assert rerun.to_rows() == restored.to_rows()
    assert tuple(record.to_dict() for record in restored.proposal_trace) == tuple(
        record.to_dict() for record in registry.proposal_trace
    )
    assert restored.best_translation == registry.best_translation
    failed = decode_stored_record(_assert_saved_graph(store, "failed-scan", scan_id, closure.values()))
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
