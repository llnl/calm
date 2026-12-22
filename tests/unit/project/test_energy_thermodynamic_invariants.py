from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from calm.interface.energy.contract import derive_thermodynamic_quantity


_EXCESS_CONVENTION = {
    "formula": "interface_excess_strained_bulk",
    "quantity": "interface_excess_energy",
    "n_interfaces": 1,
}
_EXCESS_REFERENCES = {
    "bulk_a_eV_per_formula_unit": -1.0,
    "bulk_b_eV_per_formula_unit": -2.0,
    "n_formula_units_a": 1,
    "n_formula_units_b": 1,
}


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("interface_total_energy_eV", float("nan")),
        ("interface_total_energy_eV", float("inf")),
        ("area_A2", float("nan")),
        ("area_A2", float("inf")),
    ],
)
def test_thermodynamic_scalar_contract_rejects_nonfinite_state(field, value):
    kwargs = {
        "interface_total_energy_eV": -4.0,
        "area_A2": 10.0,
        "convention": dict(_EXCESS_CONVENTION),
        "references": dict(_EXCESS_REFERENCES),
    }
    kwargs[field] = value
    with pytest.raises(ValueError, match="finite"):
        derive_thermodynamic_quantity(**kwargs)


@pytest.mark.parametrize("count", [True, 1.5, 0, -1])
def test_thermodynamic_scalar_contract_requires_exact_positive_counts(count):
    convention = dict(_EXCESS_CONVENTION)
    convention["n_interfaces"] = count
    with pytest.raises(ValueError, match="positive integer"):
        derive_thermodynamic_quantity(
            interface_total_energy_eV=-4.0,
            area_A2=10.0,
            convention=convention,
            references=_EXCESS_REFERENCES,
        )


@pytest.mark.parametrize("field", ["n_formula_units_a", "n_formula_units_b"])
def test_thermodynamic_scalar_contract_rejects_fractional_formula_counts(field):
    references = dict(_EXCESS_REFERENCES)
    references[field] = 1.5
    with pytest.raises(ValueError, match="positive integer"):
        derive_thermodynamic_quantity(
            interface_total_energy_eV=-4.0,
            area_A2=10.0,
            convention=_EXCESS_CONVENTION,
            references=references,
        )


def test_thermodynamic_scalar_contract_rejects_overflowed_results():
    maximum = float.fromhex("0x1.fffffffffffffp+1023")
    with pytest.raises(ValueError, match="finite"):
        derive_thermodynamic_quantity(
            interface_total_energy_eV=0.0,
            area_A2=maximum,
            convention={**_EXCESS_CONVENTION, "n_interfaces": 2},
            references=_EXCESS_REFERENCES,
        )
    with pytest.raises(ValueError, match="finite"):
        derive_thermodynamic_quantity(
            interface_total_energy_eV=-1.0,
            area_A2=1.0,
            convention=_EXCESS_CONVENTION,
            references={
                **_EXCESS_REFERENCES,
                "bulk_a_eV_per_formula_unit": maximum,
                "n_formula_units_a": 2,
            },
        )


def test_thermodynamic_scalar_contract_rejects_unrepresentable_integer_products():
    huge_count = 10**10000
    with pytest.raises(ValueError, match="finite"):
        derive_thermodynamic_quantity(
            interface_total_energy_eV=-4.0,
            area_A2=10.0,
            convention={**_EXCESS_CONVENTION, "n_interfaces": huge_count},
            references=_EXCESS_REFERENCES,
        )
    with pytest.raises(ValueError, match="finite"):
        derive_thermodynamic_quantity(
            interface_total_energy_eV=-4.0,
            area_A2=10.0,
            convention=_EXCESS_CONVENTION,
            references={
                **_EXCESS_REFERENCES,
                "n_formula_units_a": huge_count,
            },
        )


def test_thermodynamic_formula_and_quantity_must_agree():
    convention = dict(_EXCESS_CONVENTION)
    convention["quantity"] = "work_of_adhesion"
    with pytest.raises(ValueError, match="does not match"):
        derive_thermodynamic_quantity(
            interface_total_energy_eV=-4.0,
            area_A2=10.0,
            convention=convention,
            references=_EXCESS_REFERENCES,
        )


def test_thermodynamic_contract_rejects_coercive_string_scalars() -> None:
    with pytest.raises(TypeError, match="finite real number"):
        derive_thermodynamic_quantity(
            interface_total_energy_eV="-4.0",  # type: ignore[arg-type]
            area_A2=2.0,
            convention=_EXCESS_CONVENTION,
            references=_EXCESS_REFERENCES,
        )
    with pytest.raises(TypeError, match="Energy formula must be a string"):
        derive_thermodynamic_quantity(
            interface_total_energy_eV=-4.0,
            area_A2=2.0,
            convention={**_EXCESS_CONVENTION, "formula": 1},
            references=_EXCESS_REFERENCES,
        )
    with pytest.raises(TypeError, match="quantity must be a string"):
        derive_thermodynamic_quantity(
            interface_total_energy_eV=-4.0,
            area_A2=2.0,
            convention={**_EXCESS_CONVENTION, "quantity": 1},
            references=_EXCESS_REFERENCES,
        )
