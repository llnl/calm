"""Energetic result/reference snapshot codec round trips and fixed IDs."""

from __future__ import annotations

import json
import subprocess
import sys
from copy import deepcopy
from dataclasses import replace
from math import sqrt
from types import SimpleNamespace

import numpy as np
import pytest
from ase.calculators.emt import EMT

pytest.importorskip("sqlalchemy")

from calm import Potential

from calm.bulk.material import Material
from calm import open_project
from calm.bulk.optimization import optimize_bulk
from calm.interface.energy.standalone import (
    derive_interfacial_energy,
    evaluate_reference_energies,
    manual_reference_energies,
)
from calm.interface.refinement.relaxation import evaluate_energy
from calm.interface.search import search_interfaces
from calm.project.storage._reference_snapshots import (
    _decode_reference_geometry,
    _reference_summary,
    decode_reference_snapshot,
)
from calm.project.storage._wire import _identity_decode
from calm.project.storage.codecs import (
    decode_reference_energy_set,
    decode_stored_record,
    encode_energy_result,
    encode_interface,
    encode_interfacial_energy_result,
    encode_material,
    encode_reference_energy_set,
    encode_reference_snapshots,
    encode_surface,
    _normalize,
)
from calm.project.storage.store import StoredSnapshot, open_snapshot_store
from calm.interface.settings import BuildSettings, EnergyConvention, SearchSettings
from calm.slab.surface import generate_surfaces
from calm.structure.tutorials import tutorial_structure


from tests.unit.project.test_snapshot_content_vectors import VECTORS, replay_archived_interface_images


# A binary64 roundoff budget for this four-atom EMT example and its bulk
# references. Allow for evaluation, reduction and reference subtraction
# at the eV scale (32 ulps at 4 eV). Both fixture areas exceed 6 Å².
_ENERGY_ABS_EV = 128 * sys.float_info.epsilon
_DENSITY_ABS_EV_PER_A2 = _ENERGY_ABS_EV / 6
_RAW_VECTOR = "snapshot:v1:69beed0b5cdb96bf467eec28eaaa7c508e3aa06d2b62c683474c99efef231626"
_REFERENCE_VECTOR = "snapshot:v1:337b96ffdc56eb3f23882cdaf15f8cb50acd828470b13e15e1e9589527a5dda8"
# For this FCC(100) fixture the final QF @ Q.T has three-term dots.
# Each reduction has error bounded by gamma_3 times the sum of absolute
# products (at most 1.03 by the row norms). With u = eps/2, 8 eps covers
# two reductions. Only the in-plane block can vary. The four encodings
# must agree exactly within a live record.
_GRADIENT_ABS = 8 * sys.float_info.epsilon


def _reference_tolerances():
    bounds = {
        ("references", "*", "total_energy_eV"): _ENERGY_ABS_EV,
        ("references", "*", "energy_eV_per_formula_unit"): _ENERGY_ABS_EV / 4,
    }
    tag = "__calm_identity_tuple_v1__"
    for i, side in enumerate(("a", "b")):
        entry = ("references", i)
        compat = ("compatibility", "deformation", side)
        for j in (1, 2):
            for k in (1, 2):
                cell = (tag, j, tag, k)
                bounds[(*entry, "deformation_gradient_conventional", "values", 3 * j + k)] = _GRADIENT_ABS
                bounds[(*compat, "gradient", *cell, "__calm_identity_scalar_v1__", "value")] = _GRADIENT_ABS
                for path in ((*entry, "deformation_evidence"), (*compat, "evidence")):
                    bounds[(*path, "F_total_reference_conventional", *cell)] = _GRADIENT_ABS
    return bounds


_REFERENCE_TOLERANCES = _reference_tolerances()
_COMPONENTS = {
    ("components", key): _ENERGY_ABS_EV
    for key in (
        "bulk_a_reference_total_eV", "bulk_b_reference_total_eV", "excess_energy_eV",
        "interface_total_energy_eV", "reference_total_eV",
    )
}


def _assert_payload(actual, expected, tolerances, path=()):
    assert type(actual) is type(expected), path
    if isinstance(expected, dict):
        assert actual.keys() == expected.keys(), path
        for key in expected:
            _assert_payload(actual[key], expected[key], tolerances, (*path, key))
    elif isinstance(expected, list):
        assert len(actual) == len(expected), path
        for i, (value, reference) in enumerate(zip(actual, expected, strict=True)):
            _assert_payload(value, reference, tolerances, (*path, i))
    else:
        pattern = tuple("*" if type(part) is int else part for part in path)
        tolerance = tolerances.get(path, tolerances.get(pattern))
        if tolerance is None:
            assert actual == expected, path
        else:
            assert isinstance(expected, float), path
            assert actual == pytest.approx(expected, rel=0, abs=tolerance), path


