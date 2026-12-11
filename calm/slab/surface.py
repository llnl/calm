"""Immutable realized slab snapshots and standalone surface generation."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from copy import deepcopy
from math import isfinite
from numbers import Integral, Real
from typing import Any

import numpy as np
from ase import Atoms

from calm.bulk.bulk import Bulk
from calm.bulk.material import Material
from calm.keys._canonical_v2 import (
    CanonicalIdentityDomain,
    canonical_identity_digest_v2,
)
from calm.slab.oriented.terminations import enumerate_all_terminations
from calm.slab.oriented.transforms import (
    ORIENTED_SLAB_TRANSFORMS_INFO_KEY,
    from_transforms_payload,
)
from calm.structure.standardization import exact_integer, nonnegative_finite_float


_SURFACE_SCHEMA = "calm.scientific_snapshot"
_SURFACE_VERSION = 1


class Surface:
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
        "_basis",
        "_normal",
        "_area",
        "_thickness",
        "_wrapped_thickness",
        "_vacuum",
        "_vacuum_per_side",
        "_layers",
    )

    def __init__(self, *_: Any, **__: Any) -> None:
        raise TypeError("Surface objects are created by generate_surfaces().")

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
        result._basis = np.asarray(atoms.cell.array[:2, :2].T, dtype=np.float64).copy()
        result._normal = np.asarray(normal, dtype=np.float64).copy()
        result._area = area
        result._thickness = thickness
        result._wrapped_thickness = float(heights.max() - heights.min())
        result._vacuum = float(vacuum_total)
        result._vacuum_per_side = float(effective_per_side)
        result._layers = int(layers)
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
        return deepcopy(self._generation)

    @property
    def transforms(self) -> dict[str, Any]:
        return deepcopy(self._transforms)

    @property
    def scientific_id(self) -> str:
        return self._scientific_id

    def to_ase(self) -> Atoms:
        """Return a mutable ASE copy with detached nested metadata."""

        atoms = self._atoms.copy()
        atoms.info = deepcopy(self._atoms.info)
        atoms.calc = None
        return atoms


class SurfaceCollection(Sequence[Surface]):
    """Small immutable ordered result sequence from surface generation."""

    __slots__ = ("_surfaces",)

    def __init__(self, surfaces: Sequence[Surface]) -> None:
        self._surfaces = tuple(surfaces)

    def __len__(self) -> int:
        return len(self._surfaces)

    def __getitem__(self, index: int | slice) -> Surface | tuple[Surface, ...]:
        return self._surfaces[index]

    def __iter__(self) -> Iterator[Surface]:
        return iter(self._surfaces)


def generate_surfaces(
    material: Material | Atoms,
    *,
    miller: tuple[int, int, int],
    layers: int | None = None,
    thickness: float | None = None,
    vacuum: float = 10.0,
) -> SurfaceCollection:
    """Generate every baseline decorated termination as standalone surfaces.

    Supply exactly one of ``layers`` (fixed number of stacking repeats) or
    ``thickness`` (minimum atom-span target in angstrom). ``vacuum`` is the
    padding added on **each** side; each returned surface separately reports
    its realized total normal vacuum via ``Surface.vacuum``. No project is used.
    """

    if isinstance(material, Atoms):
        source_material = Material.from_ase(material)
    elif isinstance(material, Material):
        source_material = material
    else:
        raise TypeError("material must be a Material or ase.Atoms bulk structure.")
    if not isinstance(miller, tuple) or len(miller) != 3:
        raise TypeError("miller must be a tuple of three exact integers.")
    if any(isinstance(value, (bool, np.bool_)) or not isinstance(value, Integral) for value in miller):
        raise TypeError("miller values must be exact integers.")
    hkl = tuple(exact_integer(f"miller[{index}]", value) for index, value in enumerate(miller))
    if hkl == (0, 0, 0):
        raise ValueError("Miller index (0, 0, 0) is invalid.")
    if (layers is None) == (thickness is None):
        raise ValueError("Supply exactly one of layers or thickness.")
    if layers is not None:
        resolved_layers = exact_integer("layers", layers)
        if resolved_layers <= 0:
            raise ValueError("layers must be positive.")
        requested_layers = resolved_layers
        target_thickness = None
        size_mode = "layers"
        width_tol = 1e-4
        max_n_layers = max(10, resolved_layers)
    else:
        if isinstance(thickness, (bool, np.bool_)) or not isinstance(thickness, Real):
            raise TypeError("thickness must be a finite positive real number.")
        target_thickness = float(thickness)
        if not isfinite(target_thickness) or target_thickness <= 0.0:
            raise ValueError("thickness must be finite and positive.")
        requested_layers = None
        size_mode = "thickness"
        width_tol = 1e-4
        max_n_layers = 10
        from calm.slab.oriented._thickness import plan_target_width_layers

        # Miller indices are defined in the standardized conventional basis,
        # matching the existing project slab path and the target-width kernel.
        planner = plan_target_width_layers(
            source_material.conventional_atoms().cell.array,
            hkl,
            target_width_A=target_thickness,
            width_tolerance_A=width_tol,
            max_n_layers=max_n_layers,
        )
        resolved_layers = planner.required_layers
    resolved_vacuum = nonnegative_finite_float("vacuum", vacuum)

    standardization = source_material.standardization
    bulk = Bulk(
        source_material.to_ase(),
        symprec=float(standardization["symprec"]),
        no_idealize=bool(standardization["no_idealize"]),
    )
    symmetry_settings = {
        "surface_symmetry_mode": "discover",
        "surface_symprec": float(bulk.symprec),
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
    if size_mode == "thickness":
        common["target_width_policy"] = "minimum_cartesian_atom_span"
        common["target_width_policy_version"] = 1
        common["width_tolerance_A"] = width_tol
        common["max_n_layers"] = max_n_layers

    from calm.slab.oriented._thickness import SlabThicknessLimitError

    while True:
        generated = enumerate_all_terminations(
            bulk,
            hkl,
            resolved_layers,
            vacuum=resolved_vacuum,
            reduce_inplane=True,
            center_slab=True,
            tolerance=common["layer_tolerance_A"],
            position_tolerance_frac=common["position_tolerance_frac"],
            stacking_tolerance_frac=common["stacking_tolerance_frac"],
            max_stacking_order=common["max_stacking_order"],
            **symmetry_settings,
        )
        surfaces: list[Surface] = []
        spans: list[float] = []
        for item in generated:
            atoms = item.slab.copy()
            atoms.info = deepcopy(item.slab.info)
            transform_payload = atoms.info.get(ORIENTED_SLAB_TRANSFORMS_INFO_KEY)
            transform = from_transforms_payload(transform_payload).payload
            metadata = dict(item.metadata)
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
            termination = {
                "termination_top": str(metadata["top_composition"]),
                "termination_bottom": str(metadata["bottom_composition"]),
                "termination_shift": int(metadata["shift"]),
                "termination_identity": deepcopy(metadata["termination_identity"]),
                "termination_top_identity": top_identity,
                "termination_bottom_identity": bottom_identity,
                "termination_pair_identity": pair_identity,
                "cut_fractional": float(metadata["cut_fractional"]),
            }
            surface = Surface._from_generated(
                material=source_material,
                atoms=atoms,
                miller=tuple(int(value) for value in transform["hkl"]),
                layers=resolved_layers,
                vacuum_per_side=resolved_vacuum,
                size_mode=size_mode,
                requested_layers=requested_layers,
                target_thickness=target_thickness,
                requested_miller=hkl,
                termination=termination,
                generation_common=common,
            )
            surfaces.append(surface)
            spans.append(float((transform.get("vacuum_info") or {}).get(
                "slab_thickness_z", surface.thickness
            )))

        if target_thickness is None or all(
            span + width_tol >= target_thickness for span in spans
        ):
            return SurfaceCollection(surfaces)
        next_layers = resolved_layers + 1
        if next_layers > max_n_layers:
            raise SlabThicknessLimitError(
                "The selected surface terminations did not satisfy the requested "
                f"thickness within max_n_layers={max_n_layers}."
            )
        resolved_layers = next_layers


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
