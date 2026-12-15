from types import SimpleNamespace

import pytest

from calm.interface.refinement.contract import select_strain_point, stable_registry_seed
from calm.public.inputs.settings import RegistrySettings, StrainPartitionSettings


def test_selection_uses_exact_requested_strain_objective():
    points = [
        {
            "alpha": 0.0,
            "gamma_eV_per_A2": 1.0,
            "potential_energy_density_eV_per_A2": 0.1,
        },
        {
            "alpha": 1.0,
            "gamma_eV_per_A2": 0.2,
            "potential_energy_density_eV_per_A2": 0.9,
        },
    ]
    assert select_strain_point(points, "gamma_eV_per_A2")["alpha"] == 1.0
    assert (
        select_strain_point(points, "potential_energy_density_eV_per_A2")["alpha"]
        == 0.0
    )


def test_strain_point_ties_choose_the_smallest_finite_alpha():
    points = [
        {"alpha": 0.75, "gamma_eV_per_A2": 0.2},
        {"alpha": 0.25, "gamma_eV_per_A2": 0.2},
    ]
    assert select_strain_point(points, "gamma_eV_per_A2")["alpha"] == 0.25


def test_registry_seed_is_stable_target_specific_and_user_controlled():
    assert stable_registry_seed("run:1:iface:1", None) == stable_registry_seed(
        "run:1:iface:1", None
    )
    assert stable_registry_seed("run:1:iface:1", 7) != stable_registry_seed(
        "run:1:iface:2", 7
    )
    assert stable_registry_seed("run:1:iface:1", 7) != stable_registry_seed(
        "run:1:iface:1", 8
    )


def test_registry_seed_rejects_inexact_or_negative_values():
    with pytest.raises(TypeError, match="requested_seed must be an integer"):
        stable_registry_seed("run:1:iface:1", 1.5)
    with pytest.raises(ValueError, match="requested_seed must be non-negative"):
        stable_registry_seed("run:1:iface:1", -1)


def test_refinement_contract_rejects_coercive_scientific_values() -> None:
    from calm.interface.refinement.contract import (
        canonical_alpha_grid,
        canonical_strain_metric,
    )

    with pytest.raises(TypeError, match="target_metric"):
        canonical_strain_metric(1)  # type: ignore[arg-type]
    for value in (True, "0.5"):
        with pytest.raises(TypeError, match="alpha values must be real numbers"):
            canonical_alpha_grid((value,))  # type: ignore[arg-type]

    with pytest.raises(TypeError, match="metric .* must be a real number"):
        select_strain_point(
            [{"alpha": 0.5, "gamma_eV_per_A2": "0.1"}],
            "gamma_eV_per_A2",
        )
    with pytest.raises(TypeError, match="alpha must be a real number"):
        select_strain_point(
            [{"alpha": "0.5", "gamma_eV_per_A2": 0.1}],
            "gamma_eV_per_A2",
        )
    with pytest.raises(TypeError, match="seed base"):
        stable_registry_seed(1, None)  # type: ignore[arg-type]