def _assert_live_vector(
    record, historical_id, *, tolerances, live_targets=None, reference_interface=None
):
    archived = VECTORS[historical_id]
    payload, edges, _ = _normalize(record)
    assert (record.kind, record.codec_version, record.scientific_id) == (
        archived["kind"], archived["codec_version"], archived["scientific_id"],
    )
    # Recomputed dependencies use independently checked live content IDs.
    # Preserve all edge roles, ordinals, order and remaining archived IDs.
    live_targets = {} if live_targets is None else live_targets
    expected = {(role, index): cid for role, index, cid in archived["dependencies"]}
    assert live_targets.keys() <= expected.keys()
    expected.update(live_targets)
    assert edges == tuple((role, index, cid) for (role, index), cid in expected.items())
    expected_payload = archived["payload"]
    if reference_interface is not None:
        assert historical_id == _REFERENCE_VECTOR
        # Fresh bulk IDs include exact optimization and standardization
        # evidence (including spglib version). Resolve only these provenance
        # fields from the source interface, never from the encoded result.
        expected_payload = deepcopy(expected_payload)
        expected_payload["target_interface_id"] = reference_interface.scientific_id
        compat = expected_payload["compatibility"]
        compat["target_interface_id"] = reference_interface.scientific_id
        for i, (side, surface) in enumerate((
            ("a", reference_interface.candidate.surface_a),
            ("b", reference_interface.candidate.surface_b),
        )):
            material_id = surface.material.scientific_id
            compat["source_materials"][side]["scientific_id"] = material_id
            for evidence in (
                compat["deformation"][side]["evidence"],
                expected_payload["references"][i]["deformation_evidence"],
            ):
                evidence["source_material_scientific_id"] = material_id
                evidence["source_surface_scientific_id"] = surface.scientific_id
    _assert_payload(payload, expected_payload, tolerances)


def _write_twice(store, closure, name, root_id):
    for binding in (name, f"{name}-copy"):
        assert store.write_snapshot_graph(
            tuple(closure), root_content_id=root_id, name=binding
        ) == root_id


def _assert_fcc_geometry(atoms, gradient, side, alpha):
    # Independent conventional axes. [100] stays normal and unchanged.
    # Equal biaxial logarithmic partition gives the common lateral length.
    z, a = {"a": (29, 3.61), "b": (28, 3.52)}[side]
    t = 3.61 ** (1 - alpha) * 3.52 ** alpha
    assert atoms.numbers.tolist() == [z] * 4 and atoms.pbc.all()
    assert np.linalg.det(atoms.cell.array) > 0
    np.testing.assert_array_equal(gradient[0], [1, 0, 0])
    np.testing.assert_array_equal(gradient[:, 0], [1, 0, 0])
    np.testing.assert_allclose(gradient, np.diag([1, t / a, t / a]), rtol=0, atol=_GRADIENT_ABS)
    # Allow a second 8 eps for cell scaling and the well-conditioned
    # diagonal change of basis for scaled positions. Lengths are in Å.
    length_error = 2 * _GRADIENT_ABS * max(a, t)
    cell = np.diag([a, t, t])
    sites = np.array([[0, 0, 0], [0, .5, .5], [.5, 0, .5], [.5, .5, 0]])
    np.testing.assert_allclose(atoms.cell.array, cell, rtol=0, atol=length_error)
    np.testing.assert_allclose(atoms.positions, sites @ cell, rtol=0, atol=length_error)
    np.testing.assert_allclose(
        atoms.get_scaled_positions(wrap=False), sites, rtol=0, atol=2 * _GRADIENT_ABS
    )


def _checked_reference_targets(interface, refs, nodes, record):
    """Check the physical states before accepting their exact live node IDs."""
    assert refs.target_interface_id == interface.scientific_id
    assert refs.convention.n_interfaces == 2
    assert interface.to_ase().numbers.tolist() == [29, 29, 28, 28]
    candidate = interface.candidate
    assert candidate.rank == 0 and candidate.occurrence_identity_valid
    assert candidate.origin["accepted_correspondences"] == 16
    assert candidate.origin["population_size"] == 4 and candidate.origin["retained_count"] == 1
    assert interface.gap == interface.periodic_gap == 2.4 and interface.translation == (0.5, 0.5)
    np.testing.assert_array_equal(candidate.supercell_a, np.eye(2))
    np.testing.assert_array_equal(candidate.supercell_b, -np.eye(2))
    targets = {}
    compat = _identity_decode(record.payload["compatibility"])
    for i, (side, ref, node) in enumerate(zip(("a", "b"), refs.references, nodes, strict=True)):
        assert ref.side == side and ref.n_formula_units == 2 and ref.reference_formula_units == 4
        assert dict(ref.reduced_composition) == {29 - i: 1}
        kind, atoms, fingerprint = decode_reference_snapshot(node)
        assert kind == "strained_bulk" and fingerprint == ref.structure_fingerprint
        np.testing.assert_array_equal(atoms.cell.array, ref.atoms.cell.array)
        np.testing.assert_array_equal(atoms.positions, ref.atoms.positions)
        np.testing.assert_array_equal(atoms.numbers, ref.atoms.numbers)
        np.testing.assert_array_equal(atoms.pbc, ref.atoms.pbc)
        gradient = np.asarray(ref.deformation_gradient_conventional)
        _assert_fcc_geometry(atoms, gradient, side, interface.alpha)
        entry = record.payload["references"][i]
        deformation = compat["deformation"][side]
        assert entry["side"] == side
        assert entry["deformation_gradient_conventional"] == {
            "dtype": "<f8", "shape": [3, 3], "values": gradient.ravel().tolist()
        }
        np.testing.assert_array_equal(deformation["gradient"], gradient)
        for evidence in (deformation["evidence"], _identity_decode(entry["deformation_evidence"])):
            np.testing.assert_array_equal(evidence["F_total_reference_conventional"], gradient)
        atoms.calc = EMT()
        assert ref.total_energy_eV == pytest.approx(atoms.get_potential_energy(), rel=0, abs=_ENERGY_ABS_EV)
        assert entry["total_energy_eV"] == ref.total_energy_eV
        assert entry["energy_eV_per_formula_unit"] == ref.energy_eV_per_formula_unit == ref.total_energy_eV / 4
        targets["reference_" + side, 0] = _normalize(node)[2]
    return targets


