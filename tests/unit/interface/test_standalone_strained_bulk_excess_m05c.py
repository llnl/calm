"""M05C calculated strained-bulk references on a corrected Cu/Ni bicrystal."""

from __future__ import annotations

import warnings

import numpy as np
import pytest
from ase.calculators.calculator import Calculator, all_changes
from ase.calculators.emt import EMT

from calm.bulk.material import Material
from calm.bulk.optimization import optimize_bulk
from calm.interface.search import search_interfaces
from calm.interface.settings import BuildSettings, EnergyConvention, SearchSettings
from calm.slab.surface import generate_surfaces
from calm.structure.tutorials import tutorial_structure


class _EnergyEmt(Calculator):
    implemented_properties = ["energy", "forces", "stress"]

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._emt = EMT()
        self.calm_spec = {
            "schema_version": 1, "family": "ase", "model": "EMT",
            "version": None, "source": None, "device": None,
            "dtype": None, "options": {},
        }

    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        work = self.atoms.copy()
        work.calc = self._emt
        self.results["energy"] = float(work.get_potential_energy())
        self.results["forces"] = np.asarray(work.get_forces(), dtype=float)
        self.results["stress"] = np.asarray(work.get_stress(), dtype=float)


@pytest.fixture(scope="module")
def interface():
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        materials = []
        for element in ("cu", "ni"):
            result = optimize_bulk(
                Material.from_ase(tutorial_structure(element)),
                calculator=EMT(),
                relax_cell=False,
                steps=100,
            )
            assert result.converged and result.material is not None
            materials.append(result.material)
        surfaces = [
            generate_surfaces(material, miller=(1, 0, 0), layers=2, vacuum=8.0).one()
            for material in materials
        ]
        candidates = search_interfaces(
            *surfaces,
            settings=SearchSettings(
                max_principal_strain=0.05,
                max_atoms=100,
                max_supercell_index=2,
                max_candidates=1,
                surface_symmetry_mode="identity_only",
            ),
        )
    assert candidates.best is not None
    return candidates.best.build(
        settings=BuildSettings(
            alpha=0.4,
            gap=2.4,
            periodic_gap=9.0,
            translation=(0.2, 0.35),
        )
    )


def _convention(**kwargs):
    return EnergyConvention(
        formula="interface_excess_strained_bulk",
        n_interfaces=2,
        **kwargs,
    )


