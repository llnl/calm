from __future__ import annotations

import copy
import math
import sys
import types

import numpy as np
import pytest

from calm.project.domain.contracts.relaxation import (
    FIXED_CELL_PROTOCOL,
    INTERFACE_CELL_MASK,
    INTERFACE_CELL_PROTOCOL,
    PERSISTED_CELL_FACTOR_MODE,
    PERSISTED_CELL_FILTER,
    PERSISTED_OPTIMIZER,
    canonical_optimizer_name,
    canonical_relaxation_controls,
    validate_relaxation_result,
    validate_relaxed_structure_transition,
)


def _structure() -> dict[str, object]:
    return {
        "positions": [[0.0, 0.0, 0.0], [1.0, 1.0, 1.0]],
        "cell": [[2.0, 0.0, 0.0], [0.0, 2.0, 0.0], [0.0, 0.0, 8.0]],
        "numbers": [13, 29],
        "pbc": [True, True, True],
    }


def test_persisted_controls_define_fixed_and_interface_cell_spaces() -> None:
    fixed = canonical_relaxation_controls(
        protocol=FIXED_CELL_PROTOCOL,
        convergence={"force_tol": 0.03},
        max_steps=40,
        relax_cell=False,
    )
    assert fixed.optimizer == PERSISTED_OPTIMIZER
    assert fixed.cell_filter is None
    assert fixed.cell_mask is None

    cell = canonical_relaxation_controls(
        protocol=INTERFACE_CELL_PROTOCOL,
        convergence={"force_tol": 0.02},
        max_steps=50,
        relax_cell=True,
    )
    assert cell.optimizer == PERSISTED_OPTIMIZER
    assert cell.cell_filter == PERSISTED_CELL_FILTER
    assert cell.cell_mask == INTERFACE_CELL_MASK
    assert PERSISTED_CELL_FACTOR_MODE == "n_atoms"


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        ({"protocol": FIXED_CELL_PROTOCOL, "max_steps": 2.0}, TypeError),
        ({"protocol": FIXED_CELL_PROTOCOL, "max_steps": True}, TypeError),
        (
            {
                "protocol": FIXED_CELL_PROTOCOL,
                "convergence": {"force_tol": math.nan},
            },
            ValueError,
        ),
        (
            {
                "protocol": FIXED_CELL_PROTOCOL,
                "convergence": {"stress_tol": 0.1},
            },
            ValueError,
        ),
        ({"protocol": INTERFACE_CELL_PROTOCOL, "relax_cell": False}, ValueError),
        ({"protocol": FIXED_CELL_PROTOCOL, "relax_cell": 1}, TypeError),
    ],
)
def test_persisted_controls_reject_coercive_or_inert_values(
    kwargs: dict[str, object],
    error: type[Exception],
) -> None:
    values = {
        "protocol": FIXED_CELL_PROTOCOL,
        "convergence": {"force_tol": 0.05},
        "max_steps": 10,
        "relax_cell": False,
    }
    values.update(kwargs)
    with pytest.raises(error):
        canonical_relaxation_controls(**values)


def test_optimizer_names_are_exact_and_supported() -> None:
    for name in ("BFGS", "LBFGS", "FIRE"):
        assert canonical_optimizer_name(name) == name

    for retired in ("bfgs", "L-BFGS", "fire", " LBFGS ", "unknown"):
        with pytest.raises(ValueError):
            canonical_optimizer_name(retired)