def _assert_cu_ni_excess(interface, raw_eV, refs, derived):
    t = 3.61 ** (1 - interface.alpha) * 3.52 ** interface.alpha
    area = t**2 / 2
    assert interface.area_A2 == pytest.approx(area, rel=0, abs=2 * _GRADIENT_ABS * area)
    assert derived.normalization_area_A2 == interface.area_A2
    assert derived.n_interfaces == 2 and derived.denominator_A2 == 2 * interface.area_A2
    assert derived.energy.total_energy_eV == raw_eV
    assert derived.energy.interface.scientific_id == interface.scientific_id
    atoms = interface.to_ase()
    atoms.calc = EMT()
    assert raw_eV == pytest.approx(atoms.get_potential_energy(), rel=0, abs=_ENERGY_ABS_EV)
    # Two atoms of each element in the target, four in each reference.
    excess = raw_eV - sum(r.total_energy_eV / 2 for r in refs.references)
    assert derived.numerator_eV == pytest.approx(excess, rel=0, abs=_ENERGY_ABS_EV)
    expected = excess / (2 * area)
    assert derived.value_eV_per_A2 == pytest.approx(expected, rel=0, abs=_DENSITY_ABS_EV_PER_A2)
    assert derived.value_J_per_m2 == pytest.approx(
        expected * 16.02176634, rel=0, abs=16.1 * _DENSITY_ABS_EV_PER_A2
    )


def _assert_saved_graph(store, name, root_id, closure):
    stored = store.read_snapshot(name)
    assert stored["content_id"] == root_id
    # The named read adds binding metadata to the root row.
    direct = store.read_snapshot(root_id)
    assert {key: row for key, row in stored["graph"].items() if key != root_id} == {
        key: row for key, row in direct["graph"].items() if key != root_id
    }
    assert {k: v for k, v in stored.items() if k not in {"binding", "graph"}} == {
        k: v for k, v in direct.items() if k != "graph"
    }
    records = {}
    for record in closure:
        payload, edges, cid = _normalize(record)
        records[cid] = (record.kind, record.codec_version, record.scientific_id, payload, edges)
    pending = [root_id]
    visited = set()
    while pending:
        cid = pending.pop()
        if cid in visited:
            continue
        visited.add(cid)
        row = stored["graph"][cid]
        assert (
            row["kind"], row["codec_version"], row["scientific_id"],
            row["payload"], tuple(row["dependencies"]),
        ) == records[cid]
        pending.extend(child for _, _, child in row["dependencies"])
    assert visited == stored["graph"].keys()
    return stored


@pytest.fixture(scope="module")
def cu_ni_interface():
    materials = []
    for element in ("cu", "ni"):
        optimized = optimize_bulk(
            Material.from_ase(tutorial_structure(element)),
            calculator=EMT(), relax_cell=False, fmax=0.2, steps=100,
        )
        assert optimized.converged and optimized.material is not None
        materials.append(optimized.material)
    surfaces = [
        generate_surfaces(material, miller=(1, 0, 0), layers=2, vacuum=8.0).one()
        for material in materials
    ]
    candidates = search_interfaces(
        *surfaces,
        settings=SearchSettings(
            max_principal_strain=0.05, max_atoms=100, max_supercell_index=2,
            max_candidates=1, surface_symmetry_mode="identity_only",
        ),
    )
    return candidates.best.build(
        settings=BuildSettings(gap=2.4, periodic_gap=2.4, translation=(0.5, 0.5))
    )


