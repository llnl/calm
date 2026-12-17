"""The reference cell and the two interface slabs contain different amounts."""

from dataclasses import replace

import pytest

import calm
from tests.unit.interface import test_resource_evidence as analytic
from tests.unit.interface.test_standalone_manual_references_m05c import _manual_evidence

interface = analytic.interface
BULK = analytic.BULK


def _manual(raw, a, b):
    evidence = _manual_evidence(raw.interface, raw, BULK)
    assert evidence.interface_formula_units == (2, 2)
    assert evidence.reference_formula_units == (1, 1)
    return calm.manual_reference_energies(
        raw, convention=BULK, settings=calm.ReferenceEnergySettings(
            bulk_a_eV_per_formula_unit=a, bulk_b_eV_per_formula_unit=b,
            n_formula_units_a=2, n_formula_units_b=2, reference_evidence=evidence,
        ),
    )


def _check(raw, refs, mu_a, mu_b):
    # Each reference cell contains three distinct atoms. Each slab repeats
    # that motif twice. The cell is 3 by 5 Å and has two contacts.
    result = calm.derive_interfacial_energy(raw, refs, convention=BULK)
    assert result.components["bulk_a_reference_total_eV"] == pytest.approx(2*mu_a)
    assert result.components["bulk_b_reference_total_eV"] == pytest.approx(2*mu_b)
    assert result.denominator_A2 == pytest.approx(30)
    assert result.value_eV_per_A2 == pytest.approx((raw.total_energy_eV - 2*mu_a - 2*mu_b) / 30)
    for ref, mu in zip(refs.references, (mu_a, mu_b), strict=True):
        assert len(ref.atoms) == 3
        assert (ref.reference_formula_units, ref.n_formula_units) == (1, 2)
        assert ref.energy_eV_per_formula_unit == pytest.approx(mu)
        assert ref.total_energy_eV == pytest.approx(mu)


def test_declared_cell_total_and_target_contribution(interface):
    raw = calm.evaluate_energy(interface, potential=calm.Potential("ase", "LJ"))
    _check(raw, _manual(raw, -1.25, 2.5), -1.25, 2.5)


def test_reference_totals_survive_public_replay(tmp_path, interface):
    pytest.importorskip("sqlalchemy")
    potential = calm.Potential("ase", "LJ")
    raw = calm.evaluate_energy(interface, potential=potential)
    refs = calm.evaluate_reference_energies(interface, convention=BULK, potential=potential)
    a, b = (side.total_energy_eV for side in refs.references)
    assert a != 0 and b != 0
    manual = _manual(raw, a, b)
    with calm.open_project(tmp_path, potential=potential) as project:
        project.save(raw, name="raw")
        project.save(refs, name="calculated")
        project.save(manual, name="manual")
    with calm.open_project(tmp_path, read_only=True) as reader:
        for name in ("calculated", "manual"):
            _check(reader.load("raw"), reader.load(name), a, b)


def test_replay_rejects_historical_slab_total(interface):
    pytest.importorskip("sqlalchemy")

    from calm.project.storage import codecs

    raw = calm.evaluate_energy(interface, potential=calm.Potential("ase", "LJ"))
    refs = _manual(raw, -1.25, 2.5)
    ids = tuple("snapshot:v1:" + char * 64 for char in "abc")
    target = codecs.encode_interface(interface, candidate_content_id=ids[0], candidate_content_ids=ids)
    _, a, b, snapshot = codecs.encode_reference_set_graph(refs, target_interface=target)
    geometries = tuple(map(codecs.decode_reference_snapshot, (a, b)))
    first, second = snapshot.payload["references"]
    old_entries = ({**first, "total_energy_eV": -2.5}, second)
    old = replace(snapshot, payload={**snapshot.payload, "references": old_entries})
    with pytest.raises(ValueError, match="reference-cell total"):
        codecs.decode_reference_energy_set(old, interface, geometries)