def test_calculated_reference_deformation_counts_energy_and_q03_excess(interface):
    from calm.interface.energy.standalone import (
        derive_interfacial_energy,
        evaluate_reference_energies,
    )
    from calm.interface.refinement.relaxation import evaluate_energy
    from calm.slab.oriented.cell_contract import slab_to_conventional_map

    before = interface.to_ase()
    identifier = interface.scientific_id
    convention = _convention()
    reference_set = evaluate_reference_energies(
        interface, convention=convention, calculator=EMT()
    )
    raw = evaluate_energy(interface, calculator=EMT())

    assert reference_set.status == "completed"
    assert reference_set.origin == "calculated_strained_bulk"
    assert reference_set.target_interface_id == interface.scientific_id
    assert reference_set.calculator_evidence["status"] == "identified"
    assert tuple(ref.side for ref in reference_set.references) == ("a", "b")
    assert reference_set.compatibility["normal_contact_convention"] == (
        "periodic_bicrystal_two_contacts"
    )
    assert reference_set.compatibility["reference_mode"] == "unrelaxed_scaled_positions"

    # Independent geometry/evaluation oracle: map each recorded total slab
    # deformation through the source slab gauge, apply it to the pristine
    # conventional bulk with scaled positions, then use a fresh ASE EMT.
    direct_energies = []
    for side, ref, material, slab, map_2d, rotation_2d in zip(
        ("a", "b"),
        reference_set.references,
        (interface.surface_a.material, interface.surface_b.material),
        (interface.candidate._matching_slab_a_atoms, interface.candidate._matching_slab_b_atoms),
        (interface.candidate._map_a, interface.candidate._map_b),
        (interface.candidate._rotation_a, interface.candidate._rotation_b),
        strict=True,
    ):
        provenance = ref.deformation_evidence
        F_slab = np.asarray(provenance["F_total_slab"], dtype=float)
        gauge = np.eye(3)
        gauge[:2, :2] = rotation_2d
        Q = slab_to_conventional_map(slab, gauge_rotation=gauge, name=f"oracle {side}")
        assert Q is not None
        F_conv = Q @ F_slab @ Q.T
        pristine = material.conventional_atoms()
        expected = pristine.copy()
        expected.set_cell((F_conv @ pristine.cell.array.T).T, scale_atoms=True)
        expected.calc = EMT()
        expected_energy = float(expected.get_potential_energy())
        direct_energies.append(expected_energy)
        np.testing.assert_allclose(ref.deformation_gradient_conventional, F_conv, atol=1e-12, rtol=0)
        np.testing.assert_allclose(ref.atoms.cell.array, expected.cell.array, atol=1e-12, rtol=0)
        np.testing.assert_allclose(ref.atoms.positions, expected.positions, atol=1e-12, rtol=0)
        assert ref.total_energy_eV == pytest.approx(expected_energy, abs=2e-12)
        assert ref.energy_eV_per_formula_unit == pytest.approx(
            expected_energy / ref.reference_formula_units, abs=2e-12
        )
        formula = ref.reduced_composition
        slab_counts = {
            int(z): int(np.count_nonzero(np.asarray(slab.numbers) == z))
            * abs(int(round(np.linalg.det(map_2d))))
            for z in np.unique(slab.numbers)
        }
        factors = {slab_counts[z] // coefficient for z, coefficient in formula.items()}
        assert len(factors) == 1
        assert ref.n_formula_units == factors.pop()

    derived = derive_interfacial_energy(raw, reference_set, convention=convention)
    interface_energy = float(raw.total_energy_eV)
    n_a, n_b = (ref.n_formula_units for ref in reference_set.references)
    numerator = interface_energy - (
        n_a * reference_set.reference_a.energy_eV_per_formula_unit
        + n_b * reference_set.reference_b.energy_eV_per_formula_unit
    )
    area = float(np.linalg.norm(np.cross(before.cell.array[0], before.cell.array[1])))
    assert derived.numerator_eV == pytest.approx(numerator, abs=2e-12)
    assert derived.normalization_area_A2 == pytest.approx(area, abs=1e-12)
    assert derived.denominator_A2 == pytest.approx(2.0 * area, abs=1e-12)
    assert derived.value_eV_per_A2 == pytest.approx(numerator / (2.0 * area), abs=2e-14)
    assert derived.value_J_per_m2 == pytest.approx(
        derived.value_eV_per_A2 * 16.02176634, abs=2e-13
    )
    print(
        "M05C Cu/Ni EMT:",
        {
            "area_A2": area,
            "n_interfaces": derived.n_interfaces,
            "interface_energy_eV": interface_energy,
            "reference_total_energies_eV": tuple(direct_energies),
            "interface_formula_units": (n_a, n_b),
            "reference_formula_units": tuple(
                ref.reference_formula_units for ref in reference_set.references
            ),
            "excess_numerator_eV": derived.numerator_eV,
            "excess_eV_per_A2": derived.value_eV_per_A2,
            "excess_J_per_m2": derived.value_J_per_m2,
        },
    )
    np.testing.assert_array_equal(interface.to_ase().numbers, before.numbers)
    np.testing.assert_array_equal(interface.to_ase().positions, before.positions)
    assert interface.scientific_id == identifier
    assert not hasattr(reference_set, "project")

    # Alpha changes the strained-bulk references and cell while preserving the
    # same source recipe; calculate/deform a second state independently.
    other = interface.candidate.build(
        settings=BuildSettings(
            alpha=0.7,
            gap=interface.gap,
            periodic_gap=interface.periodic_gap,
            translation=interface.translation,
        )
    )
    other_set = evaluate_reference_energies(
        other, convention=convention, calculator=EMT()
    )
    assert other.scientific_id != interface.scientific_id
    assert any(
        not np.allclose(
            np.asarray(left.deformation_gradient_conventional),
            np.asarray(right.deformation_gradient_conventional),
        )
        for left, right in zip(reference_set.references, other_set.references, strict=True)
    )


def test_cumulative_relaxation_deformation_is_used_for_references(interface):
    from calm.interface.energy.standalone import derive_interfacial_energy, evaluate_reference_energies
    from calm.interface.refinement.relaxation import evaluate_energy, relax_interface

    relaxed = relax_interface(
        interface, calculator=EMT(), fmax=0.5, steps=3, relax_cell=True
    )
    assert relaxed.converged
    terminal_atoms = relaxed.interface.to_ase()
    relaxation = terminal_atoms.info["calm:interface_relaxation_deformation"]
    F_relax = np.asarray(relaxation["F_relaxation_interface"], dtype=float)
    assert not np.allclose(F_relax, np.eye(3), atol=1e-10, rtol=0.0)
    for side, source_key, map_2d, rotation in (
        ("a", "lower", interface.candidate._map_a, interface.candidate._rotation_a),
        ("b", "upper", interface.candidate._map_b, interface.candidate._rotation_b),
    ):
        source = (
            interface.candidate._matching_slab_a_atoms
            if side == "a"
            else interface.candidate._matching_slab_b_atoms
        )
        from types import SimpleNamespace
        from calm.interface.pipeline import _rotated_supercell_basis_3d

        source_basis = _rotated_supercell_basis_3d(
            SimpleNamespace(atoms=source),
            SimpleNamespace(N_tot=map_2d, R_sup=rotation),
        )
        F_post = np.asarray(
            relaxation[source_key]["F_total_post_relaxation_slab"], dtype=float
        )
        np.testing.assert_allclose(
            F_post,
            F_relax
            @ np.asarray(
                interface.to_ase().info["calm:slab_deformation_accounting"][source_key][
                    "F_total_slab"
                ],
                dtype=float,
            ),
            atol=1e-12,
            rtol=0,
        )
        np.testing.assert_allclose(
            (F_post @ source_basis)[:, :2],
            relaxed.interface.cell[:, :2],
            atol=1e-9,
            rtol=0,
        )
    refs = evaluate_reference_energies(
        relaxed,
        convention=_convention(),
        calculator=EMT(),
    )
    for reference, material in zip(
        refs.references,
        (interface.surface_a.material, interface.surface_b.material),
        strict=True,
    ):
        assert reference.deformation_evidence["state"] == "post_relaxation"
        assert reference.deformation_evidence["relaxation"]["composition_count"] == 1
        assert np.linalg.det(np.asarray(reference.deformation_gradient_conventional)) > 0.0
        side_rotation = (
            interface.candidate._rotation_a
            if reference.side == "a"
            else interface.candidate._rotation_b
        )
        source = (
            interface.candidate._matching_slab_a_atoms
            if reference.side == "a"
            else interface.candidate._matching_slab_b_atoms
        )
        from calm.slab.oriented.cell_contract import slab_to_conventional_map

        gauge = np.eye(3)
        gauge[:2, :2] = side_rotation
        Q = slab_to_conventional_map(source, gauge_rotation=gauge)
        assert Q is not None
        F_slab = np.asarray(
            reference.deformation_evidence["F_total_slab"], dtype=float
        )
        np.testing.assert_allclose(
            reference.deformation_gradient_conventional,
            Q @ F_slab @ Q.T,
            atol=1e-12,
            rtol=0,
        )
        pristine = material.conventional_atoms()
        expected_reference_cell = (
            np.asarray(reference.deformation_gradient_conventional)
            @ pristine.cell.array.T
        ).T
        np.testing.assert_allclose(
            reference.atoms.cell.array,
            expected_reference_cell,
            atol=1e-10,
            rtol=0,
        )
    raw = evaluate_energy(relaxed.interface, calculator=EMT())
    derive_interfacial_energy(raw, refs, convention=_convention())


def test_two_contact_reference_builder_rejects_single_interface_multiplicity(interface):
    from calm.interface.energy.standalone import evaluate_reference_energies

    convention = EnergyConvention(
        formula="interface_excess_strained_bulk", n_interfaces=1
    )
    with pytest.raises(ValueError, match="requires n_interfaces=2"):
        evaluate_reference_energies(interface, convention=convention, calculator=EMT())


def test_derived_excess_rejects_incompatible_exact_target_and_convention(interface):
    from calm.interface.energy.standalone import (
        derive_interfacial_energy,
        evaluate_reference_energies,
    )
    from calm.interface.refinement.relaxation import evaluate_energy

    convention = _convention()
    references = evaluate_reference_energies(interface, convention=convention, calculator=EMT())
    raw = evaluate_energy(interface, calculator=EMT())
    changed_geometry = interface.candidate.build(
        settings=BuildSettings(
            alpha=interface.alpha,
            gap=interface.gap,
            periodic_gap=interface.periodic_gap + 0.1,
            translation=interface.translation,
        )
    )
    changed_raw = evaluate_energy(changed_geometry, calculator=EMT())
    from calm import IncompatibleReferenceError

    with pytest.raises(IncompatibleReferenceError, match="different exact interface") as error:
        derive_interfacial_energy(changed_raw, references, convention=convention)
    assert isinstance(error.value, ValueError)
    with pytest.raises(ValueError, match="does not match"):
        derive_interfacial_energy(
            raw,
            references,
            convention=EnergyConvention(
                formula="interface_excess_strained_bulk", n_interfaces=1
            ),
        )


def test_strained_bulk_references_require_identified_calculator(interface):
    from ase.calculators.calculator import Calculator

    from calm.interface.energy.standalone import evaluate_reference_energies

    class Opaque(Calculator):
        implemented_properties = ["energy"]

        def calculate(self, atoms=None, properties=("energy",), system_changes=None):
            super().calculate(atoms, properties, system_changes)
            self.results["energy"] = 0.0

    with pytest.raises(ValueError, match="identified calculator"):
        evaluate_reference_energies(interface, convention=_convention(), calculator=Opaque())


def test_reference_and_raw_energy_calculators_must_match(interface):
    from calm.interface.energy.standalone import (
        derive_interfacial_energy,
        evaluate_reference_energies,
    )
    from calm.interface.refinement.relaxation import evaluate_energy

    references = evaluate_reference_energies(
        interface, convention=_convention(), calculator=EMT()
    )
    class Different(Calculator):
        implemented_properties = ["energy"]
        calm_spec = {
            "schema_version": 1, "family": "test", "model": "different",
            "version": "1", "source": "M05C-test", "device": None,
            "dtype": None, "options": {},
        }
        def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
            super().calculate(atoms, properties, system_changes)
            self.results["energy"] = 0.0

    raw = evaluate_energy(interface, calculator=Different())
    with pytest.raises(ValueError, match="same identified calculator"):
        derive_interfacial_energy(raw, references, convention=_convention())


def test_reference_builder_rejects_legacy_vacuum_interface():
    from calm.interface.energy.standalone import evaluate_reference_energies
    from calm.interface.search import search_interfaces
    from calm.interface.settings import SearchSettings
    from calm.slab.surface import generate_surfaces
    from calm.structure.tutorials import tutorial_structure

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        materials = [
            optimize_bulk(
                Material.from_ase(tutorial_structure(element)),
                calculator=_EnergyEmt(),
                relax_cell=False,
                steps=80,
            ).material
            for element in ("cu", "ni")
        ]
        surfaces = [
            generate_surfaces(material, miller=(1, 0, 0), layers=2, vacuum=8.0).one()
            for material in materials
        ]
        candidate = search_interfaces(
            *surfaces,
            settings=SearchSettings(
                max_principal_strain=0.05,
                max_atoms=100,
                max_supercell_index=2,
                max_candidates=1,
                surface_symmetry_mode="identity_only",
            ),
        ).best
    from calm.interface.config import InterfaceBuildConfig, StrainModel
    from calm.interface.pipeline import build_interface, compute_strain_state

    legacy = build_interface(
        candidate.group_prototype,
        compute_strain_state(candidate.group_prototype, model=StrainModel(alpha=0.4)),
        InterfaceBuildConfig(z_padding=2.4, vacuum_padding=9.0),
    )
    with pytest.raises(TypeError, match="candidate-built snapshot"):
        evaluate_reference_energies(
            legacy,
            convention=_convention(),
            calculator=_EnergyEmt(),
        )


@pytest.mark.parametrize("formula", [
    "interface_excess_strained_bulk", "work_of_separation_unrelaxed_surfaces",
])
def test_reference_inputs_are_owned_and_target_is_prepared_once(interface, formula, monkeypatch):
    import calm
    from calm.interface.energy import standalone

    target = interface.to_ase()
    materials = (interface.surface_a.material, interface.surface_b.material)
    bulks = [material.conventional_atoms() for material in materials]
    inputs, targets, sources = [], [], []
    attach = standalone.attach_calculator
    to_ase = type(interface).to_ase
    conventional = Material.conventional_atoms

    def observe_attachment(atoms, calculator):
        inputs.append(atoms)
        attach(atoms, calculator)

    def observe_target(value):
        targets.append(value)
        return to_ase(value)

    def observe_bulk(value):
        sources.append(value)
        return conventional(value)

    with monkeypatch.context() as patch:
        patch.setattr(standalone, "attach_calculator", observe_attachment)
        patch.setattr(type(interface), "to_ase", observe_target)
        patch.setattr(Material, "conventional_atoms", observe_bulk)
        result = calm.evaluate_reference_energies(
            interface, convention=EnergyConvention(formula, n_interfaces=2), calculator=EMT(),
        )
    assert len(inputs) == 2
    assert not np.shares_memory(inputs[0].positions, inputs[1].positions)
    for atoms, reference in zip(inputs, result.references, strict=True):
        expected = reference.atoms
        np.testing.assert_array_equal(atoms.positions, expected.positions)
        atoms.positions[:] += 1.
        atoms.cell[:] *= 2.
        np.testing.assert_array_equal(reference.atoms.positions, expected.positions)
        np.testing.assert_array_equal(reference.atoms.cell, expected.cell)
        assert reference.atoms.calc is None
    np.testing.assert_array_equal(interface.to_ase().positions, target.positions)
    np.testing.assert_array_equal(interface.to_ase().cell, target.cell)
    for bulk, material in zip(bulks, materials, strict=True):
        np.testing.assert_array_equal(material.conventional_atoms().cell, bulk.cell)
    assert targets == [interface]
    assert sources == (list(materials) if formula == "interface_excess_strained_bulk" else [])
