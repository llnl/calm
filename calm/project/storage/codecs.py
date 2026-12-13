"""Explicit v1 codecs for bulk Material and generated Surface snapshots."""

from __future__ import annotations

from typing import Any, Mapping

import numpy as np
from calm.serialization.json import canonical_json
from ase import Atoms

from calm.bulk.material import Material
from calm.bulk.optimization import BulkOptimizationResult, BulkOptimizationSettings
from calm.project.storage.store import CODEC_VERSION, StoredSnapshot
from calm.serialization.json import json_native
from calm.slab.surface import Surface, SurfaceCollection
from calm.interface.model import (
    CandidateCollection,
    Interface,
    InterfaceCandidate,
    InterfacePrototype,
    MatchSourceProvenance2D,
    PairIdentity2D,
    SupercellRecipe2D,
    _interface_identity_envelope,
)
from calm.interface.refinement.relaxation import RelaxationResult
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
_CANDIDATE_FIELDS = {
    "recipe", "origin", "occurrence", "rank", "scientific_id", "occurrence_id",
    "search_request_id",
}
_CANDIDATE_COLLECTION_FIELDS = {"selection_evidence", "search_evidence", "member_count"}
_SEARCH_FIELDS = {
    "settings", "requested_settings", "n_accepted_correspondences", "n_admitted",
    "audit", "admitted_population_digest", "population_witness", "pareto_policy",
    "pareto_policy_version", "identity_payload", "search_request_id", "scientific_id",
    "member_count",
}
_INTERFACE_FIELDS = {
    "structure", "atoms_info", "settings", "side_a_indices", "side_b_indices", "strain_state",
    "scientific_id", "stage", "history", "identity_envelope",
}
_BULK_RESULT_FIELDS = {
    "converged", "settings", "calculator", "final_energy_eV", "n_steps",
    "max_atomic_force_eV_per_A", "max_optimizer_residual", "termination_reason",
    "geometry_transition", "terminal_stress_eV_per_A3", "optimizer_reported_converged",
    "terminal_structure",
}
_RELAX_RESULT_FIELDS = {
    "converged", "settings", "calculator_evidence", "n_steps",
    "max_force_eV_per_A", "optimizer_residual_eV_per_A",
    "optimizer_reported_converged", "termination_reason", "constraints",
    "status", "optimizer_protocol",
}
_CANDIDATE_KINDS = {"interface_candidate", "candidate_collection", "interface_search_result", "interface"}
_SCIENTIFIC_KIND_PREFIX = {
    "material": "material",
    "surface": "surface",
    "interface_candidate": "candidate",
    "interface": "interface",
    "interface_search_result": "search",
    "bulk_optimization_result": "bulk_optimization_result",
    "relaxation_result": "relaxation_result",
}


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


