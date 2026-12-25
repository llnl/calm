"""Immutable realized slab snapshots and standalone surface generation."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from copy import deepcopy
from math import isfinite
from numbers import Integral, Real
from typing import Any

import numpy as np
from ase import Atoms

from calm.operations.plotting import Plottable
from calm.exceptions import WorkflowError
from calm.operations.observation import ObservableInput, observed
from calm.operations.reporting import current
from calm.bulk.bulk import Bulk
from calm.bulk.material import Material
from calm.keys._canonical_v2 import (
    CanonicalIdentityDomain,
    canonical_identity_digest_v2,
)
from calm.slab.oriented._thickness import (
    _closing_count,
    _conventional_floor,
    _CutSize,
    _SlabSizing,
    interplanar_spacing_A,
)
from calm.slab.oriented.terminations import (
    _analyze_terminations,
    _build_terminations,
    _minimum_cut_sizes,
)
from calm.slab.oriented.transforms import (
    ORIENTED_SLAB_TRANSFORMS_INFO_KEY,
    from_transforms_payload,
)
from calm.structure.standardization import exact_integer, nonnegative_finite_float



_SURFACE_SCHEMA = "calm.scientific_snapshot"
_SURFACE_VERSION = 1


class AmbiguousSelectionError(WorkflowError, LookupError):
    """Raised when a single requested selection has multiple matches."""


class Surface(Plottable, ObservableInput):
    """A realized, detached finite slab derived from one bulk ``Material``.

    The output ASE cell uses row vectors. ``basis`` exposes the first two
    realized cell vectors as columns in their global Cartesian xy frame. The
    requested ``vacuum_per_side`` is padding on each boundary; ``vacuum`` is
    the realized total unoccupied height along the surface normal. These values
    differ by construction (normally total vacuum is twice per-side padding).
    """

    __slots__ = (
        "_material",
        "_miller",
        "_atoms",
        "_termination_top",
        "_termination_bottom",
        "_termination_shift",
        "_termination_identity",
        "_termination_top_identity",
        "_termination_bottom_identity",
        "_termination_pair_identity",
        "_transforms",
        "_generation",
        "_scientific_id",
        "_identity_payload",
        "_basis",
        "_normal",
        "_area",
        "_thickness",
        "_wrapped_thickness",
        "_vacuum",
        "_vacuum_per_side",
        "_layers",
        "_sealed",
    )

    def __init__(self, *_: Any, **__: Any) -> None:
        raise TypeError("Surface objects are created by generate_surfaces().")

    def __setattr__(self, name: str, value: Any) -> None:
        if name == "_sealed" and getattr(self, "_sealed", False):
            raise AttributeError("Surface snapshot seal cannot be changed.")
        if getattr(self, "_sealed", False):
            raise AttributeError("Surface snapshots are immutable.")
        object.__setattr__(self, name, value)

    def __delattr__(self, name: str) -> None:
        raise AttributeError("Surface snapshots are immutable.")

    def snapshot_copy(self) -> "Surface":
        """Return a detached immutable snapshot sharing only the Material value."""

        duplicate = object.__new__(type(self))
        duplicate._sealed = False
        for name in self.__slots__:
            value = getattr(self, name)
            if name == "_material":
                copied = value
            elif name == "_atoms":
                copied = value.copy()
                copied.info = deepcopy(value.info)
                copied.calc = None
            elif isinstance(value, np.ndarray):
                copied = value.copy()
                copied.setflags(write=False)
            else:
                copied = deepcopy(value)
            setattr(duplicate, name, copied)
        object.__setattr__(duplicate, "_sealed", True)
        return duplicate

    @classmethod
    def _from_generated(
        cls,
        *,
        material: Material,
        atoms: Atoms,
        miller: tuple[int, int, int],
        layers: int,
        vacuum_per_side: float,
        size_mode: str,
        requested_layers: int | None,
        target_thickness: float | None,
        requested_miller: tuple[int, int, int],
        termination: dict[str, Any],
        generation_common: dict[str, Any],
    ) -> "Surface":
        transform_payload = atoms.info.get(ORIENTED_SLAB_TRANSFORMS_INFO_KEY)
        if transform_payload is None:
            raise ValueError("Generated slab lacks oriented-slab transform provenance.")
        transforms = from_transforms_payload(transform_payload).payload
        geometry = _geometry(atoms)
        area = float(np.linalg.norm(np.cross(atoms.cell.array[0], atoms.cell.array[1])))
        normal_vector = np.cross(atoms.cell.array[0], atoms.cell.array[1])
        normal = normal_vector / area
        heights = np.asarray(atoms.positions, dtype=np.float64) @ normal
        vacuum_info = transforms.get("vacuum_info") or {}
        # The selected-cut thickness is preserved before coordinate wrapping.
        # Using max(z)-min(z) on final wrapped coordinates can mistake the
        # inter-image gap for missing slab thickness when padding is small.
        thickness = float(vacuum_info.get("slab_thickness_z", heights.max() - heights.min()))
        vacuum_total = abs(float(np.dot(atoms.cell.array[2], normal))) - thickness
        if vacuum_total < 0.0 and abs(vacuum_total) <= 1e-10:
            vacuum_total = 0.0
        if not isfinite(vacuum_total) or vacuum_total < 0.0:
            raise ValueError("Generated slab has invalid realized total vacuum.")
        effective_per_side = vacuum_info.get("vacuum_per_side", vacuum_per_side)
        generation = {
            **deepcopy(generation_common),
            "size_mode": size_mode,
            "requested_layers": requested_layers,
            "target_thickness_A": target_thickness,
            "layers": int(layers),
            "thickness_A": thickness,
            "requested_vacuum_per_side_A": float(vacuum_per_side),
            "total_vacuum_A": float(vacuum_total),
        }
        if tuple(requested_miller) != tuple(miller):
            generation["requested_miller"] = list(requested_miller)
        if "cut_phase" in generation:
            _cut_phase(generation["cut_phase"])
            if generation["enumerate_all_terminations"] is not False or termination["termination_shift"] != 0:
                raise ValueError("An explicit cut must have one local result and no automatic enumeration.")
        identity_payload = {
            "material_scientific_id": material.scientific_id,
            "miller": np.asarray(miller, dtype=np.int64),
            "termination": {
                "top": _identity_tree(termination["termination_top_identity"]),
                "bottom": _identity_tree(termination["termination_bottom_identity"]),
                "pair": _identity_tree(termination["termination_pair_identity"]),
                "shift": int(termination["termination_shift"]),
                "cut_fractional": np.float64(termination["cut_fractional"]),
            },
            "structure": geometry,
            "basis_xy_col_A": np.asarray(atoms.cell.array[:2, :2].T, dtype=np.float64),
            "transform": _identity_tree(transforms),
            "generation": _identity_tree(generation),
        }
        envelope = {
            "schema": _SURFACE_SCHEMA,
            "version": _SURFACE_VERSION,
            "kind": "surface",
            "payload": identity_payload,
        }
        digest = canonical_identity_digest_v2(
            envelope,
            domain=CanonicalIdentityDomain.SCIENTIFIC_IDENTITY,
        )

        result = object.__new__(cls)
        result._sealed = False
        owned_atoms = atoms.copy()
        owned_atoms.info = deepcopy(atoms.info)
        owned_atoms.calc = None
        result._material = material
        result._miller = tuple(int(value) for value in miller)
        result._atoms = owned_atoms
        result._termination_top = str(termination["termination_top"])
        result._termination_bottom = str(termination["termination_bottom"])
        result._termination_shift = int(termination["termination_shift"])
        result._termination_identity = deepcopy(termination["termination_identity"])
        result._termination_top_identity = deepcopy(
            termination["termination_top_identity"]
        )
        result._termination_bottom_identity = deepcopy(
            termination["termination_bottom_identity"]
        )
        result._termination_pair_identity = deepcopy(
            termination["termination_pair_identity"]
        )
        result._transforms = deepcopy(transforms)
        result._generation = deepcopy(generation)
        result._scientific_id = f"science:surface:v1:{digest}"
        result._identity_payload = deepcopy(identity_payload)
        result._basis = np.asarray(atoms.cell.array[:2, :2].T, dtype=np.float64).copy()
        result._normal = np.asarray(normal, dtype=np.float64).copy()
        result._area = area
        result._thickness = thickness
        result._wrapped_thickness = float(heights.max() - heights.min())
        result._vacuum = float(vacuum_total)
        result._vacuum_per_side = float(effective_per_side)
        result._layers = int(layers)
        result._sealed = True
        return result

    @property
    def material(self) -> Material:
        return self._material

    @property
    def miller(self) -> tuple[int, int, int]:
        return self._miller

    @property
    def termination_top(self) -> str:
        return self._termination_top

    @property
    def termination_bottom(self) -> str:
        return self._termination_bottom

    @property
    def termination_shift(self) -> int:
        return self._termination_shift

    @property
    def termination_identity(self) -> dict[str, Any]:
        return deepcopy(self._termination_identity)

    @property
    def termination_identity_version(self) -> int:
        return int(self._termination_identity["version"])

    @property
    def termination_top_identity(self) -> dict[str, Any]:
        return deepcopy(self._termination_top_identity)

    @property
    def termination_bottom_identity(self) -> dict[str, Any]:
        return deepcopy(self._termination_bottom_identity)

    @property
    def termination_pair_identity(self) -> dict[str, Any]:
        return deepcopy(self._termination_pair_identity)

    @property
    def layers(self) -> int:
        return self._layers

    @property
    def n_atoms(self) -> int:
        return len(self._atoms)

    @property
    def thickness(self) -> float:
        """Selected-cut slab thickness before vacuum/wrapping, in angstrom."""

        return self._thickness

    @property
    def wrapped_atom_span(self) -> float:
        """Cartesian atom span in the returned ASE coordinates, in angstrom."""

        return self._wrapped_thickness

    @property
    def vacuum(self) -> float:
        """Realized total vacuum height along the surface normal, in angstrom."""

        return self._vacuum

    @property
    def vacuum_per_side(self) -> float:
        """Requested/effective vacuum padding at each slab boundary, in angstrom."""

        return self._vacuum_per_side

    @property
    def area(self) -> float:
        return self._area

    @property
    def basis(self) -> np.ndarray:
        return self._basis.copy()

    @property
    def normal(self) -> np.ndarray:
        return self._normal.copy()

    @property
    def generation(self) -> dict[str, Any]:
        """Detached sizing inputs and construction evidence for this finite cut.

        The phase counts primitive steps modulo the exact normal repeat of
        the stored parent lattice. A perpendicular cell alone does not imply
        parent closure. The construction gradient acts on Cartesian columns
        in the original slab frame, before matching or adding vacuum.
        """
        return {**deepcopy(self._generation), "construction": self._construction_evidence()}

    def _construction_evidence(self) -> dict[str, Any]:
        """Project the sealed snapshot without regenerating or reclassifying the cut."""
        from calm.slab.oriented._primitive import primitive_normal_repeat

        repeat = primitive_normal_repeat(
            self._material.primitive_atoms().cell.array.T, self._transforms["miller_primitive"]
        )
        phase = self.layers % repeat.order
        shear = self._transforms.get("shear_info")
        evidence = {
            "sizing_rule": self._generation.get("target_width_policy", "exact_layers"),
            "requested_layers": self._generation["requested_layers"],
            "target_thickness_A": self._generation["target_thickness_A"],
            "layers": self.layers,
            "thickness_A": self.thickness,
            "vacuum_per_side_A": self.vacuum_per_side,
            "termination_shift": self.termination_shift,
            "cut_fractional": float(self._identity_payload["termination"]["cut_fractional"]),
            "parent_normal_repeat_order": repeat.order,
            "parent_translation_primitive": list(repeat.translation_primitive),
            "parent_phase_steps": phase,
            "parent_bulk_closes": phase == 0,
            "sheared_repeat_layers": self._generation.get("sheared_repeat_layers"),
            "F_construction_slab": (
                np.eye(3).tolist() if shear is None else deepcopy(shear["F_shear_cart"])
            ),
        }
        if "cut_phase" in self._generation:
            evidence["cut_phase"] = self._generation["cut_phase"]
        return evidence

    @property
    def transforms(self) -> dict[str, Any]:
        return deepcopy(self._transforms)

    @property
    def scientific_id(self) -> str:
        return self._scientific_id

    def characterize(self) -> dict[str, Any]:
        """Describe the isolated slab, its faces and its bulk composition reference."""
        from calm.structure.descriptors import surface_data

        return surface_data(
            self._atoms, self.material.to_ase(), self.miller, self.termination_top,
            self.termination_bottom, self.termination_shift, self.layers,
            self.thickness, self.vacuum,
        )

    def diagnose_molecular_cut(
        self,
        *,
        source: Atoms,
        groups: Mapping[str, Sequence[tuple[int, int, tuple[int, int, int]]]],
        include_poscar_indices: bool = False,
    ) -> dict[str, Any]:
        """Report severed declared bonds on this cut without changing it.

        Supply the ordered ASE bulk used to generate this surface. Positions
        and cell (Å), images, species order and periodicity must match. Each
        named finite group lists directed bonds (i, j, shift) in zero-based
        source order. The partner is at positions[j] + shift @ cell for a
        signed triple of integers. Bonds repeat by primitive translations.

        The detached report contains the cut identity, checked groups,
        source_mapping (bulk tolerance and maximum site residual in Å),
        unique counts by face and breaks with top and bottom indices in
        to_ase() order. Set include_poscar_indices=True for additional
        zero-based indices in calm.export order. No file is written.
        declared_bonds_intact applies only to the supplied bonds.

        Invalid or missing declarations, periodic networks, disorder and
        unverifiable source mappings raise TypeError or ValueError.
        """
        from calm.slab._molecular_report import diagnose

        return diagnose(self, source, groups, include_poscar_indices)

    def to_ase(self) -> Atoms:
        """Return a mutable ASE copy with detached nested metadata."""

        atoms = self._atoms.copy()
        atoms.info = deepcopy(self._atoms.info)
        atoms.calc = None
        return atoms

    def __repr__(self) -> str:
        return (
            "Surface("
            f"material={self.material.formula!r}, miller={self.miller!r}, "
            f"termination_top={self.termination_top!r}, "
            f"termination_bottom={self.termination_bottom!r}, "
            f"{self._cut_description(shift_label='termination_shift')}, layers={self.layers}, "
            f"atoms={self.n_atoms}, thickness_A={self.thickness:.6g}, "
            f"vacuum_A={self.vacuum:.6g} (per-side={self.vacuum_per_side:.6g}), "
            f"area_A2={self.area:.6g}, scientific_id={self.scientific_id!r})"
        )

    def _cut_description(self, *, shift_label: str = "shift") -> str:
        if "cut_phase" in self._generation:
            return f"cut_phase={self._generation['cut_phase']:.6g}"
        return f"{shift_label}={self.termination_shift}"

    __str__ = __repr__


class SurfaceCollection(Plottable, Sequence[Surface]):
    """Small immutable ordered result sequence from surface generation."""

    __slots__ = ("_surfaces",)

    def __init__(self, surfaces: Sequence[Surface] = ()) -> None:
        values = tuple(surfaces)
        if any(not isinstance(surface, Surface) for surface in values):
            raise TypeError("SurfaceCollection contains only Surface instances.")
        self._surfaces = values

    def __len__(self) -> int:
        return len(self._surfaces)

    def __getitem__(self, index: int | slice) -> Surface | "SurfaceCollection":
        if isinstance(index, bool) or not isinstance(index, (int, slice)):
            raise TypeError("SurfaceCollection indices must be integers or slices.")
        value = self._surfaces[index]
        return SurfaceCollection(value) if isinstance(index, slice) else value

    def __iter__(self) -> Iterator[Surface]:
        return iter(self._surfaces)

    def characterize(self) -> list[dict[str, Any]]:
        """Return one independent descriptor row per surface in collection order."""
        return [surface.characterize() for surface in self]

    def where(
        self,
        *,
        material: Material | str | None = None,
        miller: tuple[int, int, int] | None = None,
        termination_top: str | None = None,
        termination_bottom: str | None = None,
        termination_shift: int | None = None,
    ) -> "SurfaceCollection":
        """Filter exact source surface descriptors; predicates combine by AND."""

        if material is not None:
            if isinstance(material, Material):
                material_key = material.scientific_id
            elif isinstance(material, str):
                material_key = material.casefold()
            else:
                raise TypeError("material must be Material, str, or None.")
        else:
            material_key = None
        if miller is not None:
            if not isinstance(miller, tuple) or len(miller) != 3:
                raise TypeError("miller must be a tuple of three exact integers.")
            if any(
                isinstance(value, (bool, np.bool_))
                or not isinstance(value, Integral)
                for value in miller
            ):
                raise TypeError("miller values must be exact integers.")
            miller_key = tuple(int(value) for value in miller)
        else:
            miller_key = None
        for name, value in (
            ("termination_top", termination_top),
            ("termination_bottom", termination_bottom),
        ):
            if value is not None and not isinstance(value, str):
                raise TypeError(f"{name} must be a string or None.")
        if termination_shift is not None:
            shift_key = exact_integer("termination_shift", termination_shift)
        else:
            shift_key = None

        selected = []
        for surface in self._surfaces:
            if material_key is not None:
                if isinstance(material, Material):
                    if surface.material.scientific_id != material_key:
                        continue
                elif surface.material.formula.casefold() != material_key:
                    continue
            if miller_key is not None and surface.miller != miller_key:
                continue
            if (
                termination_top is not None
                and surface.termination_top != termination_top
            ):
                continue
            if (
                termination_bottom is not None
                and surface.termination_bottom != termination_bottom
            ):
                continue
            if shift_key is not None and surface.termination_shift != shift_key:
                continue
            selected.append(surface)
        return SurfaceCollection(selected)

    def one(
        self,
        *,
        termination_top: str | None = None,
        termination_bottom: str | None = None,
        termination_shift: int | None = None,
    ) -> Surface:
        """Return exactly one selected surface; never pick by enumeration order."""

        filtered = self.where(
            termination_top=termination_top,
            termination_bottom=termination_bottom,
            termination_shift=termination_shift,
        )
        criteria = {
            key: value
            for key, value in (
                ("termination_top", termination_top),
                ("termination_bottom", termination_bottom),
                ("termination_shift", termination_shift),
            )
            if value is not None
        }
        if not filtered:
            choices = "; ".join(_surface_choice(item) for item in self._surfaces)
            raise LookupError(
                f"No surface matched {criteria!r}. Available surfaces: "
                f"{choices or '<none>'}."
            )
        if len(filtered) > 1:
            choices = "; ".join(_surface_choice(item) for item in filtered)
            raise AmbiguousSelectionError(
                f"Surface selection {criteria!r} matched {len(filtered)} surfaces. "
                f"Distinguish them by both-face identities or termination_shift. "
                f"Matches: {choices}."
            )
        return filtered[0]

    def __repr__(self) -> str:
        if not self._surfaces:
            return "SurfaceCollection(n=0, surfaces=[])"
        rows = "; ".join(
            f"{item.material.formula}{item.miller} "
            f"top={item.termination_top!r}/bottom={item.termination_bottom!r} "
            f"{item._cut_description()}"
            for item in self._surfaces
        )
        return f"SurfaceCollection(n={len(self)}, surfaces=[{rows}])"

    __str__ = __repr__


def _surface_choice(surface: Surface) -> str:
    return (
        f"material={surface.material.formula}, miller={surface.miller}, "
        f"top={surface.termination_top!r}, bottom={surface.termination_bottom!r}, "
        f"{surface._cut_description()}"
    )


def _surface_material(material: Material | Atoms) -> tuple[Material, dict[str, Any]]:
    """Prepare the same verified primitive input for any selected cut."""
    if isinstance(material, Atoms):
        source_material = Material.from_ase(material)
    elif isinstance(material, Material):
        source_material = material
    else:
        raise TypeError("material must be a Material or ase.Atoms bulk structure.")
    standardization = source_material.standardization
    if standardization.get("property_transfer", {}).get("policy") == "map":
        raise ValueError(
            "Slab generation has no verified image for bulk site properties or constraints. "
            "Use Material.from_ase(atoms, property_policy='original_only') to retain them on the input."
        )
    return source_material, standardization


def _surface_bulk(source_material: Material, standardization: dict[str, Any]) -> Bulk:
    return Bulk(
        source_material.to_ase(),
        symprec=float(standardization["symprec"]),
        no_idealize=bool(standardization["no_idealize"]),
    )


def _termination_record(atoms: Atoms, metadata: dict[str, Any]) -> dict[str, Any]:
    """Bind the selected source cut to its ASE images and surface snapshot."""
    top_identity = deepcopy(metadata["termination_top_identity"])
    bottom_identity = deepcopy(metadata["termination_bottom_identity"])
    pair_identity = deepcopy(metadata["termination_pair_identity"])
    atoms.info["calm:termination_identity"] = {
        "version": int(metadata["termination_identity_version"]),
        "scheme": str(metadata["termination_identity_scheme"]),
        "top": top_identity,
        "bottom": bottom_identity,
        "pair": pair_identity,
        "shift": int(metadata["shift"]),
    }
    return {
        "termination_top": str(metadata["top_composition"]),
        "termination_bottom": str(metadata["bottom_composition"]),
        "termination_shift": int(metadata["shift"]),
        "termination_identity": deepcopy(metadata["termination_identity"]),
        "termination_top_identity": top_identity,
        "termination_bottom_identity": bottom_identity,
        "termination_pair_identity": pair_identity,
        "cut_fractional": float(metadata["cut_fractional"]),
    }


def _generation_settings(
    symprec: float, target_thickness: float | None
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Share the classification settings and generation record across cuts."""
    symmetry_settings = {
        "surface_symmetry_mode": "discover",
        "surface_symprec": float(symprec),
        "surface_angle_tolerance": 1e-8,
        "surface_metric_tolerance": 1e-5,
    }
    common = {
        "enumerate_all_terminations": True,
        "reduce_inplane": True,
        "center_slab": True,
        "layer_tolerance_A": 0.3,
        "position_tolerance_frac": 1e-6,
        "stacking_tolerance_frac": 1e-8,
        "max_stacking_order": 96,
        "surface_symmetry": {
            "policy": "validated_surface_pointgroup",
            "policy_version": 1,
            "mode": symmetry_settings["surface_symmetry_mode"],
            "symprec": symmetry_settings["surface_symprec"],
            "angle_tolerance": symmetry_settings["surface_angle_tolerance"],
            "metric_tolerance": symmetry_settings["surface_metric_tolerance"],
        },
        "target_width": target_thickness,
    }
    return symmetry_settings, common


