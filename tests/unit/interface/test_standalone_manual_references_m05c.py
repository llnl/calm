"""Typed standalone manual thermodynamic reference evidence."""

from __future__ import annotations

import warnings

import pytest
from ase.calculators.emt import EMT

from calm.bulk.material import Material
from calm.bulk.optimization import optimize_bulk
from calm.interface.search import search_interfaces
from calm.interface.refinement.relaxation import evaluate_energy, relax_interface
from calm import ManualReferenceEvidence
from calm.interface.settings import (
    BuildSettings,
    EnergyConvention,
    ReferenceEnergySettings,
    RelaxSettings,
    SearchSettings,
)
from calm.slab.surface import generate_surfaces
from calm.structure.tutorials import tutorial_structure


def _manual_evidence(interface, energy, convention, target_relaxation=None):
    from calm.interface.energy.standalone import (
        _isolated_surface_atoms, _reference_atoms,
        _formula_units, _reduced_composition, _relax_isolated_surface,
        _structure_fingerprint,
    )

    atoms = interface.to_ase()
    refs = []
    vacuum_padding = []
    for side in ("a", "b"):
        if convention.formula == "interface_excess_strained_bulk":
            reference_atoms, deformation, _ = _reference_atoms(interface, side)
            refs.append(reference_atoms)
        else:
            reference_atoms, padding, _ = _isolated_surface_atoms(interface, side)
            vacuum_padding.append(padding)
            if convention.formula == "work_of_adhesion_relaxed_surfaces":
                initial_reference_atoms = reference_atoms.copy()
                reference_atoms, _, convergence = _relax_isolated_surface(
                    reference_atoms, calculator=EMT(), settings=RelaxSettings(
                        fmax=0.5, steps=100, relax_cell=False
                    )
                )
                convergence["calculator_uid"] = energy.calculator_evidence["calculator_uid"]
                convergence["settings"] = {"fmax": 0.5, "steps": 100, "relax_cell": False}
                convergence["cell_fixed"] = True
                convergence["reference_target_interface_id"] = interface.scientific_id
                convergence["initial_structure_fingerprint"] = _structure_fingerprint(
                    initial_reference_atoms
                )
                convergence["terminal_structure_fingerprint"] = _structure_fingerprint(
                    reference_atoms
                )
                convergence["atom_numbers"] = reference_atoms.numbers.astype(int).tolist()
                convergence["initial_cell_ASE_rows_A"] = initial_reference_atoms.cell.array.tolist()
                convergence["terminal_cell_ASE_rows_A"] = reference_atoms.cell.array.tolist()
                convergence["initial_structure_fingerprint"] = _structure_fingerprint(
                    _isolated_surface_atoms(interface, side)[0]
                )
                convergence["terminal_structure_fingerprint"] = _structure_fingerprint(
                    reference_atoms
                )
                convergence["atom_numbers"] = reference_atoms.numbers.tolist()
                convergence["initial_cell_ASE_rows_A"] = _isolated_surface_atoms(
                    interface, side
                )[0].cell.array.tolist()
                convergence["terminal_cell_ASE_rows_A"] = reference_atoms.cell.array.tolist()
                if side == "a":
                    relax_a = convergence
                else:
                    relax_b = convergence
            refs.append(reference_atoms)

    formula_counts = None
    interface_counts = None
    deformation_gradients = None
    formulas = None
    if convention.formula == "interface_excess_strained_bulk":
        formulas = tuple(
            _reduced_composition(material.conventional_atoms().numbers)
            for material in (interface.surface_a.material, interface.surface_b.material)
        )
        formula_counts = tuple(
            _formula_units(ref.numbers, formula, name=f"Manual reference {side}")
            for ref, formula, side in zip(refs, formulas, ("a", "b"), strict=True)
        )
        interface_counts = tuple(
            _formula_units(
                side_atoms.numbers,
                formula,
                name=f"Manual target side {side}",
            )
            for side_atoms, formula, side in zip(
                (atoms[interface.side_a_indices], atoms[interface.side_b_indices]),
                formulas,
                ("a", "b"),
                strict=True,
            )
        )
        deformation_gradients = tuple(
            _reference_atoms(interface, side)[1]
            for side in ("a", "b")
        )
    target_relaxation_info = None
    if target_relaxation is not None:
        target_relaxation_info = {
            "reference_target_interface_id": target_relaxation.interface.scientific_id,
            "converged": target_relaxation.converged,
            "status": target_relaxation.status,
            "settings": target_relaxation.settings.to_dict(),
            "calculator_uid": target_relaxation.calculator_evidence["calculator_uid"],
        }
    surface_relaxation_rows = None
    if convention.formula == "work_of_adhesion_relaxed_surfaces":
        if target_relaxation_info is not None:
            target_relaxation_info["reference_target_interface_id"] = (
                target_relaxation.interface.scientific_id
            )
        surface_relaxation_rows = (relax_a, relax_b)
    elif convention.formula == "work_of_separation_unrelaxed_surfaces":
        surface_relaxation_rows = None
    return ManualReferenceEvidence(
        target_interface_id=interface.scientific_id,
        target_structure_fingerprint=_structure_fingerprint(atoms),
        normal_contact_convention="periodic_bicrystal_two_contacts",
        area_A2=interface.area_A2,
        calculator_uid=energy.calculator_evidence["calculator_uid"],
        calculator_status=energy.calculator_evidence["status"],
        reference_kind={
            "interface_excess_strained_bulk": "strained_bulk",
            "work_of_separation_unrelaxed_surfaces": "unrelaxed_isolated_surfaces",
            "work_of_adhesion_relaxed_surfaces": "relaxed_isolated_surfaces",
        }[convention.formula],
        reference_atoms=tuple(refs),
        reference_geometry_fingerprints=tuple(
            _structure_fingerprint(ref_atoms) for ref_atoms in refs
        ),
        vacuum_padding_A=tuple(vacuum_padding) if vacuum_padding else None,
        reference_formula_units=formula_counts,
        interface_formula_units=interface_counts,
        deformation_gradients=deformation_gradients,
        source_formula_counts=formulas,
        interface_relaxation=target_relaxation_info,
        surface_relaxations=surface_relaxation_rows,
    )