def _write_interface(store, interface):
    surface_ids = []
    for surface in (interface.candidate.surface_a, interface.candidate.surface_b):
        material = surface.material
        if material.state == "optimized_bulk":
            parent = material.input_material
            assert parent is not None
            parent_id = store.write_snapshot(encode_material(parent))
            material_id = store.write_snapshot(encode_material(
                material, input_material=parent, input_material_content_id=parent_id
            ))
        else:
            material_id = store.write_snapshot(encode_material(material))
        surface_id = store.write_snapshot(encode_surface(surface, material_content_id=material_id))
        surface_ids.append(surface_id)
    from calm.project.storage.codecs import encode_candidate
    candidate_record = encode_candidate(
        interface.candidate, surface_a_content_id=surface_ids[0],
        surface_b_content_id=surface_ids[1],
    )
    candidate_id = store.write_snapshot(candidate_record)
    interface_record = encode_interface(
        interface, candidate_content_id=candidate_id,
        candidate_content_ids=(candidate_id, *surface_ids),
    )
    root = _normalize(interface_record)[2]
    graph = {}
    for surface_id in surface_ids:
        graph.update(store.read_snapshot(surface_id)["graph"])
    graph[candidate_id] = {
        "kind": candidate_record.kind, "codec_version": candidate_record.codec_version,
        "scientific_id": candidate_record.scientific_id, "payload": candidate_record.payload,
        "dependencies": candidate_record.dependencies,
    }
    graph[root] = {
        "kind": interface_record.kind, "codec_version": interface_record.codec_version,
        "scientific_id": interface_record.scientific_id, "payload": interface_record.payload,
        "dependencies": interface_record.dependencies,
    }
    closure = tuple(StoredSnapshot(
        kind=row["kind"], codec_version=row["codec_version"],
        scientific_id=row["scientific_id"], payload=row["payload"],
        dependencies=tuple(row["dependencies"]),
    ) for row in graph.values())
    store.write_snapshot_graph(closure, root_content_id=root, name="interface")
    return root


def _interface_closure(store, interface):
    from calm.project.storage.codecs import encode_candidate

    surface_ids = []
    graph = {}
    for surface in (interface.candidate.surface_a, interface.candidate.surface_b):
        material = surface.material
        if material.state == "optimized_bulk":
            parent = material.input_material
            assert parent is not None
            parent_id = store.write_snapshot(encode_material(parent))
            material_id = store.write_snapshot(encode_material(
                material, input_material=parent, input_material_content_id=parent_id
            ))
        else:
            material_id = store.write_snapshot(encode_material(material))
        surface_record = encode_surface(surface, material_content_id=material_id)
        surface_id = store.write_snapshot(surface_record)
        surface_ids.append(surface_id)
        graph.update(store.read_snapshot(surface_id)["graph"])
    candidate_record = encode_candidate(
        interface.candidate, surface_a_content_id=surface_ids[0],
        surface_b_content_id=surface_ids[1],
    )
    candidate_id = store.write_snapshot(candidate_record)
    interface_record = encode_interface(
        interface, candidate_content_id=candidate_id,
        candidate_content_ids=(candidate_id, *surface_ids),
    )
    graph[candidate_id] = {
        "kind": candidate_record.kind, "codec_version": candidate_record.codec_version,
        "scientific_id": candidate_record.scientific_id, "payload": candidate_record.payload,
        "dependencies": candidate_record.dependencies,
    }
    graph[_normalize(interface_record)[2]] = {
        "kind": interface_record.kind, "codec_version": interface_record.codec_version,
        "scientific_id": interface_record.scientific_id, "payload": interface_record.payload,
        "dependencies": interface_record.dependencies,
    }
    return _normalize(interface_record)[2], interface_record, graph


def _write_energy_and_interface(store, interface):
    interface_id = _write_interface(store, interface)
    raw = evaluate_energy(interface, calculator=EMT())
    raw_record = encode_energy_result(raw, interface_content_id=interface_id)
    raw_id = store.write_snapshot(raw_record, name="raw-energy")
    return interface_id, raw, raw_id


