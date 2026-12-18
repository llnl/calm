"""Independent force, stress and malformed-output controls."""

from __future__ import annotations

import numpy as np
import pytest
from ase import Atoms
from ase.calculators.calculator import Calculator, all_changes
from ase.constraints import FixAtoms

import calm
from calm.calculators.exceptions import CalculatorExecutionError


@pytest.fixture(scope="module")
def atoms():
    return Atoms("LiON", cell=[3, 5, 6], pbc=True, positions=[
        [.51, 2.05, .54], [2.16, 1.70, 2.58], [1.53, 4.30, 4.38],
    ])


class Response(Calculator):
    def __init__(self, **values):
        super().__init__()
        self.values = values
        self.implemented_properties = list(values)

    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        self.results.update(self.values)


@pytest.mark.parametrize("name,bad", [
    ("energy", np.nan), ("energy", np.inf), ("energy", True),
    ("energy", np.ones(1)), ("energy", "1.23"),
    ("forces", np.full((3, 3), np.nan)), ("forces", np.ones((1, 3))),
    ("forces", np.ma.array(np.ones((3, 3)), mask=np.eye(3, dtype=bool))),
    ("forces", np.zeros((3, 2))), ("stress", np.full(6, np.inf)),
    ("stress", np.ones((3, 3), dtype=bool)),
    ("stress", np.full((3, 3), np.nan)), ("stress", np.ones(3)),
])
def test_invalid_requested_output_fails(atoms, name, bad):
    with pytest.raises(CalculatorExecutionError, match=name):
        calm.Material.from_ase(atoms).single_point(
            calculator=Response(**{name: bad}), properties=(name,),
        )


def test_only_requested_properties_are_required(atoms):
    material = calm.Material.from_ase(atoms)
    provider = Response(energy=np.float64(2))
    assert material.single_point(calculator=provider, properties=("energy",))["properties"] == {"energy": 2}
    with pytest.raises(CalculatorExecutionError, match="energy"):
        material.single_point(calculator=Response(forces=np.zeros((3, 3))), properties=("energy",))
    for missing in ("forces", "stress"):
        with pytest.raises(CalculatorExecutionError, match=missing):
            material.single_point(calculator=provider, properties=(missing,))


def test_fixed_atom_does_not_hide_invalid_raw_force(atoms):
    constrained = atoms.copy()
    constrained.set_constraint(FixAtoms([0]))
    material = calm.Material.from_ase(constrained)
    bad = np.ones((3, 3))
    bad[0] = np.nan
    with pytest.raises(CalculatorExecutionError, match="forces"):
        material.single_point(calculator=Response(forces=bad), properties=("forces",))
    raw = np.ones((3, 3))
    result = material.single_point(calculator=Response(forces=raw), properties=("forces",))
    np.testing.assert_array_equal(result["properties"]["forces"], [[0]*3, [1]*3, [1]*3])
    np.testing.assert_array_equal(raw, np.ones((3, 3)))


@pytest.mark.parametrize("matrix", [False, True])
def test_energy_derivatives_and_ase_stress_order(atoms, matrix):
    positions = atoms.positions
    cell = atoms.cell.array
    u = np.array([1., 2., 3.]) @ cell
    tensor = (positions.T @ positions + np.outer(u, u)) / atoms.get_volume()
    stress = tensor if matrix else tensor[[0, 1, 2, 1, 0, 0], [0, 1, 2, 2, 2, 1]]

    def energy(x, rows):
        vector = rows[0] + 2 * rows[1] + 3 * rows[2]
        return (np.sum(x**2) + vector @ vector) / 2

    response = Response(energy=energy(positions, cell), forces=-positions, stress=stress)
    result = calm.Material.from_ase(atoms).single_point(
        calculator=response, properties=("energy", "forces", "stress"),
    )
    assert result["units"] == {"energy": "eV", "forces": "eV/angstrom", "stress": "eV/angstrom^3"}
    values = result["properties"]
    h = 1e-5
    for i, j in np.ndindex(positions.shape):
        delta = np.zeros_like(positions)
        delta[i, j] = h
        force = (energy(positions-delta, cell) - energy(positions+delta, cell)) / (2*h)
        assert values["forces"][i, j] == pytest.approx(force, abs=1e-8)
    expected = []
    for i, j in [(0, 0), (1, 1), (2, 2), (1, 2), (0, 2), (0, 1)]:
        delta = np.zeros((3, 3))
        delta[i, j] = h
        plus, minus = np.eye(3) + delta, np.eye(3) - delta
        derivative = energy(positions @ plus, cell @ plus) - energy(positions @ minus, cell @ minus)
        expected.append(derivative / (2*h*90))
    np.testing.assert_allclose(values["stress"], expected, atol=1e-8, rtol=0)

def test_integer_tensor_is_promoted_before_shear_averaging(atoms):
    stress = np.zeros((3, 3), dtype=np.int8)
    stress[1, 2] = stress[2, 1] = 100
    result = calm.Material.from_ase(atoms).single_point(
        calculator=Response(stress=stress), properties=("stress",),
    )
    np.testing.assert_array_equal(result["properties"]["stress"], [0, 0, 0, 100, 0, 0])