@pytest.fixture(scope="module")
def interface():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        materials = []
        for element in ("cu", "ni"):
            result = optimize_bulk(
                Material.from_ase(tutorial_structure(element)),
                calculator=EMT(), relax_cell=False, steps=100,
            )
            assert result.converged and result.material is not None
            materials.append(result.material)
        surfaces = [
            generate_surfaces(material, miller=(1, 0, 0), layers=2, vacuum=8.0).one()
            for material in materials
        ]
        result = search_interfaces(
            *surfaces,
            settings=SearchSettings(
                max_principal_strain=0.05, max_atoms=100, max_supercell_index=2,
                max_candidates=1, surface_symmetry_mode="identity_only",
            ),
        )
    assert result.best is not None
    return result.best.build(
        settings=BuildSettings(
            alpha=0.4, gap=2.4, periodic_gap=9.0, translation=(0.2, 0.35)
        )
    )


def test_manual_references_match_calculated_thermodynamics_for_all_formulas(interface):
    from calm.interface.energy.standalone import (
        derive_interfacial_energy,
        evaluate_reference_energies,
        manual_reference_energies,
    )

    conventions = (
        EnergyConvention("interface_excess_strained_bulk", n_interfaces=2),
        EnergyConvention("work_of_separation_unrelaxed_surfaces", n_interfaces=2),
        EnergyConvention("work_of_adhesion_relaxed_surfaces", n_interfaces=2),
    )
    raw = evaluate_energy(interface, calculator=EMT())
    targets = (interface, interface, None)
    calculated_sets = []
    for convention, target in zip(conventions, targets, strict=True):
        if convention.formula == "work_of_adhesion_relaxed_surfaces":
            target = relax_interface(
                interface, calculator=EMT(), fmax=0.5, steps=3, relax_cell=False
            )
            assert target.converged
            raw_energy = evaluate_energy(target.interface, calculator=EMT())
            calculated = evaluate_reference_energies(
                target, convention=convention, calculator=EMT(),
                surface_relaxation=RelaxSettings(fmax=0.5, steps=100, relax_cell=False),
            )
        else:
            raw_energy = raw
            calculated = evaluate_reference_energies(
                target, convention=convention, calculator=EMT()
            )
        calculated_sets.append((convention, target, raw_energy, calculated))

    for convention, target, raw_energy, calculated in calculated_sets:
        if convention.formula == "interface_excess_strained_bulk":
            settings = ReferenceEnergySettings(
                bulk_a_eV_per_formula_unit=calculated.reference_a.energy_eV_per_formula_unit,
                bulk_b_eV_per_formula_unit=calculated.reference_b.energy_eV_per_formula_unit,
                n_formula_units_a=calculated.reference_a.n_formula_units,
                n_formula_units_b=calculated.reference_b.n_formula_units,
                reference_evidence=_manual_evidence(
                    target, raw_energy, convention
                ),
            )
            expected_mu = tuple(
                ref.energy_eV_per_formula_unit for ref in calculated.references
            )
        else:
            settings = ReferenceEnergySettings(
                surface_a_total_energy_eV=calculated.reference_a.total_energy_eV,
                surface_b_total_energy_eV=calculated.reference_b.total_energy_eV,
                reference_evidence=_manual_evidence(
                    calculated.interface, raw_energy, convention,
                    target if convention.formula == "work_of_adhesion_relaxed_surfaces" else None,
                ),
            )
            expected_mu = tuple(ref.total_energy_eV for ref in calculated.references)
        manual = manual_reference_energies(
            raw_energy, convention=convention, settings=settings
        )
        assert manual.origin == "manual_reference_settings"
        assert manual.compatibility["manual_reference_evidence"][
            "independent_energy_verification"
        ] is False
        derived_calc = derive_interfacial_energy(
            raw_energy, calculated, convention=convention
        )
        derived_manual = derive_interfacial_energy(
            raw_energy, manual, convention=convention
        )
        observed_values = tuple(
            ref.energy_eV_per_formula_unit
            if convention.formula == "interface_excess_strained_bulk"
            else ref.total_energy_eV
            for ref in manual.references
        )
        assert observed_values == pytest.approx(expected_mu)
        if convention.formula == "interface_excess_strained_bulk":
            for declared, computed in zip(manual.references, calculated.references, strict=True):
                # Elemental Cu and Ni have one atom per reduced formula unit.
                assert declared.reference_formula_units == len(declared.atoms)
                assert declared.total_energy_eV == pytest.approx(computed.total_energy_eV, abs=2e-12)
                assert declared.total_energy_eV == pytest.approx(
                    len(declared.atoms) * declared.energy_eV_per_formula_unit, abs=2e-12
                )
        assert derived_manual.numerator_eV == pytest.approx(derived_calc.numerator_eV, abs=2e-12)
        assert derived_manual.value_eV_per_A2 == pytest.approx(derived_calc.value_eV_per_A2, abs=2e-14)
        assert derived_manual.value_J_per_m2 == pytest.approx(derived_calc.value_J_per_m2, abs=2e-13)