def test_raw_energy_and_calculated_strained_bulk_reference_graph_roundtrip(
    tmp_path, cu_ni_interface
):
    store = open_snapshot_store(tmp_path / "calculated.sqlite", potential=Potential("ase", "EMT"))
    interface_id, raw, energy_id = _write_energy_and_interface(store, cu_ni_interface)
    raw_record = encode_energy_result(raw, interface_content_id=interface_id)
    _assert_live_vector(
        raw_record, _RAW_VECTOR,
        tolerances={("total_energy_eV",): _ENERGY_ABS_EV},
        live_targets={("interface", 0): interface_id},
    )
    convention = EnergyConvention("interface_excess_strained_bulk", n_interfaces=2)
    reference_set = evaluate_reference_energies(
        cu_ni_interface, convention=convention, calculator=EMT()
    )
    reference_records = encode_reference_snapshots(reference_set)
    reference_ids = tuple(_normalize(record)[2] for record in reference_records)
    reference_record = encode_reference_energy_set(
        reference_set, dependency_content_ids=(interface_id, *reference_ids)
    )
    reference_id = _normalize(reference_record)[2]
    targets = _checked_reference_targets(cu_ni_interface, reference_set, reference_records, reference_record)
    _assert_live_vector(
        reference_record,
        _REFERENCE_VECTOR,
        tolerances=_REFERENCE_TOLERANCES,
        reference_interface=cu_ni_interface,
        live_targets={("interface", 0): interface_id, **targets},
    )
    derived = derive_interfacial_energy(raw, reference_set, convention=convention)
    _assert_cu_ni_excess(cu_ni_interface, raw.total_energy_eV, reference_set, derived)
    derived_record = encode_interfacial_energy_result(
        derived, energy_content_id=energy_id, reference_content_id=reference_id
    )
    derived_id = _normalize(derived_record)[2]
    _assert_live_vector(
        derived_record,
        "snapshot:v1:195dde4673f58bf1432352898261c80ff66c1237f905caa5290de9dfc80e84c9",
        tolerances={
            **_COMPONENTS,
            ("numerator_eV",): _ENERGY_ABS_EV,
            ("value_eV_per_A2",): _DENSITY_ABS_EV_PER_A2,
            # 1 eV/Å² is approximately 16.02 J/m².
            ("value_J_per_m2",): 16.1 * _DENSITY_ABS_EV_PER_A2,
        },
        live_targets={("energy", 0): energy_id, ("references", 0): reference_id},
    )
    # Reuse target Interface graph and raw energy, then add explicit A/B nodes.
    target_graph = store.read_snapshot(interface_id)["graph"]
    closure = [
        StoredSnapshot(
            kind=row["kind"], codec_version=row["codec_version"],
            scientific_id=row["scientific_id"], payload=row["payload"],
            dependencies=tuple(row["dependencies"]),
        ) for row in target_graph.values()
    ]
    closure.extend((
        raw_record, *reference_records, reference_record, derived_record,
    ))
    _write_twice(store, closure, "gamma", derived_id)
    store.close()
    store = open_snapshot_store(tmp_path / "calculated.sqlite", read_only=True)
    _assert_saved_graph(store, "gamma-copy", derived_id, closure)
    stored = _assert_saved_graph(store, "gamma", derived_id, closure)
    assert tuple(stored["graph"][reference_id]["dependencies"]) == (
        ("interface", 0, interface_id),
        ("reference_a", 0, reference_ids[0]),
        ("reference_b", 0, reference_ids[1]),
    )
    decoded = decode_stored_record(stored)
    assert decoded.energy.interface.scientific_id == cu_ni_interface.scientific_id
    assert decoded.references.origin == "calculated_strained_bulk"
    assert decoded.references.target_interface_id == cu_ni_interface.scientific_id
    assert tuple(ref.side for ref in decoded.references.references) == ("a", "b")
    assert tuple(ref.structure_fingerprint for ref in decoded.references.references) == tuple(
        ref.structure_fingerprint for ref in reference_set.references
    )
    assert decoded.value_eV_per_A2 == derived.value_eV_per_A2
    store.close()
    script = (
        "import json,sys; from calm.project.storage.store import open_snapshot_store; "
        "from calm.project.storage.codecs import decode_stored_record; "
        "s=open_snapshot_store(sys.argv[1], read_only=True);stored=s.read_snapshot('gamma'); "
        "r=decode_stored_record(stored);print(json.dumps({'content_id':stored['content_id'], "
        "'id':r.energy.interface.scientific_id,'gamma':r.value_eV_per_A2,"
        "'origin':r.references.origin}));s.close()"
    )
    output = subprocess.run(
        [sys.executable, "-c", script, str(tmp_path / "calculated.sqlite")],
        check=True, capture_output=True, text=True,
    )
    assert json.loads(output.stdout) == {
        "content_id": derived_id,
        "id": cu_ni_interface.scientific_id,
        "gamma": derived.value_eV_per_A2,
        "origin": "calculated_strained_bulk",
    }
    # Independent fcc(100) geometry: geometric-mean in-plane repeat at
    # alpha=1/2, half-bulk plane spacings, and two distinct periodic seams.
    cu, ni, gap = 3.61, 3.52, 2.4
    edge = sqrt(cu * ni / 2)
    height = cu / 2 + ni / 2 + 2 * gap
    atoms = decoded.energy.interface.to_ase()
    assert atoms.numbers.tolist() == [29, 29, 28, 28]
    assert atoms.pbc.all()
    assert decoded.energy.interface.area_A2 == pytest.approx(edge**2, rel=0, abs=1e-12)
    assert atoms.cell.array == pytest.approx(np.diag([edge, edge, height]), rel=0, abs=1e-12)
    assert atoms.positions == pytest.approx(np.array([
        [0, 0, cu / 2],
        [edge / 2, edge / 2, 0],
        [edge / 2, edge / 2, height - gap],
        [0, 0, cu / 2 + gap],
    ]), rel=0, abs=1e-12)


def test_raw_energy_content_identity_depends_on_calculator_even_at_equal_energy(
    tmp_path, cu_ni_interface
):
    from calm.exceptions import ProjectPersistenceError
    from calm.project.storage.codecs import decode_energy_result

    first, second = (
        evaluate_energy(cu_ni_interface, potential=Potential("ase", "EMT", options={
            "asap_cutoff": cutoff,
        }))
        for cutoff in (False, True)
    )
    assert first.calculator_evidence["calculator_uid"] != second.calculator_evidence["calculator_uid"]
    # Hold the measured scalar fixed to test the content codec independently.
    same_energy = replace(second, total_energy_eV=first.total_energy_eV)
    path = tmp_path / "calculator-identity.calm"
    with open_project(path, potential=Potential("ase", "EMT")) as project:
        project.save(first, name="first")
        with pytest.raises(ProjectPersistenceError, match="potential"):
            project.save(same_energy, name="other-calculator")
        interface_id = project.lineage(cu_ni_interface).root_content_id
        other = encode_energy_result(same_energy, interface_content_id=interface_id)
        assert project.lineage("first").root_content_id != _normalize(other)[2]
        assert project.names() == ("first",)
        restored = decode_energy_result(other, cu_ni_interface)
        assert restored.total_energy_eV == first.total_energy_eV
        assert restored.calculator_evidence == second.calculator_evidence


