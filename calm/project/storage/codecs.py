"""Explicit v1 codecs for bulk Material and generated Surface snapshots."""

from __future__ import annotations

from typing import Any, Mapping

import numpy as np
from calm.serialization.json import canonical_json
from ase import Atoms

from calm.bulk.material import Material
from calm.project.storage.store import CODEC_VERSION, StoredSnapshot
from calm.serialization.json import json_native
from calm.slab.surface import Surface, SurfaceCollection
from calm.slab.oriented.transforms import ORIENTED_SLAB_TRANSFORMS_INFO_KEY

_MATERIAL_FIELDS = {"structure", "display_info", "standardization", "state", "optimization"}
_OPTIMIZATION_EVIDENCE_FIELDS = {
    "settings", "calculator", "convergence_certificate", "geometry_transition",
    "terminal_stress_eV_per_A3", "input_material_scientific_id",
}
_SURFACE_FIELDS = {
    "structure", "atoms_info", "miller", "termination_top", "termination_bottom",
    "termination_shift", "termination_identity", "termination_top_identity",
    "termination_bottom_identity", "termination_pair_identity", "transforms",
    "generation", "layers", "identity_payload",
}
_COLLECTION_FIELDS = {"member_count"}


def _array(value: Any, *, dtype: str) -> dict[str, Any]:
    array = np.asarray(value, dtype=np.dtype(dtype))
    if array.dtype.kind in "fc" and not np.isfinite(array).all():
        raise ValueError("Snapshot arrays must contain only finite values.")
    return {"dtype": dtype, "shape": list(array.shape), "values": array.reshape(-1).tolist()}


def _decode_array(value: Any, *, dtype: str, shape: tuple[int, ...]) -> np.ndarray:
    if not isinstance(value, dict) or set(value) != {"dtype", "shape", "values"}:
        raise ValueError("Malformed typed array payload.")
    if value["dtype"] != dtype or value["shape"] != list(shape):
        raise ValueError("Typed array dtype or shape does not match its field contract.")
    raw = value["values"]
    if not isinstance(raw, list) or len(raw) != int(np.prod(shape)):
        raise ValueError("Typed array value count does not match its declared shape.")
    array = np.asarray(raw)
    target = np.dtype(dtype)
    if target.kind in "iu":
        if array.dtype.kind not in "iu" or any(isinstance(item, bool) for item in raw):
            raise ValueError("Integer snapshot array contains a non-integer value.")
        info = np.iinfo(target)
        if any(int(item) < info.min or int(item) > info.max for item in raw):
            raise ValueError("Integer snapshot array value overflows its declared dtype.")
    result = np.asarray(raw, dtype=target).reshape(shape)
    if result.dtype.kind in "fc" and not np.isfinite(result).all():
        raise ValueError("Snapshot arrays must contain only finite values.")
    return result