def test_fixed_cell_transition_preserves_cell_species_and_pbc() -> None:
    initial = _structure()
    final_positions = np.asarray(initial["positions"], dtype=float)
    final_positions[1, 0] += 0.1
    result = validate_relaxed_structure_transition(
        initial_positions=initial["positions"],
        final_positions=final_positions,
        initial_cell=initial["cell"],
        final_cell=initial["cell"],
        initial_numbers=initial["numbers"],
        final_numbers=initial["numbers"],
        initial_pbc=initial["pbc"],
        final_pbc=initial["pbc"],
        cell_mode="fixed",
    )
    assert result["max_cartesian_displacement_A"] == pytest.approx(0.1)
    assert result["cell_change_frobenius_A"] == 0.0

    changed = np.asarray(initial["cell"], dtype=float)
    changed[0, 0] += 0.1
    with pytest.raises(ValueError, match="changed the simulation cell"):
        validate_relaxed_structure_transition(
            initial_positions=initial["positions"],
            final_positions=initial["positions"],
            initial_cell=initial["cell"],
            final_cell=changed,
            initial_numbers=initial["numbers"],
            final_numbers=initial["numbers"],
            initial_pbc=initial["pbc"],
            final_pbc=initial["pbc"],
            cell_mode="fixed",
        )


def test_fixed_cell_transition_allows_nonperiodic_zero_cell() -> None:
    result = validate_relaxed_structure_transition(
        initial_positions=[[0.0, 0.0, 0.0]],
        final_positions=[[0.1, 0.0, 0.0]],
        initial_cell=np.zeros((3, 3)),
        final_cell=np.zeros((3, 3)),
        initial_numbers=[1],
        final_numbers=[1],
        initial_pbc=[False, False, False],
        final_pbc=[False, False, False],
        cell_mode="fixed",
    )

    assert result["initial_volume_A3"] == 0.0
    assert result["final_volume_A3"] == 0.0
    assert result["max_cartesian_displacement_A"] == pytest.approx(0.1)


def test_fixed_cell_transition_rejects_periodic_zero_cell() -> None:
    with pytest.raises(ValueError, match="right-handed and nonsingular"):
        validate_relaxed_structure_transition(
            initial_positions=[[0.0, 0.0, 0.0]],
            final_positions=[[0.0, 0.0, 0.0]],
            initial_cell=np.zeros((3, 3)),
            final_cell=np.zeros((3, 3)),
            initial_numbers=[1],
            final_numbers=[1],
            initial_pbc=[True, True, True],
            final_pbc=[True, True, True],
            cell_mode="fixed",
        )


def test_interface_cell_transition_allows_only_in_plane_cell_change() -> None:
    initial = _structure()
    allowed = np.asarray(initial["cell"], dtype=float)
    allowed[0, 0] *= 1.01
    allowed[1, 1] *= 0.99
    allowed[1, 0] += 0.05
    result = validate_relaxed_structure_transition(
        initial_positions=initial["positions"],
        final_positions=initial["positions"],
        initial_cell=initial["cell"],
        final_cell=allowed,
        initial_numbers=initial["numbers"],
        final_numbers=initial["numbers"],
        initial_pbc=initial["pbc"],
        final_pbc=initial["pbc"],
        cell_mode="interface_in_plane",
    )
    assert result["cell_change_frobenius_A"] > 0.0

    changed_normal = allowed.copy()
    changed_normal[2, 2] += 0.1
    with pytest.raises(ValueError, match="interface-normal cell vector"):
        validate_relaxed_structure_transition(
            initial_positions=initial["positions"],
            final_positions=initial["positions"],
            initial_cell=initial["cell"],
            final_cell=changed_normal,
            initial_numbers=initial["numbers"],
            final_numbers=initial["numbers"],
            initial_pbc=initial["pbc"],
            final_pbc=initial["pbc"],
            cell_mode="interface_in_plane",
        )

    coupled = allowed.copy()
    coupled[0, 2] = 0.2
    with pytest.raises(ValueError, match="out-of-plane coupling"):
        validate_relaxed_structure_transition(
            initial_positions=initial["positions"],
            final_positions=initial["positions"],
            initial_cell=initial["cell"],
            final_cell=coupled,
            initial_numbers=initial["numbers"],
            final_numbers=initial["numbers"],
            initial_pbc=initial["pbc"],
            final_pbc=initial["pbc"],
            cell_mode="interface_in_plane",
        )