def test_archived_strained_bulk_pair_replays_exactly(cu_ni_interface):
    def frozen(cid):
        row = VECTORS[cid]
        snapshot = StoredSnapshot(**{**row, "dependencies": tuple(map(tuple, row["dependencies"]))})
        assert _normalize(snapshot)[2] == cid
        return snapshot

    record = frozen(_REFERENCE_VECTOR)
    target, *edges = record.dependencies
    leaves = tuple(frozen(cid) for _, _, cid in edges)
    pair = tuple(map(decode_reference_snapshot, leaves))
    # The archive includes both geometry nodes and summaries, but only
    # the identity of their target. Replay the leaves independently of it.
    entries = record.payload["references"]
    restored = tuple(_decode_reference_geometry(e, g) for e, g in zip(entries, pair, strict=True))
    assert list(map(_reference_summary, restored)) == list(entries)
    encoded = encode_reference_snapshots(SimpleNamespace(references=restored))
    assert encoded == leaves
    ids = tuple(_normalize(n)[2] for n in encoded)
    assert ids == (
        "snapshot:v1:061e978e8b531ddfa3ed389a3bc10a0a089916a82c599996cb558c5eb6e0857c",
        "snapshot:v1:78ddcb62c2583f230e08ce967e0e2315cb0dfdb1eb677474554c0ea894fa101e",
    )
    # The frozen target includes spglib 2.8.0 provenance. A different
    # target must be refused, never substituted into the frozen envelope.
    target_id = record.payload["target_interface_id"]
    with replay_archived_interface_images():
        archived = cu_ni_interface.candidate.build(settings=cu_ni_interface.settings)
    material = cu_ni_interface.candidate.surface_a.material
    if material.standardization["spglib_version"] == "2.8.0":
        assert archived.scientific_id == target_id
    wrong = cu_ni_interface.candidate.build(gap=2.4, periodic_gap=2.4, translation=(0., 0.))
    with pytest.raises(ValueError, match="target Interface identity"):
        decode_reference_energy_set(record, wrong, pair)
    if cu_ni_interface.scientific_id != target_id:
        with pytest.raises(ValueError, match="target Interface identity"):
            decode_reference_energy_set(record, cu_ni_interface, pair)
    if archived.scientific_id != target_id:
        with pytest.raises(ValueError, match="target Interface identity"):
            decode_reference_energy_set(record, archived, pair)
        return
    refs = decode_reference_energy_set(record, archived, pair)
    replay = encode_reference_energy_set(refs, dependency_content_ids=(target[2], *ids))
    assert _normalize(replay) == _normalize(record)


def test_calculated_strained_bulk_geometry_vectors_and_reference_payload(cu_ni_interface):
    convention = EnergyConvention("interface_excess_strained_bulk", n_interfaces=2)
    refs = evaluate_reference_energies(cu_ni_interface, convention=convention, calculator=EMT())
    reference_nodes = encode_reference_snapshots(refs)
    ids = tuple(_normalize(node)[2] for node in reference_nodes)
    record = encode_reference_energy_set(
        refs, dependency_content_ids=("snapshot:v1:" + "a" * 64, *ids)
    )
    targets = _checked_reference_targets(cu_ni_interface, refs, reference_nodes, record)
    _assert_live_vector(
        record,
        _REFERENCE_VECTOR,
        tolerances=_REFERENCE_TOLERANCES,
        reference_interface=cu_ni_interface,
        live_targets=targets,
    )
    bad_payload = deepcopy(record.payload)
    bad_payload["compatibility"]["source_materials"]["a"]["scientific_id"] = (
        cu_ni_interface.candidate.surface_b.material.scientific_id
    )
    with pytest.raises(AssertionError, match="source_materials"):
        _assert_live_vector(
            replace(record, payload=bad_payload),
            _REFERENCE_VECTOR,
            tolerances=_REFERENCE_TOLERANCES,
            reference_interface=cu_ni_interface,
            live_targets=targets,
        )


@pytest.mark.parametrize("fault", ["cell", "site", "permutation", "species", "pbc", "gradient"])
def test_fcc_oracle_rejects_wrong_reference(cu_ni_interface, fault):
    convention = EnergyConvention("interface_excess_strained_bulk", n_interfaces=2)
    ref = evaluate_reference_energies(cu_ni_interface, convention=convention, calculator=EMT()).reference_a
    atoms = ref.atoms
    gradient = np.array(ref.deformation_gradient_conventional)
    _assert_fcc_geometry(atoms, gradient, "a", 0.5)
    if fault == "cell":
        atoms.cell[1, 2] += 1e-13
    elif fault == "site":
        atoms.positions[2, 1] += 1e-13
    elif fault == "permutation":
        atoms.positions[[1, 2]] = atoms.positions[[2, 1]]
    elif fault == "species":
        atoms.numbers[0] = 28
    elif fault == "pbc":
        atoms.pbc[2] = False
    else:
        gradient[1, 2] += 1e-14
    with pytest.raises(AssertionError):
        _assert_fcc_geometry(atoms, gradient, "a", 0.5)