def _tree_encode(value: Any) -> Any:
    if isinstance(value, np.ndarray):
        dtype = value.dtype.str
        if value.dtype.kind not in "biuf" or value.dtype.hasobject:
            raise ValueError(f"Unsupported scientific metadata array dtype {dtype!r}.")
        return {"__calm_array_v1__": _array(value, dtype=dtype)}
    if isinstance(value, np.generic):
        return _tree_encode(value.item())
    if isinstance(value, Mapping):
        return {str(key): _tree_encode(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_tree_encode(item) for item in value]
    return json_native(value)


def _tree_decode(value: Any) -> Any:
    if isinstance(value, dict):
        if set(value) == {"__calm_array_v1__"}:
            body = value["__calm_array_v1__"]
            dtype = body.get("dtype") if isinstance(body, dict) else None
            if not isinstance(dtype, str) or np.dtype(dtype).kind not in "biuf" or np.dtype(dtype).hasobject:
                raise ValueError("Unsupported typed metadata array dtype.")
            shape = body.get("shape")
            if not isinstance(shape, list) or any(type(v) is not int or v < 0 for v in shape):
                raise ValueError("Invalid typed metadata array shape.")
            return _decode_array(body, dtype=dtype, shape=tuple(shape))
        return {key: _tree_decode(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_tree_decode(item) for item in value]
    return value


def _structure_encode(atoms: Atoms) -> dict[str, Any]:
    allowed = {"numbers", "positions"}
    if set(atoms.arrays) - allowed:
        raise ValueError("M06B1 surface codec does not support additional per-atom arrays.")
    if atoms.constraints:
        raise ValueError("M06B1 surface codec does not support ASE constraints.")
    return {
        "atomic_numbers": _array(atoms.numbers, dtype="<i8"),
        "cell_ASE_rows_A": _array(atoms.cell.array, dtype="<f8"),
        "cartesian_positions_A": _array(atoms.positions, dtype="<f8"),
        "pbc": _array(atoms.pbc, dtype="|b1"),
    }


def _structure_decode(payload: Any, *, pbc: tuple[bool, bool, bool] | None = None) -> Atoms:
    if not isinstance(payload, dict) or set(payload) != {
        "atomic_numbers", "cell_ASE_rows_A", "cartesian_positions_A", "pbc"
    }:
        raise ValueError("Snapshot structure fields do not match the v1 contract.")
    numbers_payload = payload["atomic_numbers"]
    if not isinstance(numbers_payload, dict) or not isinstance(numbers_payload.get("shape"), list):
        raise ValueError("Malformed atomic-number array.")
    count_shape = tuple(numbers_payload["shape"])
    if len(count_shape) != 1 or type(count_shape[0]) is not int or count_shape[0] < 1:
        raise ValueError("Atomic-number array must be a nonempty rank-one vector.")
    count = count_shape[0]
    numbers = _decode_array(numbers_payload, dtype="<i8", shape=(count,))
    from ase.data import chemical_symbols

    if np.any(numbers <= 0) or np.any(numbers >= len(chemical_symbols)):
        raise ValueError("Snapshot atomic numbers are outside ASE's supported element range.")
    cell = _decode_array(payload["cell_ASE_rows_A"], dtype="<f8", shape=(3, 3))
    positions = _decode_array(payload["cartesian_positions_A"], dtype="<f8", shape=(count, 3))
    flags = _decode_array(payload["pbc"], dtype="|b1", shape=(3,))
    if pbc is not None and tuple(bool(x) for x in flags) != pbc:
        raise ValueError("Snapshot periodic-boundary flags do not match its type contract.")
    return Atoms(numbers=numbers, positions=positions, cell=cell, pbc=flags)


def encode_material(
    material: Material, *, input_material: Material | None = None,
    input_material_content_id: str | None = None,
) -> StoredSnapshot:
    """Encode exactly the supported Material v1 structure and bulk evidence."""
    if not isinstance(material, Material):
        raise TypeError("encode_material requires a Material.")
    if material.state not in {"unoptimized", "optimized_bulk"}:
        raise ValueError(f"Unsupported Material state {material.state!r}.")
    atoms = material.to_ase()
    payload = {
        "structure": _structure_encode(atoms),
        "display_info": dict(atoms.info),
        "standardization": _tree_encode(material.standardization),
        "state": material.state,
        "optimization": _tree_encode(material.optimization),
    }
    dependencies: tuple[tuple[str, int, str], ...] = ()
    if material.state == "optimized_bulk":
        if not isinstance(input_material, Material) or input_material_content_id is None:
            raise ValueError("Optimized Material encoding requires its input Material content ID.")
        if input_material.scientific_id != material.optimization["input_material_scientific_id"]:
            raise ValueError("Input Material does not match optimized Material provenance.")
        if set(material.optimization) != _OPTIMIZATION_EVIDENCE_FIELDS:
            raise ValueError("Optimized Material evidence fields are not supported by codec v1.")
        dependencies = (("input_material", 0, input_material_content_id),)
    elif input_material_content_id is not None or input_material is not None:
        raise ValueError("Unoptimized Material cannot have an input Material dependency.")
    return StoredSnapshot(
        kind="material", codec_version=CODEC_VERSION,
        scientific_id=material.scientific_id, payload=payload,
        dependencies=dependencies,
    )


def decode_material(snapshot: StoredSnapshot, parent: Material | None = None) -> Material:
    """Decode by rebuilding the validated immutable Material snapshot."""
    _validate_snapshot(snapshot, kind="material", fields=_MATERIAL_FIELDS)
    if not isinstance(snapshot.payload["standardization"], Mapping):
        raise ValueError("Material standardization payload must be a mapping.")
    expected_standardization = {
        "schema_version", "basis", "symprec", "no_idealize",
        "transformation_matrix_input_from_standardized",
        "origin_shift_standardized_frac", "rigid_rotation_standardized_cart",
        "conventional_to_primitive_col", "conventional_relation_verified",
        "primitive_relation_verified", "conventional_max_abs_residual",
        "primitive_max_abs_residual", "conventional_relative_residual",
        "primitive_relative_residual", "primitive_multiplicity", "primitive_volume_ratio",
        "primitive_composition_verified", "primitive_volume_verified", "angle_tolerance",
        "spglib_version", "spacegroup_number", "international_symbol", "hall_number",
        "hall_symbol", "choice", "equivalent_atoms", "crystallographic_orbits",
        "mapping_to_primitive", "std_mapping_to_primitive",
    }
    if set(snapshot.payload["standardization"]) != expected_standardization:
        raise ValueError("Material standardization fields do not match the v1 contract.")
    standardization = _tree_decode(snapshot.payload["standardization"])
    expected_shapes = {
        "transformation_matrix_input_from_standardized": (3, 3),
        "origin_shift_standardized_frac": (3,),
        "rigid_rotation_standardized_cart": (3, 3),
        "conventional_to_primitive_col": (3, 3),
    }
    for key, shape in expected_shapes.items():
        value = np.asarray(standardization[key])
        if value.shape != shape or value.dtype.kind not in "fiu" or not np.isfinite(value).all():
            raise ValueError(f"Material standardization field {key!r} has invalid shape or values.")
    atoms = _structure_decode(snapshot.payload["structure"], pbc=(True, True, True))
    display_info = snapshot.payload["display_info"]
    if not isinstance(display_info, Mapping) or set(display_info) - {
        "calm_tutorial_name", "calm_tutorial_role", "calm_tutorial_system"
    } or any(not isinstance(value, str) for value in display_info.values()):
        raise ValueError("Material display metadata is unsupported or malformed.")
    atoms.info = dict(display_info)
    material = Material.from_ase(atoms)
    if canonical_json(_tree_encode(material.standardization)) != canonical_json(
        snapshot.payload["standardization"]
    ):
        raise ValueError("Stored Material standardization does not match reconstructed geometry.")
    if snapshot.scientific_id != material.scientific_id:
        raise ValueError("Stored Material scientific identity does not match reconstructed geometry.")
    state = snapshot.payload["state"]
    optimization = _tree_decode(snapshot.payload["optimization"])
    if state == "unoptimized":
        if optimization is not None or snapshot.dependencies or parent is not None:
            raise ValueError("Unoptimized Material cannot carry optimization evidence.")
        material = Material.from_ase(atoms)
    elif state == "optimized_bulk":
        if not isinstance(optimization, dict) or set(optimization) != _OPTIMIZATION_EVIDENCE_FIELDS:
            raise ValueError("Optimized Material requires the complete supported bulk evidence.")
        if len(snapshot.dependencies) != 1 or snapshot.dependencies[0][:2] != ("input_material", 0):
            raise ValueError("Optimized Material requires one input Material dependency.")
        if not isinstance(parent, Material) or parent.scientific_id != optimization["input_material_scientific_id"]:
            raise ValueError("Optimized Material dependency does not match its input scientific identity.")
        material = Material._from_ase(atoms, parent=parent, optimization=optimization)
    else:
        raise ValueError(f"Unsupported Material state {state!r}.")
    if material.scientific_id != snapshot.scientific_id:
        raise ValueError("Stored Material scientific identity does not match reconstructed geometry.")
    return material


def encode_surface(surface: Surface, *, material_content_id: str) -> StoredSnapshot:
    """Encode a Surface with one ordered source-Material dependency."""
    if not isinstance(surface, Surface):
        raise TypeError("encode_surface requires a Surface.")
    if not isinstance(material_content_id, str) or not material_content_id.startswith("snapshot:v1:"):
        raise ValueError("Surface source Material content ID is malformed.")
    atoms = surface.to_ase()
    if set(atoms.info) - {ORIENTED_SLAB_TRANSFORMS_INFO_KEY, "calm:termination_identity"}:
        raise ValueError("Surface has unsupported Atoms.info state.")
    termination_info = {
        "version": surface.termination_identity_version,
        "scheme": surface.termination_identity["scheme"],
        "top": surface.termination_top_identity,
        "bottom": surface.termination_bottom_identity,
        "pair": surface.termination_pair_identity,
        "shift": surface.termination_shift,
    }
    if canonical_json(_tree_encode(atoms.info.get("calm:termination_identity"))) != canonical_json(
        _tree_encode(termination_info)
    ):
        raise ValueError("Surface termination metadata is inconsistent with its identity fields.")
    payload = {
        "structure": _structure_encode(atoms),
        "atoms_info": _tree_encode(atoms.info),
        "miller": _array(surface.miller, dtype="<i8"),
        "termination_top": surface.termination_top,
        "termination_bottom": surface.termination_bottom,
        "termination_shift": surface.termination_shift,
        "termination_identity": _tree_encode(surface.termination_identity),
        "termination_top_identity": _tree_encode(surface.termination_top_identity),
        "termination_bottom_identity": _tree_encode(surface.termination_bottom_identity),
        "termination_pair_identity": _tree_encode(surface.termination_pair_identity),
        "transforms": _tree_encode(surface.transforms),
        "generation": _tree_encode(surface.generation),
        "layers": surface.layers,
        "identity_payload": _tree_encode(surface._identity_payload),
    }
    return StoredSnapshot(
        kind="surface", codec_version=CODEC_VERSION,
        scientific_id=surface.scientific_id, payload=payload,
        dependencies=(("material", 0, material_content_id),),
    )


def decode_surface(snapshot: StoredSnapshot, material: Material) -> Surface:
    """Reconstruct a generated slab using Surface's existing validation path."""
    _validate_snapshot(snapshot, kind="surface", fields=_SURFACE_FIELDS)
    if not isinstance(material, Material):
        raise TypeError("Surface dependency must decode to Material.")
    if len(snapshot.dependencies) != 1 or snapshot.dependencies[0][:2] != ("material", 0):
        raise ValueError("Surface v1 requires one ordered Material dependency.")
    atoms = _structure_decode(snapshot.payload["structure"])
    atoms.info = _tree_decode(snapshot.payload["atoms_info"])
    if canonical_json(_tree_encode(atoms.info.get(ORIENTED_SLAB_TRANSFORMS_INFO_KEY))) != canonical_json(snapshot.payload["transforms"]):
        raise ValueError("Surface transform evidence is inconsistent with its ASE metadata.")
    from calm.slab.oriented.transforms import from_transforms_payload

    from_transforms_payload(_tree_decode(snapshot.payload["transforms"]))
    generation = _tree_decode(snapshot.payload["generation"])
    required_generation = {
        "enumerate_all_terminations", "reduce_inplane", "center_slab",
        "layer_tolerance_A", "position_tolerance_frac", "stacking_tolerance_frac",
        "max_stacking_order", "surface_symmetry", "target_width", "size_mode",
        "requested_layers", "target_thickness_A", "layers", "thickness_A",
        "requested_vacuum_per_side_A", "total_vacuum_A",
    }
    if not isinstance(generation, Mapping) or not required_generation <= set(generation):
        raise ValueError("Surface generation controls are incomplete.")
    identity_payload = _tree_decode(snapshot.payload["identity_payload"])
    if not isinstance(identity_payload, dict) or set(identity_payload) != {
        "material_scientific_id", "miller", "termination", "structure",
        "basis_xy_col_A", "transform", "generation",
    }:
        raise ValueError("Surface identity payload does not match its scientific contract.")
    if identity_payload["material_scientific_id"] != material.scientific_id:
        raise ValueError("Surface identity payload references a different Material.")
    identity_structure = identity_payload["structure"]
    if not isinstance(identity_structure, Mapping) or set(identity_structure) != {
        "atomic_numbers", "cell_ASE_rows_A", "cartesian_positions_A", "pbc"
    }:
        raise ValueError("Surface identity structure fields are malformed.")
    structure_atoms = _structure_decode(snapshot.payload["structure"])
    for key, actual in (
        ("atomic_numbers", structure_atoms.numbers),
        ("cell_ASE_rows_A", structure_atoms.cell.array),
        ("cartesian_positions_A", structure_atoms.positions),
        ("pbc", structure_atoms.pbc),
    ):
        expected = np.asarray(identity_structure[key])
        if not np.array_equal(expected, actual):
            raise ValueError(f"Surface identity geometry field {key!r} is inconsistent.")
    identity_termination = identity_payload["termination"]
    expected_term = {
        "top": _tree_decode(snapshot.payload["termination_top_identity"]),
        "bottom": _tree_decode(snapshot.payload["termination_bottom_identity"]),
        "pair": _tree_decode(snapshot.payload["termination_pair_identity"]),
        "shift": _exact_nonnegative_int(snapshot.payload["termination_shift"], "termination_shift"),
    }
    for key, expected in expected_term.items():
        if canonical_json(_tree_encode(identity_termination.get(key))) != canonical_json(
            _tree_encode(expected)
        ):
            raise ValueError(f"Surface termination field {key!r} is inconsistent.")
    if tuple(int(value) for value in _decode_array(
        snapshot.payload["miller"], dtype="<i8", shape=(3,)
    )) != tuple(int(value) for value in identity_payload["miller"]):
        raise ValueError("Surface Miller index does not match its identity payload.")
    termination = {
        "termination_top": snapshot.payload["termination_top"],
        "termination_bottom": snapshot.payload["termination_bottom"],
        "termination_shift": snapshot.payload["termination_shift"],
        "termination_identity": _tree_decode(snapshot.payload["termination_identity"]),
        "termination_top_identity": _tree_decode(snapshot.payload["termination_top_identity"]),
        "termination_bottom_identity": _tree_decode(snapshot.payload["termination_bottom_identity"]),
        "termination_pair_identity": _tree_decode(snapshot.payload["termination_pair_identity"]),
        "cut_fractional": _finite_number(
            identity_payload["termination"].get("cut_fractional"), "cut_fractional"
        ),
    }
    generation_common = {
        key: value for key, value in generation.items()
        if key not in {
            "size_mode", "requested_layers", "target_thickness_A", "layers",
            "thickness_A", "requested_vacuum_per_side_A", "total_vacuum_A",
            "requested_miller",
        }
    }
    result = Surface._from_generated(
        material=material,
        atoms=atoms,
        miller=tuple(int(v) for v in _decode_array(snapshot.payload["miller"], dtype="<i8", shape=(3,))),
        layers=_exact_positive_int(snapshot.payload["layers"], "layers"),
        vacuum_per_side=_finite_number(generation.get("requested_vacuum_per_side_A"), "vacuum_per_side"),
        size_mode=generation.get("size_mode"),
        requested_layers=generation.get("requested_layers"),
        target_thickness=generation.get("target_thickness_A"),
        requested_miller=tuple(int(v) for v in generation.get("requested_miller", snapshot.payload["miller"])) if "requested_miller" in generation else tuple(int(v) for v in _decode_array(snapshot.payload["miller"], dtype="<i8", shape=(3,))),
        termination=termination,
        generation_common=generation_common,
    )
    if result.scientific_id != snapshot.scientific_id:
        raise ValueError("Stored Surface scientific identity does not match reconstructed geometry.")
    identity_payload = _tree_decode(snapshot.payload["identity_payload"])
    if result.scientific_id != snapshot.scientific_id or canonical_json(
        _tree_encode(result._identity_payload)
    ) != canonical_json(_tree_encode(identity_payload)):
        raise ValueError("Stored Surface identity payload differs from reconstructed state.")
    if canonical_json(_tree_encode(atoms.info.get("calm:termination_identity"))) != canonical_json(
        _tree_encode({
            "version": result.termination_identity_version,
            "scheme": result.termination_identity["scheme"],
            "top": result.termination_top_identity,
            "bottom": result.termination_bottom_identity,
            "pair": result.termination_pair_identity,
            "shift": result.termination_shift,
        })
    ):
        raise ValueError("Stored Surface termination metadata does not match its identity fields.")
    return result


def encode_surface_collection(
    collection: SurfaceCollection, *, member_content_ids: tuple[str, ...]
) -> StoredSnapshot:
    if not isinstance(collection, SurfaceCollection):
        raise TypeError("encode_surface_collection requires a SurfaceCollection.")
    if len(member_content_ids) != len(collection):
        raise ValueError("Surface collection member content IDs do not match member order.")
    if any(not isinstance(value, str) or not value.startswith("snapshot:v1:") for value in member_content_ids):
        raise ValueError("Surface collection member content ID is malformed.")
    dependencies = tuple(("surface", index, content_id) for index, content_id in enumerate(member_content_ids))
    return StoredSnapshot(
        kind="surface_collection", codec_version=CODEC_VERSION, scientific_id=None,
        payload={"member_count": len(collection)}, dependencies=dependencies,
    )


def decode_surface_collection(
    snapshot: StoredSnapshot, surfaces: tuple[Surface, ...]
) -> SurfaceCollection:
    _validate_snapshot(snapshot, kind="surface_collection", fields=_COLLECTION_FIELDS)
    count = _exact_nonnegative_int(snapshot.payload["member_count"], "member_count")
    if len(surfaces) != count or len(snapshot.dependencies) != count:
        raise ValueError("SurfaceCollection members do not match ordered dependency manifest.")
    if tuple(role for role, _ordinal, _content in snapshot.dependencies) != ("surface",) * count:
        raise ValueError("SurfaceCollection dependency roles are invalid.")
    if tuple(ordinal for _role, ordinal, _content in snapshot.dependencies) != tuple(range(count)):
        raise ValueError("SurfaceCollection dependency ordering is invalid.")
    return SurfaceCollection(surfaces)


def encode_surface_collection_from_store(
    collection: SurfaceCollection, *, surface_content_ids: tuple[str, ...]
) -> StoredSnapshot:
    """Named variant clarifying that collection dependency IDs are stored surfaces."""
    return encode_surface_collection(collection, member_content_ids=surface_content_ids)


def _validate_snapshot(snapshot: StoredSnapshot, *, kind: str, fields: set[str]) -> None:
    if not isinstance(snapshot, StoredSnapshot):
        raise TypeError("Expected a StoredSnapshot envelope.")
    if snapshot.kind != kind or snapshot.codec_version != CODEC_VERSION:
        raise ValueError(f"Unsupported {kind} snapshot kind or codec version.")
    if kind == "surface_collection":
        if snapshot.scientific_id is not None:
            raise ValueError("SurfaceCollection must not carry a scientific state identity.")
    elif snapshot.scientific_id is None or not snapshot.scientific_id.startswith(
        f"science:{kind}:v1:"
    ):
        raise ValueError(f"{kind} snapshot scientific identity has an incompatible namespace.")
    if not isinstance(snapshot.payload, Mapping) or set(snapshot.payload) != fields:
        raise ValueError(f"{kind} payload fields do not match its versioned contract.")


def _exact_positive_int(value: Any, name: str) -> int:
    if type(value) is not int or value < 1:
        raise ValueError(f"{name} must be a positive integer.")
    return value


def _exact_nonnegative_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)) or value < 0:
        raise ValueError(f"{name} must be a nonnegative integer.")
    return value


