"""Focused standalone strain-scan geometry and calculator checks (M05A1)."""

from __future__ import annotations

import warnings

import numpy as np
import pytest
from ase.calculators.calculator import Calculator, all_changes
from types import SimpleNamespace

from calm.interface.search import search_interfaces
from calm.bulk.material import Material
from calm.bulk.optimization import optimize_bulk
from calm.public.inputs.settings import BuildSettings, EnergyConvention, SearchSettings
from calm.public.inputs.potentials import Potential
from calm.slab.surface import generate_surfaces
from calm.structure.tutorials import tutorial_structure


class _AlphaEnergy(Calculator):
    implemented_properties = ["energy", "forces"]
    calls = 0

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.calm_spec = {
            "schema_version": 1,
            "family": "ase",
            "model": "EMT",
            "version": None,
            "source": None,
            "device": None,
            "dtype": None,
            "options": {},
        }

    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        type(self).calls += 1
        self.results["energy"] = float(np.sum(self.atoms.positions[:, 0] ** 2))
        self.results["forces"] = np.zeros((len(self.atoms), 3))


@pytest.fixture(scope="module")
def candidate():
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message="Set OLD_ERROR_HANDLING to false and catch the errors directly\\.",
            category=DeprecationWarning,
        )
        surface_a = generate_surfaces(
            _optimized_bulk("cu"), miller=(1, 0, 0), layers=2, vacuum=8.0
        ).one()
        surface_b = generate_surfaces(
            _optimized_bulk("ni"), miller=(1, 0, 0), layers=2, vacuum=8.0
        ).one()
        result = search_interfaces(
            surface_a,
            surface_b,
            settings=SearchSettings(
                max_principal_strain=0.05,
                max_atoms=100,
                max_supercell_index=2,
                max_candidates=1,
                surface_symmetry_mode="identity_only",
            ),
        )
    assert result.best is not None
    return result.best


def _optimized_bulk(element: str) -> Material:
    optimized = optimize_bulk(
        Material.from_ase(tutorial_structure(element)),
        calculator=_AlphaEnergy(),
        relax_cell=False,
        steps=50,
    )
    assert optimized.converged and optimized.material is not None
    return optimized.material


@pytest.fixture(scope="module")
def potential_candidate():
    potential = Potential(family="ase", model="EMT", device="cpu")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        materials = [
            optimize_bulk(
                Material.from_ase(tutorial_structure(element)),
                potential=potential,
                relax_cell=False,
                steps=50,
            ).material
            for element in ("cu", "ni")
        ]
        surfaces = [
            generate_surfaces(material, miller=(1, 0, 0), layers=2, vacuum=8.0).one()
            for material in materials
        ]
        result = search_interfaces(
            *surfaces,
            settings=SearchSettings(
                max_principal_strain=0.05,
                max_atoms=100,
                max_supercell_index=2,
                max_candidates=1,
                surface_symmetry_mode="identity_only",
            ),
        )
    assert result.best is not None
    return result.best, potential