def test_manual_reference_input_has_no_precalculated_reference_set(interface):
    from calm import (
        EnergyConvention,
        ManualReferenceEvidence,
        ReferenceEnergySettings,
        evaluate_energy,
        manual_reference_energies,
    )

    convention = EnergyConvention("interface_excess_strained_bulk", n_interfaces=2)
    raw = evaluate_energy(interface, calculator=EMT())
    from calm.interface.energy.standalone import (
        _formula_units, _reduced_composition,
        _reference_atoms, _structure_fingerprint,
    )
    atoms = interface.to_ase()
    reference_atoms = tuple(_reference_atoms(interface, side)[0] for side in ("a", "b"))
    formulas = tuple(
        _reduced_composition(material.conventional_atoms().numbers)
        for material in (interface.surface_a.material, interface.surface_b.material)
    )
    evidence = ManualReferenceEvidence(
        target_interface_id=interface.scientific_id,
        target_structure_fingerprint=_structure_fingerprint(atoms),
        normal_contact_convention="periodic_bicrystal_two_contacts",
        area_A2=interface.area_A2,
        calculator_uid=raw.calculator_evidence["calculator_uid"],
        calculator_status=raw.calculator_evidence["status"],
        reference_kind="strained_bulk",
        reference_atoms=reference_atoms,
        reference_geometry_fingerprints=tuple(
            _structure_fingerprint(ref_atoms) for ref_atoms in reference_atoms
        ),
        interface_formula_units=tuple(
            _formula_units(side.numbers, formula, name=f"side {side}")
            for side, formula in zip(
                (atoms[interface.side_a_indices], atoms[interface.side_b_indices]), formulas, strict=True
            )
        ),
        reference_formula_units=tuple(
            _formula_units(ref.numbers, formula, name=f"ref {i}")
            for i, (ref, formula) in enumerate(zip(reference_atoms, formulas, strict=True))
        ),
        source_formula_counts=formulas,
        deformation_gradients=tuple(_reference_atoms(interface, side)[1] for side in ("a", "b")),
    )
    assert not hasattr(evidence, "reference_set")
    assert hasattr(evidence, "reference_atoms")
    manual = manual_reference_energies(
        raw,
        convention=convention,
        settings=ReferenceEnergySettings(
            bulk_a_eV_per_formula_unit=-0.123,
            bulk_b_eV_per_formula_unit=0.234,
            n_formula_units_a=evidence.interface_formula_units[0],
            n_formula_units_b=evidence.interface_formula_units[1],
            reference_evidence=evidence,
        ),
    )
    assert manual.reference_a.energy_eV_per_formula_unit == pytest.approx(-0.123)
    assert manual.reference_b.energy_eV_per_formula_unit == pytest.approx(0.234)
    assert manual.origin == "manual_reference_settings"