def test_reference_oracle_rejects_inconsistent_energy_and_evidence(cu_ni_interface):
    x = cu_ni_interface
    convention = EnergyConvention("interface_excess_strained_bulk", n_interfaces=2)
    refs = evaluate_reference_energies(x, convention=convention, calculator=EMT())
    nodes = encode_reference_snapshots(refs)
    ids = ("snapshot:v1:" + "a" * 64, *(_normalize(n)[2] for n in nodes))
    record = encode_reference_energy_set(refs, dependency_content_ids=ids)
    _checked_reference_targets(x, refs, nodes, record)
    # Even one ULP of disagreement between two live copies is corruption.
    payload = deepcopy(record.payload)
    values = payload["references"][0]["deformation_gradient_conventional"]["values"]
    values[8] = np.nextafter(values[8], np.inf).item()
    with pytest.raises(AssertionError):
        _checked_reference_targets(x, refs, nodes, replace(record, payload=payload))
    # A coherent change of both energies passes unit conversion alone.
    a, b = refs.references
    energy = a.total_energy_eV + 1e-12
    wrong_a = replace(a, total_energy_eV=energy, energy_eV_per_formula_unit=energy / 4)
    wrong = replace(refs, references=(wrong_a, b))
    changed = encode_reference_energy_set(wrong, dependency_content_ids=ids)
    with pytest.raises(AssertionError):
        _checked_reference_targets(x, wrong, nodes, changed)
    raw = evaluate_energy(x, calculator=EMT())
    derived = derive_interfacial_energy(raw, refs, convention=convention)
    _assert_cu_ni_excess(x, raw.total_energy_eV, refs, derived)
    for fault in (
        {"n_interfaces": 1, "denominator_A2": x.area_A2},
        {"value_eV_per_A2": derived.value_eV_per_A2 + 1e-13},
        {"value_J_per_m2": derived.value_J_per_m2 + 1e-12},
    ):
        with pytest.raises(AssertionError):
            _assert_cu_ni_excess(x, raw.total_energy_eV, refs, replace(derived, **fault))


def test_manual_reference_origin_roundtrip_retains_unverified_flag(tmp_path, cu_ni_interface):
    from calm.interface.settings import ReferenceEnergySettings
    from tests.unit.interface.test_standalone_manual_references_m05c import _manual_evidence

    store = open_snapshot_store(tmp_path / "manual.sqlite", potential=Potential("ase", "EMT"))
    interface_id, raw, energy_id = _write_energy_and_interface(store, cu_ni_interface)
    convention = EnergyConvention("interface_excess_strained_bulk", n_interfaces=2)
    evidence = _manual_evidence(cu_ni_interface, raw, convention)
    settings = ReferenceEnergySettings(
        bulk_a_eV_per_formula_unit=-0.123,
        bulk_b_eV_per_formula_unit=0.234,
        n_formula_units_a=evidence.interface_formula_units[0],
        n_formula_units_b=evidence.interface_formula_units[1],
        metadata={"declaration": "manual fixture"}, reference_evidence=evidence,
    )
    manual = manual_reference_energies(raw, convention=convention, settings=settings)
    refs = encode_reference_snapshots(manual)
    ref_ids = tuple(_normalize(row)[2] for row in refs)
    ref_record = encode_reference_energy_set(manual, dependency_content_ids=(interface_id, *ref_ids))
    ref_id = _normalize(ref_record)[2]
    derived = derive_interfacial_energy(raw, manual, convention=convention)
    derived_record = encode_interfacial_energy_result(derived, energy_content_id=energy_id, reference_content_id=ref_id)
    root = _normalize(derived_record)[2]
    graph = store.read_snapshot(interface_id)["graph"]
    closure = [StoredSnapshot(
        kind=row["kind"], codec_version=row["codec_version"], scientific_id=row["scientific_id"],
        payload=row["payload"], dependencies=tuple(row["dependencies"]),
    ) for row in graph.values()]
    closure.extend((encode_energy_result(raw, interface_content_id=interface_id), *refs, ref_record, derived_record))
    store.write_snapshot_graph(tuple(closure), root_content_id=root, name="manual")
    restored = decode_stored_record(store.read_snapshot("manual"))
    assert restored.references.origin == "manual_reference_settings"
    assert restored.references.compatibility["manual_reference_evidence"]["independent_energy_verification"] is False
    assert restored.references.reference_a.structure_fingerprint == manual.reference_a.structure_fingerprint
    assert restored.value_eV_per_A2 == pytest.approx(derived.value_eV_per_A2)
    store.close()


