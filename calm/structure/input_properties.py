"""Detached ASE input properties and periodic site mappings for standardized cells."""

from __future__ import annotations

from copy import copy as shallow_copy, deepcopy
from dataclasses import dataclass
from itertools import product
from math import isfinite

import numpy as np
from ase import Atoms
from ase.constraints import FixAtoms

_REQUIRED = {"numbers", "positions"}
_SPACEGROUP_SCHEMA = "calm.ase_spacegroup.v1"
# These are calculator outputs. ASE initial conditions have distinct names.
_RESULTS = {"magmoms", "charges", "forces", "energies", "stresses"}
_DTYPES = {
    np.dtype(endian + kind).str
    for endian in ("<", ">")
    for kind in ("?", "i1", "i2", "i4", "i8", "u1", "u2", "u4", "u8", "f4", "f8")
}


def _check_json(value, path, ancestors):
    if value is None or type(value) in (bool, int, str):
        if type(value) is str:
            value.encode("utf-8")
        return
    if type(value) is float and isfinite(value):
        return
    if type(value) not in (list, dict) or id(value) in ancestors:
        raise ValueError(
            f"{path} requires finite, acyclic JSON data. Got {type(value).__name__}."
        )
    ancestors.add(id(value))
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise ValueError(f"ASE Atoms.info keys must be strings at {path}.")
            key.encode("utf-8")
            _check_json(item, f"{path}[{key!r}]", ancestors)
    else:
        for i, item in enumerate(value):
            _check_json(item, f"{path}[{i}]", ancestors)
    ancestors.remove(id(value))


def normalize_symmetry(atoms: Atoms) -> Atoms:
    """Expose ASE CIF symmetry as descriptive JSON without changing the input."""
    if type(atoms.info) is not dict or "spacegroup" not in atoms.info:
        return atoms
    from ase.spacegroup import Spacegroup

    group = atoms.info["spacegroup"]
    if type(group) is not Spacegroup:
        return atoms
    # CIFs can specify operations explicitly. A space group number and
    # setting alone need not describe the supplied operation list.
    metadata = {
        "schema": _SPACEGROUP_SCHEMA,
        "number": group.no, "setting": group.setting, "symbol": group.symbol,
        "centrosymmetric": group.centrosymmetric, "subtrans": group.subtrans.tolist(),
        "rotations": group.rotations.tolist(), "translations": group.translations.tolist(),
    }
    view = shallow_copy(atoms)
    view.info = {**atoms.info, "spacegroup": metadata}
    return view


def validate_occupancy(atoms: Atoms) -> None:
    """Verify ASE CIF site kinds before standardization loses the decoration."""
    def full(value):
        return type(value) in (int, float) and value == 1

    message = (
        "CALM requires full occupancy by one element per site. "
        "Supply an explicitly ordered structure with consistent site kinds."
    )
    if "_atom_site_occupancy" in atoms.info:
        values = atoms.info["_atom_site_occupancy"]
        if not isinstance(values, list) or not values or not all(map(full, values)):
            raise ValueError(message)
    for key in ("occupancy", "occupancies"):
        values = atoms.arrays.get(key)
        if values is not None and (
            values.shape != (len(atoms),) or values.dtype.kind not in "fiu" or not np.all(values == 1)
        ):
            raise ValueError(message)
    kinds = atoms.arrays.get("spacegroup_kinds")
    if kinds is not None and (
        kinds.shape != (len(atoms),) or kinds.dtype.kind not in "iu" or np.any(kinds < 0)
    ):
        raise ValueError("ASE spacegroup_kinds must give one nonnegative integer per atom for occupancy.")
    if "occupancy" not in atoms.info:
        return

    table = atoms.info["occupancy"]
    if type(table) is not dict or not table or kinds is None:
        raise ValueError(message)
    # ASE's CIF reader may display only the dominant species of a mixture.
    # Check all rows, including alternatives omitted by symmetry expansion.
    for key, row in table.items():
        if (
            type(key) is not str or not key.isdecimal()
            or type(row) is not dict or len(row) != 1 or not full(next(iter(row.values())))
        ):
            raise ValueError(message)
    for kind, symbol in zip(kinds, atoms.symbols, strict=True):
        if symbol not in table.get(str(int(kind)), {}):
            raise ValueError(message)