def _classification_settings(symmetry: dict[str, Any], common: dict[str, Any]) -> dict[str, Any]:
    return {
        **symmetry,
        "tolerance": common["layer_tolerance_A"],
        "position_tolerance_frac": common["position_tolerance_frac"],
        "stacking_tolerance_frac": common["stacking_tolerance_frac"],
        "max_stacking_order": common["max_stacking_order"],
    }


def _surface_miller(miller: tuple[int, int, int]) -> tuple[int, int, int]:
    if not isinstance(miller, tuple) or len(miller) != 3:
        raise TypeError("miller must be a tuple of three exact integers.")
    if any(isinstance(value, (bool, np.bool_)) or not isinstance(value, Integral) for value in miller):
        raise TypeError("miller values must be exact integers.")
    hkl = tuple(exact_integer(f"miller[{index}]", value) for index, value in enumerate(miller))
    if hkl == (0, 0, 0):
        raise ValueError("Miller index (0, 0, 0) is invalid.")
    return hkl


def _thickness_target(thickness: float) -> float:
    if isinstance(thickness, (bool, np.bool_)) or not isinstance(thickness, Real):
        raise TypeError("thickness must be a finite positive real number.")
    try:
        target = float(thickness)
    except OverflowError as exc:
        raise ValueError("thickness must be finite and positive.") from exc
    if not isfinite(target) or target <= 0.0:
        raise ValueError("thickness must be finite and positive.")
    return target


