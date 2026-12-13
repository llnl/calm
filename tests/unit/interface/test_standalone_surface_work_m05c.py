"""M05C calculated surface-separation and adhesion references."""

from __future__ import annotations

import warnings

import numpy as np
import pytest
from ase.calculators.emt import EMT

from calm.bulk.material import Material
from calm.bulk.optimization import optimize_bulk
from calm.interface.search import search_interfaces
from calm.interface.refinement.relaxation import evaluate_energy, relax_interface
from calm.public.inputs.settings import BuildSettings, EnergyConvention, RelaxSettings, SearchSettings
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


def test_unrelaxed_separation_uses_exact_target_blocks_and_two_contact_formula(interface):
    from calm.interface.energy.standalone import (
        derive_interfacial_energy, evaluate_reference_energies,
    )

    convention = _convention("work_of_separation_unrelaxed_surfaces")
    references = evaluate_reference_energies(
        interface, convention=convention, calculator=EMT()
    )
    raw = evaluate_energy(interface, calculator=EMT())
    independent = []
    for side, reference in zip(("a", "b"), references.references, strict=True):
        material_surface = interface.surface_a if side == "a" else interface.surface_b
        padding = material_surface.vacuum_per_side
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
        surface_relaxation=RelaxSettings(fmax=0.5, steps=100, relax_cell=False),
    )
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