def validate(atoms: Atoms) -> None:
    """Reject unsupported input state before ASE copying or serialization."""
    if type(atoms.info) is not dict:
        raise TypeError("ASE Atoms.info must be a dictionary.")
    validate_occupancy(atoms)
    _check_json(atoms.info, "ASE Atoms.info", set())
    if np.any(atoms.get_celldisp()):
        raise ValueError("Material requires zero ASE cell display displacement.")
    for key, values in atoms.arrays.items():
        if type(key) is not str or not key:
            raise ValueError("ASE per-atom arrays require nonempty string names.")
        if key in _REQUIRED:
            continue
        if key in _RESULTS:
            raise ValueError(
                f"Calculator results in per-atom arrays ({key}) are unsupported. Supply ASE initial conditions instead."
            )
        if (
            values.dtype.str not in _DTYPES
            or values.ndim < 1
            or values.shape[0] != len(atoms)
            or not all(values.shape)
            or not np.isfinite(values).all()
        ):
            raise ValueError(
                f"ASE per-atom arrays must be finite numeric or Boolean data with one row per atom. Check {key!r}."
            )
        if key == "tags" and (values.ndim != 1 or values.dtype.kind not in "iu"):
            raise ValueError("ASE tags must be one integer per atom.")
    for constraint in atoms.constraints:
        if type(constraint) is not FixAtoms:
            raise ValueError(
                f"Unsupported ASE constraints ({type(constraint).__name__}). Only FixAtoms has a defined site mapping."
            )
        indices = constraint.get_indices()
        if (
            indices.ndim != 1
            or indices.dtype.kind not in "iu"
            or np.any(indices < 0)
            or np.any(indices >= len(atoms))
            or len(set(indices)) != len(indices)
        ):
            raise ValueError(
                "FixAtoms requires unique zero-based indices in the original structure."
            )


def detached(atoms: Atoms) -> Atoms:
    """ASE copies arrays and constraints, but shares nested info values."""
    copy = atoms.copy()
    copy.info = deepcopy(atoms.info)
    copy.calc = None
    return copy


def has_sites(atoms: Atoms) -> bool:
    return bool(atoms.arrays.keys() - _REQUIRED or atoms.constraints)


def encode(atoms: Atoms) -> dict:
    """Preserve numeric bytes, array shape, dtype and ordered FixAtoms groups."""
    validate(atoms)
    return {
        "arrays": {
            key: {
                "dtype": values.dtype.str,
                "shape": list(values.shape),
                "data": values.tobytes().hex(),
            }
            for key, values in atoms.arrays.items()
            if key not in _REQUIRED
        },
        "fixed": [item.get_indices().tolist() for item in atoms.constraints],
    }


def restore(atoms: Atoms, payload: dict) -> None:
    """Restore only validated array types and explicit FixAtoms indices."""
    if (
        type(payload) is not dict
        or set(payload) != {"arrays", "fixed"}
        or type(payload["arrays"]) is not dict
        or type(payload["fixed"]) is not list
    ):
        raise ValueError("Malformed ASE properties.")
    for key, entry in payload["arrays"].items():
        if (
            not isinstance(key, str)
            or key in _REQUIRED
            or type(entry) is not dict
            or set(entry) != {"dtype", "shape", "data"}
            or entry["dtype"] not in _DTYPES
            or type(entry["data"]) is not str
        ):
            raise ValueError("Malformed ASE array or unsupported dtype.")
        shape = entry["shape"]
        if (
            type(shape) is not list
            or not shape
            or shape[0] != len(atoms)
            or any(type(n) is not int or n <= 0 for n in shape)
        ):
            raise ValueError("Invalid ASE array shape.")
        values = np.frombuffer(bytes.fromhex(entry["data"]), dtype=entry["dtype"])
        atoms.new_array(key, values.reshape(shape))
    constraints = []
    for indices in payload["fixed"]:
        if type(indices) is not list or any(
            type(i) is not int or not 0 <= i < len(atoms) for i in indices
        ):
            raise ValueError("Invalid FixAtoms indices in ASE properties.")
        constraints.append(FixAtoms(indices=indices))
    atoms.set_constraint(constraints)
    validate(atoms)