def _cut_phase(phase: float) -> float:
    try:
        number = nonnegative_finite_float("cut_phase", phase)
    except OverflowError as exc:
        raise ValueError("cut_phase must lie in [0, 1).") from exc
    if number >= 1.0:
        raise ValueError("cut_phase must lie in [0, 1).")
    return number


def _size_record(
    minimum: _CutSize, count: int, step: float, order: int, sizing: _SlabSizing,
) -> dict[str, Any]:
    """Report one primitive surface cell without expanding its stacking repeat."""
    assert sizing.target_width_A is not None
    try:
        span = minimum.span_A + (count - minimum.layers) * step
    except OverflowError as exc:
        raise ValueError("Normal repeat span exceeds the representable range in Å.") from exc
    if not isfinite(span):
        raise ValueError("Normal repeat span exceeds the representable range in Å.")
    return {
        "layers": count,
        "thickness_A": span,
        "overshoot_A": max(0.0, span - sizing.target_width_A),
        "n_atoms": count * (minimum.atom_count // minimum.layers),
        "parent_phase_steps": count % order,
        "parent_bulk_closes": count % order == 0,
        "within_layer_limit": count <= sizing.max_n_layers,
    }


def preview_thickness(
    material: Material | Atoms,
    *,
    miller: tuple[int, int, int],
    thickness: float,
) -> list[dict[str, Any]]:
    """Compare finite, exactly closing and shared slab sizes for each registered cut.

    Use the same bulk input and signed conventional Miller triple as
    ``generate_surfaces``. The positive target in Å excludes padding and gaps.
    Each detached row contains ``minimum`` for that cut, ``exact`` for the
    first whole normal repeat meeting the target and ``generation`` for
    the shared count required by ``generate_surfaces(thickness=...)``.

    Each size reports stacking steps, predicted atom span and overshoot
    in Å, atoms per primitive surface cell, parent phase and closure.
    ``within_layer_limit`` compares the count to the automatic thickness
    limit. A shared count above the limit would be rejected by generation.
    The exact order uses the stored primitive metric and may be much
    larger than the first return within the classification tolerance.
    Over-limit sizes are estimates only. Classification and input errors
    propagate as in surface generation. No surface is saved or selected
    and the input is unchanged.
    """
    source, standardization = _surface_material(material)
    hkl = _surface_miller(miller)
    target = _thickness_target(thickness)
    sizing = _SlabSizing(target_width_A=target)
    spacing = interplanar_spacing_A(source.conventional_atoms().cell.array, hkl)
    floor = _conventional_floor(target, sizing.width_tolerance_A, spacing, sizing.max_n_layers)
    bulk = _surface_bulk(source, standardization)
    symmetry, common = _generation_settings(bulk.symprec, target)
    one, cuts = _analyze_terminations(bulk, hkl, **_classification_settings(symmetry, common))
    minima = _minimum_cut_sizes(bulk, hkl, one, cuts, sizing)
    shared = max(floor, max(size.layers for size in minima.values()))
    rows = []
    for cut in cuts:
        minimum = minima[cut["shift"]]
        order = cut["normal_repeat_order"]
        step = cut["normal_period_A"]
        exact = _closing_count(minimum.layers, order)
        rows.append({
            "miller": hkl,
            "termination_shift": cut["shift"],
            "termination_top": cut["top_composition"],
            "termination_bottom": cut["bottom_composition"],
            "cut_fractional": cut["cut_fractional"],
            "target_thickness_A": target,
            "width_tolerance_A": sizing.width_tolerance_A,
            "max_n_layers": sizing.max_n_layers,
            "stacking_translation_order": cut["stacking_translation_order"],
            "parent_normal_repeat_order": order,
            "minimum": _size_record(minimum, minimum.layers, step, order, sizing),
            "exact": _size_record(minimum, exact, step, order, sizing),
            "generation": _size_record(minimum, shared, step, order, sizing),
        })
    return rows


@observed
def generate_surfaces(
    material: Material | Atoms,
    *,
    miller: tuple[int, int, int],
    layers: int | None = None,
    thickness: float | None = None,
    vacuum: float = 0.0,
    cut_phase: float | None = None,
) -> SurfaceCollection:
    """Generate the distinct terminations or one explicit physical cut.

    Supply exactly one of ``layers`` (fixed number of stacking repeats) or
    ``thickness`` (minimum atom-span target in angstrom). ``vacuum`` is the
    padding in angstroms on **each** side of a standalone slab. By default
    no padding is added. The third vector is normal to the surface and
    retains the block height, so the gap between outermost planes
    (``Surface.vacuum``) can still be positive. Set positive padding for an
    isolated export. Interface gaps and reference vacuum are independent.

    With ``cut_phase``, select the gap containing the plane
    ``h · f = cut_phase (mod 1)``, using the signed reduced Miller indices
    ``h`` and standardized conventional fractional coordinates ``f``. Pass
    a phase in [0, 1). Phases too close to a site raise ``ValueError``.
    The gap midpoint is canonical and the returned collection contains
    one surface. Its local shift is zero.
    """

    phase = None if cut_phase is None else _cut_phase(cut_phase)
    source_material, standardization = _surface_material(material)
    hkl = _surface_miller(miller)
    if (layers is None) == (thickness is None):
        raise ValueError("Supply exactly one of layers or thickness.")
    if layers is not None:
        resolved_layers = exact_integer("layers", layers)
        if resolved_layers <= 0:
            raise ValueError("layers must be positive.")
        requested_layers = resolved_layers
        target_thickness = None
        size_mode = "layers"
        sizing = _SlabSizing(layers=resolved_layers)
    else:
        target_thickness = _thickness_target(thickness)
        requested_layers = None
        size_mode = "thickness"

        # Miller indices are defined in the standardized conventional basis,
        # matching the existing project slab path and the target-width kernel.
        sizing = _SlabSizing.for_target_width(
            source_material.conventional_atoms().cell.array, hkl, target_width_A=target_thickness,
        )
    resolved_vacuum = nonnegative_finite_float("vacuum", vacuum)

    bulk = _surface_bulk(source_material, standardization)
    symmetry_settings, common = _generation_settings(bulk.symprec, target_thickness)
    common["enumerate_all_terminations"] = phase is None
    if size_mode == "thickness":
        common["target_width_policy"] = "minimum_cartesian_atom_span"
        common["target_width_policy_version"] = 1
        common["width_tolerance_A"] = sizing.width_tolerance_A
        common["max_n_layers"] = sizing.max_n_layers

    generated = _build_terminations(
        bulk,
        hkl,
        sizing,
        vacuum=resolved_vacuum,
        reduce_inplane=True,
        center_slab=True,
        cut_phase=phase,
        **_classification_settings(symmetry_settings, common),
    )
    report = current("generate_surfaces")
    if report is not None:
        report.phase("Preparing registered surface terminations")
    surfaces: list[Surface] = []
    for item in generated:
        atoms = item.slab
        transform_payload = atoms.info.get(ORIENTED_SLAB_TRANSFORMS_INFO_KEY)
        transform = from_transforms_payload(transform_payload).payload
        metadata = dict(item.metadata)
        termination = _termination_record(atoms, metadata)
        generation = common if phase is None else {
            **common, "cut_phase": metadata["cut_phase"], "layer_tolerance_A": metadata["layer_tolerance_A"],
        }
        surface = Surface._from_generated(
            material=source_material,
            atoms=atoms,
            miller=tuple(int(value) for value in transform["hkl"]),
            layers=metadata["layers"],
            vacuum_per_side=resolved_vacuum,
            size_mode=size_mode,
            requested_layers=requested_layers,
            target_thickness=target_thickness,
            requested_miller=hkl,
            termination=termination,
            generation_common=generation,
        )
        surfaces.append(surface)
        if report is not None:
            report.checkpoint("{} surfaces prepared", len(surfaces))
    return SurfaceCollection(surfaces)


def _geometry(atoms: Atoms) -> dict[str, np.ndarray]:
    return {
        "atomic_numbers": np.asarray(atoms.numbers, dtype=np.int64),
        "cell_ASE_rows_A": np.asarray(atoms.cell.array, dtype=np.float64),
        "cartesian_positions_A": np.asarray(atoms.positions, dtype=np.float64),
        "pbc": np.asarray(atoms.pbc, dtype=np.bool_),
    }


def _identity_tree(value: Any) -> Any:
    """Encode JSON provenance with deterministic tuple sequences for identity."""

    if isinstance(value, dict):
        return {str(key): _identity_tree(item) for key, item in value.items()}
    if isinstance(value, list):
        return tuple(_identity_tree(item) for item in value)
    if isinstance(value, tuple):
        return tuple(_identity_tree(item) for item in value)
    if isinstance(value, (bool, int, float, str)) or value is None:
        return value
    if isinstance(value, np.ndarray):
        return _identity_tree(value.tolist())
    if isinstance(value, np.generic):
        return _identity_tree(value.item())
    raise TypeError(f"Unsupported surface identity provenance value: {type(value).__name__}.")
