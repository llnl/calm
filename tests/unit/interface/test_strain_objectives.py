"""Public strain scans over a skew, fixed-composition bicrystal."""

import calm
import numpy as np
import pytest
from ase import Atoms
from ase.calculators.calculator import Calculator, all_changes

from calm.calculators.spec import CalculatorSpec


TOTAL = "total_energy_eV"
DENSITY = "potential_energy_density_eV_per_A2"
SYMBOLS = ("Cu", "Ni", "Ag", "Au", "Pd", "Pt", "Al", "Fe")


class AreaEnergy(Calculator):
    """An energy of the in-plane cell with deliberately zero atomic forces."""

    implemented_properties = ["energy", "forces"]

    def __init__(self, offsets=None, mode="area", fail_alphas=()):
        super().__init__()
        self.offsets = {} if offsets is None else offsets
        self.mode = mode
        self.fail_alphas = fail_alphas
        self.calls = 0
        self.calm_spec = CalculatorSpec(
            family="calm-test", model="AreaEnergy", version="1",
            options={
                "offsets_eV": self.offsets, "mode": mode, "fail_alphas": list(fail_alphas),
            },
        )

    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        self.calls += 1
        construction = self.atoms.info.get("calm:interface_construction")
        if construction and construction["settings"]["alpha"] in self.fail_alphas:
            raise calm.CalculationError("failed audit alpha")
        area = np.linalg.norm(np.cross(*self.atoms.cell[:2]))
        if self.mode == "equal_area":
            energy = -100 + max(np.linalg.norm(self.atoms.cell[:2], axis=1))
        elif self.mode == "tie":
            energy = -100.0
        else:
            energy = -50 - 1.25 * area
        self.results = dict(
            energy=float(energy + sum(self.offsets.get(s, 0.0) for s in self.atoms.symbols)),
            forces=np.zeros((len(self.atoms), 3)),
        )


def build(*, equal_area=False, **controls):
    cells = [
        [[8.0, 0, 0], [0.8, 5, 0], [0, 0, 12]],
        [[8.8, 0, 0], [-0.4, 5 / 1.1 if equal_area else 5, 0], [0, 0, 12]],
    ]
    positions = [[.10, .13, .09], [.34, .20, .27], [.28, .48, .58], [.76, .61, .81]]
    surfaces = []
    for symbols, cell in zip((SYMBOLS[:4], SYMBOLS[4:]), cells, strict=True):
        atoms = Atoms(symbols, scaled_positions=positions, cell=cell, pbc=True)
        material = calm.optimize_bulk(
            atoms, calculator=AreaEnergy(**controls), relax_cell=False, steps=1,
        ).require_converged()
        transform = material.standardization["transformation_matrix_input_from_standardized"]
        normal = tuple(map(int, np.rint(np.linalg.solve(np.asarray(transform).T, [0, 0, 1]))))
        surfaces.append(calm.generate_surfaces(material, miller=normal, layers=1).one(
            termination_top=symbols[-1],
        ))
    result = calm.search_interfaces(
        *surfaces, max_supercell_index=1, max_atoms=8, max_principal_strain=0.24,
        max_candidates=100, surface_symmetry_mode="identity_only",
    )
    assert result.complete
    identity = np.eye(2, dtype=int)
    candidate = next(
        c for c in result if np.array_equal(c.supercell_a, identity) and np.array_equal(c.supercell_b, identity)
    )
    return candidate.build(gap=2.1, periodic_gap=2.3, translation=(.23, .38))


def scan(source, metric, alphas=(1., 0.), **controls):
    calculator = AreaEnergy(**controls)
    samples = calm.scan_strain_partition(source, calculator=calculator, target_metric=metric, alphas=alphas)
    assert calculator.calls == len(alphas)
    return samples


def test_total_energy_preserves_rank_under_constant_and_species_offsets():
    offsets = [{}, dict.fromkeys(SYMBOLS, 12.5), {"Cu": 30, "Ni": -14, "Ag": 55, "Au": 29}]
    original = None
    for index, shift in enumerate(offsets):
        source = build(offsets=shift)
        raw = scan(source, DENSITY, offsets=shift)
        total = scan(source, TOTAL, offsets=shift)
        assert raw.best_point.alpha == (0.0 if index == 0 else 1.0)
        assert total.settings.target_metric == TOTAL and total.best_point.alpha == 1.0
        assert total.require_best_interface() is total.best_point.interface
        assert [p.area_A2 for p in total.points] == pytest.approx([40., 44.], abs=1e-10)
        expected = np.array([-100., -105.]) + (100. if index else 0.)
        assert [p.objective_value for p in total.points] == pytest.approx(expected, abs=1e-10)
        assert all(p.objective_units == "eV" and p.total_energy_eV == p.objective_value for p in total.points)
        assert all(p.interface.candidate.occurrence_id == source.candidate.occurrence_id for p in total.points)
        if original is None:
            original = total
        for first, old, new in zip(original.points, raw.points, total.points, strict=True):
            assert old.interface.scientific_id == new.interface.scientific_id
            base, current = first.interface.to_ase(), new.interface.to_ase()
            np.testing.assert_array_equal(current.numbers, base.numbers)
            np.testing.assert_array_equal(current.positions, base.positions)
            np.testing.assert_array_equal(current.cell, base.cell)
            assert new.interface.settings.gap == 2.1
            assert new.interface.settings.periodic_gap == 2.3
            assert new.interface.translation == (.23, .38)
    incompatible = AreaEnergy(offsets=offsets[1])
    with pytest.raises(ValueError, match="must match the identified calculator"):
        calm.scan_strain_partition(build(), calculator=incompatible, target_metric=TOTAL)
    assert incompatible.calls == 0
    with pytest.raises(ValueError, match="rejects convention"):
        calm.scan_strain_partition(
            build(), calculator=AreaEnergy(), target_metric=TOTAL,
            convention=calm.EnergyConvention("interface_excess_strained_bulk", n_interfaces=2),
        )


def test_total_energy_exact_tie_and_equal_area_control():
    tied = scan(build(mode="tie"), TOTAL, mode="tie")
    assert [point.objective_value for point in tied.points] == [-100., -100.]
    assert tied.best_point.alpha == 0.
    for offsets in ({}, dict.fromkeys(SYMBOLS, 12.5)):
        source = build(mode="equal_area", offsets=offsets, equal_area=True)
        for metric in (TOTAL, DENSITY):
            result = scan(source, metric, mode="equal_area", offsets=offsets)
            assert [point.area_A2 for point in result.points] == pytest.approx([40., 40.], abs=1e-10)
            assert result.best_point.alpha == 0.


@pytest.mark.parametrize("alphas", [(0.5,), (0.0, 0.5, 1.0)])
def test_total_energy_failed_samples_are_retained_without_scores(alphas):
    fault = {"fail_alphas": (0.5,)}
    result = scan(build(**fault), TOTAL, alphas=alphas, **fault)
    assert result.status == "partial"
    for point in result.samples:
        if point.alpha == 0.5:
            assert point.status == "failed" and "failed audit alpha" in point.failure
            assert point.total_energy_eV is point.objective_value is point.objective_units is None
        else:
            assert point.status == "completed" and point.objective_units == "eV"
    assert (result.best_point is None) == (len(alphas) == 1)
    with pytest.raises(calm.UnsupportedOperationError, match="Strain scan partial"):
        result.require_best_interface()