def _sources(
    atoms: Atoms, target: Atoms, transform, shift, multiplicity, tolerance
) -> list[list[int]]:
    """Find periodic source images for every target in its actual ASE order."""
    from scipy.spatial import cKDTree

    # Conventional coordinates of primitive lattice vectors have denominators
    # dividing the centering multiplicity. Integer translations of the input
    # therefore generate at most that many distinct target-cell translations.
    integer = np.rint(transform * multiplicity)
    if not np.allclose(integer, transform * multiplicity, rtol=0, atol=1e-8):
        raise ValueError(
            "Cannot verify the lattice translations for ASE property mapping."
        )
    translations = np.array(list(product(range(multiplicity), repeat=3)))
    images = np.unique((translations @ integer.T) % multiplicity, axis=0) / multiplicity
    source = atoms.get_scaled_positions(wrap=False) @ transform.T + shift
    target_frac = target.get_scaled_positions() % 1.0
    tree = cKDTree(target_frac, boxsize=1.0)
    cell = target.cell.array
    radius = tolerance / np.linalg.svd(cell, compute_uv=False)[-1]
    if radius >= 0.5:
        raise ValueError(
            "The cell is too skewed to verify a unique periodic image at symprec. "
            "Use property_policy='original_only'."
        )
    groups = [[] for _ in range(len(target))]
    for image in images:
        points = (source + image) % 1.0
        for i, near in enumerate(tree.query_ball_point(points, radius)):
            matches = []
            for j in near:
                delta = points[i] - target_frac[j]
                if (
                    atoms.numbers[i] == target.numbers[j]
                    and np.linalg.norm((delta - np.rint(delta)) @ cell) <= tolerance
                ):
                    matches.append(j)
            if len(matches) != 1:
                raise ValueError(
                    f"Original atom {i} has no unique standardized site within {tolerance:g} Å. Use property_policy='original_only'."
                )
            groups[matches[0]].append(i)
    if not all(groups):
        raise ValueError(
            "Some standardized sites have no original atom. Use property_policy='original_only'."
        )
    return groups


def _primitive_frame(record: dict) -> tuple[np.ndarray, np.ndarray]:
    """Map input fractional columns to the primitive frame, including the origin."""
    reduction = np.asarray(record["conventional_to_primitive_col"])
    return (
        np.linalg.solve(reduction, record["transformation_matrix_input_from_standardized"]),
        np.linalg.solve(reduction, record["origin_shift_standardized_frac"]),
    )


@dataclass(frozen=True, slots=True)
class PrimitiveImages:
    """Original ASE site order in a standardized primitive cell.

    With ASE rows, source position i rotated and shifted to the new origin
    equals primitive position j plus images[i] @ primitive_cell, within symprec.
    A source lattice translation t maps to t @ basis in the primitive lattice.
    """

    primitive_count: int
    primitive_indices: tuple[int, ...]
    images: tuple[tuple[int, ...], ...]
    basis: tuple[tuple[int, ...], ...]
    symprec_A: float
    max_site_residual_A: float

    def relative_image(self, i: int, j: int, shift: tuple[int, ...]) -> tuple[int, ...]:
        """Transport a directed i to j + shift displacement using Python integers."""
        return tuple(
            self.images[j][k] - self.images[i][k]
            + sum(shift[axis] * self.basis[axis][k] for axis in range(3))
            for k in range(3)
        )


