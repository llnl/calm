"""Standalone translation-only registry refinement for immutable interfaces."""

from __future__ import annotations

from dataclasses import dataclass
import csv
from pathlib import Path
from math import isfinite
from typing import Any

import numpy as np

from calm.operations.plotting import Plottable
from calm.operations.observation import observed
from calm.interface.refinement.contract import stable_registry_seed
from calm.interface.refinement.registry import RegistryProposalRecord
from calm.keys._canonical_v2 import (
    CanonicalIdentityDomain,
    canonical_identity_digest_v2,
)
from calm.interface.settings import RegistrySettings
from calm.exceptions import UnsupportedOperationError


_SEED_POLICY = "calm.registry.scientific_operation.v2"


@dataclass(frozen=True, slots=True)
class RegistrySample:
    """One evaluated fractional translation and its realized interface."""

    translation: tuple[float, float]
    interface: Any | None
    status: str
    objective_value: float | None
    objective_units: str
    total_energy_eV: float | None
    area_A2: float
    failure: str | None = None


@dataclass(frozen=True, slots=True)
class RegistryTraceRecord:
    """Proposal record paired with the exact canonical translation evaluated."""

    proposal: RegistryProposalRecord
    evaluated_translation: tuple[float, float]
    evaluated_score: float
    evaluation_status: str
    current_translation: tuple[float, float]
    raw_current_translation: tuple[float, float]
    best_translation: tuple[float, float]
    sample: RegistrySample
    state_translation: tuple[float, float]

    @property
    def proposed_translation(self) -> tuple[float, float]:
        """The canonical translation actually used for the scored sample."""
        return self.evaluated_translation

    @property
    def raw_proposed_translation(self) -> tuple[float, float]:
        """Unquantized proposal drawn by the PCG64 kernel, for replay audit."""
        return tuple(self.proposal.proposed_translation)

    def __getattr__(self, name: str) -> Any:
        if name in {
            "sample",
            "evaluated_score",
            "evaluated_translation",
            "evaluation_status",
            "current_translation",
            "raw_current_translation",
            "best_translation",
            "state_translation",
        }:
            return object.__getattribute__(self, name)
        return getattr(self.proposal, name)

    def to_dict(self) -> dict[str, Any]:
        """Serialize raw chain states and the exact evaluated realization."""
        evaluated_score: float | str = self.evaluated_score
        if not isfinite(evaluated_score):
            evaluated_score = "positive_infinity" if evaluated_score > 0 else "negative_infinity"
        return {
            **self.proposal.to_dict(),
            "raw_proposed_translation": list(self.raw_proposed_translation),
            "evaluated_translation": list(self.evaluated_translation),
            "evaluated_score": evaluated_score,
            "evaluation_status": self.evaluation_status,
            "raw_current_translation": list(self.raw_current_translation),
            "realized_current_translation": list(self.current_translation),
            "realized_best_translation": list(self.best_translation),
            "realized_state_translation": list(self.state_translation),
        }


@dataclass(frozen=True, slots=True)
class RegistrySearchResult(Plottable):
    """Finite translation-torus search trace and its best sampled interface."""

    source_interface: Any
    settings: RegistrySettings
    requested_seed: int | None
    effective_seed: int
    seed_base_policy: str
    declaration_id: str
    operation_id: str
    calculator: Any
    samples: tuple[RegistrySample, ...]
    best_point: RegistrySample | None
    status: str
    n_accepted: int
    score_trace: tuple[tuple[int, float, float], ...]
    proposal_trace: tuple[RegistryTraceRecord, ...]
    protocol: str = "fractional_translation_torus_metropolis_v1"

    @property
    def best_interface(self) -> Any | None:
        return None if self.best_point is None else self.best_point.interface

    @property
    def best_translation(self) -> tuple[float, float] | None:
        return None if self.best_point is None else self.best_point.translation

    @property
    def objective(self) -> str:
        return "unrelaxed_total_energy_density_eV_per_A2"

    @property
    def objective_units(self) -> str:
        return "eV/angstrom^2"

    @property
    def trace(self) -> tuple[RegistryTraceRecord, ...]:
        """Typed proposal/acceptance trace with realized translations."""
        return self.proposal_trace

    def to_rows(self) -> list[dict[str, Any]]:
        """Return one JSON-compatible row for the initial state and each proposal."""
        rows = [
            {
                "step": 0,
                "translation": list(sample.translation),
                "objective_value": sample.objective_value,
                "status": sample.status,
                "total_energy_eV": sample.total_energy_eV,
                "area_A2": sample.area_A2,
                "failure": sample.failure,
            }
            for sample in self.samples[:1]
        ]
        rows.extend(
            {
                "step": record.step,
                "translation": list(record.evaluated_translation),
                "objective_value": (
                    record.evaluated_score
                    if isfinite(record.evaluated_score)
                    else None
                ),
                "status": record.evaluation_status,
                "accepted": record.accepted,
                "current_translation": list(record.current_translation),
                "raw_current_translation": list(record.raw_current_translation),
                "failure": record.sample.failure,
            }
            for record in self.proposal_trace
        )
        return rows

    def write_table(self, path: str | Path, *, overwrite: bool = False) -> Path:
        """Write stable trace rows to UTF-8 CSV without implicit overwrite."""
        destination = Path(path)
        if destination.suffix.lower() != ".csv":
            raise ValueError("Registry table path must have a .csv extension.")
        if destination.exists() and not overwrite:
            raise FileExistsError(destination)
        rows = self.to_rows()
        fields = [
            "step",
            "translation",
            "objective_value",
            "status",
            "total_energy_eV",
            "area_A2",
            "accepted",
            "current_translation",
            "raw_current_translation",
            "failure",
        ]
        if overwrite:
            mode = "w"
        else:
            mode = "x"
        with destination.open(mode, newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="raise")
            writer.writeheader()
            writer.writerows(rows)
        return destination

    def __repr__(self) -> str:
        best = "None" if self.best_point is None else repr(self.best_point.translation)
        return (
            f"RegistrySearchResult(status={self.status!r}, samples={len(self.samples)}, "
            f"best_translation={best}, effective_seed={self.effective_seed})"
        )


