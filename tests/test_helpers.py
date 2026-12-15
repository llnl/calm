"""Shared scientific fixtures for matching and refinement validation."""

from typing import Any


def coupled_pair_metadata(supercell_a, supercell_b):
    """Return exact coupled identity/provenance for primitive test recipes."""
    import numpy as np

    from calm.interface.model import MatchSourceProvenance2D, PairIdentity2D

    n_a = np.asarray(supercell_a.N_tot, dtype=int)
    n_b = np.asarray(supercell_b.N_tot, dtype=int)
    pair = np.vstack([n_a, n_b])
    index_pair = (
        abs(int(round(np.linalg.det(n_a)))),
        abs(int(round(np.linalg.det(n_b)))),
    )
    identity = PairIdentity2D(
        key_version=1,
        primitive_pair_key=tuple(int(value) for value in pair.ravel()),
        pair_symmetry_policy="full",
        correspondence_orientation="proper",
        material_exchange_identified=False,
    )
    provenance = MatchSourceProvenance2D(
        source_count=1,
        minimum_source_indices=index_pair,
        source_index_pairs=(index_pair,),
        repeat_indices=(1,),
        representative_source_H_A=n_a,
        representative_source_H_B=n_b,
        representative_source_N_A=n_a,
        representative_source_N_B=n_b,
        representative_correspondence_U_B=np.eye(2, dtype=int),
        representative_source_pair_matrix=pair,
        representative_source_right_factor=np.eye(2, dtype=int),
    )
    return identity, provenance
def make_current_strain_result_payload(
    *,
    alpha: float = 0.25,
    value: float = 0.1,
    metric: str = "potential_energy_density_eV_per_A2",
) -> dict[str, Any]:
    """Return one dependency-light exact-current strain result payload."""

    from calm.project.domain.contracts.refinement_result import (
        make_strain_partition_result_payload,
    )
    from calm.calculators.spec import CalculatorSpec
    from calm.interface.energy.contract import EV_PER_A2_TO_J_PER_M2

    calculator = CalculatorSpec(family="test", model="strain-result-fixture")
    total_principal = (-0.02, 0.04)
    side_a_principal = sorted(float(alpha) * item for item in total_principal)
    side_b_principal = sorted(-(1.0 - float(alpha)) * item for item in total_principal)
    side_a_distance = 2.0 * sum(item * item for item in side_a_principal) ** 0.5
    side_b_distance = 2.0 * sum(item * item for item in side_b_principal) ** 0.5
    point = {
        "alpha": float(alpha),
        "side_a_principal_log_strains": side_a_principal,
        "side_b_principal_log_strains": side_b_principal,
        "side_a_max_abs_principal_log_strain": max(
            abs(item) for item in side_a_principal
        ),
        "side_b_max_abs_principal_log_strain": max(
            abs(item) for item in side_b_principal
        ),
        "side_a_airm_distance": side_a_distance,
        "side_b_airm_distance": side_b_distance,
        "potential_energy_eV": float(value) * 10.0,
        "area_A2": 10.0,
        "interface_area_A2": 10.0,
        "potential_energy_density_eV_per_A2": float(value),
        "gamma_eV_per_A2": float(value),
        "gamma_J_per_m2": float(value) * EV_PER_A2_TO_J_PER_M2,
        "n_fu_slab_A": 1,
        "n_fu_slab_B": 1,
        "mu_bulk_A_eV_per_fu": -1.0,
        "mu_bulk_B_eV_per_fu": -1.0,
        "energy_reference": "strained_bulk",
    }
    return make_strain_partition_result_payload(
        points=[point],
        target_metric=metric,
        target_alpha=alpha,
        target_value=value,
        calculator=calculator.to_dict(),
        calculator_fingerprint=calculator.fingerprint(),
    )


def make_current_registry_result_payload(
    *,
    n_steps: int = 2,
    score: float = -0.5,
    z_padding: float = 1.5,
    vacuum: float | None = None,
) -> dict[str, Any]:
    """Return one dependency-light exact-current registry result payload."""

    from calm.interface.refinement.contract import (
        REGISTRY_SEED_DERIVATION,
        REGISTRY_SEED_DERIVATION_VERSION,
    )
    from calm.project.domain.contracts.refinement_result import (
        make_registry_search_result_payload,
    )
    from calm.calculators.spec import CalculatorSpec
    from calm.interface.refinement.registry import (
        PERSISTED_REGISTRY_IMPLEMENTATION,
        PERSISTED_REGISTRY_OBJECTIVE,
        PERSISTED_REGISTRY_SCORE_UNITS,
        PERSISTED_REGISTRY_TEMPERATURE,
        monte_carlo_registry_search,
    )

    calculator = CalculatorSpec(family="test", model="registry-result-fixture")
    result = monte_carlo_registry_search(
        lambda _translation: float(score),
        x0=(0.0, 0.0),
        n_steps=n_steps,
        seed=7,
        keep_trace=True,
        temperature=PERSISTED_REGISTRY_TEMPERATURE,
        score_units=PERSISTED_REGISTRY_SCORE_UNITS,
    )
    provenance = dict(result.metadata)
    provenance.update(
        {
            "implementation": PERSISTED_REGISTRY_IMPLEMENTATION,
            "alpha": 0.5,
            "initial_translation": [0.0, 0.0],
            "fixed_z_padding": float(z_padding),
            "fixed_vacuum_padding": vacuum,
            "z_search_enabled": False,
            "requested_seed": 7,
            "seed_derivation": REGISTRY_SEED_DERIVATION,
            "seed_derivation_version": REGISTRY_SEED_DERIVATION_VERSION,
        }
    )
    return make_registry_search_result_payload(
        registry_shift_frac_a=result.translation,
        z_padding=z_padding,
        vacuum=vacuum,
        objective=PERSISTED_REGISTRY_OBJECTIVE,
        objective_units=PERSISTED_REGISTRY_SCORE_UNITS,
        score=result.score,
        n_steps=result.n_steps,
        n_accepted=result.n_accepted,
        trace=result.trace,
        proposal_trace=[item.to_dict() for item in result.proposal_trace],
        calculator=calculator.to_dict(),
        calculator_fingerprint=calculator.fingerprint(),
        provenance=provenance,
    )
