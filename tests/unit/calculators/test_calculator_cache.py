"""Synthetic providers can depend on tags ignored by ASE's default check_state."""

import numpy as np
import pytest
from ase import Atoms
from ase.calculators.calculator import Calculator, all_changes
from ase.calculators.lj import LennardJones
from ase.calculators.singlepoint import SinglePointCalculator

import calm
from calm.calculators.exceptions import CalculatorExecutionError
from tests.unit.interface import test_resource_evidence as analytic

interface = analytic.interface


class TagEnergy(Calculator):
    implemented_properties = ["energy", "forces"]

    def __init__(self):
        super().__init__()
        self.calls = 0
        self.calm_spec = calm.Potential("tag", "sum").to_spec()

    def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
        super().calculate(atoms, properties, system_changes)
        self.calls += 1
        self.results = {
            "energy": float(self.atoms.get_tags().sum()),
            "forces": np.zeros((len(self.atoms), 3)),
        }


def material(tags):
    return calm.Material.from_ase(Atoms(
        "LiON", tags=tags, cell=[3, 5, 6], pbc=True,
        scaled_positions=[(.17, .41, .09), (.72, .34, .43), (.51, .86, .73)],
    ))


def test_tag_only_change_borrows_fresh_cache():
    calc = TagEnergy()
    a, b = material([1, 2, 3]), material([7, 11, 13])
    assert a.single_point(calculator=calc)["properties"]["energy"] == 6
    assert b.single_point(calculator=TagEnergy())["properties"]["energy"] == 31
    assert b.single_point(calculator=calc)["properties"]["energy"] == 31
    assert calc.calls == 2  # keep results between energy and forces on one structure
    assert a.to_ase().calc is None and b.to_ase().calc is None


def test_borrowed_snapshot_cannot_be_recalculated():
    target = material([1, 2, 3])
    atoms = target.to_ase()
    calc = SinglePointCalculator(atoms, energy=917.)
    with pytest.raises(CalculatorExecutionError, match="SinglePointCalculator"):
        target.single_point(calculator=calc, properties=("energy",))
    assert calc.get_potential_energy(atoms) == 917.


@pytest.mark.parametrize("kind", ["interface", "bulk", "surface"])
def test_warm_borrowed_calculator_does_not_change_energy(interface, kind):
    if kind == "interface":
        calc = TagEnergy()
        atoms = interface.to_ase()
    else:
        convention = analytic.BULK if kind == "bulk" else analytic.SURFACE

        def evaluate(calculator):
            return calm.evaluate_reference_energies(
                interface, convention=convention, calculator=calculator,
            ).reference_a

        calc = LennardJones()
        fresh = evaluate(LennardJones())
        atoms = fresh.atoms
    if kind == "interface":
        expected = int(atoms.get_tags().sum())
        atoms.set_tags(atoms.get_tags() + 1)
        atoms.calc = calc
        assert atoms.get_potential_energy() == expected + len(atoms)
        result = calm.evaluate_energy(interface, calculator=calc)
    else:
        # Synthetic stale entry in an otherwise ordinary ASE cache.
        expected = fresh.total_energy_eV
        atoms.calc = calc
        assert atoms.get_potential_energy() == expected
        calc.results["energy"] = expected + 10
        result = evaluate(calc)
    assert result.total_energy_eV == expected


def test_nested_ase_cache_is_invalidated():
    from ase.calculators.mixing import SumCalculator

    child = TagEnergy()
    calc = SumCalculator([SumCalculator([child])])
    a, b = material([1, 2, 3]), material([7, 11, 13])
    assert a.single_point(calculator=calc)["properties"]["energy"] == 6
    assert b.single_point(calculator=calc)["properties"]["energy"] == 31
    assert child.calls == 2


def test_logging_calculator_refreshes_child_and_keeps_log(interface):
    from ase.calculators.loggingcalc import LoggingCalculator
    from ase.calculators.mixing import SumCalculator

    def raw(calc):
        return calm.evaluate_energy(interface, calculator=calc).total_energy_eV

    child = LennardJones(sigma=2.)
    wrapped = LoggingCalculator(child)
    first = raw(wrapped)
    assert first != 0 and raw(wrapped) == pytest.approx(first)
    child.set(epsilon=2.)
    assert raw(wrapped) == pytest.approx(2 * first)
    assert raw(wrapped) == pytest.approx(raw(LennardJones(sigma=2., epsilon=2.)))
    assert sum(wrapped.energy_evals.values()) == 4
    assert wrapped.calculator is child
    frozen = SinglePointCalculator(interface.to_ase(), energy=666.)
    for bad in (LoggingCalculator(frozen), SumCalculator([LoggingCalculator(frozen)])):
        with pytest.raises(CalculatorExecutionError, match="SinglePointCalculator"):
            raw(bad)
    assert frozen.results["energy"] == 666.
