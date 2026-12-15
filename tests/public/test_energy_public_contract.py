from __future__ import annotations

import inspect
from dataclasses import fields

import calm
import pytest
from calm.interface.energy.contract import derive_thermodynamic_quantity
from energy_result_fixtures import raw_energy_payload, thermodynamic_payload

from calm.public.inputs.settings import (
    EnergyConvention,
    EnergySettings,
    ReferenceEnergySettings,
)


def test_energy_settings_are_explicit_and_top_level() -> None:
    assert calm.EnergySettings is EnergySettings
    assert calm.EnergyConvention is EnergyConvention
    assert calm.ReferenceEnergySettings is ReferenceEnergySettings
    assert {field.name for field in fields(EnergySettings)} == {"mode"}
    assert {field.name for field in fields(EnergyConvention)} == {
        "formula",
        "n_interfaces",
        "area_source",
    }
    assert EnergyConvention(
        formula="interface_excess_strained_bulk",
        n_interfaces=1,
    ).area_source == "authoritative_interface_area"
    assert EnergySettings().to_stage_kwargs() == {
        "calculation": {"mode": "single_point"},
    }


def test_energy_settings_and_conventions_reject_ambiguous_or_unsupported_values() -> None:
    try:
        EnergySettings(mode="relax").validate()
    except ValueError:
        pass
    else:  # pragma: no cover
        raise AssertionError("unsupported energy mode was accepted")

    for convention in (
        EnergyConvention(formula="generic_interface_energy", n_interfaces=1),
        EnergyConvention(formula="interface_excess_strained_bulk", n_interfaces=0),
        EnergyConvention(
            formula="interface_excess_strained_bulk",
            n_interfaces=1,
            area_source="guessed",
        ),
    ):
        try:
            convention.validate()
        except ValueError:
            pass
        else:  # pragma: no cover
            raise AssertionError(f"invalid convention was accepted: {convention!r}")


def test_reference_settings_are_formula_specific() -> None:
    excess = EnergyConvention(
        formula="interface_excess_strained_bulk",
        n_interfaces=2,
    )
    refs = ReferenceEnergySettings(
        bulk_a_eV_per_formula_unit=-1.0,
        bulk_b_eV_per_formula_unit=-2.0,
        n_formula_units_a=2,
        n_formula_units_b=1,
    )
    refs.validate_for(excess)

    try:
        ReferenceEnergySettings(
            surface_a_total_energy_eV=-1.0,
            surface_b_total_energy_eV=-2.0,
        ).validate_for(excess)
    except ValueError:
        pass
    else:  # pragma: no cover
        raise AssertionError("surface references were accepted for bulk subtraction")


def test_explicit_thermodynamic_formulas() -> None:
    quantity, value, components = derive_thermodynamic_quantity(
        interface_total_energy_eV=-7.0,
        area_A2=10.0,
        convention={
            "formula": "interface_excess_strained_bulk",
            "n_interfaces": 2,
        },
        references={
            "bulk_a_eV_per_formula_unit": -2.0,
            "bulk_b_eV_per_formula_unit": -1.0,
            "n_formula_units_a": 2,
            "n_formula_units_b": 1,
        },
    )
    assert quantity == "interface_excess_energy"
    assert value == -0.1
    assert components["reference_total_eV"] == -5.0

    quantity, value, _ = derive_thermodynamic_quantity(
        interface_total_energy_eV=-12.0,
        area_A2=5.0,
        convention={
            "formula": "work_of_separation_unrelaxed_surfaces",
            "n_interfaces": 1,
        },
        references={
            "surface_a_total_energy_eV": -5.0,
            "surface_b_total_energy_eV": -4.0,
        },
    )
    assert quantity == "work_of_separation"
    assert value == 0.6


def test_energy_numeric_inputs_must_be_finite_and_integral() -> None:
    invalid_conventions = [
        EnergyConvention(
            formula="interface_excess_strained_bulk",
            n_interfaces=1.5,  # type: ignore[arg-type]
        ),
        EnergyConvention(
            formula="interface_excess_strained_bulk",
            n_interfaces=True,  # type: ignore[arg-type]
        ),
    ]
    for convention in invalid_conventions:
        try:
            convention.validate()
        except ValueError:
            pass
        else:  # pragma: no cover
            raise AssertionError("non-integral interface count was accepted")

    excess = EnergyConvention(
        formula="interface_excess_strained_bulk",
        n_interfaces=1,
    )
    for references in (
        ReferenceEnergySettings(
            bulk_a_eV_per_formula_unit=float("nan"),
            bulk_b_eV_per_formula_unit=-2.0,
            n_formula_units_a=1,
            n_formula_units_b=1,
        ),
        ReferenceEnergySettings(
            bulk_a_eV_per_formula_unit=-1.0,
            bulk_b_eV_per_formula_unit=-2.0,
            n_formula_units_a=1.5,  # type: ignore[arg-type]
            n_formula_units_b=1,
        ),
    ):
        try:
            references.validate_for(excess)
        except ValueError:
            pass
        else:  # pragma: no cover
            raise AssertionError("invalid reference normalization was accepted")
