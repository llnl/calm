"""Periodic contacts, independently padded surfaces and exact registry replay."""

from dataclasses import replace
import json

import numpy as np
import pytest
from ase.io import read

import calm
from calm.slab._shear import prepare_shear_series

pytest.importorskip("sqlalchemy")
EMT = calm.Potential("ase", "EMT")


@pytest.fixture(scope="module")
def materials():
    sources = []
    for key in ("ni", "cu"):
        result = calm.optimize_bulk(
            calm.Material.from_ase(calm.tutorial_structure(key)),
            potential=EMT, relax_cell=False, steps=100,
        )
        assert result.converged
        sources.append(result.material)
    return tuple(sources)


def _search(a, b, **controls):
    return calm.search_interfaces(
        a, b, max_supercell_index=1, max_principal_strain=0.05,
        max_atoms=100, surface_symmetry_mode="identity_only", **controls,
    )


def _build(search, **controls):
    # Select a specific occurrence rather than the highest-ranked match.
    return search.candidates[1].build(alpha=0.37, gap=2.4, translation=(0.23, 0.67), **controls)


def _registry(source, seed=17, steps=3):
    result = calm.search_registry(source, potential=EMT, steps=steps, seed=seed)
    assert result.status == "completed" and len(result.trace) == steps
    return result


def _same_sampling(one, two):
    assert one.declaration_id == two.declaration_id and one.operation_id != two.operation_id
    assert one.effective_seed == two.effective_seed
    assert [(t.evaluated_translation, t.accepted) for t in one.trace] == [
        (t.evaluated_translation, t.accepted) for t in two.trace
    ]
    np.testing.assert_allclose(
        [sample.total_energy_eV for sample in one.samples],
        [sample.total_energy_eV for sample in two.samples],
        atol=1e-11, rtol=0,
    )


def _check_gaps(interface, boundary=2.4):
    atoms = interface.to_ase()
    ni, cu = (atoms.positions[atoms.numbers == number, 2] for number in (28, 29))
    assert cu.min() - ni.max() == pytest.approx(2.4, abs=1e-11)
    assert ni.min() + atoms.cell[2, 2] - cu.max() == pytest.approx(boundary, abs=1e-11)
    np.testing.assert_allclose(atoms.cell[2, :2], 0, atol=1e-11, rtol=0)


def _check_export(value, path):
    output, companion = calm.export(value, path, metadata="json")
    entry, = json.loads(companion.read_text())["members"]
    poscar = read(output, format="vasp")
    source = value.to_ase()
    order = entry["output_to_source"]
    assert entry["scientific_id"] == value.scientific_id
    assert sorted(order) == list(range(len(source)))
    np.testing.assert_array_equal(poscar.numbers, source.numbers[order])
    np.testing.assert_allclose(poscar.positions, source.positions[order], rtol=0, atol=1e-12)
    np.testing.assert_allclose(poscar.cell.array, source.cell.array, rtol=0, atol=1e-12)
    return entry


def test_default_contacts_isolated_exports_and_reference_images(tmp_path, materials):
    def faces(**controls):
        return [calm.generate_surfaces(m, miller=(1, 1, 1), layers=4, **controls).one()
                for m in materials]

    bare, isolated = faces(), faces(vacuum=5)
    search, padded = _search(*bare), _search(*isolated)
    first, second = _build(search), _build(padded)
    for left, right in zip(search.candidates, padded.candidates, strict=True):
        for key in ("supercell_a", "supercell_b", "rotation_a", "rotation_b"):
            np.testing.assert_array_equal(getattr(left, key), getattr(right, key))
    _check_gaps(first)
    _check_gaps(second)
    _check_gaps(_build(search, periodic_gap=1.7), boundary=1.7)
    convention = calm.EnergyConvention("work_of_separation_unrelaxed_surfaces", n_interfaces=2)
    for source in (first, second):
        for options, gap in (({}, 20), (dict(reference_vacuum=8), 16)):
            refs = calm.evaluate_reference_energies(source, potential=EMT, convention=convention, **options)
            assert len(refs.references) == 2
            for ref in refs.references:
                slab = ref.atoms
                assert slab.cell[2, 2] - np.ptp(slab.positions[:, 2]) == pytest.approx(gap, abs=1e-11)
            _check_gaps(source)
    slab = _check_export(isolated[0], tmp_path / "slab")
    assert slab["construction"] == isolated[0].generation["construction"]
    assert slab["construction"]["vacuum_per_side_A"] == 5
    one, two = _registry(first), _registry(second)
    _same_sampling(one, two)
    path = tmp_path / "study"
    with calm.open_project(path, potential=EMT) as p:
        p.save(search, name="search")
        p.save(one, name="registry")
        p.calculate(first)
    with calm.open_project(path) as p:
        restored = p.load("registry")
        selected = _build(p.load("search"))
        assert selected.scientific_id == restored.source_interface.scientific_id == first.scientific_id
        assert selected.candidate.occurrence_id == first.candidate.occurrence_id
        assert selected.surface_a.generation == bare[0].generation
        assert restored.to_rows() == one.to_rows() == _registry(selected).to_rows()
        p.calculate(selected, reuse=True)
        assert p.history()[-1]["reuse"]["source"]
        p.calculate(second, reuse=True)
        assert "source" not in p.history()[-1]["reuse"]
    entry = _check_export(selected, tmp_path / "bicrystal")
    assert entry["output_to_source"] == list(range(4, 8)) + list(range(4))
    assert entry["occurrence_id"] == first.candidate.occurrence_id
    for side, surface in zip(("a", "b"), bare, strict=True):
        assert entry[f"surface_{side}"]["construction"] == surface.generation["construction"]
        np.testing.assert_array_equal(entry[f"supercell_{side}"], getattr(first.candidate, f"supercell_{side}"))


