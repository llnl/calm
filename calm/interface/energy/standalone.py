"""Standalone strained-bulk references and excess-energy derivation."""

from __future__ import annotations

from contextlib import nullcontext
from dataclasses import dataclass
from math import isclose, isfinite
from numbers import Integral
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, Mapping

import numpy as np

from calm.operations.plotting import Plottable
from calm.operations.observation import ObservableInput, observed
from calm.operations.reporting import current, follow_optimizer
from calm.exceptions import IncompatibleReferenceError, UnsupportedOperationError

from calm.keys._canonical_v2 import (
    CanonicalIdentityDomain,
    canonical_identity_digest_v2,
)
from calm.calculators._output import calculator_execution, scalar_energy_eV
from calm.calculators.exceptions import SurfaceCalculationError
from calm.calculators.identity import matching_resources
from calm.calculators.runtime import attach_calculator, resolve_calculator
from calm.interface.energy.contract import (
    INTERFACE_EXCESS_STRAINED_BULK_FORMULA,
    derive_thermodynamic_quantity,
)
from calm.interface.settings import EnergyConvention, EnergySettings, ReferenceEnergySettings
from calm.structure.standardization import positive_finite_float


if TYPE_CHECKING:
    from calm.interface.refinement.relaxation import RelaxationResult
    from calm.interface.settings import RelaxSettings


_DEFAULT_REFERENCE_VACUUM_A = 10.0


def _require_resources(evidence: Mapping, other: Mapping) -> None:
    if not matching_resources(evidence, other):
        raise IncompatibleReferenceError("Calculator resource evidence is missing or inconsistent.")


def _freeze(value: Any) -> Any:
    from collections.abc import Mapping as MappingABC
    from types import MappingProxyType

    if isinstance(value, MappingABC):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(_freeze(item) for item in value)
    return value