def test_calculated_surface_separation_reference_codec_roundtrip(tmp_path):
    from tests.unit.interface.test_standalone_surface_work_m05c import interface as fixture_interface
    from tests.unit.interface.test_standalone_surface_work_m05c import _convention

    interface = fixture_interface.__wrapped__()
    store = open_snapshot_store(tmp_path / "surface-reference.sqlite", potential=Potential("ase", "EMT"))
    target_id, raw, raw_id = _write_energy_and_interface(store, interface)
    target_graph = store.read_snapshot(target_id)["graph"]
    convention = _convention("work_of_separation_unrelaxed_surfaces")
    references = evaluate_reference_energies(interface, convention=convention, calculator=EMT())
    refs = encode_reference_snapshots(references)
    ref_ids = tuple(_normalize(item)[2] for item in refs)
    ref_record = encode_reference_energy_set(references, dependency_content_ids=(target_id, *ref_ids))
    ref_id = _normalize(ref_record)[2]
    derived = derive_interfacial_energy(raw, references, convention=convention)
    result = encode_interfacial_energy_result(derived, energy_content_id=raw_id, reference_content_id=ref_id)
    root = _normalize(result)[2]
    closure = [StoredSnapshot(kind=row["kind"], codec_version=row["codec_version"],
                              scientific_id=row["scientific_id"], payload=row["payload"],
                              dependencies=tuple(row["dependencies"])) for row in target_graph.values()]
    closure.extend((encode_energy_result(raw, interface_content_id=target_id), *refs, ref_record, result))
    store.write_snapshot_graph(tuple(closure), root_content_id=root, name="separation")
    restored = decode_stored_record(store.read_snapshot("separation"))
    assert restored.references.origin == "calculated_isolated_surfaces"
    assert tuple(item.structure_fingerprint for item in restored.references.references) == tuple(
        item.structure_fingerprint for item in references.references
    )
    assert restored.value_eV_per_A2 == pytest.approx(derived.value_eV_per_A2)
    store.close()


def test_calculated_relaxed_surface_adhesion_reference_codec_roundtrip(tmp_path):
    from tests.unit.interface.test_standalone_surface_work_m05c import interface as fixture_interface
    from tests.unit.interface.test_standalone_surface_work_m05c import _convention
    from calm.interface.refinement.relaxation import relax_interface
    from calm.interface.settings import RelaxSettings

    built = fixture_interface.__wrapped__()
    relaxed = relax_interface(built, calculator=EMT(), fmax=0.5, steps=5)
    assert relaxed.converged
    store = open_snapshot_store(tmp_path / "adhesion-reference.sqlite", potential=Potential("ase", "EMT"))
    target_id, _target_record, target_graph = _interface_closure(store, relaxed.interface)
    raw = evaluate_energy(relaxed.interface, calculator=EMT())
    energy_record = encode_energy_result(raw, interface_content_id=target_id)
    convention = _convention("work_of_adhesion_relaxed_surfaces")
    references = evaluate_reference_energies(
        relaxed, convention=convention, calculator=EMT(),
        surface_relaxation=RelaxSettings(fmax=0.5, steps=100, relax_cell=False),
    )
    reference_nodes = encode_reference_snapshots(references)
    reference_ids = tuple(_normalize(node)[2] for node in reference_nodes)
    reference_record = encode_reference_energy_set(
        references, dependency_content_ids=(target_id, *reference_ids)
    )
    reference_id = _normalize(reference_record)[2]
    derived = derive_interfacial_energy(raw, references, convention=convention)
    energy_id = _normalize(energy_record)[2]
    derived_record = encode_interfacial_energy_result(
        derived, energy_content_id=energy_id, reference_content_id=reference_id
    )
    root_id = _normalize(derived_record)[2]
    closure = [StoredSnapshot(
        kind=row["kind"], codec_version=row["codec_version"],
        scientific_id=row["scientific_id"], payload=row["payload"],
        dependencies=tuple(row["dependencies"]),
    ) for row in target_graph.values()]
    closure.extend((energy_record, *reference_nodes, reference_record, derived_record))
    store.write_snapshot_graph(tuple(closure), root_content_id=root_id, name="adhesion")
    restored = decode_stored_record(store.read_snapshot("adhesion"))
    assert restored.references.origin == "calculated_isolated_surfaces"
    assert all(reference.convergence_evidence["converged"] for reference in restored.references.references)
    assert restored.references.compatibility["target_relaxation"]["converged"]
    assert restored.value_eV_per_A2 == pytest.approx(derived.value_eV_per_A2)
    store.close()


def test_energy_and_reference_corruption_rejected(cu_ni_interface):
    raw = evaluate_energy(cu_ni_interface, calculator=EMT())
    encoded = encode_energy_result(raw, interface_content_id="snapshot:v1:" + "a" * 64)
    corrupt = dict(encoded.payload)
    corrupt["total_energy_eV"] = float("nan")
    bad = StoredSnapshot(kind=encoded.kind, codec_version=encoded.codec_version,
                         scientific_id=None, payload=corrupt, dependencies=encoded.dependencies)
    from calm.project.storage.codecs import decode_energy_result
    with pytest.raises(ValueError, match="total_energy_eV must be a finite number"):
        decode_energy_result(bad, cu_ni_interface)