def _identity_encode(value: Any) -> Any:
    """Transport canonical identity distinctions through strict JSON."""
    if isinstance(value, np.ndarray):
        return {"__calm_identity_array_v1__": _array(value, dtype=value.dtype.str)}
    if isinstance(value, np.generic):
        return {
            "__calm_identity_scalar_v1__": {
                "dtype": value.dtype.str,
                "value": _tree_encode(value.item()),
            }
        }
    if isinstance(value, Mapping):
        return {key: _identity_encode(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return {"__calm_identity_tuple_v1__": [_identity_encode(item) for item in value]}
    if isinstance(value, list):
        return [_identity_encode(item) for item in value]
    return json_native(value)


def _identity_decode(value: Any) -> Any:
    if isinstance(value, dict):
        if set(value) == {"__calm_identity_array_v1__"}:
            entry = value["__calm_identity_array_v1__"]
            return _decode_array(
                entry, dtype=entry["dtype"], shape=tuple(entry["shape"])
            )
        if set(value) == {"__calm_identity_scalar_v1__"}:
            entry = value["__calm_identity_scalar_v1__"]
            dtype = np.dtype(entry["dtype"])
            scalar = np.asarray(entry["value"], dtype=dtype).item()
            return dtype.type(scalar)
        if set(value) == {"__calm_identity_tuple_v1__"}:
            return tuple(_identity_decode(item) for item in value["__calm_identity_tuple_v1__"])
        return {key: _identity_decode(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_identity_decode(item) for item in value]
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
    if kind in {"surface_collection", "candidate_collection"}:
        if snapshot.scientific_id is not None:
            raise ValueError(f"{kind} must not carry a scientific state identity.")
    elif snapshot.scientific_id is None or not snapshot.scientific_id.startswith(
        f"science:{_SCIENTIFIC_KIND_PREFIX.get(kind, kind)}:v1:"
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
    if snapshot.kind == "interface_candidate":
        if len(dependencies) != 2:
            raise ValueError("InterfaceCandidate requires two ordered Surface dependencies.")
        return decode_candidate(snapshot, dependencies)
    if snapshot.kind == "candidate_collection":
        return decode_candidate_collection(snapshot, dependencies)
    if snapshot.kind == "interface":
        if len(dependencies) != 1:
            raise ValueError("Interface requires one candidate dependency.")
        return decode_interface(snapshot, dependencies[0])
    if snapshot.kind == "interface_search_result":
        if len(dependencies) != 3:
            raise ValueError("InterfaceSearchResult requires three ordered dependencies.")
        raise ValueError("InterfaceSearchResult decoding requires its candidate occurrence graph; use decode_stored_record().")
    if snapshot.kind == "bulk_optimization_result":
        if len(dependencies) not in {1, 2}:
            raise ValueError("BulkOptimizationResult requires input Material and optional output Material dependencies.")
        return decode_bulk_optimization_result(
            snapshot, dependencies[0], dependencies[1] if len(dependencies) == 2 else None
        )
    if snapshot.kind == "relaxation_result":
        if len(dependencies) != 2:
            raise ValueError("RelaxationResult requires input and terminal Interface dependencies.")
        return decode_relaxation_result(snapshot, dependencies[0], dependencies[1])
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
    if isinstance(value, InterfaceCandidate):
        if len(dependency_content_ids) != 2:
            raise ValueError("InterfaceCandidate requires ordered Surface content IDs A then B.")
        return encode_candidate(
            value, surface_a_content_id=dependency_content_ids[0],
            surface_b_content_id=dependency_content_ids[1],
        )
    if isinstance(value, CandidateCollection):
        return encode_candidate_collection(value, member_content_ids=dependency_content_ids)
    if isinstance(value, Interface):
        if len(dependency_content_ids) != 3:
            raise ValueError("Interface requires candidate and both source Surface content IDs.")
        return encode_interface(
            value, candidate_content_id=dependency_content_ids[0],
            candidate_content_ids=dependency_content_ids,
        )
    if isinstance(value, BulkOptimizationResult):
        if len(dependency_content_ids) not in {1, 2}:
            raise ValueError("BulkOptimizationResult needs input and optionally optimized Material content IDs.")
        return encode_bulk_optimization_result(
            value, input_material_content_id=dependency_content_ids[0],
            output_material_content_id=(dependency_content_ids[1] if value.material is not None else None),
        )
    if isinstance(value, RelaxationResult):
        if len(dependency_content_ids) != 2:
            raise ValueError("RelaxationResult requires input and terminal Interface content IDs.")
        return encode_relaxation_result(
            value, input_interface_content_id=dependency_content_ids[0],
            terminal_interface_content_id=dependency_content_ids[1],
        )
    from calm.interface.results import InterfaceSearchResult
    if isinstance(value, InterfaceSearchResult):
        if len(dependency_content_ids) != 3:
            raise ValueError("InterfaceSearchResult requires surfaces A/B and candidate collection content IDs.")
        return encode_search_result(
            value,
            surface_a_content_id=dependency_content_ids[0],
            surface_b_content_id=dependency_content_ids[1],
            candidate_collection_content_id=dependency_content_ids[2],
        )
    raise TypeError(f"Unsupported scientific snapshot type {type(value).__name__}.")


def encode_candidate(
    candidate: InterfaceCandidate, *, surface_a_content_id: str, surface_b_content_id: str
) -> StoredSnapshot:
    """Encode one intrinsic recipe and its distinct search occurrence evidence."""
    if not isinstance(candidate, InterfaceCandidate) or not candidate.occurrence_identity_valid:
        raise ValueError("Candidate codec requires a validated sealed search occurrence.")
    for content_id in (surface_a_content_id, surface_b_content_id):
        if not isinstance(content_id, str) or not content_id.startswith("snapshot:v1:"):
            raise ValueError("Candidate source Surface content ID is malformed.")
    recipe = {
        "supercell_a": _tree_encode(candidate.group_prototype.supercell_a.to_dict()),
        "supercell_b": _tree_encode(candidate.group_prototype.supercell_b.to_dict()),
        "rotation_a": _array(candidate.rotation_a, dtype="<f8"),
        "rotation_b": _array(candidate.rotation_b, dtype="<f8"),
        "pair_identity": _tree_encode(candidate.pair_identity),
        "source_provenance": _tree_encode(candidate.source_provenance),
        "identity_recipe": _tree_encode(candidate.identity_recipe),
        "metrics": _tree_encode(candidate.metrics),
        "prototype_group_key": candidate.prototype_group_key,
        "n_atoms_estimate": candidate.n_atoms_estimate,
        "principal_strains": _array(candidate.principal_strains, dtype="<f8"),
        "miller_a": list(candidate.miller_a),
        "miller_b": list(candidate.miller_b),
        "k_a": candidate.k_a,
        "k_b": candidate.k_b,
        "buildable": candidate.buildable,
        "buildability_reason": candidate.buildability_reason,
        "pareto_policy": candidate.pareto_policy,
        "pareto_policy_version": candidate.pareto_policy_version,
        "pareto_population_scope": candidate.pareto_population_scope,
        "pareto_population_size": candidate.pareto_population_size,
    }
    payload = {
        "recipe": recipe,
        "origin": _tree_encode(candidate.origin),
        "occurrence": _tree_encode(candidate._occurrence_payload),
        "rank": candidate.rank,
        "scientific_id": candidate.scientific_id,
        "occurrence_id": candidate.occurrence_id,
        "search_request_id": candidate.source_search_request_id,
    }
    return StoredSnapshot(
        kind="interface_candidate", codec_version=CODEC_VERSION,
        scientific_id=candidate.scientific_id, payload=payload,
        dependencies=(("surface_a", 0, surface_a_content_id), ("surface_b", 0, surface_b_content_id)),
    )


def decode_candidate(snapshot: StoredSnapshot, surfaces: tuple[Surface, Surface]) -> InterfaceCandidate:
    _validate_snapshot(snapshot, kind="interface_candidate", fields=_CANDIDATE_FIELDS)
    if len(snapshot.dependencies) != 2 or tuple((r, o) for r, o, _ in snapshot.dependencies) != (
        ("surface_a", 0), ("surface_b", 0)
    ):
        raise ValueError("Candidate requires ordered surface_a and surface_b dependencies.")
    if len(surfaces) != 2 or not all(isinstance(value, Surface) for value in surfaces):
        raise ValueError("Candidate dependencies must be two Surface objects.")
    from calm.interface.model import _validate_surface_identity_snapshot

    _validate_surface_identity_snapshot(surfaces[0])
    _validate_surface_identity_snapshot(surfaces[1])
    recipe = snapshot.payload["recipe"]
    if not isinstance(recipe, Mapping) or set(recipe) != {
        "supercell_a", "supercell_b", "rotation_a", "rotation_b", "pair_identity",
        "source_provenance", "identity_recipe", "metrics", "prototype_group_key",
        "n_atoms_estimate", "principal_strains", "miller_a", "miller_b", "k_a", "k_b",
        "buildable", "buildability_reason", "pareto_policy", "pareto_policy_version",
        "pareto_population_scope", "pareto_population_size",
    }:
        raise ValueError("Candidate recipe payload fields are invalid.")
    proto_recipe_a = SupercellRecipe2D.from_dict(_tree_decode(recipe["supercell_a"]))
    proto_recipe_b = SupercellRecipe2D.from_dict(_tree_decode(recipe["supercell_b"]))
    if not np.array_equal(proto_recipe_a.R_sup, _decode_array(recipe["rotation_a"], dtype="<f8", shape=(2, 2))):
        raise ValueError("Candidate A rotation differs from its typed recipe.")
    if not np.array_equal(proto_recipe_b.R_sup, _decode_array(recipe["rotation_b"], dtype="<f8", shape=(2, 2))):
        raise ValueError("Candidate B rotation differs from its typed recipe.")
    pair = _tree_decode(recipe["pair_identity"])
    provenance = MatchSourceProvenance2D.from_dict(_tree_decode(recipe["source_provenance"]))
    identity_recipe = _tree_decode(recipe["identity_recipe"])
    source_a = surfaces[0]
    source_b = surfaces[1]
    if (
        identity_recipe.get("surface_a_scientific_id") != source_a.scientific_id
        or identity_recipe.get("surface_b_scientific_id") != source_b.scientific_id
    ):
        raise ValueError("Candidate surface dependencies disagree with intrinsic identity recipe.")
    expected_recipe = {
        "surface_a_scientific_id": source_a.scientific_id,
        "surface_b_scientific_id": source_b.scientific_id,
        "material_a_scientific_id": source_a.material.scientific_id,
        "material_b_scientific_id": source_b.material.scientific_id,
        "contact_roles": (
            source_a.termination_top_identity,
            source_b.termination_bottom_identity,
        ),
        "surface_a_miller": source_a.miller,
        "surface_b_miller": source_b.miller,
        "surface_a_transforms": _tree_encode(source_a.transforms),
        "surface_b_transforms": _tree_encode(source_b.transforms),
        "supercell_a": {"N_tot": proto_recipe_a.N_tot, "R_sup": proto_recipe_a.R_sup},
        "supercell_b": {"N_tot": proto_recipe_b.N_tot, "R_sup": proto_recipe_b.R_sup},
        "pair_identity": pair,
        "identity_algorithm": "primitive_coupled_pair_v2",
    }
    if canonical_json(_tree_encode(identity_recipe)) != canonical_json(
        _tree_encode(expected_recipe)
    ):
        raise ValueError("Candidate exact crystallographic identity recipe is inconsistent.")
    settings = _tree_decode(snapshot.payload["origin"]).get("settings")
    if not isinstance(settings, Mapping):
        raise ValueError("Candidate origin must preserve search settings.")
    origin = _tree_decode(snapshot.payload["origin"])
    occurrence = _tree_decode(snapshot.payload["occurrence"])
    if occurrence.get("candidate_id") != snapshot.scientific_id:
        raise ValueError("Candidate occurrence references a different intrinsic candidate.")
    if occurrence.get("search_id") != origin.get("search_id"):
        raise ValueError("Candidate occurrence search identity is inconsistent.")
    source_a = surfaces[0]
    source_b = surfaces[1]
    from calm.interface.search import _matching_slab
    slab_a = _matching_slab(source_a)
    slab_b = _matching_slab(source_b)
    metrics = _tree_decode(recipe["metrics"])
    pair_object = PairIdentity2D.from_dict(pair)
    prototype = InterfacePrototype(
        prototype_uid=recipe["prototype_group_key"],
        slab_a_uid=slab_a.slab_equivalence_uid,
        slab_b_uid=slab_b.slab_equivalence_uid,
        miller_a=tuple(int(v) for v in recipe["miller_a"]),
        miller_b=tuple(int(v) for v in recipe["miller_b"]),
        supercell_a=proto_recipe_a,
        supercell_b=proto_recipe_b,
        match_score=float(origin["score"]),
        d_size=float(metrics["d_size"]), d_cell=float(metrics["d_cell"]),
        d_area=float(metrics["d_area"]), d_shape=float(metrics["d_shape"]),
        rel_da=float(metrics["rel_da"]), rel_db=float(metrics["rel_db"]),
        d_gamma_deg=float(metrics["d_gamma_deg"]),
        n_atoms_interface=_exact_positive_int(recipe["n_atoms_estimate"], "n_atoms_estimate"),
        slab_a=slab_a, slab_b=slab_b, pair_identity=pair_object,
        source_provenance=provenance,
        is_pareto=bool(origin["is_pareto"]), pareto_rank=origin["pareto_rank"],
        pareto_policy=recipe["pareto_policy"],
        pareto_policy_version=recipe["pareto_policy_version"],
        pareto_population_scope=recipe["pareto_population_scope"],
        pareto_population_size=recipe["pareto_population_size"],
        pareto_d_cell_key=origin["pareto_d_cell_key"],
    )
    candidate = InterfaceCandidate._create_from_prototype(
        prototype,
        surface_a=source_a,
        surface_b=source_b,
        rank=_exact_nonnegative_int(origin["rank"], "rank"),
        search_id=snapshot.payload["search_request_id"],
        ordinal=_exact_nonnegative_int(origin["ordinal"], "ordinal"),
        settings=settings,
        occurrence_witness=_tree_decode(occurrence["source_witness"]),
        intrinsic_candidate_id=snapshot.scientific_id,
    )
    candidate._bind_population_context(
        accepted_correspondences=_exact_nonnegative_int(origin["accepted_correspondences"], "accepted_correspondences"),
        retained_count=_exact_nonnegative_int(origin["retained_count"], "retained_count"),
        population_digest=origin["population_digest"],
    )
    candidate._bind_search_id(origin["search_id"])
    if candidate.occurrence_id != snapshot.payload["occurrence_id"]:
        raise ValueError("Candidate occurrence identity does not match its provenance.")
    if candidate.scientific_id != snapshot.scientific_id:
        raise ValueError("Candidate scientific identity does not match its recipe.")
    return candidate


def encode_candidate_collection(
    collection: CandidateCollection, *, member_content_ids: tuple[str, ...]
) -> StoredSnapshot:
    if not isinstance(collection, CandidateCollection) or len(collection) != len(member_content_ids):
        raise ValueError("CandidateCollection content IDs must match its ordered members.")
    if any(not isinstance(cid, str) or not cid.startswith("snapshot:v1:") for cid in member_content_ids):
        raise ValueError("CandidateCollection has a malformed member content ID.")
    collection_roles = (
        ("candidate", i, cid) for i, cid in enumerate(member_content_ids)
    )
    return StoredSnapshot(
        kind="candidate_collection", codec_version=CODEC_VERSION, scientific_id=None,
        payload={
            "selection_evidence": _tree_encode(collection._selection_evidence),
            "search_evidence": _tree_encode(collection._search_evidence),
            "member_count": len(collection),
        },
        dependencies=tuple(collection_roles),
    )


def decode_candidate_collection(
    snapshot: StoredSnapshot, candidates: tuple[InterfaceCandidate, ...]
) -> CandidateCollection:
    _validate_snapshot(snapshot, kind="candidate_collection", fields=_CANDIDATE_COLLECTION_FIELDS)
    count = _exact_nonnegative_int(snapshot.payload["member_count"], "member_count")
    if len(candidates) != count or len(snapshot.dependencies) != count:
        raise ValueError("CandidateCollection members do not match their ordered dependencies.")
    if tuple((role, ordinal) for role, ordinal, _ in snapshot.dependencies) != tuple(
        ("candidate", i) for i in range(count)
    ):
        raise ValueError("CandidateCollection dependency order is invalid.")
    return CandidateCollection(
        candidates,
        _selection_evidence=_tree_decode(snapshot.payload["selection_evidence"]),
        _search_evidence=(
            None if snapshot.payload["search_evidence"] is None else
            {**_tree_decode(snapshot.payload["search_evidence"]),
             "witness": tuple(_tree_decode(snapshot.payload["search_evidence"])["witness"])}
        ),
    )


def encode_interface(
    interface: Interface, *, candidate_content_id: str,
    candidate_content_ids: tuple[str, ...] | None = None,
) -> StoredSnapshot:
    if not isinstance(interface, Interface) or interface.candidate is None:
        raise TypeError("Interface codec supports only candidate-built Interface states.")
    if not isinstance(candidate_content_id, str) or not candidate_content_id.startswith("snapshot:v1:"):
        raise ValueError("Interface candidate content ID is malformed.")
    if candidate_content_ids is None or len(candidate_content_ids) != 3:
        raise ValueError("Interface codec requires candidate, Surface A, and Surface B content IDs.")
    if candidate_content_ids[0] != candidate_content_id:
        raise ValueError("Interface dependency closure must start with its exact candidate recipe.")
    atoms = interface.to_ase()
    if atoms.info.get("calm:interface_construction", {}).get("schema") != "calm.interface_construction.v2":
        raise ValueError("Legacy vacuum-containing Interface construction metadata is unsupported.")
    rotation_a = np.eye(3)
    rotation_b = np.eye(3)
    rotation_a[:2, :2] = interface.candidate._rotation_a
    rotation_b[:2, :2] = interface.candidate._rotation_b
    identity_envelope = _interface_identity_envelope(
        candidate_id=interface.candidate.scientific_id,
        surface_a_id=interface.candidate.surface_a.scientific_id,
        surface_b_id=interface.candidate.surface_b.scientific_id,
        settings=interface.settings.to_dict(),
        supercell_a=interface.candidate._map_a,
        supercell_b=interface.candidate._map_b,
        rotation_a=rotation_a, rotation_b=rotation_b,
        atoms=atoms, side_a_indices=interface.side_a_indices,
        side_b_indices=interface.side_b_indices, strain=interface.strain_state,
        deformation_accounting=atoms.info.get("calm:slab_deformation_accounting"),
        relaxation_deformation=atoms.info.get("calm:interface_relaxation_deformation"),
        relaxation_evidence=atoms.info.get("calm:relaxation_calculator_uid"),
    )
    payload = {
        "structure": _structure_encode(atoms),
        "atoms_info": _identity_encode(atoms.info),
        "settings": _tree_encode(interface.settings.to_dict()),
        "side_a_indices": _array(interface.side_a_indices, dtype="<i8"),
        "side_b_indices": _array(interface.side_b_indices, dtype="<i8"),
        "strain_state": _tree_encode(interface.strain_state),
        "scientific_id": interface.scientific_id,
        "stage": interface.stage,
        "history": _tree_encode(interface.history),
        "identity_envelope": _identity_encode(identity_envelope),
    }
    dependencies = (
        ("candidate", 0, candidate_content_ids[0]),
        ("surface_a", 0, candidate_content_ids[1]),
        ("surface_b", 0, candidate_content_ids[2]),
    )
    return StoredSnapshot(
        kind="interface", codec_version=CODEC_VERSION, scientific_id=interface.scientific_id,
        payload=payload,
        dependencies=dependencies,
    )


def decode_interface(snapshot: StoredSnapshot, candidate: InterfaceCandidate) -> Interface:
    if not isinstance(snapshot, StoredSnapshot) or snapshot.kind != "interface" or snapshot.codec_version != CODEC_VERSION:
        raise ValueError("Unsupported Interface snapshot kind or codec version.")
    if snapshot.scientific_id is None or not snapshot.scientific_id.startswith("science:interface:v1:"):
        raise ValueError("Interface scientific identity has an incompatible namespace.")
    if not isinstance(snapshot.payload, Mapping) or set(snapshot.payload) != _INTERFACE_FIELDS:
        raise ValueError("Interface payload fields do not match its versioned contract.")
    if len(snapshot.dependencies) != 3 or tuple(
        (role, ordinal) for role, ordinal, _ in snapshot.dependencies
    ) != (("candidate", 0), ("surface_a", 0), ("surface_b", 0)):
        raise ValueError("Interface candidate closure must contain ordered source Surfaces.")
    if not isinstance(candidate, InterfaceCandidate):
        raise TypeError("Interface dependency must be an InterfaceCandidate.")
    atoms = _structure_decode(snapshot.payload["structure"], pbc=(True, True, True))
    atoms.info = _identity_decode(snapshot.payload["atoms_info"])
    from calm.public.inputs.settings import BuildSettings
    settings = BuildSettings(**_tree_decode(snapshot.payload["settings"]))
    a_shape = tuple(snapshot.payload["side_a_indices"].get("shape", ()))
    b_shape = tuple(snapshot.payload["side_b_indices"].get("shape", ()))
    if len(a_shape) != 1 or len(b_shape) != 1:
        raise ValueError("Interface membership arrays must be rank-one vectors.")
    a_indices = _decode_array(snapshot.payload["side_a_indices"], dtype="<i8", shape=a_shape)
    b_indices = _decode_array(snapshot.payload["side_b_indices"], dtype="<i8", shape=b_shape)
    strain = _tree_decode(snapshot.payload["strain_state"])
    # Interface factory validates actual geometry, source composition, and membership.
    from calm.interface.pipeline import _embed_2x2_in_3x3
    envelope = _interface_identity_envelope(
        candidate_id=candidate.scientific_id,
        surface_a_id=candidate.surface_a.scientific_id,
        surface_b_id=candidate.surface_b.scientific_id,
        settings=settings.to_dict(), supercell_a=candidate._map_a,
        supercell_b=candidate._map_b,
        rotation_a=_embed_2x2_in_3x3(candidate._rotation_a, dtype="float"),
        rotation_b=_embed_2x2_in_3x3(candidate._rotation_b, dtype="float"),
        atoms=atoms, side_a_indices=a_indices, side_b_indices=b_indices,
        strain=strain,
        deformation_accounting=atoms.info.get("calm:slab_deformation_accounting"),
        relaxation_deformation=atoms.info.get("calm:interface_relaxation_deformation"),
        relaxation_evidence=atoms.info.get("calm:relaxation_calculator_uid"),
    )
    from calm.keys._canonical_v2 import CanonicalIdentityDomain, canonical_identity_digest_v2
    expected_id = "science:interface:v1:" + canonical_identity_digest_v2(
        envelope, domain=CanonicalIdentityDomain.SCIENTIFIC_IDENTITY
    )
    if expected_id != snapshot.scientific_id or snapshot.payload["scientific_id"] != expected_id:
        raise ValueError("Interface identity does not match its exact stored state.")
    identity_payload = _identity_decode(snapshot.payload.get("identity_envelope", {})).get("payload", {})
    if (identity_payload.get("surface_a_id"), identity_payload.get("surface_b_id")) != (
        candidate.surface_a.scientific_id, candidate.surface_b.scientific_id
    ):
        raise ValueError("Interface surface IDs disagree with candidate closure.")
    history = tuple(_tree_decode(snapshot.payload["history"]))
    if snapshot.payload["stage"] not in {"built", "relaxed"}:
        raise ValueError("Interface snapshot has an unsupported stage.")
    if snapshot.payload["stage"] == "relaxed":
        if not history or history[-1].get("operation") != "interface.relax":
            raise ValueError("Relaxed Interface requires its terminal relaxation history entry.")
        if history[-1].get("input_interface_id") is None:
            raise ValueError("Relaxed Interface history lacks its input scientific identity.")
    return Interface._from_built(
        candidate=candidate, atoms=atoms, settings=settings,
        side_a_indices=a_indices, side_b_indices=b_indices,
        strain_state=strain, scientific_id=expected_id, stage=snapshot.payload["stage"],
        history=history,
    )


def encode_search_result(
    result: Any, *, surface_a_content_id: str, surface_b_content_id: str,
    candidate_collection_content_id: str,
) -> StoredSnapshot:
    from calm.interface.results import InterfaceSearchResult
    if not isinstance(result, InterfaceSearchResult) or not result.verify_identity():
        raise ValueError("Search result codec requires a fully validated completed result.")
    payload = {
        "settings": result.settings.to_dict(),
        "requested_settings": result.requested_settings.to_dict(),
        "n_accepted_correspondences": result.n_accepted_correspondences,
        "n_admitted": result.n_admitted,
        "audit": _tree_encode(result.audit),
        "admitted_population_digest": result.admitted_population_digest,
        "population_witness": _tree_encode(result.admitted_population_witness),
        "pareto_policy": result.pareto_policy,
        "pareto_policy_version": result.pareto_policy_version,
        "identity_payload": _identity_encode(result._identity_payload),
        "search_request_id": result.search_request_id,
        "scientific_id": result.scientific_id,
        "member_count": result.n_retained,
    }
    return StoredSnapshot(
        kind="interface_search_result", codec_version=CODEC_VERSION,
        scientific_id=result.scientific_id, payload=payload,
        dependencies=(
            ("candidate_collection", 0, candidate_collection_content_id),
            ("surface_a", 0, surface_a_content_id),
            ("surface_b", 0, surface_b_content_id),
        ),
    )


def encode_bulk_optimization_result(
    result: BulkOptimizationResult,
    *,
    input_material_content_id: str,
    output_material_content_id: str | None = None,
) -> StoredSnapshot:
    """Encode converged or nonconverged bulk optimization evidence."""
    if not isinstance(result, BulkOptimizationResult):
        raise TypeError("encode_bulk_optimization_result requires BulkOptimizationResult.")
    if result.converged != (result.material is not None):
        raise ValueError("Bulk result convergence and optimized Material output disagree.")
    if result.terminal_atoms is None:
        raise ValueError("Bulk result requires its exact terminal geometry.")
    if result.material is not None and output_material_content_id is None:
        raise ValueError("Converged bulk result requires optimized Material content ID.")
    if result.material is None and output_material_content_id is not None:
        raise ValueError("Nonconverged bulk result cannot reference optimized Material content.")
    terminal = result.terminal_atoms
    if terminal.constraints:
        raise ValueError("Bulk terminal Atoms constraints are unsupported by codec v1.")
    if set(terminal.arrays) - {"numbers", "positions"}:
        raise ValueError("Bulk terminal per-atom arrays are unsupported by codec v1.")
    payload = {
        "converged": result.converged,
        "settings": _tree_encode(result.settings.to_dict()),
        "calculator": _tree_encode(result.calculator),
        "final_energy_eV": float(result.final_energy_eV),
        "n_steps": int(result.n_steps),
        "max_atomic_force_eV_per_A": float(result.max_atomic_force_eV_per_A),
        "max_optimizer_residual": float(result.max_optimizer_residual),
        "termination_reason": result.termination_reason,
        "geometry_transition": _tree_encode(result.geometry_transition),
        "terminal_stress_eV_per_A3": None if result.terminal_stress_eV_per_A3 is None else _array(
            result.terminal_stress_eV_per_A3, dtype="<f8"
        ),
        "optimizer_reported_converged": result.optimizer_reported_converged,
        "terminal_structure": _structure_encode(terminal),
    }
    dependencies = [("input_material", 0, input_material_content_id)]
    if result.material is not None:
        dependencies.append(("optimized_material", 0, output_material_content_id))
    return StoredSnapshot(
        kind="bulk_optimization_result", codec_version=CODEC_VERSION,
        scientific_id=None, payload=payload, dependencies=tuple(dependencies),
    )


def decode_bulk_optimization_result(
    snapshot: StoredSnapshot, input_material: Material,
    output_material: Material | None,
) -> BulkOptimizationResult:
    if not isinstance(snapshot, StoredSnapshot) or snapshot.kind != "bulk_optimization_result" or snapshot.codec_version != CODEC_VERSION:
        raise ValueError("Unsupported BulkOptimizationResult snapshot kind or version.")
    if not isinstance(snapshot.payload, Mapping) or set(snapshot.payload) != _BULK_RESULT_FIELDS:
        raise ValueError("BulkOptimizationResult payload fields are invalid.")
    converged = snapshot.payload["converged"]
    if type(converged) is not bool:
        raise ValueError("Bulk result converged flag must be boolean.")
    deps = tuple((role, ordinal) for role, ordinal, _ in snapshot.dependencies)
    expected = (("input_material", 0),) + ((("optimized_material", 0),) if converged else ())
    if deps != expected or converged != (output_material is not None):
        raise ValueError("Bulk result input/output dependency graph is inconsistent with convergence.")
    if input_material.state == "optimized_bulk":
        raise ValueError("BulkOptimizationResult input dependency must be the original unoptimized state.")
    if output_material is not None and output_material.state != "optimized_bulk":
        raise ValueError("Converged bulk output dependency is not optimized.")
    settings_payload = _tree_decode(snapshot.payload["settings"])
    expected_settings = {
        "fmax", "steps", "relax_cell", "optimizer", "cell_filter", "cell_factor_mode"
    }
    if not isinstance(settings_payload, Mapping) or set(settings_payload) != expected_settings:
        raise ValueError("BulkOptimizationResult settings fields are invalid.")
    if settings_payload["cell_filter"] != ("FrechetCellFilter" if settings_payload["relax_cell"] else None) or settings_payload[
        "cell_factor_mode"
    ] != ("n_atoms" if settings_payload["relax_cell"] else None):
        raise ValueError("BulkOptimizationResult cell settings are inconsistent.")
    settings = BulkOptimizationSettings(
        fmax=settings_payload["fmax"], steps=settings_payload["steps"],
        relax_cell=settings_payload["relax_cell"], optimizer=settings_payload["optimizer"],
    )
    terminal_atoms = _structure_decode(snapshot.payload["terminal_structure"], pbc=(True, True, True))
    output_identity = None if output_material is None else output_material.scientific_id
    result = BulkOptimizationResult(
        input_material=input_material,
        material=output_material,
        terminal_atoms=terminal_atoms,
        converged=converged,
        settings=settings,
        calculator=_tree_decode(snapshot.payload["calculator"]),
        final_energy_eV=_finite_number(snapshot.payload["final_energy_eV"], "final_energy_eV"),
        n_steps=_exact_nonnegative_int(snapshot.payload["n_steps"], "n_steps"),
        max_atomic_force_eV_per_A=_finite_number(snapshot.payload["max_atomic_force_eV_per_A"], "max_atomic_force_eV_per_A"),
        max_optimizer_residual=_finite_number(snapshot.payload["max_optimizer_residual"], "max_optimizer_residual"),
        termination_reason=snapshot.payload["termination_reason"],
        geometry_transition=_tree_decode(snapshot.payload["geometry_transition"]),
        terminal_stress_eV_per_A3=(None if snapshot.payload["terminal_stress_eV_per_A3"] is None else _decode_array(snapshot.payload["terminal_stress_eV_per_A3"], dtype="<f8", shape=(3, 3))),
        optimizer_reported_converged=snapshot.payload["optimizer_reported_converged"],
    )
    if result.converged != (result.material is not None):
        raise ValueError("Reconstructed bulk result violates convergence invariants.")
    from calm.project.domain.contracts.relaxation import validate_relaxed_structure_transition

    validated_transition = validate_relaxed_structure_transition(
        initial_positions=input_material.to_ase().positions,
        final_positions=result.terminal_atoms.positions,
        initial_cell=input_material.to_ase().cell.array,
        final_cell=result.terminal_atoms.cell.array,
        initial_numbers=input_material.to_ase().numbers,
        final_numbers=result.terminal_atoms.numbers,
        initial_pbc=input_material.to_ase().pbc,
        final_pbc=result.terminal_atoms.pbc,
        cell_mode="full" if settings.relax_cell else "fixed",
    )
    if canonical_json(_tree_encode(validated_transition)) != canonical_json(
        _tree_encode(result.geometry_transition)
    ):
        raise ValueError("Bulk result geometry transition diagnostics do not match its states.")
    if result.n_steps > settings.steps:
        raise ValueError("Bulk result step count exceeds its effective settings.")
    if output_material is not None and (
        output_material.state != "optimized_bulk"
        or output_material.optimization.get("input_material_scientific_id") != input_material.scientific_id
    ):
        raise ValueError("Optimized Material output does not preserve input lineage.")
    if output_material is not None and output_material.scientific_id != output_identity:
        raise ValueError("Optimized Material scientific identity changed during reconstruction.")
    return result


def encode_relaxation_result(
    result: RelaxationResult,
    *,
    input_interface_content_id: str,
    terminal_interface_content_id: str,
) -> StoredSnapshot:
    """Encode interface relaxation diagnostics and exact terminal interface."""
    if not isinstance(result, RelaxationResult):
        raise TypeError("encode_relaxation_result requires RelaxationResult.")
    if result.converged != (result.interface is not None):
        raise ValueError("Relaxation convergence and output Interface disagree.")
    if result.terminal_interface.history[-1].get("input_interface_id") != result.input_interface.scientific_id:
        raise ValueError("Relaxation terminal history does not preserve its input Interface.")
    return StoredSnapshot(
        kind="relaxation_result", codec_version=CODEC_VERSION, scientific_id=None,
        payload={
            "converged": result.converged,
            "settings": _tree_encode(result.settings.to_dict()),
            "calculator_evidence": _tree_encode(result.calculator_evidence),
            "n_steps": result.n_steps,
            "max_force_eV_per_A": result.max_force_eV_per_A,
            "optimizer_residual_eV_per_A": result.optimizer_residual_eV_per_A,
            "optimizer_reported_converged": result.optimizer_reported_converged,
            "termination_reason": result.termination_reason,
            "constraints": _tree_encode(result.constraints),
            "status": result.status,
            "optimizer_protocol": _tree_encode(result.optimizer_protocol),
        },
        dependencies=(
            ("input_interface", 0, input_interface_content_id),
            ("terminal_interface", 0, terminal_interface_content_id),
        ),
    )


def decode_relaxation_result(
    snapshot: StoredSnapshot,
    input_interface: Interface,
    terminal_interface: Interface,
) -> RelaxationResult:
    if not isinstance(snapshot, StoredSnapshot) or snapshot.kind != "relaxation_result" or snapshot.codec_version != CODEC_VERSION:
        raise ValueError("Unsupported RelaxationResult snapshot kind or version.")
    if not isinstance(snapshot.payload, Mapping) or set(snapshot.payload) != _RELAX_RESULT_FIELDS:
        raise ValueError("RelaxationResult payload fields are invalid.")
    if tuple((role, ordinal) for role, ordinal, _ in snapshot.dependencies) != (
        ("input_interface", 0), ("terminal_interface", 0)
    ):
        raise ValueError("RelaxationResult dependency roles or ordering are invalid.")
    converged = snapshot.payload["converged"]
    if type(converged) is not bool or converged != (snapshot.payload["status"] == "completed"):
        raise ValueError("RelaxationResult convergence and status disagree.")
    if converged != (snapshot.payload["status"] == "completed"):
        raise ValueError("RelaxationResult status is inconsistent.")
    if terminal_interface.stage != "relaxed":
        raise ValueError("RelaxationResult terminal dependency is not relaxed.")
    if terminal_interface.history[-1].get("input_interface_id") != input_interface.scientific_id:
        raise ValueError("RelaxationResult terminal history does not reference its input interface.")
    from calm.public.inputs.settings import RelaxSettings

    settings = RelaxSettings(**_tree_decode(snapshot.payload["settings"]))
    result = RelaxationResult(
        input_interface=input_interface,
        interface=terminal_interface if converged else None,
        terminal_interface=terminal_interface,
        converged=converged,
        settings=settings,
        calculator_evidence=_tree_decode(snapshot.payload["calculator_evidence"]),
        n_steps=_exact_nonnegative_int(snapshot.payload["n_steps"], "n_steps"),
        max_force_eV_per_A=_finite_number(snapshot.payload["max_force_eV_per_A"], "max_force_eV_per_A"),
        optimizer_residual_eV_per_A=_finite_number(snapshot.payload["optimizer_residual_eV_per_A"], "optimizer_residual_eV_per_A"),
        optimizer_reported_converged=snapshot.payload["optimizer_reported_converged"],
        termination_reason=snapshot.payload["termination_reason"],
        constraints=_tree_decode(snapshot.payload["constraints"]),
        status=snapshot.payload["status"],
        optimizer_protocol=_tree_decode(snapshot.payload["optimizer_protocol"]),
    )
    if result.n_steps > settings.steps:
        raise ValueError("RelaxationResult step count exceeds its effective settings.")
    terminal_evidence = terminal_interface.to_ase().info.get("calm:relaxation_calculator_uid", {})
    if (
        terminal_evidence.get("input_interface_id") != input_interface.scientific_id
        or terminal_evidence.get("converged") is not result.converged
        or terminal_evidence.get("n_steps") != result.n_steps
        or terminal_evidence.get("calculator_uid") != result.calculator_evidence.get("calculator_uid")
        or terminal_evidence.get("termination_reason") != result.termination_reason
    ):
        raise ValueError("RelaxationResult diagnostics disagree with terminal Interface evidence.")
    from calm.project.domain.contracts.relaxation import validate_relaxed_structure_transition

    input_atoms = input_interface.to_ase()
    terminal_atoms = terminal_interface.to_ase()
    transition = validate_relaxed_structure_transition(
        initial_positions=input_atoms.positions,
        final_positions=terminal_atoms.positions,
        initial_cell=input_atoms.cell.array,
        final_cell=terminal_atoms.cell.array,
        initial_numbers=input_atoms.numbers,
        final_numbers=terminal_atoms.numbers,
        initial_pbc=input_atoms.pbc,
        final_pbc=terminal_atoms.pbc,
        cell_mode="interface_in_plane" if settings.relax_cell else "fixed",
    )
    if canonical_json(_tree_encode(transition)) != canonical_json(
        _tree_encode(result.constraints.get("geometry_transition"))
    ):
        raise ValueError("RelaxationResult geometry transition diagnostics are inconsistent.")
    expected_reason = (
        {"converged", "residual_satisfied_after_optimizer_stop"}
        if converged else {"maximum_steps_reached", "optimizer_stopped_without_convergence"}
    )
    if result.termination_reason not in expected_reason:
        raise ValueError("RelaxationResult termination reason is inconsistent with convergence.")
    return result


def decode_search_result(
    snapshot: StoredSnapshot,
    surface_a: Surface,
    surface_b: Surface,
    candidates: CandidateCollection,
):
    from calm.interface.results import InterfaceSearchResult
    from calm.public.inputs.settings import SearchSettings

    _validate_snapshot(snapshot, kind="interface_search_result", fields=_SEARCH_FIELDS)
    if len(snapshot.dependencies) != 3 or tuple(
        (role, ordinal) for role, ordinal, _ in snapshot.dependencies
    ) != (("candidate_collection", 0), ("surface_a", 0), ("surface_b", 0)):
        raise ValueError("Search result dependencies must be ordered surfaces A/B then candidate collection.")
    payload = snapshot.payload
    result = InterfaceSearchResult(
        surface_a=surface_a,
        surface_b=surface_b,
        settings=SearchSettings.from_dict(_tree_decode(payload["settings"])),
        requested_settings=SearchSettings.from_dict(_tree_decode(payload["requested_settings"])),
        candidates=candidates,
        n_accepted_correspondences=_exact_nonnegative_int(
            payload["n_accepted_correspondences"], "n_accepted_correspondences"
        ),
        n_admitted=_exact_nonnegative_int(payload["n_admitted"], "n_admitted"),
        audit=_tree_decode(payload["audit"]),
        admitted_population_digest=payload["admitted_population_digest"],
        admitted_population_witness=_tree_decode(payload["population_witness"]),
        pareto_policy=payload["pareto_policy"],
        pareto_policy_version=_exact_positive_int(payload["pareto_policy_version"], "pareto_policy_version"),
        identity_payload=_identity_decode(payload["identity_payload"]),
        search_request_id=payload["search_request_id"],
    )
    if result.scientific_id != snapshot.scientific_id or not result.verify_identity():
        raise ValueError("Search result identity or population evidence is inconsistent.")
    if result.n_retained != payload["member_count"]:
        raise ValueError("Search result retained count differs from candidate dependency.")
    return result


def decode_candidate_graph(search_snapshot: StoredSnapshot, graph: Mapping[str, Any]) -> tuple[InterfaceCandidate, ...]:
    """Decode all retained candidate occurrence snapshots for one search result."""
    candidate_collection = next(
        (dependency_id for role, _ordinal, dependency_id in search_snapshot.dependencies
         if role == "candidate_collection"),
        None,
    )
    if candidate_collection is None or candidate_collection not in graph:
        raise ValueError("Search graph lacks its candidate collection snapshot.")
    collection_record = graph[candidate_collection]
    collection = StoredSnapshot(
        kind=collection_record["kind"],
        codec_version=collection_record["codec_version"],
        scientific_id=collection_record["scientific_id"],
        payload=collection_record["payload"],
        dependencies=tuple(collection_record["dependencies"]),
    )
    if collection.kind != "candidate_collection":
        raise ValueError("Search candidate dependency is not a CandidateCollection.")
    values = []
    for role, ordinal, content_id in collection.dependencies:
        row = graph.get(content_id)
        if role != "candidate" or not isinstance(row, Mapping) or row["kind"] != "interface_candidate":
            raise ValueError("CandidateCollection references an invalid candidate occurrence.")
        candidate_snapshot = StoredSnapshot(
            kind=row["kind"], codec_version=row["codec_version"],
            scientific_id=row["scientific_id"], payload=row["payload"],
            dependencies=tuple(row["dependencies"]),
        )
        source_ids = {edge[0]: edge[2] for edge in candidate_snapshot.dependencies}
        surface_a_value = decode_stored_record(
            {"content_id": source_ids["surface_a"], "graph": graph}
        )
        surface_b_value = decode_stored_record(
            {"content_id": source_ids["surface_b"], "graph": graph}
        )
        values.append(decode_candidate(candidate_snapshot, (surface_a_value, surface_b_value)))
    if tuple(role for role, _ordinal, _cid in collection.dependencies) != ("candidate",) * len(values):
        raise ValueError("CandidateCollection roles are invalid.")
    if tuple(ordinal for _role, ordinal, _cid in collection.dependencies) != tuple(range(len(values))):
        raise ValueError("CandidateCollection ordinals are invalid.")
    return tuple(values)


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
        if snapshot.kind in {"surface_collection", "candidate_collection"}:
            if len(dependencies) != len(snapshot.dependencies):
                raise ValueError("SurfaceCollection stored dependency count is invalid.")
            for (role, ordinal, dep_id), dep in zip(snapshot.dependencies, dependencies, strict=True):
                if (
                    role != ("surface" if snapshot.kind == "surface_collection" else "candidate")
                    or ordinal < 0
                    or graph[dep_id]["kind"] != ("surface" if snapshot.kind == "surface_collection" else "interface_candidate")
                    or dep.scientific_id != graph[dep_id]["scientific_id"]
                ):
                    raise ValueError("SurfaceCollection references an invalid ordered member.")
            declared_count = _exact_nonnegative_int(snapshot.payload.get("member_count"), "member_count")
            if declared_count != len(dependencies):
                raise ValueError("Collection payload count differs from its dependencies.")
            if snapshot.kind == "surface_collection":
                value = decode_surface_collection(snapshot, dependencies)
            else:
                value = decode_candidate_collection(snapshot, dependencies)
        elif snapshot.kind == "interface_search_result":
            if len(snapshot.dependencies) != 3:
                raise ValueError("InterfaceSearchResult must reference ordered surfaces A/B and candidate collection.")
            edge_by_role = {role: content_id for role, _ordinal, content_id in snapshot.dependencies}
            if set(edge_by_role) != {"candidate_collection", "surface_a", "surface_b"}:
                raise ValueError("InterfaceSearchResult dependency roles are invalid.")
            surface_a = decode_stored_record({"content_id": edge_by_role["surface_a"], "graph": graph})
            surface_b = decode_stored_record({"content_id": edge_by_role["surface_b"], "graph": graph})
            candidate_values = decode_candidate_graph(snapshot, graph)
            collection_row = graph[edge_by_role["candidate_collection"]]
            if collection_row["kind"] != "candidate_collection":
                raise ValueError("Search result candidate dependency has the wrong snapshot kind.")
            collection_snapshot = StoredSnapshot(
                kind=collection_row["kind"], codec_version=collection_row["codec_version"],
                scientific_id=collection_row["scientific_id"], payload=collection_row["payload"],
                dependencies=tuple(collection_row["dependencies"]),
            )
            collection = decode_candidate_collection(collection_snapshot, candidate_values)
            value = decode_search_result(snapshot, surface_a, surface_b, collection)
        elif snapshot.kind == "interface":
            if len(snapshot.dependencies) != 3 or tuple(
                (role, ordinal) for role, ordinal, _ in snapshot.dependencies
            ) != (("candidate", 0), ("surface_a", 0), ("surface_b", 0)):
                raise ValueError("Interface candidate closure must begin with the exact recipe and ordered Surfaces.")
            if graph[snapshot.dependencies[0][2]]["kind"] != "interface_candidate":
                raise ValueError("Interface primary dependency is not an InterfaceCandidate.")
            if tuple(graph[dep_id]["scientific_id"] for _role, _ordinal, dep_id in snapshot.dependencies[1:]) != (
                graph[snapshot.dependencies[0][2]]["payload"]["recipe"]["identity_recipe"][
                    "surface_a_scientific_id"
                ],
                graph[snapshot.dependencies[0][2]]["payload"]["recipe"]["identity_recipe"][
                    "surface_b_scientific_id"
                ],
            ):
                raise ValueError("Interface source Surface edges do not match candidate identity.")
            candidate = dependencies[0]
            value = decode_interface(snapshot, candidate)
        elif snapshot.kind == "bulk_optimization_result":
            if len(snapshot.dependencies) not in {1, 2}:
                raise ValueError("BulkOptimizationResult dependency count is inconsistent.")
            expected_roles = (("input_material", 0),) + (
                (("optimized_material", 0),)
                if bool(snapshot.payload.get("converged")) else ()
            )
            if tuple((role, ordinal) for role, ordinal, _ in snapshot.dependencies) != expected_roles:
                raise ValueError("BulkOptimizationResult dependency roles disagree with convergence evidence.")
            if graph[snapshot.dependencies[0][2]]["kind"] != "material":
                raise ValueError("BulkOptimizationResult input dependency must be Material.")
            input_material = dependencies[0]
            output_material = None
            if len(snapshot.dependencies) == 2:
                if graph[snapshot.dependencies[1][2]]["kind"] != "material":
                    raise ValueError("BulkOptimizationResult output dependency must be Material.")
                output_material = dependencies[1]
            value = decode_bulk_optimization_result(snapshot, input_material, output_material)
        elif snapshot.kind == "relaxation_result":
            if len(snapshot.dependencies) != 2 or tuple(
                (role, ordinal) for role, ordinal, _ in snapshot.dependencies
            ) != (("input_interface", 0), ("terminal_interface", 0)):
                raise ValueError("RelaxationResult dependency roles are invalid.")
            value = decode_relaxation_result(snapshot, dependencies[0], dependencies[1])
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