def _finite_number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not np.isfinite(value):
        raise ValueError(f"{name} must be a finite number.")
    return float(value)


def decode_snapshot(snapshot: StoredSnapshot, dependencies: tuple[Any, ...] = ()) -> Any:
    """Explicit extension point for current snapshot codecs."""
    if snapshot.kind == "material":
        if snapshot.payload.get("state") == "optimized_bulk":
            if len(dependencies) != 1:
                raise ValueError("Optimized Material requires one input Material dependency.")
            if tuple((role, ordinal) for role, ordinal, _ in snapshot.dependencies) != (
                ("input_material", 0),
            ):
                raise ValueError("Optimized Material dependency role or ordinal is invalid.")
            return decode_material(snapshot, dependencies[0])
        if dependencies:
            raise ValueError("Unoptimized Material v1 has no dependencies.")
        return decode_material(snapshot)
    if snapshot.kind == "surface":
        if len(dependencies) != 1:
            raise ValueError("Surface v1 requires one Material dependency.")
        if tuple((role, ordinal) for role, ordinal, _ in snapshot.dependencies) != (("material", 0),):
            raise ValueError("Surface Material dependency role or ordinal is invalid.")
        if not isinstance(snapshot.payload.get("identity_payload"), Mapping) or snapshot.payload[
            "identity_payload"
        ].get("material_scientific_id") != dependencies[0].scientific_id:
            raise ValueError("Surface dependency does not match source Material identity.")
        return decode_surface(snapshot, dependencies[0])
    if snapshot.kind == "surface_collection":
        if snapshot.scientific_id is not None:
            raise ValueError("SurfaceCollection has no scientific state identity.")
        return decode_surface_collection(snapshot, dependencies)
    raise ValueError(f"No scientific snapshot codec is registered for {snapshot.kind!r}.")