def test_potential_backed_emt_gamma_scan_preserves_spec_identity(potential_candidate):
    from calm.calculators.identity import calculator_identity_evidence
    from calm.calculators.runtime import operation_calculator_identity
    from calm.interface.refinement.scan import scan_strain_partition

    candidate, potential = potential_candidate
    interface = candidate.build()
    expected = operation_calculator_identity(potential=potential)
    assert expected["spec"]["device"] == "cpu"
    runtime_identity = calculator_identity_evidence(potential.calculator())
    assert runtime_identity["calculator_uid"] != expected["calculator_uid"]
    incompatible = Potential(family="ase", model="EMT", device="gpu")
    with pytest.raises(ValueError, match="must match the identified"):
        scan_strain_partition(
            candidate.build(),
            potential=incompatible,
            convention=EnergyConvention(
                "interface_excess_strained_bulk", n_interfaces=2
            ),
            target_metric="gamma_eV_per_A2",
            alphas=(0.5,),
        )
    assert expected["calculator_uid"] == interface.surface_a.material.optimization[
        "calculator"
    ]["calculator_uid"]
    scan = scan_strain_partition(
        interface,
        potential=potential,
        convention=EnergyConvention("interface_excess_strained_bulk", n_interfaces=2),
        target_metric="gamma_eV_per_A2",
        alphas=(0.0, 0.5, 1.0),
    )
    assert scan.status == "completed"
    assert scan.calculator["calculator_uid"] == expected["calculator_uid"]
    for sample in scan.points:
        assert sample.status == "completed"
        assert sample.references.calculator_evidence["calculator_uid"] == expected[
            "calculator_uid"
        ]
        assert all(
            reference.calculator_evidence["calculator_uid"] == expected["calculator_uid"]
            for reference in sample.references.references
        )
        assert sample.interfacial_energy.energy.calculator_evidence[
            "calculator_uid"
        ] == expected["calculator_uid"]
        reference_a = (
            sample.references.reference_a.n_formula_units
            * sample.references.reference_a.energy_eV_per_formula_unit
        )
        reference_b = (
            sample.references.reference_b.n_formula_units
            * sample.references.reference_b.energy_eV_per_formula_unit
        )
        independently_derived_gamma = (
            sample.total_energy_eV - reference_a - reference_b
        ) / (2.0 * sample.area_A2)
        assert sample.interfacial_energy.value_eV_per_A2 == pytest.approx(
            independently_derived_gamma, abs=1e-13
        )


