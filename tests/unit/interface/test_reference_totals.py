"""The reference cell and the two interface slabs contain different amounts."""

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
    from dataclasses import replace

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