def _registry_side(surface: Any, supercell: np.ndarray, rotation: np.ndarray) -> dict[str, Any]:
    """Describe the selected crystal cut and build map before slab padding."""
    return {
        "material": surface.material.scientific_id,
        "miller": surface.miller,
        "layers": surface.layers,
        "termination": surface.termination_pair_identity["digest"],
        "shift": surface.termination_shift,
        "basis_xy_col_A": surface.basis,
        "supercell": supercell,
        "rotation": rotation,
    }


def _registry_declaration(
    interface: Any, settings: RegistrySettings, calculator_uid: str
) -> dict[str, Any]:
    # The exact surface and interface IDs include the isolated slab cells.
    # Use the construction inputs to avoid hashing padding or roundoff from
    # centering the slabs. Keep the exact source in the operation ID below.
    candidate = interface.candidate
    return {
        "schema": _SEED_POLICY,
        "version": 2,
        "operation": "search_registry",
        "protocol": {
            "id": "fractional_translation_torus_metropolis",
            "version": 1,
            "rng": "numpy.random.PCG64",
            "rng_version": 1,
            "temperature_eV_per_A2": 0.03,
        },
        "inputs": (
            _registry_side(interface.surface_a, candidate._map_a, candidate._rotation_a),
            _registry_side(interface.surface_b, candidate._map_b, candidate._rotation_b),
        ),
        "settings": {
            "steps": settings.steps,
            "translation_step": settings.operational_translation_step,
            "objective": "unrelaxed_total_energy_density_eV_per_A2",
            "alpha": interface.alpha,
            "initial_translation": interface.translation,
            "contact_gaps_A": (interface.gap, interface.periodic_gap),
        },
        "calculator": {"status": "identified", "calculator_uid": calculator_uid},
    }


def _registry_seed_base(
    interface: Any, settings: RegistrySettings, calculator_uid: str
) -> str:
    declaration = _registry_declaration(interface, settings, calculator_uid)
    digest = canonical_identity_digest_v2(
        {
            "schema": "calm.scientific_snapshot",
            "version": 1,
            "kind": "operation",
            "payload": declaration,
        },
        domain=CanonicalIdentityDomain.SCIENTIFIC_IDENTITY,
    )
    return f"science:operation:v1:{digest}:registry"


def _operation_id(seed_base: str, requested_seed: int | None, source_id: str) -> str:
    digest = canonical_identity_digest_v2(
        {
            "schema": "calm.scientific_snapshot",
            "version": 1,
            "kind": "operation",
            "payload": {
                "declaration_id": seed_base.removesuffix(":registry"),
                "source_interface_id": source_id,
                "requested_seed": requested_seed,
            },
        },
        domain=CanonicalIdentityDomain.SCIENTIFIC_IDENTITY,
    )
    return f"science:operation:v1:{digest}"