def test_same_count_different_derivative_is_a_distinct_registry_and_calculation(tmp_path, materials):
    ni, cu = materials

    def series(material, steps):
        return prepare_shear_series(
            material, miller=(2, 1, 0), termination_shift=0, layers=steps,
            max_n_layers=9, max_shear=0.4,
        )

    nickel, copper = series(ni, 7), series(cu, 3)
    fixed = _build(_search(nickel.build(), copper.build(repeats=3)))
    isolated = _build(_search(nickel.build(vacuum=8), copper.build(repeats=3, vacuum=8)))
    refit = _build(_search(nickel.build(), series(cu, 9).build()))
    first, padded, changed = map(_registry, (fixed, isolated, refit))
    _same_sampling(first, padded)
    assert first.effective_seed != changed.effective_seed
    assert first.declaration_id != changed.declaration_id
    assert first.samples[0].total_energy_eV != pytest.approx(changed.samples[0].total_energy_eV)
    evidence = fixed.surface_b.generation["construction"]
    assert evidence["parent_normal_repeat_order"] == 10 and evidence["parent_phase_steps"] == 9
    assert evidence["sheared_repeat_layers"] == 3
    assert evidence["F_construction_slab"][1][2] == pytest.approx(-1 / 3, abs=1e-12)
    path = tmp_path / "derivatives"
    with calm.open_project(path, potential=EMT) as p:
        p.save(first, name="first")
        p.calculate(fixed)
        p.calculate(refit, reuse=True)
        assert "source" not in p.history()[-1]["reuse"]
    with calm.open_project(path, read_only=True) as p:
        loaded = p.load("first")
    assert loaded.source_interface.surface_b.generation["construction"] == evidence
    assert _registry(loaded.source_interface).to_rows() == first.to_rows()
    entry = _check_export(loaded.source_interface, tmp_path / "sheared")
    assert entry["surface_b"]["construction"] == evidence


def test_stale_registry_never_publishes_a_name(tmp_path, materials):
    bare = [calm.generate_surfaces(m, miller=(1, 1, 1), layers=4).one() for m in materials]
    search = _search(*bare)
    source = _build(search)
    original = _registry(source)
    cases = [
        (replace(original, source_interface=_build(search, periodic_gap=1.7)), "declaration"),
        (replace(original, effective_seed=42), "seed"),
        (replace(original, seed_base_policy="calm.registry.scientific_operation.v1"), "declaration"),
    ]
    # Same intrinsic candidate and geometry, different search occurrence.
    different = _build(_search(*bare, max_candidates=2))
    assert different.candidate.scientific_id == source.candidate.scientific_id
    assert different.candidate.occurrence_id != source.candidate.occurrence_id
    initial = replace(original.samples[0], interface=different)
    best = initial if original.best_point is original.samples[0] else original.best_point
    cases.append((replace(original, samples=(initial, *original.samples[1:]), best_point=best), "candidate"))
    for change in (dict(evaluated_score=999.0), dict(current_translation=(0.9, 0.9))):
        trial = replace(original.trace[0], **change)
        cases.append((replace(original, proposal_trace=(trial, *original.trace[1:])), "reports"))
    for other, message in ((_registry(source, steps=2), "count"), (_registry(source, seed=18), "seeded")):
        cases.append((replace(
            original, samples=other.samples, proposal_trace=other.proposal_trace,
            score_trace=other.score_trace, best_point=other.best_point, n_accepted=other.n_accepted,
        ), message))
    path = tmp_path / "study"
    with calm.open_project(path, potential=EMT) as p:
        p.save(original, name="original")
        for wrong, message in cases:
            with pytest.raises(ValueError, match=message):
                p.save(wrong, name="wrong")
    with calm.open_project(path, read_only=True) as p:
        assert p.names() == ("original",)
        assert p.load("original").to_rows() == original.to_rows()


def test_reopen_validates_stored_trial_evidence_without_recalculating(materials, monkeypatch):
    from calm.project.storage.codecs import decode_registry_search_result, encode_registry_search_result
    from ase.calculators.emt import EMT as Calculator

    faces = [calm.generate_surfaces(m, miller=(1, 1, 1), layers=3).one() for m in materials]
    source = _build(_search(*faces))
    result = _registry(source)
    inputs = (source, *(s.interface for s in result.samples))
    stored = encode_registry_search_result(
        result, dependency_content_ids=tuple(f"snapshot:v1:{i:064x}" for i in range(len(inputs)))
    )

    def forbidden(*args, **kwargs):
        pytest.fail("Reading trial evidence must not invoke the calculator")

    monkeypatch.setattr(Calculator, "calculate", forbidden)
    assert decode_registry_search_result(stored, inputs).to_rows() == result.to_rows()
    stored.payload["proposal_trace"][0]["evaluated_score"] = 999.0
    with pytest.raises(ValueError, match="reports"):
        decode_registry_search_result(stored, inputs)
