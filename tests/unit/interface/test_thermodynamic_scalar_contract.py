"""Calculator-free arithmetic oracles for the three energy conventions.

These synthetic scalar cases verify signs, explicit interface multiplicity,
normalization units and conversion only. They make no claim about whether any
particular physical interface has the declared multiplicity or compatible
reference states.
"""

from __future__ import annotations

import pytest

from calm.interface.energy.contract import (
    EV_PER_A2_TO_J_PER_M2,
    derive_thermodynamic_quantity,
)


@pytest.mark.parametrize(
    ("formula", "references", "expected_quantity", "expected_numerator"),
    [
        (
            "interface_excess_strained_bulk",
            {
                "bulk_a_eV_per_formula_unit": -2.0,
                "bulk_b_eV_per_formula_unit": -1.0,
                "n_formula_units_a": 2,
                "n_formula_units_b": 1,
            },
            "interface_excess_energy",
            -2.0,  # -7 - (2 * -2) - (1 * -1)
        ),
        (
            "work_of_separation_unrelaxed_surfaces",
            {
                "surface_a_total_energy_eV": -8.0,
                "surface_b_total_energy_eV": -9.0,
            },
            "work_of_separation",
            3.0,  # -8 + -9 - (-20)
        ),
        (
            "work_of_adhesion_relaxed_surfaces",
            {
                "surface_a_total_energy_eV": -9.0,
                "surface_b_total_energy_eV": -10.0,
            },
            "work_of_adhesion",
            1.0,  # -9 + -10 - (-20)
        ),
    ],
)
def test_each_formula_has_independent_sign_and_multiplicity_oracle(
    formula: str,
    references: dict[str, float | int],
    expected_quantity: str,
    expected_numerator: float,
) -> None:
    """Evaluate signed synthetic numerators with area 10 Å² and m=1."""
    n_interfaces = 1
    convention = {"formula": formula, "n_interfaces": n_interfaces}
    quantity, density_eV_per_A2, components = derive_thermodynamic_quantity(
        interface_total_energy_eV=-7.0 if formula == "interface_excess_strained_bulk" else -20.0,
        area_A2=10.0,
        convention=convention,
        references=references,
    )

    independently_expected_density = expected_numerator / (n_interfaces * 10.0)
    assert quantity == expected_quantity
    assert density_eV_per_A2 == pytest.approx(independently_expected_density)
    numerator_field = {
        "interface_excess_strained_bulk": "excess_energy_eV",
        "work_of_separation_unrelaxed_surfaces": "separation_energy_eV",
        "work_of_adhesion_relaxed_surfaces": "adhesion_energy_eV",
    }[formula]
    assert components[numerator_field] == pytest.approx(expected_numerator)
    assert "interface_total_energy_eV" in components


def test_negative_surface_work_is_not_clipped_or_relabelled() -> None:
    for formula, references, expected_quantity, numerator_field, expected_numerator in (
        (
            "work_of_separation_unrelaxed_surfaces",
            {"surface_a_total_energy_eV": -8.0, "surface_b_total_energy_eV": -9.0},
            "work_of_separation",
            "separation_energy_eV",
            -2.0,  # -8 + -9 - (-15)
        ),
        (
            "work_of_adhesion_relaxed_surfaces",
            {"surface_a_total_energy_eV": -9.0, "surface_b_total_energy_eV": -10.0},
            "work_of_adhesion",
            "adhesion_energy_eV",
            -4.0,  # -9 + -10 - (-15)
        ),
    ):
        quantity, density, components = derive_thermodynamic_quantity(
            interface_total_energy_eV=-15.0,
            area_A2=2.0,
            convention={"formula": formula, "n_interfaces": 1},
            references=references,
        )
        assert quantity == expected_quantity
        assert components[numerator_field] == pytest.approx(expected_numerator)
        assert density == pytest.approx(expected_numerator / 2.0)
        assert density < 0.0


def test_explicit_multiplicity_halves_density_and_conversion_uses_approved_factor() -> None:
    reference = {
        "surface_a_total_energy_eV": -8.0,
        "surface_b_total_energy_eV": -9.0,
    }
    densities = [
        derive_thermodynamic_quantity(
            interface_total_energy_eV=-20.0,
            area_A2=10.0,
            convention={
                "formula": "work_of_separation_unrelaxed_surfaces",
                "n_interfaces": multiplicity,
            },
            references=reference,
        )[1]
        for multiplicity in (1, 2)
    ]
    assert densities == pytest.approx([0.3, 0.15])
    assert densities[1] == pytest.approx(densities[0] / 2.0)

    # The reducer reports eV/Å²; conversion is a separate, explicitly checked
    # operation using the established factor, not a hidden scalar-kernel output.
    assert EV_PER_A2_TO_J_PER_M2 == 16.02176634
    assert densities[0] * EV_PER_A2_TO_J_PER_M2 == pytest.approx(4.806529902)


def test_scalar_contract_requires_explicit_multiplicity() -> None:
    with pytest.raises((KeyError, ValueError)):
        derive_thermodynamic_quantity(
            interface_total_energy_eV=-20.0,
            area_A2=10.0,
            convention={"formula": "work_of_separation_unrelaxed_surfaces"},
            references={
                "surface_a_total_energy_eV": -8.0,
                "surface_b_total_energy_eV": -9.0,
            },
        )
    with pytest.raises(ValueError, match="positive integer"):
        derive_thermodynamic_quantity(
            interface_total_energy_eV=-20.0,
            area_A2=10.0,
            convention={
                "formula": "work_of_separation_unrelaxed_surfaces",
                "n_interfaces": 0,
            },
            references={
                "surface_a_total_energy_eV": -8.0,
                "surface_b_total_energy_eV": -9.0,
            },
        )