def test_transition_rejects_empty_species_reordering_and_pbc_change() -> None:
    initial = _structure()
    with pytest.raises(ValueError, match="at least one atom"):
        validate_relaxed_structure_transition(
            initial_positions=[],
            final_positions=[],
            initial_cell=initial["cell"],
            final_cell=initial["cell"],
            initial_numbers=[],
            final_numbers=[],
            initial_pbc=initial["pbc"],
            final_pbc=initial["pbc"],
            cell_mode="fixed",
        )
    with pytest.raises(ValueError, match="species order"):
        validate_relaxed_structure_transition(
            initial_positions=initial["positions"],
            final_positions=initial["positions"],
            initial_cell=initial["cell"],
            final_cell=initial["cell"],
            initial_numbers=initial["numbers"],
            final_numbers=[29, 13],
            initial_pbc=initial["pbc"],
            final_pbc=initial["pbc"],
            cell_mode="fixed",
        )
    with pytest.raises(ValueError, match="periodic-boundary flags"):
        validate_relaxed_structure_transition(
            initial_positions=initial["positions"],
            final_positions=initial["positions"],
            initial_cell=initial["cell"],
            final_cell=initial["cell"],
            initial_numbers=initial["numbers"],
            final_numbers=initial["numbers"],
            initial_pbc=initial["pbc"],
            final_pbc=[True, True, False],
            cell_mode="fixed",
        )


def test_convergence_is_certified_from_recomputed_optimizer_residual() -> None:
    certificate = validate_relaxation_result(
        final_energy_eV=-3.0,
        n_steps=4,
        max_steps=5,
        converged=False,
        max_atomic_force_eV_per_A=0.02,
        max_optimizer_residual=0.02,
        force_tolerance_eV_per_A=0.03,
    )
    assert certificate["converged"] is True
    assert certificate["optimizer_reported_converged"] is False
    assert certificate["termination_reason"] == (
        "residual_satisfied_after_optimizer_stop"
    )

    nonconverged = validate_relaxation_result(
        final_energy_eV=-3.0,
        n_steps=5,
        max_steps=5,
        converged=False,
        max_atomic_force_eV_per_A=0.04,
        max_optimizer_residual=0.04,
        force_tolerance_eV_per_A=0.03,
    )
    assert nonconverged["converged"] is False
    assert nonconverged["residual_satisfied"] is False

    with pytest.raises(ValueError, match="reported convergence"):
        validate_relaxation_result(
            final_energy_eV=-3.0,
            n_steps=5,
            max_steps=5,
            converged=True,
            max_atomic_force_eV_per_A=0.04,
            max_optimizer_residual=0.04,
            force_tolerance_eV_per_A=0.03,
        )


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("final_energy_eV", math.nan, ValueError),
        ("n_steps", 1.0, TypeError),
        ("n_steps", 6, ValueError),
        ("max_atomic_force_eV_per_A", math.inf, ValueError),
        ("max_optimizer_residual", -1.0, ValueError),
    ],
)
def test_convergence_certificate_rejects_invalid_state(
    field: str,
    value: object,
    error: type[Exception],
) -> None:
    kwargs = {
        "final_energy_eV": -1.0,
        "n_steps": 1,
        "max_steps": 5,
        "converged": True,
        "max_atomic_force_eV_per_A": 0.01,
        "max_optimizer_residual": 0.01,
        "force_tolerance_eV_per_A": 0.03,
    }
    kwargs[field] = value
    with pytest.raises(error):
        validate_relaxation_result(**kwargs)


def test_persisted_relaxation_protocol_rejects_legacy_or_normalized_tokens() -> None:
    common = {
        "convergence": {"force_tol": 0.05},
        "max_steps": 10,
        "relax_cell": False,
    }
    with pytest.raises(ValueError, match="expected 'ionic_positions_v1'"):
        canonical_relaxation_controls(protocol="dft_ionic_v1", **common)
    with pytest.raises(ValueError, match="surrounding whitespace"):
        canonical_relaxation_controls(protocol=" ionic_positions_v1", **common)