def test_manual_energy_values_can_differ_and_run_without_calculator(monkeypatch, interface):
    from ase import Atoms
    from calm import derive_interfacial_energy, manual_reference_energies

    convention = EnergyConvention("interface_excess_strained_bulk", n_interfaces=2)
    raw = evaluate_energy(interface, calculator=EMT())
    evidence = _manual_evidence(interface, raw, convention)
    settings = ReferenceEnergySettings(
        bulk_a_eV_per_formula_unit=-0.123,
        bulk_b_eV_per_formula_unit=0.234,
        n_formula_units_a=evidence.interface_formula_units[0],
        n_formula_units_b=evidence.interface_formula_units[1],
        reference_evidence=evidence,
    )

    def forbidden(*args, **kwargs):
        raise AssertionError("manual construction and derivation must not invoke a calculator")

    monkeypatch.setattr(Atoms, "get_potential_energy", forbidden)
    manual = manual_reference_energies(raw, convention=convention, settings=settings)
    derived = derive_interfacial_energy(raw, manual, convention=convention)
    assert manual.reference_a.energy_eV_per_formula_unit == pytest.approx(-0.123)
    assert manual.reference_b.energy_eV_per_formula_unit == pytest.approx(0.234)
    assert derived.numerator_eV == pytest.approx(
        raw.total_energy_eV
        - evidence.interface_formula_units[0] * -0.123
        - evidence.interface_formula_units[1] * 0.234
    )


def test_manual_creation_and_derivation_do_not_run_a_calculator(interface):
    from ase.calculators.calculator import Calculator
    from calm.interface.energy.standalone import derive_interfacial_energy, manual_reference_energies

    class Counting(Calculator):
        implemented_properties = ["energy"]
        def calculate(self, atoms=None, properties=("energy",), system_changes=None):
            raise AssertionError("manual operations must not execute calculators")

    convention = EnergyConvention("interface_excess_strained_bulk", n_interfaces=2)
    raw = evaluate_energy(interface, calculator=EMT())
    evidence = _manual_evidence(interface, raw, convention)
    manual = manual_reference_energies(
        raw,
        convention=convention,
        settings=ReferenceEnergySettings(
            bulk_a_eV_per_formula_unit=-0.2,
            bulk_b_eV_per_formula_unit=0.3,
            n_formula_units_a=evidence.interface_formula_units[0],
            n_formula_units_b=evidence.interface_formula_units[1],
            reference_evidence=evidence,
        ),
    )
    result = derive_interfacial_energy(raw, manual, convention=convention)
    assert result.numerator_eV == pytest.approx(
        raw.total_energy_eV
        - evidence.interface_formula_units[0] * -0.2
        - evidence.interface_formula_units[1] * 0.3
    )


