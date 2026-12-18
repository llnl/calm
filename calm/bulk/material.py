"""Storage-independent snapshots of periodic bulk material states."""

from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from typing import Any

import numpy as np
from ase import Atoms
from ase.data import chemical_symbols
from ase.formula import Formula

from calm.operations.plotting import Plottable
from calm.bulk.bulk import Bulk
from calm.bulk.provenance import get_bulk_canonicalization_transforms
from calm.keys._canonical_v2 import (
    CanonicalIdentityDomain,
    canonical_identity_digest_v2,
)
from calm.operations.observation import ObservableInput
from calm.operations.reporting import reported
from calm.structure import input_properties
from calm.structure.validation import validate_atoms


_MATERIAL_SNAPSHOT_SCHEMA = "calm.scientific_snapshot"
_MATERIAL_SNAPSHOT_VERSION = 1


class Material(Plottable, ObservableInput):
    """An immutable snapshot of one periodic bulk geometry state.

    ``to_ase()`` returns the submitted geometry (ASE row-cell convention),
    while ``conventional_atoms()`` and ``primitive_atoms()`` return detached
    cells from the existing spglib-backed :class:`calm.bulk.bulk.Bulk`
    standardization. Lengths are in angstrom. Optimized states retain their
    original immutable input Material. Numeric ASE arrays, nested JSON
    metadata and FixAtoms constraints are retained. Live calculators are excluded.
    """

    __slots__ = (
        "_source_atoms",
        "_conventional_atoms",
        "_primitive_atoms",
        "_standardization",
        "_identity_payload",
        "_scientific_id",
        "_formula",
        "_optimization",
        "_input_material",
        "_state",
        "_sealed",
    )

    def __init__(self, *_: Any, **__: Any) -> None:
        raise TypeError("Use Material.from_ase(atoms) to create a validated snapshot.")

    def __setattr__(self, name: str, value: Any) -> None:
        if getattr(self, "_sealed", False):
            raise AttributeError("Material snapshots are immutable.")
        object.__setattr__(self, name, value)

    def __delattr__(self, name: str) -> None:
        raise AttributeError("Material snapshots are immutable.")

    @classmethod
    def from_ase(cls, atoms: Atoms, *, property_policy: str = "map") -> "Material":
        """Snapshot a fully periodic ASE bulk, including supported input properties.

        The default "map" maps scalar arrays and FixAtoms onto standardized
        cells. An ambiguous merge raises ValueError when that cell is requested.
        Choose "original_only" to retain properties on the submitted state
        and use geometry alone for standardized cells and slab generation.
        ASE CIF symmetry becomes descriptive JSON. CIF site kinds alone
        stay with the original input. Unsupported data raise before
        copying. The caller's atoms and calculator are never modified.
        """
        if not isinstance(atoms, Atoms):
            raise TypeError(f"atoms must be ase.Atoms, got {type(atoms).__name__}.")
        if property_policy not in ("map", "original_only"):
            raise ValueError("property_policy must be 'map' or 'original_only'.")
        atoms = input_properties.normalize_symmetry(atoms)
        input_properties.validate(atoms)
        invalid_species = [
            int(number)
            for number in atoms.numbers
            if int(number) <= 0 or int(number) >= len(chemical_symbols)
        ]
        if invalid_species:
            raise ValueError(
                "Material requires atomic numbers in ASE's supported element range "
                f"1..{len(chemical_symbols) - 1}; got {invalid_species}."
            )

        validate_atoms(atoms, expected_pbc=(True, True, True))
        source = input_properties.detached(atoms)
        bulk = Bulk(source)
        transforms = get_bulk_canonicalization_transforms(bulk.conv)
        if transforms is None:
            raise RuntimeError("Bulk standardization did not provide verified transforms.")

        conventional = bulk.conv.copy()
        primitive = bulk.prim.copy()
        conventional.calc = None
        primitive.calc = None
        standardization = transforms.to_dict()

        identity_payload = _material_identity_payload(
            source,
            conventional,
            primitive,
            standardization,
        )
        if input_properties.has_sites(source):
            standardization["property_transfer"] = input_properties.mapping(
                source, conventional, primitive, standardization, property_policy
            )
            identity_payload["site_properties"] = input_properties.encode(source)
        envelope = {
            "schema": _MATERIAL_SNAPSHOT_SCHEMA,
            "version": _MATERIAL_SNAPSHOT_VERSION,
            "kind": "material",
            "payload": identity_payload,
        }
        digest = canonical_identity_digest_v2(
            envelope,
            domain=CanonicalIdentityDomain.SCIENTIFIC_IDENTITY,
        )

        result = object.__new__(cls)
        result._sealed = False
        result._source_atoms = source
        result._conventional_atoms = conventional
        result._primitive_atoms = primitive
        result._standardization = deepcopy(standardization)
        result._identity_payload = identity_payload
        result._scientific_id = f"science:material:v1:{digest}"
        formula, _ = Formula(source.get_chemical_formula(mode="metal")).reduce()
        result._formula = str(formula)
        result._optimization = None
        result._input_material = None
        result._state = "unoptimized"
        result._sealed = True
        return result

    @classmethod
    def _from_ase(
        cls,
        atoms: Atoms,
        *,
        parent: "Material",
        optimization: Mapping[str, Any],
    ) -> "Material":
        """Create an optimized geometry retaining its originating evidence."""
        transfer = parent._standardization.get("property_transfer", {})
        result = cls.from_ase(atoms, property_policy=transfer.get("policy", "map"))
        evidence = deepcopy(dict(optimization))
        evidence["input_material_scientific_id"] = parent.scientific_id
        object.__setattr__(result, "_optimization", evidence)
        object.__setattr__(result, "_input_material", parent)
        object.__setattr__(result, "_state", "optimized_bulk")
        return result

    @property
    def formula(self) -> str:
        """Reduced chemical formula of the submitted bulk geometry."""

        return self._formula

    def __repr__(self) -> str:
        atoms = self._source_atoms
        cell_lengths = np.linalg.norm(np.asarray(atoms.cell.array), axis=1)
        return (
            f"Material(formula={self.formula!r}, atoms={len(atoms)}, "
            f"cell_lengths_A={tuple(float(x) for x in cell_lengths)!r}, "
            f"optimization={'present' if self.optimization is not None else 'None'}, "
            f"scientific_id={self.scientific_id!r})"
        )

    __str__ = __repr__

    @property
    def scientific_id(self) -> str:
        """Full exact, versioned identity of this ordered material snapshot."""

        return self._scientific_id

    @property
    def optimization(self) -> dict[str, Any] | None:
        """Detached calculator/optimizer evidence, if this is an optimized state."""

        return None if self._optimization is None else deepcopy(self._optimization)

    @property
    def input_material(self) -> "Material | None":
        """Immutable original Material used to construct this optimized state."""
        return self._input_material

    @property
    def state(self) -> str:
        """Bulk geometry state; does not independently prove convergence."""
        return self._state

    @property
    def standardization(self) -> dict[str, Any]:
        """Detached verified standardization controls and transformation record."""

        return deepcopy(self._standardization)

    def to_ase(self) -> Atoms:
        """Return a detached ASE copy of the submitted bulk state."""

        return input_properties.detached(self._source_atoms)

    def conventional_atoms(self) -> Atoms:
        """Return a detached standardized conventional ASE cell."""

        return input_properties.standardized(
            self._source_atoms, self._conventional_atoms, self._standardization, "conventional"
        )

    def primitive_atoms(self) -> Atoms:
        """Return a detached standardized primitive ASE cell."""

        return input_properties.standardized(
            self._source_atoms, self._primitive_atoms, self._standardization, "primitive"
        )

    def characterize(self, *, frame: str = "source") -> dict[str, Any]:
        """Describe composition, cell geometry, mass and symmetry in one frame.

        Choose source (default), conventional or primitive. Values include
        units and definitions. Ambiguous site transfer raises ValueError.
        """
        from calm.structure.descriptors import material_data

        if frame == "source":
            atoms = self._source_atoms
        elif frame == "conventional":
            atoms = self.conventional_atoms()
        elif frame == "primitive":
            atoms = self.primitive_atoms()
        else:
            raise ValueError("Choose frame='source', 'conventional' or 'primitive'.")
        return material_data(
            atoms, self.state, self._standardization, frame,
            masses_excluded=self._source_atoms.has("masses") and not atoms.has("masses"),
        )

    @reported
    def single_point(
        self,
        *,
        calculator: Any = None,
        potential: Any = None,
        properties: tuple[str, ...] = ("energy", "forces"),
    ) -> dict[str, Any]:
        """Evaluate explicit properties with one synchronous calculator runtime.

        Direct ASE calculators are borrowed. Potential specifications construct
        a fresh provider runtime for this call. Evaluation uses a detached ASE
        copy, never attaches mutable calculators to this immutable Material, and
        returns available configuration/provenance plus the computed values.
        Energy is a scalar in eV. Forces have shape (N, 3) in eV/Å with
        FixAtoms applied. Stress is in eV/Å³ in ASE order xx, yy, zz, yz,
        xz, xy. ASE converts a 3×3 stress tensor to this six-vector.
        Missing, nonfinite or malformed requested values raise
        CalculatorExecutionError. Unknown calculator identity stays unknown.
        """
        if (calculator is None) == (potential is None):
            raise ValueError("Provide exactly one of calculator= or potential=.")
        if potential is not None:
            from calm.calculators.runtime import resolve_calculator

            with resolve_calculator(potential=potential) as resolved:
                return self._evaluate_calculator(resolved, properties)
        from calm.calculators.runtime import resolve_calculator_instance

        resolved = resolve_calculator_instance(calculator=calculator)
        return self._evaluate_calculator(resolved, properties)

    def _evaluate_calculator(self, resolved: Any, properties: tuple[str, ...]):
        """Evaluate on detached working atoms under an existing runtime scope."""
        from calm.calculators.exceptions import CalculatorExecutionError
        from calm.calculators.runtime import attach_calculator

        if not isinstance(properties, tuple) or not properties:
            raise TypeError("properties must be a nonempty tuple of ASE property names.")
        supported = {"energy", "forces", "stress"}
        if any(not isinstance(name, str) or name not in supported for name in properties):
            raise ValueError(f"properties must be selected from {sorted(supported)}.")
        if len(set(properties)) != len(properties):
            raise ValueError("properties must not contain duplicates.")
        atoms = self.to_ase()
        attach_calculator(atoms, resolved.calculator)
        results = {}
        for name in properties:
            try:
                if name == "energy":
                    raw, shapes = atoms.get_potential_energy(), ((),)
                elif name == "forces":
                    # Validate before FixAtoms can hide a nonfinite component.
                    raw, shapes = atoms.get_forces(apply_constraint=False), ((len(atoms), 3),)
                else:
                    # Validate and promote before ASE averages tensor shear
                    # pairs. The only supported constraint is FixAtoms.
                    raw, shapes = atoms.calc.get_stress(atoms), ((6,), (3, 3))
                array = np.asarray(raw)
                if array.shape not in shapes or array.dtype.kind not in "iuf":
                    raise ValueError(f"Expected real numeric shape in {shapes}, got {array.shape} ({array.dtype}).")
                with np.errstate(over="raise", invalid="raise"):
                    value = array.astype(np.float64, copy=True)
                    if name == "stress" and value.ndim == 2:
                        from ase.stress import full_3x3_to_voigt_6_stress

                        value = full_3x3_to_voigt_6_stress(value)
                if not np.isfinite(value).all():
                    raise ValueError("Requested property must contain only finite values.")
                if name == "forces":
                    for constraint in atoms.constraints:
                        constraint.adjust_forces(atoms, value)
                results[name] = float(value) if name == "energy" else value
            except Exception as exc:
                raise CalculatorExecutionError(
                    f"Calculator failed while evaluating Material {name}: {type(exc).__name__}: {exc}"
                ) from exc
        return {
            "material_scientific_id": self.scientific_id,
            "calculator": deepcopy(resolved.evidence),
            "properties": results,
            "units": {name: {"energy": "eV", "forces": "eV/angstrom", "stress": "eV/angstrom^3"}[name] for name in properties},
        }