def _reduced_composition(numbers: Any) -> dict[int, int]:
    values, counts = np.unique(np.asarray(numbers, dtype=np.int64), return_counts=True)
    if len(values) == 0:
        raise ValueError("Reference composition cannot be empty.")
    divisor = int(np.gcd.reduce(counts))
    return {int(number): int(count // divisor) for number, count in zip(values, counts, strict=True)}


def _formula_units(numbers: Any, formula: Mapping[int, int], *, name: str) -> int:
    values, counts = np.unique(np.asarray(numbers, dtype=np.int64), return_counts=True)
    observed = {int(number): int(count) for number, count in zip(values, counts, strict=True)}
    if set(observed) != set(formula):
        raise ValueError(f"{name} composition is not an integer multiple of its reduced bulk formula.")
    factors = set()
    for number, coefficient in formula.items():
        amount = observed[number]
        if amount % coefficient:
            raise ValueError(f"{name} composition is not an integer multiple of its reduced bulk formula.")
        factors.add(amount // coefficient)
    if len(factors) != 1 or not factors or next(iter(factors)) < 1:
        raise ValueError(f"{name} composition is not an integer multiple of its reduced bulk formula.")
    return next(iter(factors))


def _structure_fingerprint(atoms: Any) -> str:
    """Canonical exact-geometry fingerprint for standalone reference evidence."""
    return canonical_identity_digest_v2(
        {
            "schema": "calm.scientific_snapshot",
            "version": 1,
            "kind": "atoms_geometry",
            "payload": {
                "numbers": np.asarray(atoms.numbers, dtype=np.int64),
                "positions_A": np.asarray(atoms.positions, dtype=np.float64),
                "cell_rows_A": np.asarray(atoms.cell.array, dtype=np.float64),
                "pbc": np.asarray(atoms.pbc, dtype=np.bool_),
            },
        },
        domain=CanonicalIdentityDomain.SCIENTIFIC_IDENTITY,
    )


def _periodic_positions_match(observed: Any, expected: Any, *, atol: float = 1e-10) -> bool:
    """Compare ordered atom positions modulo the periodic cell, using existing tolerance scale."""
    if not np.array_equal(np.asarray(observed.numbers), np.asarray(expected.numbers)):
        return False
    if not np.allclose(observed.cell.array, expected.cell.array, atol=atol, rtol=1e-12):
        return False
    delta = np.asarray(observed.positions, dtype=float) - np.asarray(expected.positions, dtype=float)
    fractional = delta @ np.linalg.inv(np.asarray(expected.cell.array, dtype=float))
    pbc = np.asarray(expected.pbc, dtype=bool)
    fractional[:, pbc] -= np.rint(fractional[:, pbc])
    cartesian = fractional @ np.asarray(expected.cell.array, dtype=float)
    return bool(np.allclose(cartesian, 0.0, atol=atol, rtol=0.0))


def _finite_positive_area(interface: Any, convention: EnergyConvention) -> float:
    if convention.area_source != "authoritative_interface_area":
        raise ValueError(
            "Standalone strained-bulk references currently support only authoritative_interface_area normalization."
        )
    area = float(interface.area_A2)
    if not isfinite(area) or area <= 0.0:
        raise ValueError("Reference normalization area must be finite and positive.")
    return area


@dataclass(frozen=True, slots=True)
class _ReferenceGeometry:
    """Owned target snapshot and validated cell evidence for both sides of one evaluation."""

    atoms: Any
    deformation: Mapping[str, Any]

    @classmethod
    def from_atoms(cls, atoms: Any) -> _ReferenceGeometry:
        from calm.slab.oriented.cell_contract import validate_interface_deformation_provenance

        return cls(atoms, validate_interface_deformation_provenance(atoms, require_source=True))


@dataclass(frozen=True, slots=True)
class _BulkReferenceInput:
    """One side's detached cell, formula counts and source evidence."""

    atoms: Any
    formula: Mapping[int, int]
    interface_units: int
    reference_units: int
    deformation: np.ndarray
    provenance: Mapping[str, Any]
    optimization: Mapping[str, Any] | None
    material_state: str


def _total_deformation_for_side(
    interface: Any, side: str, geometry: _ReferenceGeometry,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Compose construction/matching and cumulative relaxation deformation."""
    from calm.slab.oriented.cell_contract import (
        INTERFACE_DEFORMATION_ACCOUNTING_INFO_KEY,
        INTERFACE_RELAXATION_DEFORMATION_INFO_KEY,
    )

    info = geometry.deformation
    accounting = info[INTERFACE_DEFORMATION_ACCOUNTING_INFO_KEY]
    side_key = {"a": "lower", "b": "upper"}[side]
    source = accounting[side_key]
    total = np.asarray(source["F_total_slab"], dtype=np.float64)
    relaxation = info.get(INTERFACE_RELAXATION_DEFORMATION_INFO_KEY)
    if relaxation is not None:
        total = np.asarray(
            relaxation[side_key]["F_total_post_relaxation_slab"], dtype=np.float64
        )
    _validate_geometry_matches_recipe(interface, side, source, total)
    if total.shape != (3, 3) or not np.isfinite(total).all() or np.linalg.det(total) <= 0:
        raise ValueError(f"Side {side.upper()} reference deformation must be finite and orientation-preserving.")
    return total, {
        "policy": accounting["policy"],
        "version": accounting["version"],
        "state": "post_relaxation" if relaxation is not None else "pre_relaxation",
        "F_construction_slab": source["F_construction_slab"],
        "F_interface_slab": source["F_interface_slab"],
        "F_total_slab": total.tolist(),
        "relaxation": None if relaxation is None else dict(relaxation),
    }


def _validate_geometry_matches_recipe(
    interface: Any, side: str, accounting: Mapping, total_deformation: np.ndarray
) -> None:
    """Bind the recorded maps to the chosen slabs and terminal target cell."""

    candidate = interface.candidate
    source = (
        candidate._matching_slab_a_atoms if side == "a"
        else candidate._matching_slab_b_atoms
    )
    mapping = candidate._map_a if side == "a" else candidate._map_b
    rotation = candidate._rotation_a if side == "a" else candidate._rotation_b
    from calm.interface.pipeline import _rotated_supercell_basis_3d
    from calm.slab.oriented.cell_contract import compose_slab_deformations

    # A normal shear leaves both in-plane vectors unchanged. Checking only
    # the final basis cannot detect a missing or substituted construction map.
    gauge = np.eye(3)
    gauge[:2, :2] = rotation
    recipe = compose_slab_deformations(
        source, interface.strain_state[f"F_{side.upper()}"], gauge_rotation=gauge,
    )
    for name, expected in (
        ("F_construction_slab", recipe.F_construction),
        ("F_interface_slab", recipe.F_interface),
    ):
        if not np.allclose(accounting[name], expected, atol=1e-12, rtol=1e-12):
            raise IncompatibleReferenceError(
                f"Target side {side.upper()} {name} differs from the selected construction."
            )
    source_basis = _rotated_supercell_basis_3d(
        SimpleNamespace(atoms=source),
        SimpleNamespace(N_tot=mapping, R_sup=rotation),
    )
    total = np.asarray(total_deformation, dtype=float)
    expected_basis = (total @ source_basis)[:, :2]
    target_cell_columns = interface.cell
    observed_basis = target_cell_columns[:, :2]
    scale = max(1.0, float(np.linalg.norm(expected_basis)), float(np.linalg.norm(observed_basis)))
    if not np.allclose(expected_basis, observed_basis, atol=1e-10 * scale, rtol=0.0):
        raise ValueError(
            f"Target side {side.upper()} accumulated deformation does not reproduce the target in-plane cell."
        )


def _reference_deformation(
    interface: Any, side: str, geometry: _ReferenceGeometry, surface: Any,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Map the target's cumulative deformation back to conventional axes."""
    from calm.slab.oriented.cell_contract import slab_to_conventional_map

    candidate = interface.candidate
    slab_atoms = candidate._matching_slab_a_atoms if side == "a" else candidate._matching_slab_b_atoms
    gauge_2d = candidate._rotation_a if side == "a" else candidate._rotation_b
    gauge = np.eye(3, dtype=np.float64)
    gauge[:2, :2] = gauge_2d
    total_slab, provenance = _total_deformation_for_side(interface, side, geometry)
    transform = slab_to_conventional_map(
        slab_atoms, gauge_rotation=gauge, name=f"Reference side {side.upper()} source slab"
    )
    if transform is None:
        transform = slab_to_conventional_map(
            surface.to_ase(),
            gauge_rotation=gauge,
            name=f"Reference side {side.upper()} source Surface",
        )
    if transform is None:
        raise ValueError(
            f"Calculated strained-bulk side {side.upper()} requires exact slab-to-conventional transform provenance."
        )
    total_conventional = transform @ total_slab @ transform.T
    if not np.isfinite(total_conventional).all() or np.linalg.det(total_conventional) <= 0:
        raise ValueError(f"Side {side.upper()} mapped deformation is invalid.")
    return total_conventional, provenance


def _reference_atoms(
    interface: Any, side: str, *, geometry: _ReferenceGeometry | None = None, surface: Any = None,
) -> tuple[Any, np.ndarray, dict[str, Any]]:
    """Return a detached conventional bulk cell under exact target deformation."""
    if surface is None:
        surface = interface.surface_a if side == "a" else interface.surface_b
    if geometry is None:
        geometry = _ReferenceGeometry.from_atoms(interface.to_ase())
    total_conventional, provenance = _reference_deformation(interface, side, geometry, surface)
    bulk = surface.material.conventional_atoms()
    original_cell_columns = np.asarray(bulk.cell.array, dtype=np.float64).T.copy()
    scaled = np.asarray(bulk.get_scaled_positions(wrap=False), dtype=np.float64).copy()
    # ASE uses row vectors. set_cell(scale_atoms=True) implements the approved
    # unrelaxed scaled-position strained-bulk reference convention.
    strained = bulk  # conventional_atoms() already returned a detached cell.
    strained.set_cell((total_conventional @ original_cell_columns).T, scale_atoms=True)
    np.testing.assert_allclose(
        strained.get_scaled_positions(wrap=False), scaled, atol=1e-12, rtol=0
    )

    construction = geometry.atoms.info.get("calm:interface_construction", {})
    provenance["construction_metadata"] = {
        key: construction.get(key)
        for key in ("schema", "normal_contact_convention", "settings")
    }
    strained.calc = None
    provenance.update(
        {
            "F_total_reference_conventional": total_conventional.tolist(),
            "source_material_scientific_id": surface.material.scientific_id,
            "source_bulk_formula": _reduced_composition(bulk.numbers),
            "source_surface_scientific_id": surface.scientific_id,
            "reference_mode": "unrelaxed_scaled_positions",
        }
    )
    return strained, total_conventional, provenance


@dataclass(frozen=True, slots=True)
class StrainedBulkReference:
    """A calculated or manually declared strained reference.

    total_energy_eV covers the reference cell (reference_formula_units).
    n_formula_units counts the corresponding target slab for subtraction.
    """

    side: str
    total_energy_eV: float
    energy_eV_per_formula_unit: float
    n_formula_units: int
    reference_formula_units: int
    reduced_composition: Mapping[int, int]
    deformation_gradient_conventional: tuple[tuple[float, ...], ...]
    deformation_evidence: Mapping[str, Any]
    structure_fingerprint: str
    calculator_evidence: Mapping[str, Any]
    _atoms: Any

    def __post_init__(self) -> None:
        if self.side not in {"a", "b"}:
            raise ValueError("A strained-bulk reference side must be 'a' or 'b'.")
        ReferenceEnergySettings._finite(self.total_energy_eV, name="total_energy_eV")
        ReferenceEnergySettings._finite(self.energy_eV_per_formula_unit, name="energy_eV_per_formula_unit")
        if self.n_formula_units < 1 or self.reference_formula_units < 1:
            raise ValueError("Strained-bulk formula-unit counts must be positive.")
        if not isinstance(self.structure_fingerprint, str) or len(self.structure_fingerprint) != 64:
            raise ValueError("Strained-bulk reference requires its exact geometry fingerprint.")
        object.__setattr__(self, "reduced_composition", _freeze(self.reduced_composition))
        object.__setattr__(self, "deformation_evidence", _freeze(self.deformation_evidence))
        object.__setattr__(self, "calculator_evidence", _freeze(self.calculator_evidence))
        stored = self._atoms.copy()
        stored.calc = None
        object.__setattr__(self, "_atoms", stored)

    @property
    def atoms(self) -> Any:
        """Return a detached mutable ASE copy of the calculated reference geometry."""
        out = self._atoms.copy()
        out.calc = None
        return out


@dataclass(frozen=True, slots=True)
class SurfaceReference:
    """One isolated constituent-slab reference for separation or adhesion.

    vacuum_padding_A is the per-side padding at cleavage. The cell stays
    fixed during ionic relaxation, which can change the slab thickness.
    """

    side: str
    total_energy_eV: float
    structure_fingerprint: str
    calculator_evidence: Mapping[str, Any]
    vacuum_padding_A: float
    cell_height_A: float
    relaxation_settings: Mapping[str, Any] | None
    convergence_evidence: Mapping[str, Any] | None
    _atoms: Any

    def __post_init__(self) -> None:
        if self.side not in {"a", "b"}:
            raise ValueError("Surface reference side must be 'a' or 'b'.")
        ReferenceEnergySettings._finite(self.total_energy_eV, name="total_energy_eV")
        positive_finite_float("Surface-reference vacuum", self.vacuum_padding_A)
        positive_finite_float("Surface-reference cell height", self.cell_height_A)
        if self.structure_fingerprint != _structure_fingerprint(self._atoms):
            raise ValueError("Surface reference geometry fingerprint is inconsistent.")
        object.__setattr__(self, "calculator_evidence", _freeze(self.calculator_evidence))
        object.__setattr__(self, "relaxation_settings", _freeze(self.relaxation_settings))
        object.__setattr__(self, "convergence_evidence", _freeze(self.convergence_evidence))
        owned = self._atoms.copy()
        owned.calc = None
        object.__setattr__(self, "_atoms", owned)

    @property
    def atoms(self) -> Any:
        """Return a detached reference-slab geometry."""
        atoms = self._atoms.copy()
        atoms.calc = None
        return atoms


@dataclass(frozen=True, slots=True)
class ReferenceEnergySet(ObservableInput):
    """Ordered, compatible strained-bulk or isolated-surface references."""

    interface: Any
    target_interface_id: str
    convention: EnergyConvention
    references: tuple[Any, Any]
    calculator_evidence: Mapping[str, Any]
    compatibility: Mapping[str, Any]
    origin: str = "calculated_strained_bulk"
    status: str = "completed"
    _manual_evidence: Any = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "references", tuple(self.references))
        object.__setattr__(self, "calculator_evidence", _freeze(self.calculator_evidence))
        object.__setattr__(self, "compatibility", _freeze(self.compatibility))
        if len(self.references) != 2 or tuple(item.side for item in self.references) != ("a", "b"):
            raise ValueError("Calculated references must be ordered as sides A then B.")
        calc_uid = self.calculator_evidence.get("calculator_uid")
        if self.calculator_evidence.get("status") != "identified" or not calc_uid:
            raise ValueError("Calculated reference set requires identified calculator evidence.")
        if any(item.calculator_evidence.get("calculator_uid") != calc_uid for item in self.references):
            raise ValueError("Reference pair has inconsistent calculator or geometry evidence.")
        if self.origin != "manual_reference_settings":
            for item in self.references:
                _require_resources(self.calculator_evidence, item.calculator_evidence)
        if any(
            item.structure_fingerprint != _structure_fingerprint(item._atoms)
            for item in self.references
        ):
            raise ValueError("Reference pair has inconsistent geometry evidence.")

    def __repr__(self) -> str:
        return (f"ReferenceEnergySet({self.convention.formula}, {self.origin}, "
                f"{self.convention.n_interfaces} contacts, energies in eV, {self.status})")

    def require_source(
        self, relaxation: RelaxationResult, *, convention: EnergyConvention, calculator_uid: str,
        reference_vacuum: float | None = None, surface_relaxation: RelaxSettings | None = None,
    ) -> ReferenceEnergySet:
        """Check a calculated pair against a completed joined relaxation and request.

        Parameters
        ----------
        relaxation : RelaxationResult
            The converged, fixed-cell joined state used to calculate the pair.
        convention : EnergyConvention
            Requested formula and contact multiplicity.
        calculator_uid : str
            Expected calculator identifier. Verify the provider and its
            resources separately.
        reference_vacuum : float, optional
            Initial vacuum in Å per face for a surface reference. Default 10.
        surface_relaxation : RelaxSettings, optional
            Expected surface relaxation settings. Omit both surface controls
            for strained-bulk references.

        Returns
        -------
        ReferenceEnergySet
            This reference set if compatible. Raises ValueError on mismatch.
        """
        from calm.interface.refinement.relaxation import RelaxationResult
        from calm.interface.settings import RelaxSettings

        if not isinstance(relaxation, RelaxationResult):
            raise TypeError("Supply the joined relaxation result.")
        target = _validated_terminal_interface(relaxation)
        if not isinstance(calculator_uid, str) or not calculator_uid:
            raise ValueError("Supply the requested calculator identity.")
        if self.convention != convention:
            raise ValueError("Reference energy convention differs from the request.")
        bulk = convention.formula == INTERFACE_EXCESS_STRAINED_BULK_FORMULA
        origin = "calculated_strained_bulk" if bulk else "calculated_isolated_surfaces"
        if self.origin != origin or self.status != "completed" or self._manual_evidence is not None:
            raise ValueError("Expected completed calculated references.")
        self.interface._require_source(
            target, settings=None, actual_settings=None, calculator_uid=calculator_uid,
            calculator=self.calculator_evidence,
        )
        if self.target_interface_id != target.scientific_id or self.interface.history != target.history:
            raise ValueError("Reference target or relaxation evidence differs.")
        if (self.compatibility.get("target_interface_id") != self.target_interface_id
                or self.compatibility.get("calculator_uid") != calculator_uid):
            raise ValueError("Reference compatibility evidence differs from the request.")
        if relaxation.calculator_evidence.get("calculator_uid") != calculator_uid:
            raise ValueError("Joined calculator differs.")
        if bulk:
            if reference_vacuum is not None or surface_relaxation is not None:
                raise ValueError("Strained bulk does not accept surface controls.")
            return self
        expected = dict(converged=True, status=relaxation.status, settings=relaxation.settings.to_dict(),
                        calculator_uid=calculator_uid)
        if (self.compatibility.get("target_relaxation") != expected
                or self.compatibility.get("target_structure_fingerprint") != _structure_fingerprint(target.to_ase())):
            raise ValueError("Surface references lack matching joined relaxation evidence.")
        vacuum = _DEFAULT_REFERENCE_VACUUM_A if reference_vacuum is None else reference_vacuum
        if self.compatibility.get("reference_vacuum_A") != vacuum:
            raise ValueError("Reference vacuum differs from the request.")
        relaxed = convention.formula == "work_of_adhesion_relaxed_surfaces"
        if relaxed and not isinstance(surface_relaxation, RelaxSettings):
            raise ValueError("Supply the requested surface relaxation settings.")
        if not relaxed and surface_relaxation is not None:
            raise ValueError("Unexpected surface relaxation settings.")
        settings = surface_relaxation.to_dict() if relaxed else None
        if relaxed:
            _check_adhesion_relaxation(self.compatibility.get("target_relaxation"), target=target)
        if self.compatibility.get("relaxation_settings") != settings:
            raise ValueError("Surface relaxation settings differ from the request.")
        for ref in self.references:
            if ref.vacuum_padding_A != vacuum:
                raise ValueError("Surface vacuum differs from the request.")
            if relaxed:
                _check_calculated_surface_relaxation(ref, settings)
        return self

    @property
    def reference_a(self) -> Any:
        return self.references[0]

    @property
    def reference_b(self) -> Any:
        return self.references[1]


@dataclass(frozen=True, slots=True)
class ManualReferenceEvidence:
    """Typed structure, state, and calculation evidence for manual values.

    The contract has no energy fields; users supply reference energies only via
    :class:`ReferenceEnergySettings`.
    """

    target_interface_id: str
    target_structure_fingerprint: str
    normal_contact_convention: str
    area_A2: float
    calculator_uid: str
    calculator_status: str
    reference_kind: str
    reference_atoms: tuple[Any, Any]
    vacuum_padding_A: tuple[float, float] | None = None
    interface_formula_units: tuple[int, int] | None = None
    reference_formula_units: tuple[int, int] | None = None
    reference_geometry_fingerprints: tuple[str, str] | None = None
    deformation_gradients: tuple[Any, Any] | None = None
    source_formula_counts: tuple[Mapping[int, int], Mapping[int, int]] | None = None
    interface_relaxation: Mapping[str, Any] | None = None
    surface_relaxations: tuple[Mapping[str, Any], Mapping[str, Any]] | None = None

    @classmethod
    def from_ase(
        cls, raw: Any, *, convention: EnergyConvention, reference_atoms: tuple[Any, Any],
        calculator_uid: str, vacuum_padding_A: tuple[float, float] | None = None,
        interface_formula_units: tuple[int, int] | None = None,
        reference_formula_units: tuple[int, int] | None = None,
        deformation_gradients: tuple[Any, Any] | None = None,
        source_formula_counts: tuple[Mapping[int, int], Mapping[int, int]] | None = None,
        interface_relaxation: Mapping[str, Any] | None = None,
        surface_relaxations: tuple[Mapping[str, Any], Mapping[str, Any]] | None = None,
        initial_reference_atoms: tuple[Any, Any] | None = None,
        target_structure_fingerprint: str | None = None,
        reference_geometry_fingerprints: tuple[str, str] | None = None,
    ) -> ManualReferenceEvidence:
        """Bind ordered ASE structures to a raw CALM energy without running a calculator.

        Declare the reference calculator UID independently. Supply bulk formula
        counts and deformation, or vacuum per face in Å for each isolated slab.
        Adhesion requires explicit joined and surface relaxation records. Supply
        the two initial slabs or their recorded fingerprints. Geometry checks
        cannot verify external energies or prove convergence.
        """
        from calm.interface.refinement.relaxation import EnergyResult

        if not isinstance(raw, EnergyResult) or not isinstance(convention, EnergyConvention):
            raise TypeError("Supply a raw EnergyResult and EnergyConvention.")
        convention.validate()
        if len(reference_atoms) != 2:
            raise ValueError("Supply reference structures in A, B order.")
        target = raw.interface
        atoms = target.to_ase()
        fingerprint = _structure_fingerprint(atoms)
        if target_structure_fingerprint is not None and target_structure_fingerprint != fingerprint:
            raise IncompatibleReferenceError("Saved target geometry fingerprint differs.")
        fingerprints = tuple(_structure_fingerprint(item) for item in reference_atoms)
        if reference_geometry_fingerprints is not None and tuple(reference_geometry_fingerprints) != fingerprints:
            raise IncompatibleReferenceError("Saved reference geometry fingerprints differ.")
        bulk = convention.formula == INTERFACE_EXCESS_STRAINED_BULK_FORMULA
        relaxed = convention.formula == "work_of_adhesion_relaxed_surfaces"
        if bulk and vacuum_padding_A is not None:
            raise ValueError("Strained bulk does not accept surface padding.")
        if not bulk and any(x is not None for x in (
            interface_formula_units, reference_formula_units, deformation_gradients, source_formula_counts,
        )):
            raise ValueError("Surface references do not accept bulk declarations.")
        if relaxed:
            if surface_relaxations is None or len(surface_relaxations) != 2:
                raise ValueError("Adhesion needs two surface relaxation records.")
            if initial_reference_atoms is not None and len(initial_reference_atoms) != 2:
                raise ValueError("Supply both initial surface structures.")
            rows = []
            for i, record in enumerate(surface_relaxations):
                row = dict(record)
                if initial_reference_atoms is not None:
                    initial = _structure_fingerprint(initial_reference_atoms[i])
                    if row.setdefault("initial_structure_fingerprint", initial) != initial:
                        raise ValueError("Initial surface fingerprint differs.")
                if row.setdefault("terminal_structure_fingerprint", fingerprints[i]) != fingerprints[i]:
                    raise ValueError("Terminal surface fingerprint differs.")
                rows.append(row)
            surface_relaxations = tuple(rows)
        elif any(x is not None for x in (initial_reference_atoms, interface_relaxation, surface_relaxations)):
            raise ValueError("Only adhesion accepts relaxation declarations.")
        evidence = cls(
            target_interface_id=target.scientific_id, target_structure_fingerprint=fingerprint,
            normal_contact_convention=atoms.info["calm:interface_construction"]["normal_contact_convention"],
            area_A2=_finite_positive_area(target, convention), calculator_uid=calculator_uid,
            calculator_status=raw.calculator_evidence["status"],
            reference_kind=("strained_bulk" if bulk else "relaxed_isolated_surfaces" if relaxed
                            else "unrelaxed_isolated_surfaces"),
            reference_atoms=reference_atoms, reference_geometry_fingerprints=fingerprints,
            vacuum_padding_A=vacuum_padding_A, interface_formula_units=interface_formula_units,
            reference_formula_units=reference_formula_units, deformation_gradients=deformation_gradients,
            source_formula_counts=source_formula_counts, interface_relaxation=interface_relaxation,
            surface_relaxations=surface_relaxations,
        )
        _assemble_manual_references(raw, convention, evidence)
        return evidence

    def __post_init__(self) -> None:
        if not isinstance(self.target_interface_id, str) or not self.target_interface_id:
            raise ValueError("Manual reference evidence requires the exact target interface ID.")
        if self.normal_contact_convention != "periodic_bicrystal_two_contacts":
            raise ValueError("Manual reference evidence requires the corrected two-contact target.")
        if not isfinite(float(self.area_A2)) or self.area_A2 <= 0:
            raise ValueError("Manual reference evidence area must be finite and positive.")
        if self.calculator_status != "identified" or not self.calculator_uid:
            raise ValueError("Manual reference evidence requires an identified calculator identity.")
        if self.reference_kind not in {
            "strained_bulk", "unrelaxed_isolated_surfaces", "relaxed_isolated_surfaces"
        }:
            raise ValueError("Manual reference evidence reference_kind is unsupported.")
        if len(self.reference_atoms) != 2:
            raise ValueError("Manual reference evidence requires ordered A and B structures.")
        if any(not hasattr(atoms, "numbers") or not hasattr(atoms, "cell") for atoms in self.reference_atoms):
            raise TypeError("Manual reference structures must be ASE-compatible atoms.")
        for atoms in self.reference_atoms:
            if not np.all(np.isfinite(np.asarray(atoms.positions, dtype=float))):
                raise ValueError("Manual reference structures require finite positions.")
        if self.reference_geometry_fingerprints is None or len(self.reference_geometry_fingerprints) != 2:
            raise ValueError("Manual reference evidence requires fingerprints for both supplied reference structures.")
        if any(
            fingerprint != _structure_fingerprint(atoms)
            for fingerprint, atoms in zip(self.reference_geometry_fingerprints, self.reference_atoms, strict=True)
        ):
            raise ValueError("Manual reference geometry fingerprint does not match supplied structure.")
        object.__setattr__(
            self,
            "reference_atoms",
            tuple(atoms.copy() for atoms in self.reference_atoms),
        )


@dataclass(frozen=True, slots=True)
class InterfacialEnergyResult(Plottable):
    """Derived interfacial excess quantity tied to exact raw and reference states."""

    energy: Any
    references: ReferenceEnergySet
    convention: EnergyConvention
    quantity: str
    numerator_eV: float
    normalization_area_A2: float
    n_interfaces: int
    denominator_A2: float
    value_eV_per_A2: float
    value_J_per_m2: float
    components: Mapping[str, float]

    def __post_init__(self) -> None:
        object.__setattr__(self, "components", _freeze(self.components))


def _isolated_surface_atoms(
    interface: Any, side: str, *, reference_vacuum: float = _DEFAULT_REFERENCE_VACUUM_A,
    target_atoms: Any = None,
) -> tuple[Any, float, dict[str, Any]]:
    """Isolate the exact target block with the requested reference padding."""
    from ase import Atoms

    padding = positive_finite_float("reference_vacuum", reference_vacuum)
    candidate = interface.candidate
    surface = candidate.surface_a if side == "a" else candidate.surface_b
    indices = interface.side_a_indices if side == "a" else interface.side_b_indices
    target = interface.to_ase() if target_atoms is None else target_atoms
    block = target[indices]
    if not len(block) or not np.all(block.pbc):
        raise ValueError(f"Target side {side.upper()} must be a nonempty periodic atom block.")
    normal = np.cross(target.cell.array[0], target.cell.array[1])
    area = float(np.linalg.norm(normal))
    if not isfinite(area) or area <= 0:
        raise ValueError("Target in-plane cell must have finite positive area.")
    normal /= area
    positions = np.asarray(block.positions, dtype=np.float64).copy()
    if not np.isfinite(positions).all():
        raise ValueError(f"Target side {side.upper()} requires finite positions.")
    height = positions @ normal
    span = float(np.max(height) - np.min(height))
    if not isfinite(span) or span < 0:
        raise ValueError(f"Target side {side.upper()} has invalid normal atom span.")
    cell_height = span + 2.0 * padding
    if not isfinite(cell_height) or cell_height <= span:
        raise ValueError("reference_vacuum must give a finite cell taller than the slab.")
    cell = np.asarray(target.cell.array, dtype=np.float64).copy()
    cell[2] = normal * cell_height
    displacement = (padding - float(np.min(height))) * normal
    positions += displacement
    isolated = Atoms(
        numbers=np.asarray(block.numbers, dtype=np.int64).copy(),
        positions=positions,
        cell=cell,
        pbc=(True, True, True),
    )
    # Preserve exact in-plane coordinates and all pairwise intrablock vectors.
    if not np.array_equal(isolated.numbers, block.numbers):
        raise ValueError(f"Separated side {side.upper()} changed atom membership.")
    if not np.allclose(
        isolated.positions - block.positions,
        displacement,
        atol=1e-12,
        rtol=0,
    ):
        raise ValueError(f"Separated side {side.upper()} changed intrablock geometry.")
    provenance = {
        "source_surface_id": surface.scientific_id,
        "source_material_id": surface.material.scientific_id,
        "target_side": side,
        "target_atom_indices": np.asarray(indices, dtype=np.int64).tolist(),
        "vacuum_padding_per_side_A": padding,
        "normal_span_A": span,
        "cell_height_A": cell_height,
        "in_plane_cell_ASE_rows_A": cell[:2].tolist(),
        "normal_unit_vector": normal.tolist(),
        "separation_reference_mode": "actual_target_atom_block",
    }
    return isolated, padding, provenance


def _relax_isolated_surface(
    atoms: Any,
    *,
    calculator: Any,
    settings: Any,
    side: str | None = None,
) -> tuple[Any, float, dict[str, Any]]:
    """Independently relax one isolated slab at fixed cell and certify convergence."""
    from ase.optimize import BFGS
    from calm.bulk.relaxation_contract import (
        max_vector_norm,
        validate_relaxation_result,
    )

    work = atoms.copy()
    attach_calculator(work, calculator)
    optimizer = BFGS(work, logfile=None)
    follow_optimizer(optimizer, "Relaxing isolated surface")
    stage = "Isolated surface relaxation failed"
    if side is not None:
        stage += f" on side {side.upper()}"
    with calculator_execution(stage, SurfaceCalculationError):
        reported = bool(optimizer.run(fmax=settings.fmax, steps=settings.steps))
        energy = scalar_energy_eV(work.get_potential_energy())
        forces = np.asarray(work.get_forces(), dtype=np.float64)
        force = max_vector_norm("Surface relaxation atomic forces", forces, rows=len(work))
        certificate = validate_relaxation_result(
            final_energy_eV=energy,
            n_steps=int(optimizer.nsteps),
            max_steps=settings.steps,
            converged=reported,
            max_atomic_force_eV_per_A=force,
            max_optimizer_residual=force,
            force_tolerance_eV_per_A=settings.fmax,
        )
    if not certificate["converged"]:
        raise ValueError(
            "Work of adhesion requires converged fixed-cell relaxation of both isolated surfaces."
        )
    if not np.array_equal(work.cell.array, atoms.cell.array):
        raise ValueError("Isolated surface relaxation changed its reference cell.")
    return work, energy, {
        "converged": True,
        "n_steps": int(optimizer.nsteps),
        "max_force_eV_per_A": force,
        "fmax_eV_per_A": float(settings.fmax),
        "steps": int(settings.steps),
        "cell_fixed": True,
        "optimizer_reported_converged": reported,
        "termination_reason": certificate["termination_reason"],
    }


def _evaluate_surface_references(
    *,
    interface: Any,
    target: Any,
    convention: EnergyConvention,
    reference_vacuum: float,
    surface_relaxation: Any,
    calculator: Any,
    potential: Any,
    target_atoms: Any,
) -> ReferenceEnergySet:
    from calm.interface.refinement.relaxation import RelaxationResult

    target_construction = target_atoms.info["calm:interface_construction"]

    if target_construction.get("normal_contact_convention") != "periodic_bicrystal_two_contacts":
        raise ValueError("Surface references require the corrected two-contact periodic bicrystal.")
    if not np.array_equal(target_atoms.pbc, [True, True, True]):
        raise ValueError("Surface references require a fully periodic target interface.")
    target_geometry = _ReferenceGeometry.from_atoms(target_atoms)
    for side in ("a", "b"):
        _total_deformation_for_side(interface, side, target_geometry)
    if convention.area_source != "authoritative_interface_area":
        raise ValueError("Standalone surface references require authoritative interface area.")
    if isinstance(target, RelaxationResult):
        relaxation = target_geometry.deformation.get("calm:interface_relaxation_deformation")
        if relaxation is None:
            raise ValueError("Relaxed interface lacks cumulative deformation evidence.")
        if relaxation["cell_mode"] != "fixed":
            raise UnsupportedOperationError("Variable-cell relaxed interface references are unsupported.")
        if not np.allclose(
            np.asarray(relaxation["F_relaxation_interface"], dtype=float),
            np.eye(3),
            atol=1e-12,
            rtol=0.0,
        ):
            raise UnsupportedOperationError("Surface-reference workflows do not support changed interface cells.")
    if (calculator is None) == (potential is None):
        raise ValueError("Provide exactly one of calculator= or potential=.")

    prepared = []
    for side in ("a", "b"):
        atoms, vacuum, geometry = _isolated_surface_atoms(
            interface, side, reference_vacuum=reference_vacuum, target_atoms=target_atoms
        )
        original_numbers = target_atoms.numbers[
            interface.side_a_indices if side == "a" else interface.side_b_indices
        ]
        if not np.array_equal(atoms.numbers, original_numbers):
            raise ValueError(f"Separated side {side.upper()} changed composition or atom membership.")
        prepared.append((side, atoms, vacuum, geometry))

    with resolve_calculator(calculator=calculator, potential=potential) as resolved:
        evidence = dict(resolved.evidence)
        if evidence.get("status") != "identified" or not evidence.get("calculator_uid"):
            raise ValueError("Calculated surface references require identified calculator evidence.")
        if isinstance(target, RelaxationResult):
            target_uid = target.calculator_evidence.get("calculator_uid")
            if target.calculator_evidence.get("status") != "identified" or target_uid != evidence["calculator_uid"]:
                raise ValueError("Interface relaxation and surface references require the same identified calculator.")
            _require_resources(evidence, target.calculator_evidence)
        source_ids = set()
        for surface in (interface.surface_a, interface.surface_b):
            optimization = surface.material.optimization
            if surface.material.state == "optimized_bulk" and optimization is not None:
                calculator_evidence = optimization.get("calculator", {})
                source_id = calculator_evidence.get("calculator_uid")
                if calculator_evidence.get("status") != "identified" or not source_id:
                    raise ValueError("Optimized source material lacks identified calculator evidence.")
                _require_resources(evidence, calculator_evidence)
                source_ids.add(source_id)
        if source_ids and source_ids != {evidence["calculator_uid"]}:
            raise ValueError("Surface reference calculator must match optimized source-bulk calculators.")
        results = []
        report = current("evaluate_reference_energies")
        for side, atoms, vacuum, geometry in prepared:
            if report is not None:
                report.phase("Evaluating isolated surface " + side.upper())
                report.diagnostic("surface_reference", side=side, vacuum_per_side=vacuum)
            atoms = atoms.copy()
            convergence = None
            settings_evidence = None
            if convention.formula == "work_of_adhesion_relaxed_surfaces":
                atoms, total, convergence = _relax_isolated_surface(
                    atoms,
                    calculator=resolved.calculator,
                    settings=surface_relaxation,
                    side=side,
                )
                settings_evidence = surface_relaxation.to_dict()
            else:
                attach_calculator(atoms, resolved.calculator)
                with calculator_execution(
                    f"Unrelaxed isolated surface {side.upper()} evaluation failed",
                    SurfaceCalculationError,
                ):
                    total = scalar_energy_eV(
                        atoms.get_potential_energy(),
                        nonfinite_message=f"Surface reference {side.upper()} energy is non-finite.",
                    )
            results.append(
                SurfaceReference(
                    side=side,
                    total_energy_eV=total,
                    structure_fingerprint=_structure_fingerprint(atoms),
                    calculator_evidence=evidence,
                    vacuum_padding_A=vacuum,
                    cell_height_A=float(np.linalg.norm(atoms.cell.array[2])),
                    relaxation_settings=settings_evidence,
                    convergence_evidence=convergence,
                    _atoms=atoms,
                )
            )
    return ReferenceEnergySet(
        interface=interface,
        target_interface_id=interface.scientific_id,
        convention=convention,
        references=tuple(results),
        calculator_evidence=evidence,
        compatibility={
            "target_interface_id": interface.scientific_id,
            "target_structure_fingerprint": _structure_fingerprint(target_atoms),
            "target_contact_convention": target_construction.get("normal_contact_convention"),
            "area_source": convention.area_source,
            "normalization_area_A2": _finite_positive_area(interface, convention),
            "n_interfaces": 2,
            "reference_vacuum_A": results[0].vacuum_padding_A,
            "calculator_uid": evidence["calculator_uid"],
            "target_relaxation": (
                None
                if not isinstance(target, RelaxationResult)
                else {
                    "converged": target.converged,
                    "status": target.status,
                    "settings": target.settings.to_dict(),
                    "calculator_uid": target.calculator_evidence.get("calculator_uid"),
                }
            ),
            "surface_reference_geometry": {
                item.side: {
                    "target_atom_indices": geometry["target_atom_indices"],
                    "vacuum_padding_per_side_A": geometry["vacuum_padding_per_side_A"],
                    "cell_height_A": float(np.linalg.norm(atoms.cell.array[2])),
                    "normal_span_A": geometry["normal_span_A"],
                    "in_plane_cell_ASE_rows_A": geometry["in_plane_cell_ASE_rows_A"],
                    "reference_structure_fingerprint": item.structure_fingerprint,
                }
                for item, (_, atoms, _, geometry) in zip(results, prepared, strict=True)
            },
            "relaxation_settings": (
                None if surface_relaxation is None else surface_relaxation.to_dict()
            ),
        },
        origin="calculated_isolated_surfaces",
    )


def _check_isolated_cell(
    observed: Any, initial: Any, side: str, padding: float, declared: float,
    height: float, *, relaxed: bool,
) -> None:
    """Check the cleavage cell independently of ionic motion inside it."""
    expected = initial.cell.array
    normal = expected[2] / np.linalg.norm(expected[2])
    span = float(np.ptp(observed.positions @ normal))
    if (
        not np.isclose(declared, padding, atol=1e-12, rtol=0)
        or not np.isclose(height, np.linalg.norm(expected[2]), atol=1e-9, rtol=0)
        or not np.allclose(observed.cell.array, expected, atol=1e-9, rtol=0)
        or not isfinite(span)
        or span >= height
        or (not relaxed and not np.isclose(height, span + 2 * padding, atol=1e-9, rtol=0))
    ):
        raise ValueError(f"Surface reference {side.upper()} vacuum/cell-height evidence is incompatible.")


def _check_adhesion_relaxation(row, *, target=None, surface=False, manual=False):
    """Check fixed-cell completion independently of truthiness or file encoding."""
    from calm.interface.settings import RelaxSettings

    settings = row.get("settings") if isinstance(row, Mapping) else None
    if (
        not isinstance(settings, Mapping) or settings.get("relax_cell") is not False
        or row.get("converged") is not True
        or row.get("status", "completed" if surface else None) != "completed"
        or row.get("cell_fixed", not surface) is not True
        or set(settings) != {"fmax", "steps", "relax_cell"}
    ):
        raise ValueError("Adhesion requires converged fixed-cell relaxation evidence.")
    controls = RelaxSettings(**settings)
    controls.validate()
    if manual:
        residuals = ("max_force_eV_per_A", "optimizer_residual_eV_per_A",
                     "max_atomic_force_eV_per_A", "max_optimizer_residual")
        for key in residuals:
            if key in row:
                value = row[key]
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= controls.fmax:
                    raise ValueError(f"Adhesion relaxation {key} must satisfy the force tolerance.")
        reason = row.get("termination_reason", "converged")
        reported = row.get("optimizer_reported_converged", True)
        stopped = (reason == "residual_satisfied_after_optimizer_stop" and reported is False
                   and any(key in row for key in residuals))
        steps = row.get("n_steps", 0)
        if (
            not (stopped or (reason == "converged" and reported is True))
            or row.get("residual_satisfied", True) is not True
            or type(steps) is not int or not 0 <= steps <= controls.steps
            or any(row[key] != controls.fmax or isinstance(row[key], bool)
                   for key in ("fmax_eV_per_A", "force_tolerance_eV_per_A") if key in row)
            or any(type(row[key]) is not int or row[key] != controls.steps
                   for key in ("steps", "max_steps") if key in row)
        ):
            raise ValueError("Contradictory manual adhesion convergence evidence.")
    if target is not None:
        history = target.history[-1] if target.history else {}
        if (
            target.stage != "relaxed" or history.get("converged") is not True
            or history.get("settings") != settings
            or history.get("calculator_uid") != row.get("calculator_uid")
            or (manual and row.get("reference_target_interface_id") != target.scientific_id)
        ):
            raise ValueError("Adhesion requires matching fixed-cell interface relaxation history.")


def _check_calculated_surface_relaxation(reference: SurfaceReference, settings: Mapping | None) -> None:
    """An adhesion reference must meet its own fixed-cell force threshold."""
    from calm.bulk.relaxation_contract import validate_relaxation_result

    row = reference.convergence_evidence
    if (
        row is None or settings is None or reference.relaxation_settings != settings
        or settings.get("relax_cell") is not False or row.get("cell_fixed") is not True
        or "fmax" not in settings or "steps" not in settings
        or row.get("fmax_eV_per_A") != settings.get("fmax")
        or row.get("steps") != settings.get("steps")
    ):
        raise ValueError("Adhesion surface relaxation disagrees with its fixed-cell settings.")
    _check_adhesion_relaxation(dict(row, settings=settings), surface=True)
    certificate = validate_relaxation_result(
        final_energy_eV=reference.total_energy_eV,
        n_steps=row.get("n_steps"),
        max_steps=settings["steps"],
        converged=row.get("optimizer_reported_converged"),
        max_atomic_force_eV_per_A=row.get("max_force_eV_per_A"),
        max_optimizer_residual=row.get("max_force_eV_per_A"),
        force_tolerance_eV_per_A=settings["fmax"],
    )
    if (
        not certificate["converged"] or row.get("converged") is not True
        or row.get("termination_reason") != certificate["termination_reason"]
    ):
        raise ValueError("Adhesion surface relaxation lacks matching convergence evidence.")


def _derive_surface_energy(
    energy: Any,
    references: ReferenceEnergySet,
    convention: EnergyConvention,
) -> InterfacialEnergyResult:
    from calm.interface.refinement.relaxation import EnergyResult
    from calm.interface.model import Interface

    if not isinstance(energy, EnergyResult):
        raise TypeError("energy must be an EnergyResult.")
    if references.origin not in {"calculated_isolated_surfaces", "manual_reference_settings"}:
        raise IncompatibleReferenceError("Surface work requires compatible isolated-surface reference evidence.")
    if energy.interface.scientific_id != references.target_interface_id:
        raise IncompatibleReferenceError("Raw energy and references target different exact interface states.")
    target_interface = references.interface
    if not isinstance(target_interface, Interface):
        raise ValueError("Surface reference set is not bound to a standalone Interface.")
    if convention.formula == "work_of_adhesion_relaxed_surfaces":
        energy_target_uid = energy.calculator_evidence.get("calculator_uid")
        if energy_target_uid != references.calculator_evidence.get("calculator_uid"):
            raise IncompatibleReferenceError("Interface energy calculator is incompatible with adhesion references.")
        target_relaxation_evidence = (
            references.compatibility.get("manual_reference_evidence", {}).get("interface_relaxation")
            if references.origin == "manual_reference_settings"
            else references.compatibility.get("target_relaxation")
        )
        if target_relaxation_evidence is None:
            raise ValueError("Work of adhesion requires the converged interface RelaxationResult.")
        _check_adhesion_relaxation(
            target_relaxation_evidence, target=target_interface,
            manual=references.origin == "manual_reference_settings",
        )
        if target_relaxation_evidence.get("calculator_uid") != energy_target_uid:
            raise IncompatibleReferenceError("Work of adhesion target relaxation evidence is incompatible.")
        target_atoms = references.interface.to_ase()
        from calm.slab.oriented.cell_contract import validate_interface_deformation_provenance

        target_provenance = validate_interface_deformation_provenance(
            target_atoms, require_source=True
        )
        cumulative = target_provenance.get("calm:interface_relaxation_deformation")
        if cumulative is not None and not np.allclose(
            np.asarray(cumulative["F_relaxation_interface"], dtype=float),
            np.eye(3),
            atol=1e-12,
            rtol=0.0,
        ):
            raise ValueError("Work of adhesion requires a fixed-cell interface relaxation.")
    if references.convention.to_dict() != convention.to_dict():
        raise IncompatibleReferenceError("Reference set convention does not match requested convention.")
    if not isfinite(float(energy.total_energy_eV)) or energy.status != "completed":
        raise ValueError("Raw target energy result is incomplete or non-finite.")
    if energy.calculator_evidence.get("status") != "identified" or not energy.calculator_evidence.get("calculator_uid"):
        raise ValueError("Manual references require identified target-energy calculator evidence.")
    target_uid = energy.calculator_evidence.get("calculator_uid")
    reference_uid = references.calculator_evidence.get("calculator_uid")
    if (
        energy.calculator_evidence.get("status") != "identified"
        or references.calculator_evidence.get("status") != "identified"
        or not target_uid
        or target_uid != reference_uid
    ):
        raise IncompatibleReferenceError("Raw target energy and surface references require the same identified calculator.")
    target_atoms = energy.interface.to_ase()
    if _structure_fingerprint(target_atoms) != references.compatibility["target_structure_fingerprint"]:
        raise IncompatibleReferenceError("Surface references were constructed for a different target geometry.")
    if convention.n_interfaces != 2 or references.compatibility.get("n_interfaces") != 2:
        raise ValueError("Two-contact surface work requires n_interfaces=2.")
    if convention.area_source != "authoritative_interface_area":
        raise ValueError("Surface work requires authoritative interface area normalization.")
    expected_area = _finite_positive_area(energy.interface, convention)
    if expected_area != references.compatibility.get("normalization_area_A2"):
        raise ValueError("Surface references do not share the target interface normalization area.")
    expected_contact = target_atoms.info.get("calm:interface_construction", {}).get(
        "normal_contact_convention"
    )
    if expected_contact != "periodic_bicrystal_two_contacts":
        raise ValueError("Surface work requires a corrected two-contact periodic target.")
    if expected_contact != references.compatibility.get("target_contact_convention"):
        raise ValueError("Surface references do not match the target contact convention.")
    a, b = references.references
    if not all(isinstance(ref, SurfaceReference) for ref in (a, b)):
        raise IncompatibleReferenceError("Expected two isolated-surface references.")
    for reference, side, indices in (
        (a, "a", energy.interface.side_a_indices),
        (b, "b", energy.interface.side_b_indices),
    ):
        expected_atoms = target_atoms[indices]
        if references.origin == "manual_reference_settings" and (
            references.compatibility["interface_compositions"][side] != _reduced_composition(expected_atoms.numbers)
        ):
            raise ValueError(f"Manual surface {side.upper()} composition evidence differs from target.")
        observed_atoms = reference.atoms
        if not np.array_equal(observed_atoms.numbers, expected_atoms.numbers):
            raise ValueError(f"Surface reference {side.upper()} composition or membership differs from target.")
        if _structure_fingerprint(observed_atoms) != reference.structure_fingerprint:
            raise ValueError(f"Surface reference {side.upper()} geometry evidence is inconsistent.")
        if not np.array_equal(observed_atoms.pbc, np.asarray([True, True, True])):
            raise ValueError(f"Surface reference {side.upper()} must be periodic in its isolated cell.")
        geometry = references.compatibility["surface_reference_geometry"][side]
        if references.origin == "calculated_isolated_surfaces":
            # Earlier snapshots stored only the two per-side declarations.
            if "reference_vacuum_A" in references.compatibility:
                declared = positive_finite_float(
                    "reference_vacuum", references.compatibility["reference_vacuum_A"]
                )
            else:
                surface = energy.interface.surface_a if side == "a" else energy.interface.surface_b
                declared = surface.vacuum_per_side
            if reference.vacuum_padding_A != declared:
                raise ValueError(f"Surface reference {side.upper()} vacuum differs from the calculation.")
        initial, padding, cleavage = _isolated_surface_atoms(
            energy.interface, side, reference_vacuum=geometry["vacuum_padding_per_side_A"],
            target_atoms=target_atoms,
        )
        _check_isolated_cell(
            observed_atoms, initial, side, padding, reference.vacuum_padding_A, reference.cell_height_A,
            relaxed=convention.formula == "work_of_adhesion_relaxed_surfaces",
        )
        if (convention.formula == "work_of_separation_unrelaxed_surfaces"
                and not _periodic_positions_match(observed_atoms, initial)):
            raise IncompatibleReferenceError(
                f"Unrelaxed surface {side.upper()} geometry differs from the target cleavage."
            )
        if not np.isclose(geometry["cell_height_A"], reference.cell_height_A, atol=1e-9, rtol=0):
            raise ValueError(f"Surface reference {side.upper()} recorded vacuum or cell height differs.")
        if references.origin == "calculated_isolated_surfaces":
            for key in ("normal_span_A", "in_plane_cell_ASE_rows_A"):
                if (np.shape(geometry.get(key)) != np.shape(cleavage[key])
                        or geometry.get(key) is None
                        or not np.allclose(geometry[key], cleavage[key], atol=1e-9, rtol=0)):
                    raise ValueError(f"Surface reference {side.upper()} cleavage {key} differs.")
        if reference.structure_fingerprint != geometry["reference_structure_fingerprint"]:
            raise ValueError(f"Surface reference {side.upper()} is incompatible with recorded geometry.")
        if tuple(geometry["target_atom_indices"]) != tuple(np.asarray(indices).tolist()):
            raise ValueError(f"Surface reference {side.upper()} target membership binding is inconsistent.")
    if convention.formula == "work_of_adhesion_relaxed_surfaces":
        if references.origin == "calculated_isolated_surfaces":
            for reference in references.references:
                _check_calculated_surface_relaxation(
                    reference, references.compatibility.get("relaxation_settings")
                )
        elif any(
            reference.convergence_evidence is None
            or reference.convergence_evidence.get("converged") is not True
            or reference.relaxation_settings is None
            or reference.relaxation_settings.get("relax_cell")
            or reference.convergence_evidence.get("calculator_uid") != reference_uid
            or reference.convergence_evidence.get("reference_target_interface_id") != references.target_interface_id
            for reference in references.references
        ):
            raise ValueError("Work of adhesion requires converged fixed-cell relaxation evidence for both surfaces.")
    elif any(reference.relaxation_settings is not None for reference in references.references):
        raise IncompatibleReferenceError("Unrelaxed work of separation cannot use relaxed surface references.")

    quantity, value, components = derive_thermodynamic_quantity(
        interface_total_energy_eV=energy.total_energy_eV,
        area_A2=expected_area,
        convention=convention.to_dict(),
        references={
            "surface_a_total_energy_eV": a.total_energy_eV,
            "surface_b_total_energy_eV": b.total_energy_eV,
        },
    )
    from calm.interface.energy.contract import EV_PER_A2_TO_J_PER_M2

    return InterfacialEnergyResult(
        energy=energy,
        references=references,
        convention=convention,
        quantity=quantity,
        numerator_eV=float(
            components[
                "adhesion_energy_eV"
                if convention.formula == "work_of_adhesion_relaxed_surfaces"
                else "separation_energy_eV"
            ]
        ),
        normalization_area_A2=expected_area,
        n_interfaces=2,
        denominator_A2=2.0 * expected_area,
        value_eV_per_A2=float(value),
        value_J_per_m2=float(value * EV_PER_A2_TO_J_PER_M2),
        components=components,
    )


@observed
def manual_reference_energies(
    energy: Any,
    *,
    convention: EnergyConvention,
    settings: Any,
) -> ReferenceEnergySet:
    """Bind declared reference energies to typed scientific evidence, without calculations."""
    from calm.interface.refinement.relaxation import EnergyResult

    if not isinstance(energy, EnergyResult):
        raise TypeError("energy must be an EnergyResult.")
    if not isinstance(convention, EnergyConvention):
        raise TypeError("convention must be an EnergyConvention.")
    if not isinstance(settings, ReferenceEnergySettings):
        raise TypeError("settings must be ReferenceEnergySettings.")
    settings.validate_for(convention, require_typed_evidence=True)
    return _assemble_manual_references(energy, convention, settings.reference_evidence, settings)


def _assemble_manual_references(energy, convention, evidence, settings=None):
    """Validate geometry and state first. Only supplied energies produce a reference set."""
    from calm.interface.model import Interface

    if convention.area_source != "authoritative_interface_area" or convention.n_interfaces != 2:
        raise ValueError("Manual references require authoritative area and n_interfaces=2.")
    if energy.status != "completed":
        raise ValueError("Manual references require one completed finite target energy.")
    ReferenceEnergySettings._finite(energy.total_energy_eV, name="target total_energy_eV")
    target = energy.interface
    if not isinstance(target, Interface) or target.candidate is None:
        raise TypeError("Manual references require a standalone candidate-built Interface.")
    target_atoms = target.to_ase()
    construction = target_atoms.info.get("calm:interface_construction", {})
    if construction.get("schema") != "calm.interface_construction.v2" or construction.get(
        "normal_contact_convention"
    ) != "periodic_bicrystal_two_contacts":
        raise ValueError("Manual references require the corrected two-contact periodic target.")
    if not isinstance(evidence, ManualReferenceEvidence):
        raise ValueError("reference_evidence must be ManualReferenceEvidence.")
    if evidence.target_interface_id != target.scientific_id:
        raise IncompatibleReferenceError("Manual reference evidence belongs to a different exact target state.")
    if _structure_fingerprint(target_atoms) != evidence.target_structure_fingerprint:
        raise IncompatibleReferenceError("Manual reference evidence target geometry is incompatible.")
    uid = evidence.calculator_uid
    if (
        evidence.calculator_status != "identified"
        or not uid
        or energy.calculator_evidence.get("status") != "identified"
        or energy.calculator_evidence.get("calculator_uid") != uid
    ):
        raise IncompatibleReferenceError("Manual reference evidence and target energy require one identified calculator.")
    # The snapshot codec replays this declaration from its UID alone.
    # Derivation always checks the actual target energy's full evidence.
    if energy.calculator_evidence.get("spec") is not None or energy.calculator_evidence.get("resource_sha256"):
        _require_resources(energy.calculator_evidence, {})
    if evidence.normal_contact_convention != "periodic_bicrystal_two_contacts":
        raise ValueError("Manual evidence does not identify the supported periodic bicrystal.")
    area = _finite_positive_area(target, convention)
    if evidence.area_A2 != area:
        raise IncompatibleReferenceError("Manual reference evidence area is incompatible with target.")

    target_sides = (target_atoms[target.side_a_indices], target_atoms[target.side_b_indices])
    interface_relaxation = None
    if convention.formula == INTERFACE_EXCESS_STRAINED_BULK_FORMULA:
        if evidence.reference_kind != "strained_bulk":
            raise ValueError("Strained-bulk convention requires strained-bulk geometry evidence.")
        if any(value is None for value in (
            evidence.interface_formula_units, evidence.reference_formula_units,
            evidence.deformation_gradients, evidence.source_formula_counts,
        )):
            raise ValueError("Strained-bulk manual references require counts, formula, deformation and position geometry evidence.")
        for pair in (evidence.interface_formula_units, evidence.reference_formula_units,
                     evidence.deformation_gradients, evidence.source_formula_counts):
            if len(pair) != 2:
                raise ValueError("Supply ordered A and B bulk evidence.")
        counts = evidence.interface_formula_units
        if settings is not None:
            counts = (settings.n_formula_units_a, settings.n_formula_units_b)
            values = (settings.bulk_a_eV_per_formula_unit, settings.bulk_b_eV_per_formula_unit)
        refs = []
        geometry = _ReferenceGeometry.from_atoms(target_atoms)
        for i, side in enumerate(("a", "b")):
            formula = _reduced_composition(target_sides[i].numbers)
            if dict(evidence.source_formula_counts[i]) != formula:
                raise ValueError(f"Manual side {side.upper()} reduced composition is incompatible with target.")
            if _formula_units(target_sides[i].numbers, formula, name=f"Target side {side.upper()}") != counts[i]:
                raise ValueError(f"Manual formula-unit count for side {side.upper()} disagrees with target.")
            if evidence.interface_formula_units[i] != counts[i]:
                raise ValueError(f"Manual interface formula-unit evidence for side {side.upper()} is inconsistent.")
            if any(isinstance(n, bool) or not isinstance(n, Integral) or n < 1 for n in (
                evidence.reference_formula_units[i], evidence.interface_formula_units[i],
            )):
                raise ValueError(f"Manual reference formula-unit count for side {side.upper()} must be positive.")
            expected_atoms, expected_deformation, _ = _reference_atoms(target, side, geometry=geometry)
            reference_atoms = evidence.reference_atoms[i]
            deformation = np.asarray(evidence.deformation_gradients[i], dtype=float)
            if deformation.shape != (3, 3) or not np.allclose(deformation, expected_deformation, atol=1e-12, rtol=1e-12):
                raise ValueError(f"Manual deformation for side {side.upper()} differs from target provenance.")
            reference_atoms = evidence.reference_atoms[i]
            if not np.array_equal(reference_atoms.numbers, expected_atoms.numbers):
                raise ValueError(f"Manual strained-bulk side {side.upper()} composition differs from target reference.")
            if not np.array_equal(reference_atoms.pbc, [True, True, True]):
                raise ValueError("Strained-bulk manual reference cells must be fully periodic.")
            if not np.allclose(reference_atoms.cell.array, expected_atoms.cell.array, atol=1e-10, rtol=1e-12):
                raise IncompatibleReferenceError(f"Manual strained-bulk cell for side {side.upper()} is incompatible with target deformation.")
            if not _periodic_positions_match(reference_atoms, expected_atoms):
                raise IncompatibleReferenceError(f"Manual strained-bulk positions for side {side.upper()} are incompatible with scaled-position geometry.")
            if _formula_units(reference_atoms.numbers, formula, name=f"Reference side {side.upper()}") != evidence.reference_formula_units[i]:
                raise ValueError(f"Manual reference formula-unit evidence for side {side.upper()} is inconsistent.")
            if settings is None:
                continue
            refs.append(StrainedBulkReference(
                side=side,
                total_energy_eV=float(values[i]) * evidence.reference_formula_units[i],
                energy_eV_per_formula_unit=float(values[i]),
                n_formula_units=counts[i],
                reference_formula_units=evidence.reference_formula_units[i],
                reduced_composition=formula,
                deformation_gradient_conventional=tuple(map(tuple, deformation.tolist())),
                deformation_evidence={"manual_typed_evidence": True},
                structure_fingerprint=_structure_fingerprint(reference_atoms),
                calculator_evidence={"status": "identified", "calculator_uid": uid},
                _atoms=reference_atoms,
            ))
        manual_refs = tuple(refs)
    else:
        kind = "unrelaxed_isolated_surfaces" if convention.formula == "work_of_separation_unrelaxed_surfaces" else "relaxed_isolated_surfaces"
        if evidence.reference_kind != kind:
            raise IncompatibleReferenceError("Manual surface convention requires matching isolated-surface geometry evidence.")
        if evidence.surface_relaxations is not None and len(evidence.surface_relaxations) != 2:
            raise ValueError("Supply ordered A and B surface relaxation evidence.")
        if evidence.vacuum_padding_A is None or len(evidence.vacuum_padding_A) != 2:
            raise ValueError("Manual surface evidence requires vacuum padding for sides A and B.")
        refs = []
        for i, side in enumerate(("a", "b")):
            observed = evidence.reference_atoms[i]
            initial, padding, _ = _isolated_surface_atoms(
                target, side, reference_vacuum=evidence.vacuum_padding_A[i],
                target_atoms=target_atoms,
            )
            if not np.array_equal(observed.numbers, target_sides[i].numbers):
                raise IncompatibleReferenceError(f"Manual surface side {side.upper()} membership differs from target.")
            if not np.array_equal(observed.pbc, [True, True, True]):
                raise ValueError("Manual isolated-surface references must be periodic.")
            if not np.allclose(observed.cell.array[:2], initial.cell.array[:2], atol=1e-10, rtol=1e-12):
                raise IncompatibleReferenceError(f"Manual surface side {side.upper()} in-plane cell differs from target cleavage.")
            if kind == "unrelaxed_isolated_surfaces" and not _periodic_positions_match(observed, initial):
                raise IncompatibleReferenceError(f"Manual surface side {side.upper()} intrablock geometry differs from target cleavage.")
            _check_isolated_cell(
                observed, initial, side, padding, evidence.vacuum_padding_A[i],
                float(np.linalg.norm(observed.cell.array[2])), relaxed=kind == "relaxed_isolated_surfaces",
            )
            relaxation_row = None if evidence.surface_relaxations is None else evidence.surface_relaxations[i]
            if convention.formula == "work_of_adhesion_relaxed_surfaces":
                if not isinstance(relaxation_row, Mapping):
                    raise ValueError("Manual adhesion requires terminal state and convergence evidence for both surfaces.")
                if relaxation_row.get("reference_target_interface_id") != target.scientific_id or relaxation_row.get("calculator_uid") != uid:
                    raise ValueError("Manual surface relaxation evidence target/calculator is incompatible.")
                _check_adhesion_relaxation(relaxation_row, surface=True, manual=True)
                for key, expected in (
                    ("atom_numbers", initial.numbers),
                    ("initial_cell_ASE_rows_A", initial.cell.array),
                    ("terminal_cell_ASE_rows_A", observed.cell.array),
                ):
                    if key in relaxation_row and not np.array_equal(relaxation_row[key], expected):
                        raise ValueError(f"Manual surface relaxation {key} differs from supplied geometry.")
                if relaxation_row.get("initial_structure_fingerprint") != _structure_fingerprint(initial):
                    raise ValueError("Manual surface relaxation initial structure is not target cleavage geometry.")
                if relaxation_row.get("terminal_structure_fingerprint") != _structure_fingerprint(observed):
                    raise ValueError("Manual surface relaxation terminal structure does not match supplied geometry.")
                if not np.array_equal(initial.numbers, observed.numbers) or not np.array_equal(initial.cell.array, observed.cell.array):
                    raise ValueError("Manual surface relaxation changed atom membership or fixed cell.")
            if settings is None:
                continue
            refs.append(SurfaceReference(
                side=side,
                total_energy_eV=float((settings.surface_a_total_energy_eV, settings.surface_b_total_energy_eV)[i]),
                structure_fingerprint=_structure_fingerprint(observed),
                calculator_evidence={"status": "identified", "calculator_uid": uid},
                vacuum_padding_A=float(evidence.vacuum_padding_A[i]),
                cell_height_A=float(np.linalg.norm(observed.cell.array[2])),
                relaxation_settings=None if relaxation_row is None else dict(relaxation_row["settings"]),
                convergence_evidence=relaxation_row,
                _atoms=observed,
            ))
        if convention.formula == "work_of_adhesion_relaxed_surfaces":
            interface_relaxation = evidence.interface_relaxation
            _check_adhesion_relaxation(interface_relaxation, target=target, manual=True)
            if interface_relaxation.get("calculator_uid") != uid:
                raise ValueError("Manual adhesion requires matching converged fixed-cell interface relaxation evidence.")
        manual_refs = tuple(refs)
    if settings is None:
        return None
    compatibility = {
        "target_interface_id": target.scientific_id,
        "target_structure_fingerprint": _structure_fingerprint(target_atoms),
        "normal_contact_convention": "periodic_bicrystal_two_contacts",
        "target_contact_convention": "periodic_bicrystal_two_contacts",
        "area_source": convention.area_source,
        "normalization_area_A2": area,
        "n_interfaces": 2,
        "calculator_uid": uid,
        "interface_compositions": {s: _reduced_composition(x.numbers) for s, x in zip(("a", "b"), target_sides, strict=True)},
        "interface_formula_units": None if convention.formula != INTERFACE_EXCESS_STRAINED_BULK_FORMULA else {"a": settings.n_formula_units_a, "b": settings.n_formula_units_b},
        "reference_formula_units": None if evidence.reference_formula_units is None else {"a": evidence.reference_formula_units[0], "b": evidence.reference_formula_units[1]},
        "source_bulk_formulas": None if evidence.source_formula_counts is None else {"a": dict(evidence.source_formula_counts[0]), "b": dict(evidence.source_formula_counts[1])},
        "deformation": None if evidence.deformation_gradients is None else {"a": {"gradient": np.asarray(evidence.deformation_gradients[0]).tolist()}, "b": {"gradient": np.asarray(evidence.deformation_gradients[1]).tolist()}},
        "surface_reference_geometry": None if not convention.formula.startswith("work_of_") else {s: {"target_atom_indices": (target.side_a_indices if s == "a" else target.side_b_indices).tolist(), "reference_structure_fingerprint": r.structure_fingerprint, "vacuum_padding_per_side_A": r.vacuum_padding_A, "cell_height_A": r.cell_height_A} for s, r in zip(("a", "b"), manual_refs, strict=True)},
    }
    compatibility["manual_reference_evidence"] = {
        "source": "typed_external_geometry_and_calculation_evidence",
        "reference_set_target_id": target.scientific_id,
        "calculator_uid": uid,
        "units": "eV",
        "independent_energy_verification": False,
        "declared_metadata": dict(settings.metadata),
        "interface_relaxation": (
            interface_relaxation
            if convention.formula == "work_of_adhesion_relaxed_surfaces"
            else None
        ),
        "surface_relaxations": evidence.surface_relaxations,
    }
    return ReferenceEnergySet(
        interface=target,
        target_interface_id=target.scientific_id,
        convention=convention,
        references=manual_refs,
        calculator_evidence={"status": "identified", "calculator_uid": uid},
        compatibility=compatibility,
        origin="manual_reference_settings",
        _manual_evidence=(
            evidence,
            settings.to_dict(),
        ),
    )


def _validated_terminal_interface(target: Any) -> Any:
    """Bind all calculated references to the same completed relaxation."""
    interface = target.interface
    if target.converged is not True or interface is None or target.status != "completed":
        raise ValueError("Strained-bulk references require a converged terminal interface.")
    if (
        interface.stage != "relaxed"
        or target.terminal_interface is None
        or interface.scientific_id != target.terminal_interface.scientific_id
    ):
        raise ValueError("Relaxation result does not identify its terminal interface.")
    history = interface.history[-1]
    if history.get("input_interface_id") != target.input_interface.scientific_id:
        raise ValueError("Relaxation result parent identity is inconsistent.")
    if history.get("settings") != target.settings.to_dict():
        raise ValueError("Relaxation result effective controls do not match its interface history.")
    evidence = target.calculator_evidence
    if (
        evidence.get("status") != "identified"
        or evidence.get("calculator_uid") != history.get("calculator_uid")
        or history.get("converged") is not True
        or history.get("n_steps") != target.n_steps
        or history.get("termination_reason") != target.termination_reason
        or target.optimizer_reported_converged is not (target.termination_reason == "converged")
    ):
        raise ValueError("Relaxation result lacks complete matching calculator/convergence evidence.")
    for key in ("max_force_eV_per_A", "optimizer_residual_eV_per_A"):
        residual = float(history.get(key, float("nan")))
        if not isfinite(residual) or residual != getattr(target, key):
            raise ValueError(f"Relaxation terminal evidence has inconsistent {key}.")
        if not 0 <= residual <= target.settings.fmax:
            raise ValueError("References require interface convergence at the effective force tolerance.")
    return interface


@observed
def evaluate_reference_energies(
    target: Any,
    *,
    convention: EnergyConvention,
    potential: Any = None,
    calculator: Any = None,
    surface_relaxation: Any = None,
    reference_vacuum: float | None = None,
    settings: EnergySettings | None = None,
    **controls: Any,
) -> ReferenceEnergySet:
    """Calculate strained-bulk or isolated-surface references for one exact target.

    For separation and adhesion, ``reference_vacuum`` is the positive finite
    padding in Å on each side of each cleaved slab. Omit it (or pass None)
    for 10 Å per side, independent of surface generation and both interface
    gaps. The target is unchanged. Strained-bulk references reject padding.
    """
    from calm.interface.model import Interface
    from calm.interface.refinement.relaxation import RelaxationResult

    surface_formulas = {
        "work_of_separation_unrelaxed_surfaces",
        "work_of_adhesion_relaxed_surfaces",
    }
    if convention is None or not isinstance(convention, EnergyConvention):
        raise TypeError("convention must be an EnergyConvention.")
    convention.validate()
    is_surface = convention.formula in surface_formulas
    if reference_vacuum is not None and not is_surface:
        raise ValueError("reference_vacuum is only supported for isolated-surface references.")
    if surface_relaxation is not None and (
        not is_surface or convention.formula != "work_of_adhesion_relaxed_surfaces"
    ):
        raise ValueError("surface_relaxation is supported only for relaxed-surface adhesion.")
    if convention.formula == "work_of_adhesion_relaxed_surfaces":
        from calm.interface.settings import RelaxSettings

        if not isinstance(surface_relaxation, RelaxSettings):
            raise ValueError("Relaxed-surface adhesion requires surface_relaxation settings.")
        surface_relaxation.validate()
        if surface_relaxation.relax_cell:
            raise ValueError("Relaxed-surface adhesion requires fixed-cell surface relaxation.")
        if surface_relaxation.fmax <= 0 or surface_relaxation.steps < 1:
            raise ValueError("Relaxed-surface adhesion requires positive fmax and step count.")
    resolved_calculator = controls.pop("_resolved_calculator", None)
    if settings is not None and controls:
        raise TypeError("Use either settings= or energy controls, not both.")
    effective_settings = EnergySettings(**controls) if settings is None else settings
    if not isinstance(effective_settings, EnergySettings):
        raise TypeError("settings must be EnergySettings.")
    effective_settings.validate()
    convention.reference_capability().raise_for_calculated_references()
    if effective_settings.mode != "single_point":
        raise ValueError("Strained-bulk reference calculations require single_point energy mode.")
    if resolved_calculator is None:
        if (calculator is None) == (potential is None):
            raise ValueError("Provide exactly one of calculator= or potential=.")
        calculator_scope = resolve_calculator(calculator=calculator, potential=potential)
    else:
        if calculator is not None or potential is not None:
            raise ValueError("A resolved calculator cannot be combined with calculator= or potential=.")
        calculator_scope = nullcontext(resolved_calculator)
    if isinstance(target, RelaxationResult):
        interface = _validated_terminal_interface(target)
        if is_surface and target.settings.relax_cell:
            raise UnsupportedOperationError("Surface references require a fixed-cell relaxed interface.")
    elif isinstance(target, Interface):
        if convention.formula == "work_of_adhesion_relaxed_surfaces":
            raise UnsupportedOperationError("Work of adhesion requires a converged fixed-cell relaxation result.")
        interface = target
    else:
        raise TypeError("target must be Interface or RelaxationResult.")
    if interface.candidate is None:
        raise TypeError("Target interface must be a standalone candidate-built snapshot.")
    if interface.stage != "built" and not isinstance(target, RelaxationResult):
        raise UnsupportedOperationError("A non-built interface requires its converged RelaxationResult evidence.")
    target_atoms = interface.to_ase()
    construction = target_atoms.info.get("calm:interface_construction", {})
    if (
        construction.get("schema") != "calm.interface_construction.v2"
        or construction.get("normal_contact_convention")
        != "periodic_bicrystal_two_contacts"
    ):
        raise ValueError("Strained-bulk excess requires a corrected two-contact periodic bicrystal.")
    if convention.n_interfaces != 2:
        raise ValueError(
            "The periodic_bicrystal_two_contacts strained-bulk pathway requires n_interfaces=2."
        )
    if is_surface:
        return _evaluate_surface_references(
            interface=interface,
            target=target,
            convention=convention,
            reference_vacuum=(
                _DEFAULT_REFERENCE_VACUUM_A if reference_vacuum is None else reference_vacuum
            ),
            surface_relaxation=surface_relaxation,
            calculator=calculator,
            potential=potential,
            target_atoms=target_atoms,
        )
    target_state_id = interface.scientific_id
    if not np.array_equal(target_atoms.pbc, np.asarray([True, True, True])):
        raise ValueError("Strained-bulk excess target must remain fully periodic.")
    geometry = _ReferenceGeometry.from_atoms(target_atoms)
    prepared = {}
    for side, surface in (("a", interface.surface_a), ("b", interface.surface_b)):
        atoms, deformation, provenance = _reference_atoms(
            interface, side, geometry=geometry, surface=surface,
        )
        formula = provenance["source_bulk_formula"]
        count = _formula_units(
            target_atoms.numbers[
                interface.side_a_indices if side == "a" else interface.side_b_indices
            ],
            formula,
            name=f"Interface side {side.upper()}",
        )
        reference_count = _formula_units(
            atoms.numbers, formula, name=f"Strained bulk {side.upper()} reference"
        )
        prepared[side] = _BulkReferenceInput(
            atoms=atoms, formula=formula, interface_units=count, reference_units=reference_count,
            deformation=deformation, provenance=provenance,
            optimization=surface.material.optimization, material_state=surface.material.state,
        )

    with calculator_scope as resolved:
        evidence = dict(resolved.evidence)
        if evidence.get("status") != "identified" or not isinstance(evidence.get("calculator_uid"), str):
            raise ValueError("Calculated references require identified calculator evidence.")
        if isinstance(target, RelaxationResult):
            if target.calculator_evidence.get("calculator_uid") != evidence["calculator_uid"]:
                raise IncompatibleReferenceError("Relaxation and references require the same identified calculator.")
            _require_resources(evidence, target.calculator_evidence)
        source_ids = set()
        optimized_sides = []
        for entry in prepared.values():
            optimization = entry.optimization
            optimized = entry.material_state == "optimized_bulk" and optimization is not None
            optimized_sides.append(optimized)
            if optimized:
                source_calc = optimization.get("calculator", {})
                uid = source_calc.get("calculator_uid")
                if source_calc.get("status") != "identified" or not isinstance(uid, str) or not uid:
                    raise ValueError("Optimized source material lacks identified calculator evidence.")
                _require_resources(evidence, source_calc)
                source_ids.add(uid)
        if any(optimized_sides) and (
            not all(optimized_sides) or len(source_ids) != 1
        ):
            raise ValueError("Both optimized source materials must carry one common calculator identity.")
        if source_ids and source_ids != {evidence["calculator_uid"]}:
            raise ValueError("Reference calculator must match both optimized source-bulk calculators.")
        # Work only on detached ASE copies; calculations cannot attach runtime
        # state to the source Interface, Surface, Material, or reference result.
        evaluated = []
        report = current("evaluate_reference_energies")
        for side, entry in prepared.items():
            if report is not None:
                report.phase("Evaluating strained bulk " + side.upper())
                report.diagnostic("bulk_reference", side=side)
            atoms = entry.atoms.copy()
            attach_calculator(atoms, resolved.calculator)
            with calculator_execution(f"Strained-bulk side {side.upper()} evaluation failed"):
                total = scalar_energy_eV(
                    atoms.get_potential_energy(),
                    nonfinite_message=f"Strained-bulk side {side.upper()} energy is non-finite.",
                )
            evaluated.append(
                StrainedBulkReference(
                    side=side,
                    total_energy_eV=total,
                    energy_eV_per_formula_unit=total / entry.reference_units,
                    n_formula_units=entry.interface_units,
                    reference_formula_units=entry.reference_units,
                    reduced_composition=entry.formula,
                    deformation_gradient_conventional=tuple(
                        tuple(float(value) for value in row) for row in entry.deformation
                    ),
                    deformation_evidence=entry.provenance,
                    structure_fingerprint=_structure_fingerprint(atoms),
                    calculator_evidence=evidence,
                    _atoms=atoms,
                )
            )
    deformation_state = {
        side: {
            "gradient": [list(row) for row in entry.deformation],
            "evidence": entry.provenance,
            "target_side_numbers": target_atoms.numbers[
                interface.side_a_indices if side == "a" else interface.side_b_indices
            ].tolist(),
        }
        for side, entry in prepared.items()
    }
    compatibility = {
        "target_interface_id": target_state_id,
        "normal_contact_convention": construction["normal_contact_convention"],
        "interface_compositions": {side: entry.formula for side, entry in prepared.items()},
        "source_bulk_formulas": {side: entry.formula for side, entry in prepared.items()},
        "interface_formula_units": {side: entry.interface_units for side, entry in prepared.items()},
        "reference_formula_units": {side: entry.reference_units for side, entry in prepared.items()},
        "deformation": deformation_state,
        "area_source": convention.area_source,
        "normalization_area_A2": _finite_positive_area(interface, convention),
        "n_interfaces": int(convention.n_interfaces),
        "calculator_uid": evidence["calculator_uid"],
        "reference_mode": "unrelaxed_scaled_positions",
        "source_materials": {
            side: {
                "scientific_id": entry.provenance["source_material_scientific_id"],
                "optimized_total_energy_eV": (entry.optimization or {}).get("final_energy_eV"),
                "optimization_calculator_uid": (entry.optimization or {}).get("calculator", {}).get("calculator_uid"),
                "optimization_converged": bool(
                    (entry.optimization or {}).get("convergence_certificate", {}).get("converged")
                ),
            }
            for side, entry in prepared.items()
        },
    }
    return ReferenceEnergySet(
        interface=interface,
        target_interface_id=target_state_id,
        convention=convention,
        references=tuple(evaluated),
        calculator_evidence=evidence,
        compatibility=compatibility,
    )


def _validate_manual_declaration(references: ReferenceEnergySet) -> None:
    """Cross-check both constituents against the original typed declaration."""
    record = references._manual_evidence
    if not isinstance(record, tuple) or len(record) != 2:
        raise ValueError("Manual references require the original declaration.")
    evidence, settings = record
    if not isinstance(evidence, ManualReferenceEvidence) or not isinstance(settings, Mapping):
        raise ValueError("Invalid manual reference declaration.")
    ReferenceEnergySettings(**settings).validate_for(references.convention)
    if (
        evidence.target_interface_id != references.target_interface_id
        or evidence.area_A2 != references.compatibility.get("normalization_area_A2")
        or evidence.calculator_uid != references.calculator_evidence.get("calculator_uid")
        or evidence.target_structure_fingerprint != references.compatibility.get("target_structure_fingerprint")
    ):
        raise ValueError("Manual declaration target, calculator or area is inconsistent.")
    if evidence.reference_kind == "relaxed_isolated_surfaces":
        declared = references.compatibility["manual_reference_evidence"]
        _check_adhesion_relaxation(evidence.interface_relaxation, target=references.interface, manual=True)
        if (not evidence.surface_relaxations or len(evidence.surface_relaxations) != 2
                or declared.get("interface_relaxation") != evidence.interface_relaxation):
            raise ValueError("Inconsistent manual adhesion relaxation declarations.")
        recorded = declared.get("surface_relaxations")
        if recorded is None or len(recorded) != 2:
            raise ValueError("Missing manual surface relaxation evidence.")
        for ref, row, stored in zip(references.references, evidence.surface_relaxations, recorded, strict=True):
            _check_adhesion_relaxation(stored, surface=True, manual=True)
            _check_adhesion_relaxation(row, surface=True, manual=True)
            _check_adhesion_relaxation(ref.convergence_evidence, surface=True, manual=True)
            if (stored != _freeze(row) or ref.convergence_evidence != stored
                    or ref.relaxation_settings != row["settings"]):
                raise ValueError("Inconsistent manual surface relaxation evidence.")
    for i, ref in enumerate(references.references):
        if (
            evidence.reference_geometry_fingerprints[i] != ref.structure_fingerprint
            or _structure_fingerprint(evidence.reference_atoms[i]) != ref.structure_fingerprint
        ):
            raise ValueError("Manual reference geometry differs from the declaration.")
        if isinstance(ref, StrainedBulkReference):
            if (
                evidence.reference_kind != "strained_bulk"
                or settings.get(f"bulk_{ref.side}_eV_per_formula_unit") != ref.energy_eV_per_formula_unit
                or settings.get(f"n_formula_units_{ref.side}") != ref.n_formula_units
                or not evidence.interface_formula_units or evidence.interface_formula_units[i] != ref.n_formula_units
                or not evidence.reference_formula_units or evidence.reference_formula_units[i] != ref.reference_formula_units
                or not evidence.source_formula_counts or evidence.source_formula_counts[i] != ref.reduced_composition
            ):
                raise ValueError("Manual bulk energy, formula or composition differs from the declaration.")
        else:
            if settings.get(f"surface_{ref.side}_total_energy_eV") != ref.total_energy_eV:
                raise ValueError("Manual surface energy differs from the declaration.")
            if (evidence.vacuum_padding_A is None or len(evidence.vacuum_padding_A) != 2
                    or evidence.vacuum_padding_A[i] != ref.vacuum_padding_A):
                raise ValueError("Manual surface vacuum differs from the declaration.")


def _check_formula_count(count: int, recorded: int, expected: int, side: str) -> None:
    if any(
        isinstance(value, bool) or not isinstance(value, Integral) or value != expected
        for value in (count, recorded)
    ):
        raise IncompatibleReferenceError(f"Reference side {side.upper()} formula-unit count is inconsistent.")


def _check_reference_deformation(
    interface: Any, geometry: _ReferenceGeometry, surface: Any,
    reference: StrainedBulkReference, record: Mapping, *, calculated: bool,
) -> np.ndarray:
    """Validate both declarations against the target, without rebuilding the bulk."""
    side = reference.side
    expected, provenance = _reference_deformation(interface, side, geometry, surface)
    for value in (reference.deformation_gradient_conventional, record.get("gradient")):
        gradient = np.asarray(value, dtype=float)
        if (
            gradient.shape != (3, 3) or not np.isfinite(gradient).all()
            or np.linalg.det(gradient) <= 0
            or not np.allclose(gradient, expected, atol=1e-12, rtol=1e-12)
        ):
            raise IncompatibleReferenceError(
                f"Reference side {side.upper()} deformation differs from the target."
            )
    if calculated:
        evidence = reference.deformation_evidence
        if (
            record.get("evidence") != evidence
            or any(evidence.get(key) != _freeze(value) for key, value in provenance.items())
            or evidence.get("F_total_reference_conventional")
            != reference.deformation_gradient_conventional
        ):
            raise IncompatibleReferenceError(
                f"Reference side {side.upper()} deformation evidence differs from the source."
            )
    return expected


@observed
def derive_interfacial_energy(
    energy: Any,
    references: ReferenceEnergySet,
    *,
    convention: EnergyConvention,
) -> InterfacialEnergyResult:
    """Validate compatible exact-state evidence and derive excess density."""
    from calm.interface.refinement.relaxation import EnergyResult

    if not isinstance(energy, EnergyResult):
        raise TypeError("energy must be an EnergyResult.")
    if not isinstance(references, ReferenceEnergySet):
        raise TypeError("references must be a calculated ReferenceEnergySet.")
    if not isinstance(convention, EnergyConvention):
        raise TypeError("convention must be an EnergyConvention.")
    convention.validate()
    compatibility = references.compatibility
    if references.status != "completed":
        raise ValueError("Incomplete reference energy set.")
    if compatibility.get("area_source") != references.convention.area_source:
        raise ValueError("Reference area source differs from its declared convention.")
    if (
        compatibility.get("target_interface_id") != references.target_interface_id
        or references.interface.scientific_id != references.target_interface_id
        or compatibility.get("calculator_uid") != references.calculator_evidence.get("calculator_uid")
    ):
        raise ValueError("Reference set target or calculator binding is inconsistent.")
    if references.origin == "manual_reference_settings":
        _validate_manual_declaration(references)
    # Preserve the formula-specific diagnostics for unrelated specifications.
    if energy.calculator_evidence.get("calculator_uid") == references.calculator_evidence.get("calculator_uid"):
        _require_resources(energy.calculator_evidence, references.calculator_evidence)
    if convention.formula != INTERFACE_EXCESS_STRAINED_BULK_FORMULA:
        if convention.formula not in {
            "work_of_separation_unrelaxed_surfaces",
            "work_of_adhesion_relaxed_surfaces",
        }:
            raise UnsupportedOperationError("Unsupported standalone interfacial energy formula.")
        return _derive_surface_energy(energy, references, convention)
    if references.origin not in {"calculated_strained_bulk", "manual_reference_settings"}:
        raise IncompatibleReferenceError("Strained-bulk excess requires strained-bulk references.")
    if energy.interface.scientific_id != references.target_interface_id:
        raise IncompatibleReferenceError("Raw energy and reference set target different exact interface states.")
    if references.convention.to_dict() != convention.to_dict():
        raise IncompatibleReferenceError("Reference set convention does not match requested convention.")
    energy_uid = energy.calculator_evidence.get("calculator_uid")
    reference_uid = references.calculator_evidence.get("calculator_uid")
    if (
        energy.calculator_evidence.get("status") != "identified"
        or references.calculator_evidence.get("status") != "identified"
        or not energy_uid
        or energy_uid != reference_uid
    ):
        raise IncompatibleReferenceError("Raw target energy and references require the same identified calculator.")
    if not isfinite(float(energy.total_energy_eV)) or energy.status != "completed":
        raise ValueError("Raw target energy result is incomplete or non-finite.")
    if references.compatibility.get("normal_contact_convention") != "periodic_bicrystal_two_contacts":
        raise ValueError("Interfacial excess requires references for the corrected periodic bicrystal.")
    ref_a, ref_b = references.references
    if not all(isinstance(ref, StrainedBulkReference) for ref in (ref_a, ref_b)):
        raise IncompatibleReferenceError("Expected two strained-bulk references.")
    if ref_a.side != "a" or ref_b.side != "b":
        raise ValueError("Reference sides must be ordered A then B.")
    candidate = energy.interface.candidate
    target_atoms = energy.interface.to_ase()
    target_construction = target_atoms.info.get("calm:interface_construction", {})
    if references.origin == "manual_reference_settings" and (
        _structure_fingerprint(target_atoms) != compatibility["target_structure_fingerprint"]
    ):
        raise ValueError("Manual declaration target geometry is inconsistent.")
    if (
        target_construction.get("schema") != "calm.interface_construction.v2"
        or target_construction.get("normal_contact_convention")
        != "periodic_bicrystal_two_contacts"
    ):
        raise ValueError("Interfacial excess target is not a corrected two-contact periodic bicrystal.")
    if convention.n_interfaces != 2:
        raise ValueError(
            "The periodic_bicrystal_two_contacts strained-bulk pathway requires n_interfaces=2."
        )
    geometry = _ReferenceGeometry.from_atoms(target_atoms)
    for reference, surface, side_indices in zip(
        (ref_a, ref_b), (candidate.surface_a, candidate.surface_b),
        (energy.interface.side_a_indices, energy.interface.side_b_indices), strict=True
    ):
        source = surface.material.conventional_atoms()
        formula = _reduced_composition(source.numbers)
        if dict(reference.reduced_composition) != formula:
            raise IncompatibleReferenceError(f"Reference side {reference.side.upper()} composition is incompatible with target.")
        expected_count = _formula_units(
            target_atoms.numbers[side_indices], formula,
            name=f"Target interface side {reference.side.upper()}"
        )
        side = reference.side
        _check_formula_count(
            reference.n_formula_units, compatibility["interface_formula_units"][side], expected_count, side
        )
        if compatibility["interface_compositions"][side] != formula:
            raise IncompatibleReferenceError(f"Target side {side.upper()} composition evidence is inconsistent.")
        deformation_record = references.compatibility["deformation"][reference.side]
        gradient = _check_reference_deformation(
            energy.interface, geometry, surface, reference, deformation_record,
            calculated=references.origin == "calculated_strained_bulk",
        )
        reference_atoms = reference.atoms
        if _structure_fingerprint(reference_atoms) != reference.structure_fingerprint:
            raise ValueError(f"Reference side {reference.side.upper()} structure evidence changed.")
        if references.origin == "calculated_strained_bulk":
            material_id = surface.material.scientific_id
            if (
                reference.deformation_evidence.get("source_material_scientific_id") != material_id
                or reference.deformation_evidence.get("source_surface_scientific_id") != surface.scientific_id
                or compatibility["source_materials"][side]["scientific_id"] != material_id
                or not np.array_equal(deformation_record["target_side_numbers"], target_atoms.numbers[side_indices])
            ):
                raise IncompatibleReferenceError(f"Reference side {side.upper()} source differs from target.")
        # The target gradient fixes the expected cell and every scaled site.
        source.set_cell((gradient @ source.cell.array.T).T, scale_atoms=True)
        if not reference_atoms.pbc.all() or not _periodic_positions_match(reference_atoms, source):
            raise IncompatibleReferenceError(f"Reference side {side.upper()} geometry differs from strained source.")
        cell_count = _formula_units(reference_atoms.numbers, formula, name=f"Reference side {side.upper()}")
        _check_formula_count(
            reference.reference_formula_units, compatibility["reference_formula_units"][side], cell_count, side
        )
        # Calculations divide the total, declarations multiply the per-unit value.
        # Allow only roundoff from those operations, with no absolute energy floor.
        if not isclose(
            reference.total_energy_eV, reference.energy_eV_per_formula_unit * cell_count,
            rel_tol=4 * np.finfo(float).eps, abs_tol=0.0,
        ):
            raise ValueError(f"Reference side {side.upper()} total and per-formula energy are inconsistent.")
        if dict(references.compatibility["source_bulk_formulas"][reference.side]) != formula:
            raise ValueError(f"Reference side {reference.side.upper()} source-bulk formula evidence is inconsistent.")
    requested_area = _finite_positive_area(energy.interface, convention)
    if requested_area != references.compatibility["normalization_area_A2"]:
        raise ValueError("Reference normalization area differs from the target energy convention.")
    if convention.n_interfaces != references.compatibility["n_interfaces"]:
        raise ValueError("Interface multiplicity differs from the compatible reference convention.")
    area = requested_area
    quantity, value, components = derive_thermodynamic_quantity(
        interface_total_energy_eV=energy.total_energy_eV,
        area_A2=area,
        convention=convention.to_dict(),
        references={
            "bulk_a_eV_per_formula_unit": ref_a.energy_eV_per_formula_unit,
            "bulk_b_eV_per_formula_unit": ref_b.energy_eV_per_formula_unit,
            "n_formula_units_a": ref_a.n_formula_units,
            "n_formula_units_b": ref_b.n_formula_units,
        },
    )
    from calm.interface.energy.contract import EV_PER_A2_TO_J_PER_M2

    return InterfacialEnergyResult(
        energy=energy,
        references=references,
        convention=convention,
        quantity=quantity,
        numerator_eV=float(components["excess_energy_eV"]),
        normalization_area_A2=float(area),
        n_interfaces=int(convention.n_interfaces),
        denominator_A2=float(area * convention.n_interfaces),
        value_eV_per_A2=float(value),
        value_J_per_m2=float(value * EV_PER_A2_TO_J_PER_M2),
        components=components,
    )


__all__ = [
    "InterfacialEnergyResult",
    "ReferenceEnergySet",
    "StrainedBulkReference",
    "derive_interfacial_energy",
    "evaluate_reference_energies",
]