def test_manual_references_fail_closed_without_compatible_typed_evidence(interface):
    from calm.interface.energy.standalone import (
        evaluate_reference_energies,
        manual_reference_energies,
    )

    convention = EnergyConvention("interface_excess_strained_bulk", n_interfaces=2)
    raw = evaluate_energy(interface, calculator=EMT())
    calculated = evaluate_reference_energies(
        interface, convention=convention, calculator=EMT()
    )
    scalar_values = dict(
        bulk_a_eV_per_formula_unit=calculated.reference_a.energy_eV_per_formula_unit,
        bulk_b_eV_per_formula_unit=calculated.reference_b.energy_eV_per_formula_unit,
        n_formula_units_a=calculated.reference_a.n_formula_units,
        n_formula_units_b=calculated.reference_b.n_formula_units,
    )
    with pytest.raises(ValueError, match="typed reference_evidence"):
        manual_reference_energies(
            raw, convention=convention, settings=ReferenceEnergySettings(**scalar_values)
        )
    missing_geometry = _manual_evidence(interface, raw, convention)
    from dataclasses import replace
    with pytest.raises(ValueError, match="counts, formula, deformation and position geometry evidence"):
        manual_reference_energies(
            raw,
            convention=convention,
            settings=ReferenceEnergySettings(
                **scalar_values,
                reference_evidence=replace(missing_geometry, deformation_gradients=None),
            ),
        )
    changed_positions = missing_geometry.reference_atoms[0].copy()
    changed_positions.positions[0, 0] += 0.05
    from calm.interface.energy.standalone import _structure_fingerprint

    altered = replace(
        missing_geometry,
        reference_atoms=(changed_positions, missing_geometry.reference_atoms[1]),
        reference_geometry_fingerprints=(
            _structure_fingerprint(changed_positions),
            missing_geometry.reference_geometry_fingerprints[1],
        ),
    )
    with pytest.raises(ValueError, match="positions.*scaled-position geometry"):
        manual_reference_energies(
            raw,
            convention=convention,
            settings=ReferenceEnergySettings(
                **scalar_values, reference_evidence=altered
            ),
        )
    with pytest.raises(ValueError, match="formula-unit count"):
        manual_reference_energies(
            raw,
            convention=convention,
            settings=ReferenceEnergySettings(
                **{**scalar_values, "n_formula_units_a": scalar_values["n_formula_units_a"] + 1},
                reference_evidence=_manual_evidence(interface, raw, convention),
            ),
        )
    changed = interface.candidate.build(
        settings=BuildSettings(
            alpha=interface.alpha,
            gap=interface.gap,
            periodic_gap=interface.periodic_gap + 0.1,
            translation=interface.translation,
        )
    )
    with pytest.raises(ValueError, match="different exact target"):
        manual_reference_energies(
            evaluate_energy(changed, calculator=EMT()),
            convention=convention,
            settings=ReferenceEnergySettings(
                **scalar_values,
                reference_evidence=_manual_evidence(interface, raw, convention),
            ),
        )


@pytest.mark.parametrize("mutation", ["in_plane_cell", "intrablock_position"])
def test_manual_unrelaxed_surface_rejects_incompatible_cleavage_geometry(interface, mutation):
    from dataclasses import replace
    from calm import IncompatibleReferenceError
    from calm.interface.energy.standalone import (
        _structure_fingerprint,
        manual_reference_energies,
    )

    convention = EnergyConvention("work_of_separation_unrelaxed_surfaces", n_interfaces=2)
    raw = evaluate_energy(interface, calculator=EMT())
    evidence = _manual_evidence(interface, raw, convention)
    changed = evidence.reference_atoms[0].copy()
    if mutation == "in_plane_cell":
        cell = changed.cell.array.copy()
        cell[0] *= 1.01
        changed.set_cell(cell, scale_atoms=False)
        message = "in-plane cell"
    else:
        changed.positions[0] += [0.05, 0.0, 0.0]
        message = "intrablock geometry"
    altered = replace(
        evidence,
        reference_atoms=(changed, evidence.reference_atoms[1]),
        reference_geometry_fingerprints=(
            _structure_fingerprint(changed), evidence.reference_geometry_fingerprints[1]
        ),
    )
    with pytest.raises(IncompatibleReferenceError, match=message):
        manual_reference_energies(
            raw,
            convention=convention,
            settings=ReferenceEnergySettings(
                surface_a_total_energy_eV=-1.0,
                surface_b_total_energy_eV=-2.0,
                reference_evidence=altered,
            ),
        )