def test_scan_strain_partition_preserves_geometry_and_source(candidate):
    from calm.interface.refinement.scan import scan_strain_partition

    initial = candidate.build(
        settings=BuildSettings(
            alpha=0.5, gap=2.7, periodic_gap=9.0, translation=(0.25, 0.4)
        )
    )
    original_atoms = initial.to_ase()
    original_cell = original_atoms.cell.array.copy()
    original_positions = original_atoms.positions.copy()
    original_id = initial.scientific_id
    result = scan_strain_partition(
        initial,
        calculator=_AlphaEnergy(),
        target_metric="potential_energy_density_eV_per_A2",
        alphas=(1.0, 0.5, 0.0),
    )

    assert result.status == "completed"
    assert tuple(point.alpha for point in result.points) == (0.0, 0.5, 1.0)
    assert tuple(point.alpha for point in result.samples) == (0.0, 0.5, 1.0)
    assert result.best_point.alpha in {0.0, 0.5, 1.0}
    assert result.best_point.objective_value == min(
        point.objective_value for point in result.points
    )
    assert all(point.references is None for point in result.points)
    assert all(point.interfacial_energy is None for point in result.points)
    assert result.settings.resolve_alphas() == (0.0, 0.5, 1.0)
    for point in result.points:
        assert point.status == "completed"
        assert point.total_energy_eV > 0.0
        assert point.objective_value == pytest.approx(
            point.total_energy_eV / point.area_A2
        )
        assert point.objective_units == "eV/angstrom^2"
        assert point.interface.settings.gap == 2.7
        assert point.interface.settings.periodic_gap == 9.0
        assert point.interface.settings.translation == (0.25, 0.4)
        assert point.interface.periodic_gap == initial.periodic_gap
        assert point.scientific_state["alpha"] == point.alpha
        deformation = point.scientific_state["F_A"]
        assert not deformation.flags.writeable
        with pytest.raises(ValueError):
            deformation.setflags(write=True)
        with pytest.raises(ValueError):
            deformation.shape = (9,)
        assert point.scientific_state["F_A"].shape == (3, 3)
        assert point.scientific_state["F_A"].dtype == np.float64
        atoms = point.interface.to_ase()
        np.testing.assert_allclose(atoms.cell.array, point.interface.cell.T)
        common_cell = point.interface.cell
        expected_common = point.scientific_state["F_A"] @ _basis_a(candidate)
        np.testing.assert_allclose(
            expected_common[:, :2], common_cell[:, :2], atol=1e-10, rtol=0
        )
        if point.alpha == 0.0:
            np.testing.assert_allclose(
                point.scientific_state["F_A"], np.eye(3), atol=1e-12
            )
        if point.alpha == 1.0:
            np.testing.assert_allclose(
                point.scientific_state["F_B"], np.eye(3), atol=1e-12
            )
        side_a = atoms.positions[point.interface.side_a_indices]
        side_b = atoms.positions[point.interface.side_b_indices]
        normal = np.cross(atoms.cell.array[0], atoms.cell.array[1])
        normal /= np.linalg.norm(normal)
        measured_gap = float(np.min(side_b @ normal) - np.max(side_a @ normal))
        assert measured_gap == pytest.approx(2.7, abs=1e-10)
        normal_period = abs(float(atoms.cell.array[2] @ normal))
        measured_periodic_gap = normal_period - (
            float(np.max(side_b @ normal)) - float(np.min(side_a @ normal))
        )
        assert measured_periodic_gap == pytest.approx(9.0, abs=1e-10)
        assert measured_periodic_gap == pytest.approx(
            point.interface.periodic_gap, abs=1e-10
        )
        assert np.linalg.norm(atoms.cell.array[2]) == pytest.approx(
            np.linalg.norm(original_cell[2]), abs=1e-10
        )
        assert atoms.numbers.tolist() == original_atoms.numbers.tolist()

    # Each alpha is a compatible common in-plane cell; the recipe is unchanged.
    for point in result.points:
        metadata = point.interface.to_ase().info["calm:interface_construction"]
        np.testing.assert_array_equal(metadata["supercell_a_N_tot"], candidate.supercell_a)
        np.testing.assert_array_equal(metadata["supercell_b_N_tot"], candidate.supercell_b)
        for matrix_name in ("supercell_a_N_tot", "supercell_b_N_tot"):
            assert metadata[matrix_name].shape == (2, 2)
        from calm.interface.pipeline import _rotated_supercell_basis_3d

        basis_a = _rotated_supercell_basis_3d(
            SimpleNamespace(atoms=candidate._matching_slab_a_atoms),
            SimpleNamespace(N_tot=candidate._map_a, R_sup=candidate._rotation_a),
        )
        basis_b = _rotated_supercell_basis_3d(
            SimpleNamespace(atoms=candidate._matching_slab_b_atoms),
            SimpleNamespace(N_tot=candidate._map_b, R_sup=candidate._rotation_b),
        )
        common_a = point.scientific_state["F_A"] @ basis_a
        common_b = point.scientific_state["F_B"] @ basis_b
        np.testing.assert_allclose(common_a[:, :2], common_b[:, :2], atol=1e-10, rtol=0)
        untranslated = candidate.build(
            settings=BuildSettings(
                alpha=point.alpha,
                gap=2.7,
                periodic_gap=9.0,
                translation=(0.0, 0.0),
            )
        )
        shifted = point.interface.to_ase().positions[point.interface.side_b_indices]
        baseline = untranslated.to_ase().positions[untranslated.side_b_indices]
        fractional_shift = (shifted - baseline) @ np.linalg.inv(
            point.interface.to_ase().cell.array
        )
        np.testing.assert_allclose(
            np.mod(fractional_shift[:, :2], 1.0),
            np.broadcast_to((0.25, 0.4), (len(fractional_shift), 2)),
            atol=1e-10,
            rtol=0,
        )
    np.testing.assert_array_equal(initial.to_ase().cell.array, original_cell)
    np.testing.assert_array_equal(initial.to_ase().positions, original_positions)
    assert initial.scientific_id == original_id
    assert result.source_interface is initial
    assert not hasattr(result, "project")


def _basis_a(candidate):
    from calm.interface.pipeline import _rotated_supercell_basis_3d

    return _rotated_supercell_basis_3d(
        SimpleNamespace(atoms=candidate._matching_slab_a_atoms),
        SimpleNamespace(N_tot=candidate._map_a, R_sup=candidate._rotation_a),
    )