def _material_identity_payload(
    source: Atoms,
    conventional: Atoms,
    primitive: Atoms,
    transforms: dict[str, Any],
) -> dict[str, Any]:
    """Return the frozen Material v1 identity payload with exact typed arrays."""

    return {
        "optimization": None,
        "state": "unoptimized",
        "structure": _identity_structure(source),
        "standardization": {
            "angle_tolerance_deg": np.float64(transforms["angle_tolerance"]),
            "conventional_atomic_numbers": np.asarray(
                conventional.numbers, dtype=np.int64
            ),
            "conventional_cell_ASE_rows_A": np.asarray(
                conventional.cell.array, dtype=np.float64
            ),
            "conventional_cartesian_positions_A": np.asarray(
                conventional.positions, dtype=np.float64
            ),
            "conventional_to_primitive_col": np.asarray(
                transforms["conventional_to_primitive_col"], dtype=np.float64
            ),
            "no_idealize": bool(transforms["no_idealize"]),
            "origin_shift_standardized_frac": np.asarray(
                transforms["origin_shift_standardized_frac"], dtype=np.float64
            ),
            "primitive_atomic_numbers": np.asarray(
                primitive.numbers, dtype=np.int64
            ),
            "primitive_cell_ASE_rows_A": np.asarray(
                primitive.cell.array, dtype=np.float64
            ),
            "primitive_cartesian_positions_A": np.asarray(
                primitive.positions, dtype=np.float64
            ),
            "rigid_rotation_standardized_cart": np.asarray(
                transforms["rigid_rotation_standardized_cart"], dtype=np.float64
            ),
            "spglib_version": str(transforms["spglib_version"]),
            "symprec_A": np.float64(transforms["symprec"]),
            "transformation_matrix_input_from_standardized": np.asarray(
                transforms["transformation_matrix_input_from_standardized"],
                dtype=np.float64,
            ),
        },
    }


def _identity_structure(atoms: Atoms) -> dict[str, np.ndarray]:
    return {
        "atomic_numbers": np.asarray(atoms.numbers, dtype=np.int64),
        "cell_ASE_rows_A": np.asarray(atoms.cell.array, dtype=np.float64),
        "cartesian_positions_A": np.asarray(atoms.positions, dtype=np.float64),
        "pbc": np.asarray(atoms.pbc, dtype=np.bool_),
    }