def test_manual_surface_adhesion_requires_converged_calculated_evidence(interface):
    from calm.interface.energy.standalone import (
        evaluate_reference_energies,
        manual_reference_energies,
    )

    convention = EnergyConvention("work_of_adhesion_relaxed_surfaces", n_interfaces=2)
    failed = relax_interface(interface, calculator=EMT(), fmax=1e-12, steps=1, relax_cell=False)
    with pytest.raises(ValueError, match="Strained-bulk references require a converged terminal interface"):
        evaluate_reference_energies(
            failed, convention=convention, calculator=EMT(),
            surface_relaxation=RelaxSettings(fmax=0.05, steps=100, relax_cell=False),
        )
    successful = relax_interface(interface, calculator=EMT(), fmax=0.5, steps=3, relax_cell=False)
    assert successful.converged
    calculated = evaluate_reference_energies(
        successful, convention=convention, calculator=EMT(),
        surface_relaxation=RelaxSettings(fmax=0.5, steps=100, relax_cell=False),
    )
    raw = evaluate_energy(successful.interface, calculator=EMT())
    settings = ReferenceEnergySettings(
        surface_a_total_energy_eV=calculated.reference_a.total_energy_eV,
        surface_b_total_energy_eV=calculated.reference_b.total_energy_eV,
        reference_evidence=_manual_evidence(
            successful.interface, raw, convention, successful
        ),
    )
    manual = manual_reference_energies(raw, convention=convention, settings=settings)
    assert manual.origin == "manual_reference_settings"
    assert all(ref.convergence_evidence["converged"] for ref in manual.references)


def test_manual_relaxed_surface_evidence_fails_closed_when_incomplete(interface):
    from dataclasses import replace
    from calm.interface.energy.standalone import manual_reference_energies

    convention = EnergyConvention("work_of_adhesion_relaxed_surfaces", n_interfaces=2)
    successful = relax_interface(interface, calculator=EMT(), fmax=0.5, steps=3, relax_cell=False)
    raw = evaluate_energy(successful.interface, calculator=EMT())
    evidence = _manual_evidence(successful.interface, raw, convention, successful)
    incomplete = replace(evidence, surface_relaxations=None)
    with pytest.raises(ValueError, match="terminal state and convergence evidence"):
        manual_reference_energies(
            raw,
            convention=convention,
            settings=ReferenceEnergySettings(
                surface_a_total_energy_eV=-1.0,
                surface_b_total_energy_eV=-2.0,
                reference_evidence=incomplete,
            ),
        )


def test_manual_relaxed_surface_rejects_wrong_cleavage_origin(interface):
    from dataclasses import replace
    from calm.interface.energy.standalone import manual_reference_energies

    convention = EnergyConvention("work_of_adhesion_relaxed_surfaces", n_interfaces=2)
    successful = relax_interface(interface, calculator=EMT(), fmax=0.5, steps=3, relax_cell=False)
    raw = evaluate_energy(successful.interface, calculator=EMT())
    evidence = _manual_evidence(successful.interface, raw, convention, successful)
    rows = tuple(dict(row) for row in evidence.surface_relaxations)
    rows[0]["initial_structure_fingerprint"] = "0" * 64
    altered = replace(evidence, surface_relaxations=rows)
    with pytest.raises(ValueError, match="initial structure is not target cleavage geometry"):
        manual_reference_energies(
            raw,
            convention=convention,
            settings=ReferenceEnergySettings(
                surface_a_total_energy_eV=-1.0,
                surface_b_total_energy_eV=-2.0,
                reference_evidence=altered,
            ),
        )