def test_gamma_scan_requires_approved_explicit_convention(candidate):
    from calm.interface.refinement.scan import scan_strain_partition

    interface = candidate.build()
    with pytest.raises(ValueError, match="explicit EnergyConvention"):
        scan_strain_partition(
            interface,
            calculator=_AlphaEnergy(),
            target_metric="gamma_eV_per_A2",
            alphas=(0.0, 0.5, 1.0),
        )
    scan = scan_strain_partition(
        interface,
        calculator=_AlphaEnergy(),
        convention=EnergyConvention(
            formula="interface_excess_strained_bulk", n_interfaces=2
        ),
        target_metric="gamma_eV_per_A2",
        alphas=(0.0, 0.5, 1.0),
    )
    assert scan.status == "completed"
    assert scan.best_point is not None
    assert all(point.objective_value is not None for point in scan.points)
    assert all("eV/angstrom^2" in point.objective_units for point in scan.points)
    for point in scan.points:
        assert point.references is not None
        assert point.interfacial_energy is not None
        assert point.references.target_interface_id == point.interface.scientific_id
        assert point.references.convention == scan.convention
        assert point.references.convention.area_source == "authoritative_interface_area"
        assert point.references.compatibility["normalization_area_A2"] == pytest.approx(
            point.area_A2
        )
        assert point.references.compatibility["n_interfaces"] == 2
        assert all(ref.deformation_evidence["state"] == "pre_relaxation" for ref in point.references.references)

    with pytest.raises(ValueError, match="requires an explicit EnergyConvention"):
        scan_strain_partition(
            interface,
            calculator=_AlphaEnergy(),
            target_metric="gamma_eV_per_A2",
            alphas=(0.0, 0.5, 1.0),
        )


def test_gamma_scan_retains_per_sample_reference_and_derived_state(candidate):
    from calm.interface.energy.standalone import derive_interfacial_energy
    from calm.interface.refinement.scan import scan_strain_partition
    from calm.interface.refinement.relaxation import EnergyResult
    from calm.public.inputs.settings import EnergyConvention, EnergySettings

    interface = candidate.build(
        settings=BuildSettings(alpha=0.5, gap=2.4, periodic_gap=2.4, translation=(0.5, 0.5))
    )
    convention = EnergyConvention("interface_excess_strained_bulk", n_interfaces=2)
    scan = scan_strain_partition(
        interface,
        calculator=_AlphaEnergy(),
        convention=convention,
        target_metric="gamma_eV_per_A2",
        alphas=(0.0, 0.5, 1.0),
    )
    assert tuple(p.alpha for p in scan.points) == (0.0, 0.5, 1.0)
    assert scan.best_point is min(scan.points, key=lambda p: (p.objective_value, p.alpha))
    for point in scan.points:
        assert point.interface.gap == 2.4
        assert point.interface.periodic_gap == 2.4
        assert point.interface.translation == (0.5, 0.5)
        assert point.interface.candidate.scientific_id == candidate.scientific_id
        assert point.interfacial_energy is not None
        raw = point.total_energy_eV
        references = point.references
        assert len(references.references) == 2
        assert references.target_interface_id == point.interface.scientific_id
        assert references.compatibility["normalization_area_A2"] == pytest.approx(
            point.interface.area_A2
        )
        oracle_energy = EnergyResult(
            interface=point.interface,
            total_energy_eV=raw,
            settings=EnergySettings(),
            calculator_evidence=dict(scan.calculator),
        )
        oracle = derive_interfacial_energy(oracle_energy, references, convention=convention)
        assert point.objective_value == pytest.approx(oracle.value_eV_per_A2)
        atoms = point.interface.to_ase()
        normal = np.cross(atoms.cell.array[0], atoms.cell.array[1])
        normal /= np.linalg.norm(normal)
        directional_contact_distances = {"positive": [], "negative": []}
        for index_a in point.interface.side_a_indices:
            for index_b in point.interface.side_b_indices:
                vector = atoms.get_distance(index_a, index_b, mic=True, vector=True)
                signed_normal_separation = float(np.dot(vector, normal))
                direction = "positive" if signed_normal_separation >= 0 else "negative"
                directional_contact_distances[direction].append(float(np.linalg.norm(vector)))
        measured_contacts = {
            direction: min(distances)
            for direction, distances in directional_contact_distances.items()
        }
        assert measured_contacts["positive"] == pytest.approx(2.4)
        assert measured_contacts["negative"] == pytest.approx(2.4)