@pytest.fixture(scope="module", params=["calculated", "manual"])
def matched(request, interface):
    potential = calm.Potential("ase", "LJ")
    raw = calm.evaluate_energy(interface, potential=potential)
    if request.param == "manual":
        refs = _manual(raw, -1.25, 2.5)
    else:
        refs = calm.evaluate_reference_energies(interface, convention=BULK, potential=potential)
    return raw, refs


@pytest.mark.parametrize("field", [
    "total_energy_eV", "energy_eV_per_formula_unit", "n_formula_units",
    "reference_formula_units", "reduced_composition", "boolean_count",
])
def test_inconsistent_constituent_cannot_be_used(matched, field):
    raw, refs = matched
    side = refs.reference_b
    if field == "reduced_composition":
        altered = replace(side, reduced_composition=refs.reference_a.reduced_composition)
    elif field == "boolean_count":
        altered = replace(side, reference_formula_units=True)
    else:
        altered = replace(side, **{field: getattr(side, field) + 1})
    changed = replace(refs, references=(refs.reference_a, altered))
    with pytest.raises(ValueError, match="energy|formula|composition|declaration"):
        calm.derive_interfacial_energy(raw, changed, convention=BULK)


@pytest.mark.parametrize(("key", "wrong"), [
    ("normalization_area_A2", 30.0), ("n_interfaces", 1), ("area_source", "nominal"),
    ("interface_formula_units", {"a": 1, "b": 2}),
    ("reference_formula_units", {"a": 2, "b": 1}),
    ("interface_compositions", {"a": {1: 1}, "b": {2: 1}}),
])
def test_contradictory_compatibility_cannot_be_used(matched, key, wrong):
    raw, refs = matched
    altered = replace(refs, compatibility={**refs.compatibility, key: wrong})
    with pytest.raises(ValueError, match="area|multiplicity|formula|composition"):
        calm.derive_interfacial_energy(raw, altered, convention=BULK)


@pytest.mark.parametrize("convention", [BULK, analytic.SURFACE])
def test_manual_values_must_match_original_declaration(interface, convention):
    raw = calm.evaluate_energy(interface, potential=calm.Potential("ase", "LJ"))
    if convention == BULK:
        refs = _manual(raw, -1.25, 2.5)
        side = replace(refs.reference_a, total_energy_eV=3, energy_eV_per_formula_unit=3)
    else:
        refs = calm.manual_reference_energies(
            raw, convention=convention, settings=calm.ReferenceEnergySettings(
                surface_a_total_energy_eV=-1.25, surface_b_total_energy_eV=2.5,
                reference_evidence=_manual_evidence(interface, raw, convention),
            ),
        )
        result = calm.derive_interfacial_energy(raw, refs, convention=convention)
        assert result.value_eV_per_A2 == pytest.approx((1.25 - raw.total_energy_eV) / 30)
        wrong = {**refs.compatibility, "interface_compositions": {"a": {1: 1}, "b": {2: 1}}}
        with pytest.raises(ValueError, match="composition"):
            calm.derive_interfacial_energy(raw, replace(refs, compatibility=wrong), convention=convention)
        side = replace(refs.reference_a, total_energy_eV=3)
    altered = replace(refs, references=(side, refs.reference_b))
    with pytest.raises(ValueError, match="declaration"):
        calm.derive_interfacial_energy(raw, altered, convention=convention)


def test_consistent_geometry_fingerprint_alone_does_not_bind_source(interface):
    from calm.interface.energy.standalone import _structure_fingerprint

    potential = calm.Potential("ase", "LJ")
    raw = calm.evaluate_energy(interface, potential=potential)
    refs = calm.evaluate_reference_energies(interface, convention=BULK, potential=potential)
    side = refs.reference_a
    atoms = side.atoms
    atoms.positions[0, 0] += .05
    displaced = replace(side, _atoms=atoms, structure_fingerprint=_structure_fingerprint(atoms))
    foreign = replace(side, deformation_evidence={
        **side.deformation_evidence, "source_material_scientific_id": interface.surface_b.material.scientific_id,
    })
    for changed in (displaced, foreign):
        altered = replace(refs, references=(changed, refs.reference_b))
        with pytest.raises(ValueError, match="source|geometry"):
            calm.derive_interfacial_energy(raw, altered, convention=BULK)
