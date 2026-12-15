from __future__ import annotations

import inspect
import json
from pathlib import Path

import pytest

from calm.interface.energy.contract import UnsupportedReferenceWorkflowError
from calm.public.errors import (
    UnsupportedReferenceWorkflowError as PublicUnsupportedReferenceWorkflowError,
)
from calm.public.inputs.settings import EnergyConvention, ReferenceEnergyCapability


ROOT = Path(__file__).resolve().parents[2]


def _convention(formula: str) -> EnergyConvention:
    return EnergyConvention(formula=formula, n_interfaces=2)


def test_reference_capability_contract_is_formula_specific() -> None:
    excess = _convention("interface_excess_strained_bulk").reference_capability()
    assert isinstance(excess, ReferenceEnergyCapability)
    assert excess.calculated_references_supported
    assert not excess.manual_references_required
    assert excess.reference_kinds == ("strained_bulk_a", "strained_bulk_b")
    assert "n_formula_units_a" in excess.manual_reference_fields
    assert any("non-stoichiometric" in value for value in excess.limitations)

    separation = _convention(
        "work_of_separation_unrelaxed_surfaces"
    ).reference_capability()
    assert separation.calculated_references_supported
    assert separation.reference_kinds == (
        "isolated_surface_a",
        "isolated_surface_b",
    )
    assert any("unrelaxed" in value for value in separation.limitations)

    adhesion = _convention(
        "work_of_adhesion_relaxed_surfaces"
    ).reference_capability()
    assert adhesion.calculated_references_supported
    assert not adhesion.manual_references_required
    assert adhesion.reference_kinds == (
        "relaxed_surface_a",
        "relaxed_surface_b",
    )
    assert adhesion.manual_reference_fields == (
        "surface_a_total_energy_eV",
        "surface_b_total_energy_eV",
    )
    assert "first-class calculated references" in adhesion.summary()


def test_relaxed_adhesion_formula_is_first_class() -> None:
    assert PublicUnsupportedReferenceWorkflowError is UnsupportedReferenceWorkflowError
    capability = _convention(
        "work_of_adhesion_relaxed_surfaces"
    ).reference_capability()
    capability.raise_for_calculated_references()
    assert capability.reference_kinds == (
        "relaxed_surface_a",
        "relaxed_surface_b",
    )