def primitive_images(source: Atoms, primitive: Atoms, record: dict) -> PrimitiveImages:
    """Verify unique site images and the integer translation basis after standardization."""
    transform, origin = _primitive_frame(record)
    rotation = np.array(record["rigid_rotation_standardized_cart"])
    cell = primitive.cell.array
    basis = np.rint(transform.T)
    if (np.any(abs(basis) >= 2**53)
            or not np.allclose(basis @ cell, source.cell.array @ rotation.T, atol=2e-8, rtol=0)):
        raise ValueError("Cannot verify source lattice translations in the standardized primitive cell.")
    # Standardization can idealize the raw sites within symprec. Use the
    # same tolerance as property mapping, separately from lattice verification.
    tolerance = record["symprec"]
    try:
        matches = _sources(source, primitive, transform, origin, 1, tolerance)
    except ValueError as error:
        raise ValueError("Cannot verify a unique source mapping to the primitive motif.") from error
    indices = np.empty(len(source), dtype=int)
    for j, sites in enumerate(matches):
        indices[sites] = j
    delta = source.positions @ rotation.T + origin @ cell - primitive.positions[indices]
    images = np.rint(delta @ np.linalg.inv(cell))
    residual = float(np.linalg.norm(images @ cell - delta, axis=1).max())
    if np.any(abs(images) >= 2**53) or not residual <= tolerance:
        raise ValueError("Cannot verify source site images after standardization.")
    return PrimitiveImages(
        primitive_count=len(primitive),
        primitive_indices=tuple(indices.tolist()),
        images=tuple(map(tuple, images.astype(np.int64).tolist())),
        basis=tuple(map(tuple, basis.astype(np.int64).tolist())),
        symprec_A=tolerance,
        max_site_residual_A=residual,
    )


def mapping(
    source: Atoms, conventional: Atoms, primitive: Atoms, record: dict, policy: str
) -> dict:
    """Record a target-to-source mapping or a deliberate original-only choice."""
    # CIF kind numbers index the submitted occupancy table. They have
    # no meaning on a newly standardized cell or slab without that table.
    group = source.info.get("spacegroup")
    if (
        source.arrays.keys() - _REQUIRED == {"spacegroup_kinds"}
        and not source.constraints and isinstance(group, dict)
        and group.get("schema") == _SPACEGROUP_SCHEMA
    ):
        return {"policy": "original_only"}
    if policy == "original_only":
        return {"policy": policy}
    transform = np.array(record["transformation_matrix_input_from_standardized"])
    shift = np.array(record["origin_shift_standardized_frac"])
    primitive_transform, primitive_origin = _primitive_frame(record)
    tolerance = record["symprec"]
    return {
        "policy": policy,
        "conventional": _sources(
            source,
            conventional,
            transform,
            shift,
            record["primitive_multiplicity"],
            tolerance,
        ),
        "primitive": _sources(
            source,
            primitive,
            primitive_transform,
            primitive_origin,
            1,
            tolerance,
        ),
    }


def standardized(source: Atoms, target: Atoms, record: dict, frame: str) -> Atoms:
    """Map scalar site properties when all periodic images agree."""
    result = detached(target)
    transfer = record.get("property_transfer")
    if transfer is None or transfer["policy"] == "original_only":
        return result
    groups = transfer[frame]
    first = np.array([group[0] for group in groups])
    for key in source.arrays.keys() - _REQUIRED:
        values = source.arrays[key]
        if values.ndim != 1:
            raise ValueError(
                f"Cannot infer how to rotate ASE array {key!r}. Use property_policy='original_only'."
            )
        for indices in groups:
            if len(indices) > 1 and not np.all(values[indices] == values[indices[0]]):
                raise ValueError(
                    f"Ambiguous {key!r} at merged atoms {indices} in the {frame} cell. Use property_policy='original_only'."
                )
        result.new_array(key, values[first])
    if not source.constraints:
        return result
    destinations = [[] for _ in range(len(source))]
    for j, indices in enumerate(groups):
        for i in indices:
            destinations[i].append(j)
    fixed = []
    for constraint in source.constraints:
        selected = set(constraint.get_indices())
        targets = {j for i in selected for j in destinations[i]}
        for j in targets:
            if not selected.issuperset(groups[j]):
                raise ValueError(
                    f"Ambiguous FixAtoms constraint at merged atoms {groups[j]} in the {frame} cell. Use property_policy='original_only'."
                )
        fixed.append(FixAtoms(indices=sorted(targets)))
    result.set_constraint(fixed)
    return result
