"""M05C calculated surface-separation and adhesion references."""

from __future__ import annotations

from dataclasses import replace
import warnings

import numpy as np
import pytest
from ase.calculators.emt import EMT

from calm.bulk.material import Material
from calm.bulk.optimization import optimize_bulk
from calm.interface.search import search_interfaces
from calm.interface.refinement.relaxation import evaluate_energy, relax_interface
from calm.interface.settings import BuildSettings, EnergyConvention, RelaxSettings, SearchSettings
from calm.slab.surface import generate_surfaces
from calm.structure.tutorials import tutorial_structure


@pytest.fixture(scope="module")
def interface():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        materials = []
        for element in ("cu", "ni"):
            optimized = optimize_bulk(
                Material.from_ase(tutorial_structure(element)),
                calculator=EMT(), relax_cell=False, steps=100,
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
    assert candidates.best is not None
    return candidates.best.build(
        settings=BuildSettings(
            alpha=0.4, gap=2.4, periodic_gap=9.0, translation=(0.2, 0.35)
        )
    )


def _convention(formula: str) -> EnergyConvention:
    return EnergyConvention(formula=formula, n_interfaces=2)


def _separated_reference(target, side, padding):
    atoms = target.to_ase()
    indices = target.side_a_indices if side == "a" else target.side_b_indices
    block = atoms[indices]
    normal = np.cross(atoms.cell.array[0], atoms.cell.array[1])
    normal /= np.linalg.norm(normal)
    h = block.positions @ normal
    span = np.ptp(h)
    cell = atoms.cell.array.copy()
    cell[2] = normal * (span + 2 * padding)
    positions = block.positions + np.outer(padding - h.min(), normal)
    from ase import Atoms

    return Atoms(numbers=block.numbers, positions=positions, cell=cell, pbc=True)


@pytest.mark.parametrize(("controls", "padding"), [({}, 10.0), ({"reference_vacuum": 6.25}, 6.25)])
def test_unrelaxed_separation_uses_exact_target_blocks_and_two_contact_formula(interface, controls, padding):
    from calm.interface.energy.standalone import (
        derive_interfacial_energy, evaluate_reference_energies,
    )

    convention = _convention("work_of_separation_unrelaxed_surfaces")
    references = evaluate_reference_energies(
        interface, convention=convention, calculator=EMT(), **controls
    )
    raw = evaluate_energy(interface, calculator=EMT())
    assert interface.surface_a.vacuum_per_side == interface.surface_b.vacuum_per_side == 8.0
    assert references.compatibility["reference_vacuum_A"] == padding
    independent = []
    for side, reference in zip(("a", "b"), references.references, strict=True):
        oracle = _separated_reference(interface, side, padding)
        oracle.calc = EMT()
        expected_energy = float(oracle.get_potential_energy())
        observed = reference.atoms
        assert np.array_equal(observed.numbers, oracle.numbers)
        np.testing.assert_allclose(observed.cell.array, oracle.cell.array, atol=1e-11, rtol=0)
        np.testing.assert_allclose(observed.positions, oracle.positions, atol=1e-11, rtol=0)
        assert reference.total_energy_eV == pytest.approx(expected_energy, abs=1e-12)
        assert reference.relaxation_settings is None
        assert reference.convergence_evidence is None
        assert reference.vacuum_padding_A == pytest.approx(padding)
        assert reference.cell_height_A == pytest.approx(np.linalg.norm(oracle.cell.array[2]))
        assert tuple(references.compatibility["surface_reference_geometry"][side]["target_atom_indices"]) == tuple(
            (interface.side_a_indices if side == "a" else interface.side_b_indices).tolist()
        )
        independent.append(expected_energy)

    derived = derive_interfacial_energy(raw, references, convention=convention)
    expected_numerator = sum(independent) - raw.total_energy_eV
    area = interface.area_A2
    assert derived.numerator_eV == pytest.approx(expected_numerator, abs=2e-12)
    assert derived.normalization_area_A2 == pytest.approx(area, abs=1e-12)
    assert derived.n_interfaces == 2
    assert derived.denominator_A2 == pytest.approx(2 * area, abs=1e-12)
    assert derived.value_eV_per_A2 == pytest.approx(expected_numerator / (2 * area), abs=2e-14)
    assert derived.value_J_per_m2 == pytest.approx(
        derived.value_eV_per_A2 * 16.02176634, abs=2e-13
    )
    print("M05C surface separation EMT:", {
        "area_A2": area, "n_interfaces": derived.n_interfaces,
        "interface_energy_eV": raw.total_energy_eV,
        "surface_reference_energies_eV": tuple(independent),
        "numerator_eV": derived.numerator_eV,
        "work_of_separation_eV_per_A2": derived.value_eV_per_A2,
        "work_of_separation_J_per_m2": derived.value_J_per_m2,
    })


@pytest.mark.parametrize("value", [0, -1, np.nan, np.inf, -np.inf, True, "10", (8, 9)])
def test_reference_vacuum_requires_a_positive_finite_length(interface, value):
    import calm

    with pytest.raises((TypeError, ValueError), match="reference_vacuum"):
        calm.evaluate_reference_energies(
            interface, convention=_convention("work_of_separation_unrelaxed_surfaces"),
            calculator=EMT(), reference_vacuum=value,
        )


def test_no_unused_or_misspelled_reference_vacuum(interface):
    import calm

    with pytest.raises(ValueError, match="reference_vacuum"):
        calm.evaluate_reference_energies(
            interface, convention=_convention("interface_excess_strained_bulk"),
            calculator=EMT(), reference_vacuum=12.0,
        )
    with pytest.raises(TypeError, match="vacuum"):
        calm.evaluate_reference_energies(
            interface, convention=_convention("work_of_separation_unrelaxed_surfaces"),
            calculator=EMT(), vacuum=12.0,
        )


def test_reference_padding_is_independent_of_zero_or_mixed_source_vacuum(interface):
    import calm

    convention = _convention("work_of_separation_unrelaxed_surfaces")
    for padding in ((0.0, 0.0), (4.0, 14.0)):
        surfaces = [
            generate_surfaces(s.material, miller=s.miller, layers=s.layers, vacuum=v).one()
            for s, v in zip((interface.surface_a, interface.surface_b), padding, strict=True)
        ]
        candidate = search_interfaces(
            *surfaces, max_principal_strain=0.05, max_atoms=100, max_supercell_index=2,
            max_candidates=1, surface_symmetry_mode="identity_only",
        ).best
        target = candidate.build(gap=2.4)
        raw = evaluate_energy(target, calculator=EMT())
        refs = calm.evaluate_reference_energies(target, convention=convention, calculator=EMT())
        for ref in refs.references:
            assert ref.vacuum_padding_A == 10.0
            expected = _separated_reference(target, ref.side, 10.0)
            np.testing.assert_allclose(ref.atoms.cell.array, expected.cell.array, atol=1e-11, rtol=0)
        result = calm.derive_interfacial_energy(raw, refs, convention=convention)
        assert result.energy.interface is target


def test_mixed_calculated_padding_and_shifted_motif_are_rejected(interface):
    import calm
    from calm.interface.energy.standalone import _structure_fingerprint

    convention = _convention("work_of_separation_unrelaxed_surfaces")
    raw = evaluate_energy(interface, calculator=EMT())
    first, other = [
        calm.evaluate_reference_energies(
            interface, convention=convention, calculator=EMT(), mode="single_point",
            reference_vacuum=v,
        ) for v in (5.0, 7.0)
    ]
    geometry = first.compatibility["surface_reference_geometry"]
    mixed = dict(geometry, b=other.compatibility["surface_reference_geometry"]["b"])
    hybrid = replace(
        first, references=(first.reference_a, other.reference_b),
        compatibility=dict(first.compatibility, surface_reference_geometry=mixed),
    )
    with pytest.raises(ValueError, match="vacuum"):
        calm.derive_interfacial_energy(raw, hybrid, convention=convention)

    shifted = first.reference_b.atoms
    shifted.positions[0, 0] += 0.01
    fingerprint = _structure_fingerprint(shifted)
    changed = replace(first.reference_b, _atoms=shifted, structure_fingerprint=fingerprint)
    edited = dict(geometry, b=dict(geometry["b"], reference_structure_fingerprint=fingerprint))
    incorrect = replace(
        first, references=(first.reference_a, changed),
        compatibility=dict(first.compatibility, surface_reference_geometry=edited),
    )
    with pytest.raises(calm.IncompatibleReferenceError, match="target cleavage"):
        calm.derive_interfacial_energy(raw, incorrect, convention=convention)


def test_manual_surfaces_use_their_own_ordered_padding(interface):
    import calm
    from calm.interface.energy.standalone import _structure_fingerprint
    from tests.unit.interface.test_standalone_manual_references_m05c import _manual_evidence

    convention = _convention("work_of_separation_unrelaxed_surfaces")
    raw = evaluate_energy(interface, calculator=EMT())
    slabs = (_separated_reference(interface, "a", 6.0), _separated_reference(interface, "b", 9.5))
    evidence = replace(
        _manual_evidence(interface, raw, convention), reference_atoms=slabs,
        vacuum_padding_A=(6.0, 9.5),
        reference_geometry_fingerprints=tuple(_structure_fingerprint(s) for s in slabs),
    )
    settings = calm.ReferenceEnergySettings(
        surface_a_total_energy_eV=3.0, surface_b_total_energy_eV=4.0, reference_evidence=evidence,
    )
    refs = calm.manual_reference_energies(raw, convention=convention, settings=settings)
    assert [r.vacuum_padding_A for r in refs.references] == [6.0, 9.5]
    result = calm.derive_interfacial_energy(raw, refs, convention=convention)
    assert result.numerator_eV == pytest.approx(7.0 - raw.total_energy_eV)
    swapped = replace(evidence, vacuum_padding_A=(9.5, 6.0))
    with pytest.raises(ValueError, match="geometry|vacuum"):
        calm.manual_reference_energies(
            raw, convention=convention, settings=replace(settings, reference_evidence=swapped)
        )


def test_adhesion_requires_converged_interface_and_both_fixed_cell_surfaces(interface):
    from calm.interface.energy.standalone import (
        derive_interfacial_energy, evaluate_reference_energies,
    )

    convention = _convention("work_of_adhesion_relaxed_surfaces")
    failed_interface = relax_interface(
        interface, calculator=EMT(), fmax=1e-12, steps=1, relax_cell=False
    )
    with pytest.raises(ValueError, match="converged terminal interface"):
        evaluate_reference_energies(
            failed_interface, convention=convention, calculator=EMT(),
            surface_relaxation=RelaxSettings(fmax=0.05, steps=100, relax_cell=False),
        )

    with pytest.raises(ValueError, match="converged fixed-cell relaxation result"):
        evaluate_reference_energies(
            interface,
            convention=convention,
            calculator=EMT(),
            surface_relaxation=RelaxSettings(
                fmax=1e-12, steps=1, relax_cell=False
            ),
        )
    relaxed_interface = relax_interface(
        interface, calculator=EMT(), fmax=0.5, steps=3, relax_cell=False
    )
    assert relaxed_interface.converged
    refs = evaluate_reference_energies(
        relaxed_interface, convention=convention, calculator=EMT(),
        reference_vacuum=7.5,
        surface_relaxation=RelaxSettings(fmax=0.5, steps=100, relax_cell=False),
    )
    for ref in refs.references:
        initial = _separated_reference(relaxed_interface.interface, ref.side, 7.5)
        assert ref.vacuum_padding_A == 7.5
        np.testing.assert_allclose(ref.atoms.cell.array, initial.cell.array, rtol=0, atol=1e-12)
    assert all(reference.convergence_evidence["converged"] for reference in refs.references)
    assert all(reference.atoms.cell.array.flags.writeable for reference in refs.references)
    raw = evaluate_energy(relaxed_interface.interface, calculator=EMT())
    derived = derive_interfacial_energy(raw, refs, convention=convention)
    assert derived.n_interfaces == 2
    assert derived.denominator_A2 == pytest.approx(2 * relaxed_interface.interface.area_A2)
    surface_totals = tuple(reference.total_energy_eV for reference in refs.references)
    expected_numerator = sum(surface_totals) - raw.total_energy_eV
    assert derived.numerator_eV == pytest.approx(expected_numerator, abs=2e-12)
    assert derived.value_eV_per_A2 == pytest.approx(
        expected_numerator / derived.denominator_A2, abs=2e-14
    )
    print("M05C surface adhesion EMT:", {
        "area_A2": derived.normalization_area_A2,
        "n_interfaces": derived.n_interfaces,
        "interface_energy_eV": raw.total_energy_eV,
        "relaxed_surface_energies_eV": surface_totals,
        "excess_numerator_eV": derived.numerator_eV,
        "work_of_adhesion_eV_per_A2": derived.value_eV_per_A2,
        "work_of_adhesion_J_per_m2": derived.value_J_per_m2,
        "reference_vacuum_padding_A": tuple(
            reference.vacuum_padding_A for reference in refs.references
        ),
        "reference_cell_height_A": tuple(
            reference.cell_height_A for reference in refs.references
        ),
    })


def test_surface_references_reject_changed_target_and_unknown_calculator(interface):
    from calm.interface.energy.standalone import (
        derive_interfacial_energy, evaluate_reference_energies,
    )
    from ase.calculators.calculator import Calculator

    convention = _convention("work_of_separation_unrelaxed_surfaces")
    refs = evaluate_reference_energies(interface, convention=convention, calculator=EMT())
    changed = interface.candidate.build(
        settings=BuildSettings(
            alpha=interface.alpha, gap=interface.gap,
            periodic_gap=interface.periodic_gap + 0.1,
            translation=interface.translation,
        )
    )
    with pytest.raises(ValueError, match="different exact interface"):
        derive_interfacial_energy(
            evaluate_energy(changed, calculator=EMT()), refs, convention=convention
        )

    class Opaque(Calculator):
        implemented_properties = ["energy"]
        def calculate(self, atoms=None, properties=("energy",), system_changes=None):
            super().calculate(atoms, properties, system_changes)
            self.results["energy"] = 0.0

    with pytest.raises(ValueError, match="identified calculator"):
        evaluate_reference_energies(interface, convention=convention, calculator=Opaque())


@pytest.mark.parametrize("layers", [(1, 3), (3, 1), (1, 1), (2, 3)])
def test_isolated_block_with_zero_span_and_finite_padding(layers):
    import calm
    from ase.build import bulk

    slabs = [generate_surfaces(
        bulk(symbol, "fcc", a=a, cubic=True), miller=(1, 0, 0), layers=count,
    ).one() for (symbol, a), count in zip((("Al", 4.05), ("Ag", 4.09)), layers, strict=True)]
    model = search_interfaces(*slabs, max_supercell_index=1)[0].build(gap=2.1, periodic_gap=2.5)
    conv = EnergyConvention("work_of_separation_unrelaxed_surfaces", 2)
    raw = evaluate_energy(model, calculator=EMT())
    refs = calm.evaluate_reference_energies(model, calculator=EMT(), convention=conv)
    total = 0.
    joined = model.to_ase()
    for side, indices, count in zip(
        refs.references, (model.side_a_indices, model.side_b_indices), layers, strict=True,
    ):
        slab = joined[indices]
        slab.center(vacuum=10., axis=2)
        total += EMT().get_potential_energy(slab)
        np.testing.assert_allclose(slab.cell, side.atoms.cell, atol=1e-12)
        if count == 1:
            assert side.cell_height_A == pytest.approx(20.)
    work = calm.derive_interfacial_energy(raw, refs, convention=conv)
    assert work.value_eV_per_A2 == pytest.approx((total - raw.total_energy_eV) / (2 * joined.cell.area(2)))
    for invalid in (0., -1., float("nan"), float("inf")):
        with pytest.raises(ValueError):
            calm.evaluate_reference_energies(
                model, calculator=EMT(), convention=conv, reference_vacuum=invalid,
            )