def encode_snapshot(
    value: Any, *, dependency_content_ids: tuple[str, ...] = (),
    input_material: Material | None = None,
) -> StoredSnapshot:
    """Explicit type dispatch; future codecs add a single named branch."""
    if isinstance(value, Material):
        if value.state == "optimized_bulk":
            if len(dependency_content_ids) != 1:
                raise ValueError("Optimized Material codec needs one input Material content ID.")
            return encode_material(
                value, input_material=input_material,
                input_material_content_id=dependency_content_ids[0]
            )
        if dependency_content_ids or input_material is not None:
            raise ValueError("Material codec accepts no dependency IDs.")
        return encode_material(value)
    if isinstance(value, Surface):
        if len(dependency_content_ids) != 1:
            raise ValueError("Surface codec needs its stored Material content ID.")
        return encode_surface(value, material_content_id=dependency_content_ids[0])
    if isinstance(value, SurfaceCollection):
        return encode_surface_collection(value, member_content_ids=dependency_content_ids)
    raise TypeError(f"Unsupported scientific snapshot type {type(value).__name__}.")


def decode_stored_record(record: Mapping[str, Any]) -> Any:
    """Decode a validated M06A record graph using this explicit codec dispatch."""
    graph = record.get("graph")
    if not isinstance(graph, Mapping):
        raise ValueError("Stored record lacks a validated dependency graph.")
    memo: dict[str, Any] = {}

    def decode_node(content_id: str) -> Any:
        if content_id in memo:
            return memo[content_id]
        row = graph.get(content_id)
        if not isinstance(row, Mapping):
            raise ValueError(f"Missing stored dependency {content_id!r}.")
        snapshot = StoredSnapshot(
            kind=row["kind"],
            codec_version=row["codec_version"],
            scientific_id=row["scientific_id"],
            payload=row["payload"],
            dependencies=tuple(row["dependencies"]),
        )
        dependencies = tuple(decode_node(dep_id) for _role, _ordinal, dep_id in snapshot.dependencies)
        if snapshot.kind == "surface_collection":
            if len(dependencies) != len(snapshot.dependencies):
                raise ValueError("SurfaceCollection stored dependency count is invalid.")
            for (role, ordinal, dep_id), dep in zip(snapshot.dependencies, dependencies, strict=True):
                if (
                    role != "surface"
                    or ordinal < 0
                    or graph[dep_id]["kind"] != "surface"
                    or dep.scientific_id != graph[dep_id]["scientific_id"]
                ):
                    raise ValueError("SurfaceCollection references an invalid ordered member.")
            declared_count = _exact_nonnegative_int(
                snapshot.payload.get("member_count"), "member_count"
            )
            if declared_count != len(dependencies):
                raise ValueError("SurfaceCollection payload count differs from its dependencies.")
            value = decode_surface_collection(snapshot, dependencies)
        elif snapshot.kind == "material" and snapshot.payload.get("state") == "optimized_bulk":
            parent_id = snapshot.dependencies[0][2] if len(snapshot.dependencies) == 1 else None
            parent_row = graph.get(parent_id) if parent_id is not None else None
            if not isinstance(parent_row, Mapping) or parent_row.get("kind") != "material":
                raise ValueError("Optimized Material input dependency must be a Material snapshot.")
            if dependencies[0].scientific_id != snapshot.payload["optimization"][
                "input_material_scientific_id"
            ]:
                raise ValueError("Optimized Material dependency does not match its evidence.")
            value = decode_material(snapshot, dependencies[0])
        elif snapshot.kind == "surface":
            if len(snapshot.dependencies) != 1:
                raise ValueError("Surface snapshot requires one Material dependency.")
            dependency_id = snapshot.dependencies[0][2]
            dependency_row = graph.get(dependency_id)
            if not isinstance(dependency_row, Mapping) or dependency_row.get("kind") != "material":
                raise ValueError("Surface dependency must be a Material snapshot.")
            if dependencies[0].scientific_id != snapshot.payload["identity_payload"][
                "material_scientific_id"
            ]:
                raise ValueError("Surface Material dependency scientific identity is inconsistent.")
            value = decode_surface(snapshot, dependencies[0])
        else:
            value = decode_snapshot(snapshot, dependencies)
        memo[content_id] = value
        return value

    return decode_node(record["content_id"])