def test_gamma_scan_retains_failed_reference_samples_and_raw_scan_skips_references(candidate):
    from calm.interface.refinement.scan import scan_strain_partition

    class FailReferenceEMT(_AlphaEnergy):
        def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
            if len(atoms) == 4 and len(set(atoms.numbers.tolist())) == 1:
                raise RuntimeError("reference calculation failure")
            super().calculate(atoms, properties, system_changes)

    base = candidate.build()
    failed = scan_strain_partition(
        base,
        calculator=FailReferenceEMT(),
        convention=EnergyConvention("interface_excess_strained_bulk", n_interfaces=2),
        target_metric="gamma_eV_per_A2",
        alphas=(0.0, 0.5, 1.0),
    )
    assert failed.status == "partial"
    assert all(point.status == "failed" for point in failed.points)
    assert all(point.references is None and point.interfacial_energy is None for point in failed.points)

    calls_before = _AlphaEnergy.calls
    raw = scan_strain_partition(
        base,
        calculator=_AlphaEnergy(),
        target_metric="potential_energy_density_eV_per_A2",
        alphas=(0.0, 0.5, 1.0),
    )
    assert raw.status == "completed"
    assert all(point.references is None and point.interfacial_energy is None for point in raw.points)
    assert _AlphaEnergy.calls - calls_before == len(raw.points)


def test_scan_retains_failed_samples_as_partial(candidate):
    from calm.interface.refinement.scan import scan_strain_partition

    class _FailMidpoint(_AlphaEnergy):
        def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
            if atoms.info["calm:interface_construction"]["settings"]["alpha"] == 0.5:
                raise RuntimeError("deliberate midpoint failure")
            super().calculate(atoms, properties, system_changes)

    result = scan_strain_partition(
        candidate.build(),
        calculator=_FailMidpoint(),
        target_metric="potential_energy_density_eV_per_A2",
        alphas=(0.0, 0.5, 1.0),
    )
    assert result.status == "partial"
    assert tuple(point.status for point in result.points) == (
        "completed", "failed", "completed"
    )
    assert result.points[1].objective_value is None
    assert result.points[1].area_A2 == pytest.approx(
        result.points[1].interface.area_A2
    )
    assert result.points[1].scientific_state["alpha"] == 0.5
    assert "deliberate midpoint failure" in result.points[1].failure
    assert result.best_interface is not None


def test_scan_with_no_valid_energy_has_no_best_interface(candidate):
    from calm.interface.refinement.scan import scan_strain_partition

    class _AlwaysFail(_AlphaEnergy):
        def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
            raise RuntimeError("all points fail")

    result = scan_strain_partition(
        candidate.build(),
        calculator=_AlwaysFail(),
        target_metric="potential_energy_density_eV_per_A2",
        alphas=(0.0, 0.5, 1.0),
    )
    assert result.status == "partial"
    assert result.best_point is None
    assert result.best_interface is None
    assert all(point.status == "failed" for point in result.points)


def test_scan_rejects_unknown_or_mismatched_source_calculator(candidate):
    from calm.interface.refinement.scan import scan_strain_partition

    class _UnknownWithUID(Calculator):
        def __init__(self):
            super().__init__()
            self.calm_uid = "test-explicit-uid"

    with pytest.raises(ValueError, match="must match the identified"):
        scan_strain_partition(
            candidate.build(),
            calculator=_UnknownWithUID(),
            target_metric="potential_energy_density_eV_per_A2",
            alphas=(0.5,),
        )

    class _OtherIdentified(_AlphaEnergy):
        def __init__(self):
            super().__init__()
            self.calm_spec = {
                "schema_version": 1,
                "family": "test",
                "model": "different",
                "version": "1",
                "source": "test",
                "device": None,
                "dtype": None,
                "options": {},
            }

    with pytest.raises(ValueError, match="must match the identified"):
        scan_strain_partition(
            candidate.build(),
            calculator=_OtherIdentified(),
            target_metric="potential_energy_density_eV_per_A2",
            alphas=(0.5,),
        )


def test_raw_energy_density_rejects_energy_convention(candidate):
    from calm.interface.refinement.scan import scan_strain_partition
    from calm.public.inputs.settings import EnergyConvention

    with pytest.raises(ValueError, match="rejects convention"):
        scan_strain_partition(
            candidate.build(),
            calculator=_AlphaEnergy(),
            convention=EnergyConvention(
                formula="interface_excess_strained_bulk", n_interfaces=2
            ),
            target_metric="potential_energy_density_eV_per_A2",
            alphas=(0.5,),
        )
