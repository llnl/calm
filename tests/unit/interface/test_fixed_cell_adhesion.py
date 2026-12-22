"""Relaxed slab span may change inside a fixed isolated reference cell."""

from dataclasses import replace

import numpy as np
import pytest
from ase.calculators.emt import EMT
from ase.optimize import BFGS

import calm
from calm.interface.energy.standalone import _structure_fingerprint
from tests.unit.interface.test_standalone_manual_references_m05c import _manual_evidence
from tests.unit.interface.test_standalone_surface_work_m05c import _separated_reference


@pytest.fixture
def study(potential_candidate):
    c, p = potential_candidate
    settings = calm.RelaxSettings(fmax=0.03, steps=500)
    t = calm.relax_interface(c.build(gap=1.5), potential=p, settings=settings)
    assert t.converged
    convention = calm.EnergyConvention(
        "work_of_adhesion_relaxed_surfaces", n_interfaces=2
    )
    refs = calm.evaluate_reference_energies(
        t, potential=p, convention=convention, surface_relaxation=settings
    )
    raw = calm.evaluate_energy(t.interface, potential=p)
    return t, convention, refs, raw, p


def test_adhesion_with_changed_thickness_matches_separate_ase_calculations(study):
    t, convention, refs, raw, _ = study
    energies = []
    for reference in refs.references:
        expected = _separated_reference(
            t.interface, reference.side, reference.vacuum_padding_A
        )
        cell = expected.cell.array.copy()
        normal = cell[2] / np.linalg.norm(cell[2])
        initial_span = np.ptp(expected.positions @ normal)
        expected.calc = EMT()
        assert BFGS(expected, logfile=None).run(fmax=0.03, steps=500)
        assert abs(np.ptp(expected.positions @ normal) - initial_span) > 0.01
        np.testing.assert_allclose(reference.atoms.cell.array, cell, rtol=0, atol=1e-12)
        np.testing.assert_allclose(
            reference.atoms.positions, expected.positions, rtol=0, atol=1e-11
        )
        energies.append(expected.get_potential_energy())
    value = calm.derive_interfacial_energy(raw, refs, convention=convention)
    assert value.value_eV_per_A2 == pytest.approx(
        (sum(energies) - raw.total_energy_eV) / (2 * t.interface.area_A2),
        abs=2e-14,
        rel=0,
    )


def test_typed_manual_fixed_cell_and_bad_padding(study):
    t, convention, refs, raw, _ = study
    evidence = _manual_evidence(t.interface, raw, convention, t)
    rows = tuple(
        dict(
            earlier,
            **dict(ref.convergence_evidence),
            settings=dict(ref.relaxation_settings),
            terminal_structure_fingerprint=_structure_fingerprint(ref.atoms),
        )
        for earlier, ref in zip(
            evidence.surface_relaxations, refs.references, strict=True
        )
    )
    evidence = replace(
        evidence,
        surface_relaxations=rows,
        reference_atoms=tuple(ref.atoms for ref in refs.references),
        reference_geometry_fingerprints=tuple(
            ref.structure_fingerprint for ref in refs.references
        ),
    )

    def manual(evidence):
        settings = calm.ReferenceEnergySettings(
            surface_a_total_energy_eV=refs.references[0].total_energy_eV,
            surface_b_total_energy_eV=refs.references[1].total_energy_eV,
            reference_evidence=evidence,
        )
        return calm.manual_reference_energies(
            raw, convention=convention, settings=settings
        )

    for key in ("atom_numbers", "initial_cell_ASE_rows_A", "terminal_cell_ASE_rows_A"):
        with pytest.raises(ValueError, match=key):
            manual(
                replace(
                    evidence, surface_relaxations=(dict(rows[0], **{key: [0]}), rows[1])
                )
            )
    for key in ("normal_span_A", "in_plane_cell_ASE_rows_A"):
        original = refs.compatibility["surface_reference_geometry"]
        wrong = dict(original, a=dict(original["a"], **{key: 0.0}))
        bad = replace(
            refs,
            compatibility=dict(refs.compatibility, surface_reference_geometry=wrong),
        )
        with pytest.raises(ValueError, match=key):
            calm.derive_interfacial_energy(raw, bad, convention=convention)
    recorded = manual(evidence)
    with pytest.raises(ValueError, match="calculated"):
        recorded.require_source(t, convention=convention, calculator_uid=raw.calculator_evidence["calculator_uid"],
                                surface_relaxation=t.settings)
    assert (
        calm.derive_interfacial_energy(
            raw, recorded, convention=convention
        ).value_eV_per_A2
        == calm.derive_interfacial_energy(
            raw, refs, convention=convention
        ).value_eV_per_A2
    )
    with pytest.raises(ValueError, match="vacuum"):
        manual(replace(evidence, vacuum_padding_A=(1.0, 1.0)))
    ref, other = refs.references
    for mismatch in (
        replace(ref, vacuum_padding_A=ref.vacuum_padding_A + 0.1),
        replace(ref, cell_height_A=ref.cell_height_A + 0.1),
    ):
        with pytest.raises(ValueError, match="vacuum"):
            calm.derive_interfacial_energy(
                raw, replace(refs, references=(mismatch, other)), convention=convention
            )


def test_round_trip(tmp_path, study):
    pytest.importorskip("sqlalchemy")
    _, convention, refs, raw, p = study
    value = calm.derive_interfacial_energy(raw, refs, convention=convention)
    with calm.open_project(tmp_path, potential=p) as project:
        project.save(value, name="adhesion")
    with calm.open_project(tmp_path, read_only=True) as reader:
        assert reader.load("adhesion").value_eV_per_A2 == value.value_eV_per_A2


def test_reference_request_distinguishes_vacuum_geometry_and_occurrence(study):
    joined, convention, ten, raw, potential = study
    request = dict(convention=convention, calculator_uid=raw.calculator_evidence["calculator_uid"],
                   surface_relaxation=joined.settings)
    eight = calm.evaluate_reference_energies(joined, potential=potential, convention=convention,
                                             reference_vacuum=8, surface_relaxation=joined.settings)
    assert ten.require_source(joined, reference_vacuum=10, **request) is ten
    assert eight.require_source(joined, reference_vacuum=8, **request) is eight
    with pytest.raises(ValueError, match="vacuum"):
        ten.require_source(joined, reference_vacuum=8, **request)
    with pytest.raises(ValueError, match="vacuum"):
        eight.require_source(joined, reference_vacuum=10, **request)
    original = joined.input_interface.candidate
    other = calm.search_interfaces(
        original.surface_a, original.surface_b, max_principal_strain=.05, max_atoms=100,
        max_supercell_index=2, max_candidates=2, surface_symmetry_mode="identity_only",
    )[0]
    assert other.scientific_id == original.scientific_id
    assert other.occurrence_id != original.occurrence_id
    for source in (other.build(gap=1.5), original.build(gap=1.7)):
        different = calm.relax_interface(source, potential=potential, settings=joined.settings)
        if source.candidate is other:
            assert different.interface.scientific_id == joined.interface.scientific_id
        with pytest.raises(ValueError, match="geometry or occurrence"):
            ten.require_source(different, **request)