@observed
def search_registry(
    interface: Any,
    *,
    calculator: Any = None,
    potential: Any = None,
    settings: RegistrySettings | None = None,
    **controls: Any,
) -> RegistrySearchResult:
    """Search periodic fractional registries of one candidate-built Interface.

    This is a finite translation-only Monte Carlo minimization of raw unrelaxed
    total potential-energy density, ``E_total / A`` in eV/Å². It is neither an
    interfacial excess energy nor a global optimizer. The source bulk structures
    must have identified optimizer evidence for the same calculator used here.
    The effective seed combines the requested seed with the ordered crystal
    cuts, build maps, strain partition, contact gaps, starting translation,
    search controls and calculator. Isolated slab vacuum is excluded.
    """
    from calm.calculators.runtime import attach_calculator, clear_calculator_cache, resolve_calculator
    from calm.interface.pipeline import construct_candidate_interface
    from calm.interface.building._kernel import quantize_translation_frac
    from calm.interface.model import Interface
    from calm.interface.refinement.registry import monte_carlo_registry_search
    from calm.interface.settings import BuildSettings

    if not isinstance(interface, Interface):
        raise TypeError("interface must be a calm Interface.")
    if interface.candidate is None:
        raise UnsupportedOperationError("Registry search requires a candidate-built Interface.")
    if interface.stage != "built" or any(
        row.get("operation") == "interface.relax" for row in interface.history
    ):
        raise UnsupportedOperationError(
            "Registry search reconstructs candidate geometry and does not accept "
            "relaxed or terminal interfaces."
        )
    if settings is not None and controls:
        raise TypeError("Use either settings= or registry controls, not both.")
    if settings is None:
        settings = RegistrySettings(**controls)
    elif not isinstance(settings, RegistrySettings):
        raise TypeError("settings must be a RegistrySettings instance.")
    settings.validate()
    if (calculator is None) == (potential is None):
        raise ValueError("Provide exactly one of calculator= or potential=.")

    candidate = interface.candidate
    source_calculator_ids: set[str] = set()
    for side, surface in (("A", interface.surface_a), ("B", interface.surface_b)):
        material = surface.material
        optimization = material.optimization
        if material.state != "optimized_bulk" or optimization is None:
            raise ValueError(f"Registry search requires optimized source bulk {side}.")
        evidence = optimization.get("calculator", {})
        uid = evidence.get("calculator_uid")
        if evidence.get("status") != "identified" or not isinstance(uid, str) or not uid:
            raise ValueError(f"Source bulk {side} lacks identified calculator evidence.")
        source_calculator_ids.add(uid)

    with resolve_calculator(calculator=calculator, potential=potential) as resolved:
        calc_uid = resolved.evidence.get("calculator_uid")
        if resolved.evidence.get("status") != "identified" or source_calculator_ids != {calc_uid}:
            raise ValueError(
                "Registry calculator must match the identified calculator used to "
                "optimize both source bulks."
            )
        seed_base = _registry_seed_base(interface, settings, str(calc_uid))
        effective_seed = stable_registry_seed(seed_base, settings.seed)
        operation_id = _operation_id(seed_base, settings.seed, interface.scientific_id)
        area = float(interface.area_A2)
        evaluated: list[
            tuple[tuple[float, float], Any | None, float | None, float | None, str | None]
        ] = []

        def objective(translation: np.ndarray) -> float:
            key = quantize_translation_frac(translation, 8)
            sample = construct_candidate_interface(
                candidate,
                BuildSettings(
                    alpha=interface.alpha,
                    gap=interface.gap,
                    periodic_gap=interface.periodic_gap,
                    translation=key,
                ),
            )
            # Registry result states are calculator-operation outputs. Add the
            # effective dual-contact settings to the exact identity calculation
            # while retaining the constructed geometry and deformation state.
            from calm.interface.model import _interface_identity_envelope
            from calm.keys._canonical_v2 import (
                CanonicalIdentityDomain,
                canonical_identity_digest_v2,
            )

            atoms = sample.to_ase()
            metadata = atoms.info["calm:interface_construction"]
            candidate_value = sample.candidate
            envelope = _interface_identity_envelope(
                candidate_id=candidate_value.scientific_id,
                surface_a_id=candidate_value.surface_a.scientific_id,
                surface_b_id=candidate_value.surface_b.scientific_id,
                settings=sample.settings.to_dict(),
                supercell_a=candidate_value._map_a,
                supercell_b=candidate_value._map_b,
                rotation_a=np.block([
                    [candidate_value._rotation_a, np.zeros((2, 1))],
                    [np.zeros((1, 2)), np.ones((1, 1))],
                ]),
                rotation_b=np.block([
                    [candidate_value._rotation_b, np.zeros((2, 1))],
                    [np.zeros((1, 2)), np.ones((1, 1))],
                ]),
                atoms=atoms,
                side_a_indices=sample.side_a_indices,
                side_b_indices=sample.side_b_indices,
                strain=sample.strain_state,
                deformation_accounting=metadata["deformation_accounting"],
            )
            identity = "science:interface:v1:" + canonical_identity_digest_v2(
                envelope, domain=CanonicalIdentityDomain.SCIENTIFIC_IDENTITY
            )
            object.__setattr__(sample, "_scientific_id", identity)
            sample_area = float(sample.area_A2)
            atoms = sample.to_ase()
            attach_calculator(atoms, resolved.calculator)
            try:
                energy = float(atoms.get_potential_energy())
                value = energy / sample_area
                if not isfinite(energy) or not isfinite(value):
                    raise ValueError("Registry energy density is non-finite.")
                evaluated.append((key, sample, energy, value, None))
                return value
            except Exception as exc:
                clear_calculator_cache(resolved.calculator)
                evaluated.append((key, sample, None, None, f"{type(exc).__name__}: {exc}"))
                return float("inf")

        start = tuple(float(value) for value in interface.translation)
        try:
            kernel = monte_carlo_registry_search(
                objective,
                n_steps=settings.steps,
                step_scale=settings.operational_translation_step,
                temperature=0.03,
                seed=effective_seed,
                x0=start,
                keep_trace=True,
                score_units="eV_per_A2",
            )
        except ValueError as exc:
            first = evaluated[0] if evaluated else None
            if first is None or first[0] != start or first[3] is not None:
                raise
            return RegistrySearchResult(
                source_interface=interface,
                settings=RegistrySettings(
                    steps=settings.steps,
                    translation_step=settings.operational_translation_step,
                    seed=settings.seed,
                ),
                requested_seed=settings.seed,
                effective_seed=effective_seed,
                seed_base_policy=_SEED_POLICY,
                declaration_id=seed_base.removesuffix(":registry"),
                operation_id=operation_id,
                calculator=dict(resolved.evidence),
                samples=(
                    RegistrySample(
                        translation=start,
                        interface=first[1],
                        status="failed",
                        objective_value=None,
                        objective_units="eV/angstrom^2",
                        total_energy_eV=None,
                        area_A2=area,
                        failure=first[4] or str(exc),
                    ),
                ),
                best_point=None,
                status="failed",
                n_accepted=0,
                score_trace=(),
                proposal_trace=(),
            )
        runtime_evidence = dict(resolved.evidence)

    records: list[RegistrySample] = []
    for translation, built, energy, value, failure in evaluated:
        sample_area = area if built is None else float(built.area_A2)
        records.append(
            RegistrySample(
                translation=translation,
                interface=built,
                status="completed" if value is not None else "failed",
                objective_value=value,
                objective_units="eV/angstrom^2",
                total_energy_eV=energy,
                area_A2=sample_area,
                failure=failure,
            )
        )
    valid = [record for record in records if record.objective_value is not None]
    best = min(valid, key=lambda record: record.objective_value, default=None)
    proposal_trace_records: list[RegistryTraceRecord] = []
    for index, proposal in enumerate(kernel.proposal_trace or (), start=1):
        sample = records[index]
        realized_current = (
            sample.translation
            if proposal.accepted
            else quantize_translation_frac(proposal.current_translation, 8)
        )
        previous_best = min(
            records[: index + 1],
            key=lambda record: float("inf")
            if record.objective_value is None
            else record.objective_value,
        )
        proposal_trace_records.append(
            RegistryTraceRecord(
                proposal=proposal,
                evaluated_translation=sample.translation,
                evaluated_score=(
                    float("inf")
                    if sample.objective_value is None
                    else sample.objective_value
                ),
                evaluation_status=sample.status,
                current_translation=realized_current,
                raw_current_translation=tuple(proposal.current_translation),
                best_translation=previous_best.translation,
                sample=sample,
                state_translation=realized_current,
            )
        )
    proposal_trace = tuple(proposal_trace_records)
    return RegistrySearchResult(
        source_interface=interface,
        settings=RegistrySettings(
            steps=settings.steps,
            translation_step=settings.operational_translation_step,
            seed=settings.seed,
        ),
        requested_seed=settings.seed,
        effective_seed=effective_seed,
        seed_base_policy=_SEED_POLICY,
        declaration_id=seed_base.removesuffix(":registry"),
        operation_id=operation_id,
        calculator=runtime_evidence,
        samples=tuple(records),
        best_point=best,
        status="completed" if len(valid) == len(records) else "partial",
        n_accepted=kernel.n_accepted,
        score_trace=tuple(kernel.trace or ()),
        proposal_trace=proposal_trace,
    )


__all__ = ["RegistrySample", "RegistrySearchResult", "search_registry"]
