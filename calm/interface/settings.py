"""Typed settings used by CALM's public workflow facades."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from math import isfinite
from numbers import Integral, Real
from typing import Any, Mapping

from calm.structure.standardization import (
    nonnegative_finite_float,
    positive_finite_float,
)
from calm.interface.energy.contract import (
    canonical_energy_formula,
    reference_energy_capability_contract,
)
from calm.interface.refinement.contract import (
    canonical_alpha_grid,
    canonical_strain_metric,
)
from calm.interface.matching.conditioning import DEFAULT_SUPERCELL_CONDITION_LIMIT


def _require_finite_positive(name: str, value: object) -> None:
    """Validate one finite positive floating-point setting."""
    result = float(value)
    if not isfinite(result) or result <= 0.0:
        raise ValueError(f"{name} must be finite and positive.")


def _require_integer_at_least(
    name: str,
    value: object,
    *,
    minimum: int,
) -> None:
    """Validate one exact integer setting with a lower bound."""
    if isinstance(value, bool) or not isinstance(value, Integral):
        raise TypeError(f"{name} must be an integer.")
    if int(value) < minimum:
        raise ValueError(f"{name} must be >= {minimum}.")


def _require_optional_integer_at_least(
    name: str,
    value: object | None,
    *,
    minimum: int,
) -> None:
    """Validate an optional exact integer setting with a lower bound."""
    if value is not None:
        _require_integer_at_least(name, value, minimum=minimum)


def _require_unit_interval(name: str, value: object) -> None:
    """Validate one finite floating-point setting in [0, 1]."""
    result = float(value)
    if not isfinite(result) or not 0.0 <= result <= 1.0:
        raise ValueError(f"{name} must be finite and between 0 and 1.")


@dataclass(frozen=True, init=False)
class SearchSettings:
    """Operational controls for interface-superlattice search.

    Exact primitive-pair aggregation is mandatory for authoritative searches.
    No alternate matching or deduplication policy is accepted. Every field is
    validated before execution and participates in deterministic search identity.

    Attributes:
        max_principal_strain: Inclusive upper bound on the absolute principal
            Hencky mismatch between the unstrained paired cells, before strain
            partitioning. Dimensionless. Default: ``0.10``.
        max_atoms: Inclusive upper bound on the exact interface atom count for the prepared slabs.
            ``None`` disables the public atom-count gate. Default: ``1000``.
        max_supercell_index: Largest positive surface-supercell index enumerated
            for each side. Default: ``12``.
        max_candidates: Maximum number of ranked candidates returned after the
            complete admitted population is classified. ``None`` uses the current
            operational result limit. Default: ``25``.
        mismatch_weight: Weight in ``[0, 1]`` assigned to cell mismatch in the
            post-Pareto ranking score. Default: ``0.5``.
        cond_max: Inclusive upper bound on the spectral condition number of
            admitted surface supercells. Default: ``1e6``.
        surface_symmetry_mode: ``"discover"`` validates discovered finite
            surface-symmetry groups; ``"identity_only"`` records the deliberately
            narrower identity equivalence. Default: ``"discover"``.
        surface_symprec: Cartesian tolerance supplied to surface-symmetry
            discovery, in angstrom. Default: ``1e-5``.
        surface_angle_tolerance: Dimensionless normal-direction mismatch tolerance
            used to validate discovered operations. Default: ``1e-8``.
        surface_metric_tolerance: Scale-free Frobenius residual tolerance used to
            validate surface-metric preservation. Default: ``1e-5``.
    """

    max_principal_strain: float = 0.10
    max_atoms: int | None = 1000
    max_supercell_index: int = 12
    max_candidates: int | None = 25
    mismatch_weight: float = 0.5
    cond_max: float = DEFAULT_SUPERCELL_CONDITION_LIMIT
    surface_symmetry_mode: str = "discover"
    surface_symprec: float = 1e-5
    surface_angle_tolerance: float = 1e-8
    surface_metric_tolerance: float = 1e-5

    def __init__(
        self,
        max_principal_strain: float = 0.10,
        max_atoms: int | None = 1000,
        max_supercell_index: int = 12,
        max_candidates: int | None = 25,
        mismatch_weight: float = 0.5,
        cond_max: float = DEFAULT_SUPERCELL_CONDITION_LIMIT,
        surface_symmetry_mode: str = "discover",
        surface_symprec: float = 1e-5,
        surface_angle_tolerance: float = 1e-8,
        surface_metric_tolerance: float = 1e-5,
    ) -> None:
        object.__setattr__(self, "max_principal_strain", max_principal_strain)
        object.__setattr__(self, "max_atoms", max_atoms)
        object.__setattr__(self, "max_supercell_index", max_supercell_index)
        object.__setattr__(self, "max_candidates", max_candidates)
        object.__setattr__(self, "mismatch_weight", mismatch_weight)
        object.__setattr__(self, "cond_max", cond_max)
        object.__setattr__(self, "surface_symmetry_mode", surface_symmetry_mode)
        object.__setattr__(self, "surface_symprec", surface_symprec)
        object.__setattr__(
            self,
            "surface_angle_tolerance",
            surface_angle_tolerance,
        )
        object.__setattr__(
            self,
            "surface_metric_tolerance",
            surface_metric_tolerance,
        )

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "SearchSettings":
        """Read one current coupled-search settings mapping."""

        return cls(**dict(value))

    def validate(self) -> None:
        _require_finite_positive(
            "SearchSettings.max_principal_strain",
            self.max_principal_strain,
        )
        _require_integer_at_least(
            "SearchSettings.max_supercell_index",
            self.max_supercell_index,
            minimum=1,
        )
        _require_optional_integer_at_least(
            "SearchSettings.max_atoms",
            self.max_atoms,
            minimum=1,
        )
        _require_optional_integer_at_least(
            "SearchSettings.max_candidates",
            self.max_candidates,
            minimum=0,
        )
        _require_unit_interval(
            "SearchSettings.mismatch_weight",
            self.mismatch_weight,
        )
        positive_finite_float("SearchSettings.cond_max", self.cond_max)
        if self.surface_symmetry_mode not in {"discover", "identity_only"}:
            raise ValueError(
                "SearchSettings.surface_symmetry_mode must be 'discover' "
                "or 'identity_only'."
            )
        positive_finite_float(
            "SearchSettings.surface_symprec",
            self.surface_symprec,
        )
        nonnegative_finite_float(
            "SearchSettings.surface_angle_tolerance",
            self.surface_angle_tolerance,
        )
        positive_finite_float(
            "SearchSettings.surface_metric_tolerance",
            self.surface_metric_tolerance,
        )

    def to_internal_config(self):
        self.validate()
        from calm.interface.config import PrototypeSearchConfig

        return PrototypeSearchConfig(
            k_max=int(self.max_supercell_index),
            cond_max=float(self.cond_max),
            eps_principal_max=float(self.max_principal_strain),
            N_at_max=int(self.max_atoms) if self.max_atoms is not None else 10**12,
            w_match=float(self.mismatch_weight),
            max_results=(
                int(self.max_candidates) if self.max_candidates is not None else 25
            ),
            surface_symmetry_mode=self.surface_symmetry_mode,
            surface_symprec=float(self.surface_symprec),
            surface_angle_tolerance=float(self.surface_angle_tolerance),
            surface_metric_tolerance=float(self.surface_metric_tolerance),
            correspondence_entry_limit=None,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class BuildSettings:
    """Operational controls for constructing an atomistic interface.

    Construction applies the selected coherent in-plane target metric, preserves
    the ordered contacting faces, translates side B on the periodic in-plane
    torus, and sets both normal contact separations in the periodic bicrystal.

    Attributes:
        strain_partition: Which side receives coherent matching strain. Accepted
            canonical values are ``"both"``, ``"a"``, and ``"b"``; documented
            case aliases normalize to the same policies. Default: ``"both"``.
        alpha: Geodesic interpolation coordinate for ``strain_partition="both"``.
            ``0`` leaves side A unstrained, ``1`` leaves side B unstrained, and
            ``0.5`` selects the geometric midpoint. Default: ``0.5``.
        gap: Initial solid--solid separation along the interface normal, in
            angstrom, between A top and B bottom. Default: ``1.5``.
        periodic_gap: Separation between B top and A bottom across the periodic
            boundary, in angstrom. Defaults to ``gap``.
        translation: Fractional in-plane translation ``(u, v)`` of side B in the
            matched interface lattice. Values are interpreted periodically.
            Default: ``(0.0, 0.0)``.
    """

    strain_partition: str = "both"
    alpha: float = 0.5
    gap: float = 1.5
    periodic_gap: float | None = None
    translation: tuple[float, float] = (0.0, 0.0)

    def __post_init__(self) -> None:
        if self.periodic_gap is None:
            object.__setattr__(self, "periodic_gap", float(self.gap))

    def validate(self) -> None:
        allowed = {"both", "a", "b", "A", "B", "side_a", "side_b"}
        if self.strain_partition not in allowed:
            raise ValueError(
                "BuildSettings.strain_partition must be one of 'both', 'a', or 'b'."
            )
        alpha = float(self.alpha)
        if not isfinite(alpha) or not 0.0 <= alpha <= 1.0:
            raise ValueError("BuildSettings.alpha must be finite and between 0 and 1.")
        gap = float(self.gap)
        if not isfinite(gap) or gap < 0.0:
            raise ValueError("BuildSettings.gap must be finite and non-negative.")
        periodic_gap = float(self.periodic_gap)
        if not isfinite(periodic_gap) or periodic_gap < 0.0:
            raise ValueError(
                "BuildSettings.periodic_gap must be finite and non-negative."
            )
        translation = tuple(float(value) for value in self.translation)
        if len(translation) != 2 or not all(isfinite(value) for value in translation):
            raise ValueError(
                "BuildSettings.translation must contain two finite fractional "
                "coordinates."
            )

    def to_internal(self):
        self.validate()
        from calm.interface.config import InterfaceBuildConfig, StrainModel

        part = self.strain_partition
        if part in {"a", "A", "side_a"}:
            internal_part = "A_only"
        elif part in {"b", "B", "side_b"}:
            internal_part = "B_only"
        else:
            internal_part = "both"
        return (
            StrainModel(partition=internal_part, alpha=float(self.alpha)),
            InterfaceBuildConfig(
                z_padding=float(self.gap),
                vacuum_padding=None,
                periodic_gap=float(self.periodic_gap),
                translation_frac=tuple(float(x) for x in self.translation),
            ),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def __repr__(self) -> str:
        return (
            f"BuildSettings(alpha={float(self.alpha):g}, gap_A={float(self.gap):g}, "
            f"periodic_gap_A={float(self.periodic_gap):g}, translation={tuple(self.translation)!r}, "
            f"strain_partition={self.strain_partition!r})"
        )


@dataclass(frozen=True)
class RegistrySettings:
    """Controls for persisted translation-only registry refinement.

    The workflow holds strain partition and both interface gaps fixed.
    It uses the versioned fractional-torus PCG64 protocol and the fixed score
    temperature ``0.03 eV/Å²``. Every field affects execution and authoritative
    run identity; fixed protocol constants are recorded in result provenance.

    Attributes:
        steps: Number of Monte Carlo proposal steps attempted on the periodic
            translation torus. Must be at least one. Default: ``500``.
        translation_step: Positive proposal scale in fractional lattice
            coordinates. ``None`` selects the operational value ``0.08``.
            Default: ``None``.
        seed: Optional non-negative integer combined with the physical build,
            search controls and calculator to derive the PCG64 seed.
            Isolated slab vacuum is excluded even when the seed is omitted.
            Default: ``None``.
    """

    steps: int = 500
    translation_step: float | None = None
    seed: int | None = None

    @property
    def operational_translation_step(self) -> float:
        return 0.08 if self.translation_step is None else float(self.translation_step)

    def validate(self) -> None:
        _require_integer_at_least(
            "RegistrySettings.steps",
            self.steps,
            minimum=1,
        )
        _require_finite_positive(
            "RegistrySettings.translation_step",
            self.operational_translation_step,
        )
        _require_optional_integer_at_least(
            "RegistrySettings.seed",
            self.seed,
            minimum=0,
        )

    def validate_for_persisted_refinement(self) -> None:
        """Validate all settings for the authoritative persisted workflow."""
        self.validate()

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return {
            "steps": int(self.steps),
            "translation_step": self.operational_translation_step,
            "seed": int(self.seed) if self.seed is not None else None,
        }


@dataclass(frozen=True)
class RelaxSettings:
    """Operational controls for authoritative structural relaxation.

    Every field affects execution, authoritative run identity, and persisted
    provenance. For interfaces, variable-cell relaxation exposes only in-plane
    cell degrees of freedom; the interface-normal boundary vector remains fixed.

    Attributes:
        fmax: Required maximum residual force for convergence, in eV/Å.
            Default: ``0.05``.
        steps: Maximum optimizer steps per target. Default: ``500``.
        relax_cell: ``False`` selects ionic/position-only relaxation. ``True``
            additionally permits the in-plane ``xx``, ``yy``, and ``xy`` cell
            components to relax. Default: ``False``.
    """

    fmax: float = 0.05
    steps: int = 500
    relax_cell: bool = False

    def validate(self) -> None:
        from calm.bulk.relaxation_contract import (
            canonical_relaxation_controls,
        )

        canonical_relaxation_controls(
            protocol=self.protocol,
            convergence={"force_tol": self.fmax},
            max_steps=self.steps,
            relax_cell=self.relax_cell,
        )

    @property
    def protocol(self) -> str:
        from calm.bulk.relaxation_contract import (
            FIXED_CELL_PROTOCOL,
            INTERFACE_CELL_PROTOCOL,
        )

        return INTERFACE_CELL_PROTOCOL if self.relax_cell else FIXED_CELL_PROTOCOL

    def to_dict(self) -> dict[str, Any]:
        from calm.bulk.relaxation_contract import (
            canonical_relaxation_controls,
        )

        controls = canonical_relaxation_controls(
            protocol=self.protocol,
            convergence={"force_tol": self.fmax},
            max_steps=self.steps,
            relax_cell=self.relax_cell,
        )
        return {
            "fmax": controls.force_tolerance_eV_per_A,
            "steps": controls.max_steps,
            "relax_cell": controls.relax_cell,
        }

    def to_stage_kwargs(self) -> dict[str, Any]:
        from calm.bulk.relaxation_contract import (
            canonical_relaxation_controls,
        )

        controls = canonical_relaxation_controls(
            protocol=self.protocol,
            convergence={"force_tol": self.fmax},
            max_steps=self.steps,
            relax_cell=self.relax_cell,
        )
        return {
            "protocol": controls.protocol,
            "convergence": {
                "force_tol": controls.force_tolerance_eV_per_A,
            },
            "max_steps": controls.max_steps,
            "payload": {"relax_settings": self.to_dict()},
        }


@dataclass(frozen=True)
class EnergySettings:
    """Operational controls for authoritative raw total-energy evaluation.

    The selected calculator backend is supplied separately to the workflow. The
    calculation mode affects execution, run identity, and persisted provenance.

    Attributes:
        mode: Calculation protocol. The stable public contract supports exactly
            ``"single_point"``. Default: ``"single_point"``.
    """

    mode: str = "single_point"

    def validate(self) -> None:
        if self.mode != "single_point":
            raise ValueError("EnergySettings.mode must be 'single_point'.")

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return {"mode": self.mode}

    def to_stage_kwargs(self) -> dict[str, Any]:
        self.validate()
        return {"calculation": self.to_dict()}


@dataclass(frozen=True)
class ReferenceEnergyCapability:
    """Typed support contract for one thermodynamic reference formula."""

    formula: str
    quantity: str
    calculated_reference_mode: str
    reference_kinds: tuple[str, ...]
    manual_reference_fields: tuple[str, ...]
    requirements: tuple[str, ...]
    limitations: tuple[str, ...]

    @classmethod
    def from_formula(cls, formula: str) -> "ReferenceEnergyCapability":
        return cls(**reference_energy_capability_contract(formula))

    @property
    def calculated_references_supported(self) -> bool:
        return self.calculated_reference_mode == "first_class"

    @property
    def manual_references_required(self) -> bool:
        return not self.calculated_references_supported

    def raise_for_calculated_references(self) -> None:
        if self.calculated_references_supported:
            return
        from calm.interface.energy.contract import UnsupportedReferenceWorkflowError

        raise UnsupportedReferenceWorkflowError(
            f"{self.formula} has no calculated-reference workflow in the stable "
            "contract. Supply explicit ReferenceEnergySettings using: "
            + ", ".join(self.manual_reference_fields)
            + "."
        )

    def summary(self) -> str:
        support = (
            "first-class calculated references"
            if self.calculated_references_supported
            else "manual references only"
        )
        lines = [
            f"Reference capability: {self.formula}",
            f" quantity={self.quantity}",
            f" support={support}",
        ]
        if self.reference_kinds:
            lines.append(" reference_kinds=" + ", ".join(self.reference_kinds))
        lines.append(
            " manual_reference_fields=" + ", ".join(self.manual_reference_fields)
        )
        if self.requirements:
            lines.append(" requirements=" + "; ".join(self.requirements))
        if self.limitations:
            lines.append(" limitations=" + "; ".join(self.limitations))
        return "\n".join(lines)


@dataclass(frozen=True)
class EnergyConvention:
    """Explicit convention for a derived interfacial thermodynamic quantity.

    Choose the reference process and contact count explicitly. Derived
    results record both choices and the area used for normalization.

    Attributes:
        formula: Exact reference-process identifier. Supported values are
            ``"interface_excess_strained_bulk"``,
            ``"work_of_separation_unrelaxed_surfaces"``, and
            ``"work_of_adhesion_relaxed_surfaces"``.
        n_interfaces: Contact count in the periodic repeat. Required, with
            no default. Use ``2`` for the periodic bicrystal. The result is
            a mean even when the two contacts differ chemically.
        area_source: Choice of area for one contact in Å². The standalone two-contact
            calculation requires the realized cell area, the default
            ``"authoritative_interface_area"``.
    """

    formula: str
    n_interfaces: int
    area_source: str = "authoritative_interface_area"

    @property
    def quantity(self) -> str:
        _formula, quantity = canonical_energy_formula(self.formula)
        return quantity

    def reference_capability(self) -> ReferenceEnergyCapability:
        """Return the current support contract for this reference formula."""
        self.validate()
        return ReferenceEnergyCapability.from_formula(self.formula)

    def validate(self) -> None:
        _ = self.quantity
        if (
            isinstance(self.n_interfaces, bool)
            or not isinstance(self.n_interfaces, Integral)
            or int(self.n_interfaces) < 1
        ):
            raise ValueError(
                "EnergyConvention.n_interfaces must be a positive integer."
            )
        if self.area_source not in {
            "authoritative_interface_area",
            "prototype_interface_area",
        }:
            raise ValueError(
                "EnergyConvention.area_source must be "
                "'authoritative_interface_area' or 'prototype_interface_area'."
            )

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return {
            "formula": self.formula,
            "quantity": self.quantity,
            "n_interfaces": int(self.n_interfaces),
            "area_source": self.area_source,
        }


@dataclass(frozen=True)
class ReferenceEnergySettings:
    """Explicit manual reference values for a thermodynamic convention.

    Values are named with their units to prevent ambiguous interpretation. Only
    fields required by the selected ``EnergyConvention`` are accepted. Supplying
    unrelated reference families is rejected.

    Attributes:
        bulk_a_eV_per_formula_unit: Strained-bulk A energy per formula unit, in
            eV. Required only by ``interface_excess_strained_bulk``. Default:
            ``None``.
        bulk_b_eV_per_formula_unit: Strained-bulk B energy per formula unit, in
            eV. Required only by ``interface_excess_strained_bulk``. Default:
            ``None``.
        n_formula_units_a: Positive number of bulk-A formula units represented in
            the interface cell. Default: ``None``.
        n_formula_units_b: Positive number of bulk-B formula units represented in
            the interface cell. Default: ``None``.
        surface_a_total_energy_eV: Total energy of the selected isolated surface-A
            reference, in eV. Used by separation and adhesion conventions. Default:
            ``None``.
        surface_b_total_energy_eV: Total energy of the selected isolated surface-B
            reference, in eV. Used by separation and adhesion conventions. Default:
            ``None``.
        metadata: Additional JSON-compatible provenance for manual references.
            Default: an empty mapping.
        reference_evidence: Typed exact-target reference structures, calculator
            identity and applicable convergence evidence for standalone manual
            references. Default: ``None``.
    """

    bulk_a_eV_per_formula_unit: float | None = None
    bulk_b_eV_per_formula_unit: float | None = None
    n_formula_units_a: int | None = None
    n_formula_units_b: int | None = None
    surface_a_total_energy_eV: float | None = None
    surface_b_total_energy_eV: float | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)
    reference_evidence: Any = field(default=None, repr=False, compare=False)

    @staticmethod
    def _finite(value: Any, *, name: str) -> float:
        import numpy as np

        if isinstance(value, (bool, np.bool_)) or not isinstance(value, Real):
            raise ValueError(f"{name} must be a finite real scalar in eV.")
        try:
            number = float(value)
        except (OverflowError, TypeError) as exc:
            raise ValueError(f"{name} must be a finite real scalar in eV.") from exc
        if not isfinite(number):
            raise ValueError(f"{name} must be finite.")
        return number

    @staticmethod
    def _positive_count(value: Any, *, name: str) -> int:
        if isinstance(value, bool) or not isinstance(value, Integral):
            raise ValueError(f"{name} must be a positive integer.")
        count = int(value)
        if count < 1:
            raise ValueError(f"{name} must be a positive integer.")
        return count

    def validate_for(
        self,
        convention: EnergyConvention,
        *,
        require_typed_evidence: bool = False,
    ) -> None:
        convention.validate()
        if not isinstance(self.metadata, Mapping):
            raise TypeError("ReferenceEnergySettings.metadata must be a mapping.")
        if require_typed_evidence and self.reference_evidence is None:
            raise ValueError(
                "Standalone manual references require typed reference_evidence; "
                "free-text metadata is not scientific evidence."
            )
        bulk_fields = (
            self.bulk_a_eV_per_formula_unit,
            self.bulk_b_eV_per_formula_unit,
            self.n_formula_units_a,
            self.n_formula_units_b,
        )
        surface_fields = (
            self.surface_a_total_energy_eV,
            self.surface_b_total_energy_eV,
        )
        if convention.formula == "interface_excess_strained_bulk":
            if any(value is None for value in bulk_fields):
                raise ValueError(
                    "interface_excess_strained_bulk requires bulk A/B energies "
                    "per formula unit and formula-unit counts."
                )
            if any(value is not None for value in surface_fields):
                raise ValueError(
                    "Surface reference energies are not used by "
                    "interface_excess_strained_bulk."
                )
            self._finite(
                self.bulk_a_eV_per_formula_unit,
                name="bulk_a_eV_per_formula_unit",
            )
            self._finite(
                self.bulk_b_eV_per_formula_unit,
                name="bulk_b_eV_per_formula_unit",
            )
            self._positive_count(
                self.n_formula_units_a,
                name="n_formula_units_a",
            )
            self._positive_count(
                self.n_formula_units_b,
                name="n_formula_units_b",
            )
        else:
            if any(value is None for value in surface_fields):
                raise ValueError(
                    f"{convention.formula} requires surface A/B total energies."
                )
            if any(value is not None for value in bulk_fields):
                raise ValueError(
                    "Bulk reference fields are not used by surface-separation "
                    "or adhesion conventions."
                )
            self._finite(
                self.surface_a_total_energy_eV,
                name="surface_a_total_energy_eV",
            )
            self._finite(
                self.surface_b_total_energy_eV,
                name="surface_b_total_energy_eV",
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "bulk_a_eV_per_formula_unit": self.bulk_a_eV_per_formula_unit,
            "bulk_b_eV_per_formula_unit": self.bulk_b_eV_per_formula_unit,
            "n_formula_units_a": self.n_formula_units_a,
            "n_formula_units_b": self.n_formula_units_b,
            "surface_a_total_energy_eV": self.surface_a_total_energy_eV,
            "surface_b_total_energy_eV": self.surface_b_total_energy_eV,
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True)
class StrainPartitionSettings:
    """Operational settings for authoritative strain-partition selection.

    Alpha grids are canonicalized so equivalent requests have identical run
    identity. Selection evaluates the persisted scan and chooses the alpha that
    minimizes the explicitly named scientific objective.

    Attributes:
        target_metric: Required exact metric name. Use ``"total_energy_eV"`` to
            compare fixed-composition samples. ``"gamma_eV_per_A2"`` uses
            strained-bulk references. ``"potential_energy_density_eV_per_A2"``
            retains the diagnostic raw energy per current area.
        alphas: Optional finite, non-empty alpha grid in ``[0, 1]``. Values are
            de-duplicated and sorted. ``None`` selects the canonical operational
            grid. Default: ``None``.
    """

    target_metric: str
    alphas: tuple[float, ...] | None = None

    def resolve_metric(self) -> str:
        return canonical_strain_metric(self.target_metric)

    def resolve_alphas(self) -> tuple[float, ...]:
        return canonical_alpha_grid(self.alphas)

    def validate(self) -> None:
        self.resolve_metric()
        self.resolve_alphas()

    def to_dict(self) -> dict[str, Any]:
        self.validate()
        return {
            "target_metric": self.resolve_metric(),
            "alphas": list(self.resolve_alphas()),
        }
