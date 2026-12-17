"""Explicit v1 codecs for bulk Material and generated Surface snapshots."""

from __future__ import annotations

from typing import Any, Mapping

import numpy as np
from calm.operations.observation import suspended
from calm.operations.retention import Retained
from calm.serialization.json import canonical_json
from ase import Atoms

from calm.bulk.material import Material
from calm.structure import input_properties
from calm.bulk.optimization import BulkOptimizationResult, BulkOptimizationSettings
from calm.project.storage.store import CODEC_VERSION, StoredSnapshot, _normalize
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
    _CandidateSource,
    _interface_identity_envelope,
)
from calm.interface.refinement.relaxation import RelaxationResult
from calm.interface.refinement.relaxation import EnergyResult
from calm.interface.energy.standalone import (
    InterfacialEnergyResult,
    ManualReferenceEvidence,
    ReferenceEnergySet,
    StrainedBulkReference,
    SurfaceReference,
    _structure_fingerprint,
    derive_interfacial_energy,
)
from calm.interface.settings import EnergyConvention, EnergySettings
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
_ENERGY_RESULT_FIELDS = {"total_energy_eV", "settings", "calculator_evidence", "status"}
_REFERENCE_SET_FIELDS = {
    "target_interface_id", "convention", "reference_kind", "origin", "status",
    "references", "calculator_evidence", "compatibility", "manual_evidence",
}
_DERIVED_ENERGY_FIELDS = {
    "convention", "quantity", "numerator_eV", "normalization_area_A2",
    "n_interfaces", "denominator_A2", "value_eV_per_A2", "value_J_per_m2",
    "components",
}
_STRAIN_SCAN_FIELDS = {"settings", "calculator", "status", "convention", "samples", "best_index"}
_REGISTRY_RESULT_FIELDS = {
    "settings", "requested_seed", "effective_seed", "seed_base_policy",
    "declaration_id", "operation_id", "calculator", "status", "n_accepted",
    "score_trace", "proposal_trace", "protocol", "samples", "best_index",
    "objective", "objective_units",
}
_REFERENCE_FIELDS = {
    "side", "kind", "total_energy_eV", "energy_eV_per_formula_unit",
    "n_formula_units", "reference_formula_units", "reduced_composition",
    "deformation_gradient_conventional", "deformation_evidence", "structure",
    "structure_fingerprint", "calculator_evidence", "vacuum_padding_A",
    "cell_height_A", "relaxation_settings", "convergence_evidence",
}


def _snapshot_from_row(row: Mapping[str, Any]) -> StoredSnapshot:
    if not isinstance(row, Mapping):
        raise ValueError("Snapshot dependency row is malformed.")
    return StoredSnapshot(
        kind=row["kind"], codec_version=row["codec_version"],
        scientific_id=row["scientific_id"], payload=row["payload"],
        dependencies=tuple(row["dependencies"]),
    )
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
        if any(not isinstance(key, str) for key in value):
            if any(isinstance(key, bool) or not isinstance(key, (int, np.integer)) for key in value):
                raise TypeError("Identity mappings support only string or exact integer keys.")
            return {
                "__calm_identity_int_map_v1__": [
                    [_identity_encode(int(key)), _identity_encode(item)]
                    for key, item in sorted(value.items(), key=lambda pair: int(pair[0]))
                ]
            }
        return {key: _identity_encode(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return {"__calm_identity_tuple_v1__": [_identity_encode(item) for item in value]}
    if isinstance(value, list):
        return [_identity_encode(item) for item in value]
    return json_native(value)


def _identity_decode(value: Any) -> Any:
    if isinstance(value, dict):
        if set(value) == {"__calm_identity_int_map_v1__"}:
            pairs = value["__calm_identity_int_map_v1__"]
            if not isinstance(pairs, list):
                raise ValueError("Typed integer-key mapping must contain ordered pairs.")
            output = {}
            for key_value, item_value in pairs:
                key = _identity_decode(key_value)
                if isinstance(key, bool) or not isinstance(key, int) or key in output:
                    raise ValueError("Typed integer-key mapping has invalid or duplicate keys.")
                output[key] = _identity_decode(item_value)
            return output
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


def _structure_encode(atoms: Atoms, *, bulk: bool = False) -> dict[str, Any]:
    allowed = {"numbers", "positions"}
    if not bulk and set(atoms.arrays) - allowed:
        raise ValueError("M06B1 surface codec does not support additional per-atom arrays.")
    if not bulk and atoms.constraints:
        raise ValueError("M06B1 surface codec does not support ASE constraints.")
    result = {
        "atomic_numbers": _array(atoms.numbers, dtype="<i8"),
        "cell_ASE_rows_A": _array(atoms.cell.array, dtype="<f8"),
        "cartesian_positions_A": _array(atoms.positions, dtype="<f8"),
        "pbc": _array(atoms.pbc, dtype="|b1"),
    }
    if bulk and input_properties.has_sites(atoms):
        result["ase_properties"] = input_properties.encode(atoms)
    return result


def _bulk_structure_decode(data: dict) -> Atoms:
    if not isinstance(data, dict):
        raise ValueError("Malformed bulk structure.")
    geometry = dict(data)
    properties = geometry.pop("ase_properties", None)
    atoms = _structure_decode(geometry, pbc=(True, True, True))
    if "ase_properties" in data:
        input_properties.restore(atoms, properties)
    return atoms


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


def _check_bulk_properties(source: Atoms, output: Atoms) -> None:
    if input_properties.encode(source) != input_properties.encode(output):
        raise ValueError("Bulk optimization changed original ASE site properties.")
    if canonical_json(source.info) != canonical_json(output.info):
        raise ValueError("Bulk optimization changed original ASE metadata.")


def _check_bulk_parent(source: Material, retained: Material | None) -> None:
    if retained is not source and (
        retained is None or _normalize(encode_material(source))[2] != _normalize(encode_material(retained))[2]
    ):
        raise ValueError("Optimized Material does not retain the exact input Material.")


def encode_material(
    material: Material, *, input_material: Material | None = None,
    input_material_content_id: str | None = None,
) -> StoredSnapshot:
    """Encode the original ASE input and its verified standardization evidence."""
    if not isinstance(material, Material):
        raise TypeError("encode_material requires a Material.")
    if material.state not in {"unoptimized", "optimized_bulk"}:
        raise ValueError(f"Unsupported Material state {material.state!r}.")
    atoms = material.to_ase()
    payload = {
        "structure": _structure_encode(atoms, bulk=True),
        "display_info": dict(atoms.info),
        "standardization": _tree_encode(material.standardization),
        "state": material.state,
        "optimization": _tree_encode(material.optimization),
    }
    dependencies: tuple[tuple[str, int, str], ...] = ()
    if material.state == "optimized_bulk":
        retained_input = material.input_material
        if retained_input is None:
            raise ValueError(
                "Optimized Material lacks its original input Material dependency; "
                "it cannot be reconstructed from scientific ID alone."
            )
        if input_material is not None:
            _check_bulk_parent(input_material, retained_input)
        _check_bulk_properties(retained_input.to_ase(), atoms)
        input_material = retained_input
        if input_material_content_id is None:
            input_material_content_id = _normalize(encode_material(input_material))[2]
        elif not isinstance(input_material_content_id, str) or not input_material_content_id.startswith("snapshot:v1:"):
            raise ValueError("Optimized Material input content ID is malformed.")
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
    if "property_transfer" in snapshot.payload["standardization"]:
        expected_standardization.add("property_transfer")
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
    atoms = _bulk_structure_decode(snapshot.payload["structure"])
    display_info = snapshot.payload["display_info"]
    if not isinstance(display_info, dict):
        raise ValueError("Material display metadata is unsupported or malformed.")
    atoms.info = dict(display_info)
    transfer = standardization.get("property_transfer", {})
    if not isinstance(transfer, dict):
        raise ValueError("Malformed material property transfer record.")
    state = snapshot.payload["state"]
    optimization = _tree_decode(snapshot.payload["optimization"])
    if state == "unoptimized":
        if optimization is not None or snapshot.dependencies or parent is not None:
            raise ValueError("Unoptimized Material cannot carry optimization evidence.")
        material = (Material.from_ase(atoms, property_policy="original_only")
                    if transfer.get("policy") == "original_only" else Material.from_ase(atoms))
    elif state == "optimized_bulk":
        if not isinstance(optimization, dict) or set(optimization) != _OPTIMIZATION_EVIDENCE_FIELDS:
            raise ValueError("Optimized Material requires the complete supported bulk evidence.")
        if len(snapshot.dependencies) != 1 or snapshot.dependencies[0][:2] != ("input_material", 0):
            raise ValueError("Optimized Material requires one input Material dependency.")
        if not isinstance(parent, Material) or parent.scientific_id != optimization["input_material_scientific_id"]:
            raise ValueError("Optimized Material dependency does not match its input scientific identity.")
        _check_bulk_properties(parent.to_ase(), atoms)
        material = Material._from_ase(atoms, parent=parent, optimization=optimization)
        if material.input_material is not parent:
            raise ValueError("Optimized Material did not retain its decoded input dependency.")
    else:
        raise ValueError(f"Unsupported Material state {state!r}.")
    if canonical_json(_tree_encode(material.standardization)) != canonical_json(snapshot.payload["standardization"]):
        raise ValueError("Stored Material standardization does not match reconstructed geometry.")
    if snapshot.scientific_id != material.scientific_id:
        raise ValueError("Stored Material scientific identity does not match reconstructed geometry.")
    return material


def _same_surface_value(left: Any, right: Any) -> bool:
    """Conservative equality for detached copies of surface metadata."""
    if left is right:
        return True
    if type(left) is not type(right):
        return False
    if isinstance(left, (np.ndarray, np.generic)):
        return (
            left.dtype == right.dtype
            and left.shape == right.shape
            and left.tobytes() == right.tobytes()
        )
    if type(left) is dict:
        return len(left) == len(right) and all(
            type(key) is str and key in right and _same_surface_value(value, right[key])
            for key, value in left.items()
        )
    if type(left) in (list, tuple):
        return len(left) == len(right) and all(
            _same_surface_value(a, b) for a, b in zip(left, right)
        )
    if type(left) is float:
        return left.hex() == right.hex()
    return type(left) in (str, int, bool) and left == right


def _same_surface_inputs(left: Surface, right: Surface) -> bool:
    """Check the complete surface state after matching the Material content ID."""
    if type(left) is not Surface or type(right) is not Surface:
        return False
    a, b = left._atoms, right._atoms
    return (
        not a.constraints and not b.constraints
        and _same_surface_value(a.arrays, b.arrays)
        and _same_surface_value(a.cell.array, b.cell.array)
        and _same_surface_value(a.pbc, b.pbc)
        and _same_surface_value(a.info, b.info)
        and all(
            _same_surface_value(getattr(left, field), getattr(right, field))
            for field in Surface.__slots__ if field not in {"_atoms", "_material"}
        )
    )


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
    if kind in {"surface_collection", "candidate_collection", "strain_partition_scan", "registry_search_result"}:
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
    if snapshot.kind == "energy_result":
        if len(dependencies) != 1:
            raise ValueError("EnergyResult requires one exact Interface dependency.")
        return decode_energy_result(snapshot, dependencies[0])
    if snapshot.kind == "reference_energy_set":
        if len(dependencies) != 3:
            raise ValueError("ReferenceEnergySet requires target and ordered reference snapshots.")
        return decode_reference_energy_set(
            snapshot, dependencies[0],
            tuple(decode_reference_snapshot(row) for row in dependencies[1:]),
        )
    if snapshot.kind == "interfacial_energy_result":
        if len(dependencies) != 2:
            raise ValueError("InterfacialEnergyResult requires raw EnergyResult and reference-set dependencies.")
        return decode_interfacial_energy_result(snapshot, dependencies[0], dependencies[1])
    if snapshot.kind == "strain_partition_scan":
        return decode_strain_partition_scan(snapshot, dependencies)
    if snapshot.kind == "registry_search_result":
        return decode_registry_search_result(snapshot, dependencies)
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
    if isinstance(value, EnergyResult):
        if len(dependency_content_ids) != 1:
            raise ValueError("EnergyResult requires its exact target Interface content ID.")
        return encode_energy_result(value, interface_content_id=dependency_content_ids[0])
    if isinstance(value, ReferenceEnergySet):
        if len(dependency_content_ids) != 3:
            raise ValueError("ReferenceEnergySet requires target and ordered A/B reference snapshot content IDs.")
        return encode_reference_energy_set(value, dependency_content_ids=dependency_content_ids)
    if isinstance(value, InterfacialEnergyResult):
        if len(dependency_content_ids) != 2:
            raise ValueError("InterfacialEnergyResult requires raw-energy and reference-set content IDs.")
        return encode_interfacial_energy_result(
            value, energy_content_id=dependency_content_ids[0],
            reference_content_id=dependency_content_ids[1],
        )
    from calm.interface.refinement.scan import StrainPartitionScan
    if isinstance(value, StrainPartitionScan):
        return encode_strain_partition_scan(value, dependency_content_ids=dependency_content_ids)
    from calm.interface.refinement.registry_search import RegistrySearchResult
    if isinstance(value, RegistrySearchResult):
        return encode_registry_search_result(value, dependency_content_ids=dependency_content_ids)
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
    prototype = candidate.group_prototype
    recipe = {
        "supercell_a": _tree_encode(prototype.supercell_a.to_dict()),
        "supercell_b": _tree_encode(prototype.supercell_b.to_dict()),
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


def _candidate_source(
    role: str, surface: Surface, sources: dict[tuple[str, Surface], _CandidateSource],
) -> _CandidateSource:
    from calm.interface.search import _matching_slab

    # Each graph node decodes to one Surface instance. Distinct snapshots can
    # have equal scientific IDs, and the two sides must stay independent.
    key = (role, surface)
    if key not in sources:
        owned = surface.snapshot_copy()
        sources[key] = _CandidateSource(owned, _matching_slab(owned))
    return sources[key]


def decode_candidate(
    snapshot: StoredSnapshot,
    surfaces: tuple[Surface, Surface],
    *,
    _sources: dict[tuple[str, Surface], _CandidateSource] | None = None,
) -> InterfaceCandidate:
    _validate_snapshot(snapshot, kind="interface_candidate", fields=_CANDIDATE_FIELDS)
    if len(snapshot.dependencies) != 2 or tuple((r, o) for r, o, _ in snapshot.dependencies) != (
        ("surface_a", 0), ("surface_b", 0)
    ):
        raise ValueError("Candidate requires ordered surface_a and surface_b dependencies.")
    if len(surfaces) != 2 or not all(isinstance(value, Surface) for value in surfaces):
        raise ValueError("Candidate dependencies must be two Surface objects.")
    sources = {} if _sources is None else _sources
    checked_a = _candidate_source("surface_a", surfaces[0], sources)
    checked_b = _candidate_source("surface_b", surfaces[1], sources)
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
    source_a = checked_a.surface
    source_b = checked_b.surface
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
    origin = _tree_decode(snapshot.payload["origin"])
    settings = origin.get("settings")
    if not isinstance(settings, Mapping):
        raise ValueError("Candidate origin must preserve search settings.")
    occurrence = _tree_decode(snapshot.payload["occurrence"])
    if occurrence.get("candidate_id") != snapshot.scientific_id:
        raise ValueError("Candidate occurrence references a different intrinsic candidate.")
    if occurrence.get("search_id") != origin.get("search_id"):
        raise ValueError("Candidate occurrence search identity is inconsistent.")
    slab_a, slab_b = checked_a.slab, checked_b.slab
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
        source_a=checked_a,
        source_b=checked_b,
        rank=_exact_nonnegative_int(origin["rank"], "rank"),
        search_id=snapshot.payload["search_request_id"],
        ordinal=_exact_nonnegative_int(origin["ordinal"], "ordinal"),
        settings=settings,
        occurrence_witness=_tree_decode(occurrence["source_witness"]),
        intrinsic_candidate_id=snapshot.scientific_id,
    )
    # Construction defaults to buildable. Restore the retained restriction
    # before sealing the occurrence, without re-evaluating the search.
    buildable, reason = recipe["buildable"], recipe["buildability_reason"]
    if (
        type(buildable) is not bool
        or (buildable and reason is not None)
        or (not buildable and (not isinstance(reason, str) or not reason.strip()))
    ):
        raise ValueError("Candidate buildability and reason are inconsistent.")
    candidate._buildable = buildable
    candidate._buildability_reason = reason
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
    from calm.interface.settings import BuildSettings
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


def _check_bulk_transition(initial: Atoms, result: BulkOptimizationResult) -> None:
    from calm.bulk.relaxation_contract import validate_relaxed_structure_transition

    validated_transition = validate_relaxed_structure_transition(
        initial_positions=initial.positions,
        final_positions=result.terminal_atoms.positions,
        initial_cell=initial.cell.array,
        final_cell=result.terminal_atoms.cell.array,
        initial_numbers=initial.numbers,
        final_numbers=result.terminal_atoms.numbers,
        initial_pbc=initial.pbc,
        final_pbc=result.terminal_atoms.pbc,
        cell_mode="full" if result.settings.relax_cell else "fixed",
    )
    if canonical_json(_tree_encode(validated_transition)) != canonical_json(
        _tree_encode(result.geometry_transition)
    ):
        raise ValueError("Bulk result geometry transition diagnostics do not match its states.")
    if result.n_steps > result.settings.steps:
        raise ValueError("Bulk result step count exceeds its effective settings.")


def encode_retained(result, *, dependency_content_ids: tuple[str, ...]) -> StoredSnapshot:
    """Enrich the intrinsic v1 scientific encoding at project publication only."""
    from dataclasses import replace

    record = encode_snapshot(result, dependency_content_ids=dependency_content_ids)
    if result.retained is None:
        return record
    if not isinstance(result.retained, Retained):
        raise ValueError("Invalid retained result.")
    if isinstance(result, BulkOptimizationResult):
        count, steps, energy = len(result.terminal_atoms), result.n_steps, result.final_energy_eV
    elif isinstance(result, RelaxationResult):
        count, steps, energy = result.terminal_interface.n_atoms, result.n_steps, None
    else:
        count, steps, energy = result.interface.n_atoms, 0, result.total_energy_eV
    data = result.retained.to_dict()
    Retained.restore(data, count=count, steps=steps, energy=energy)
    return replace(record, payload={**record.payload, "retained": data})


def _retained(payload, count, steps, energy=None):
    if "retained" not in payload:
        return None
    return Retained.restore(payload["retained"], count=count, steps=steps, energy=energy)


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
    initial = result.input_material.to_ase()
    _check_bulk_properties(initial, terminal)
    _check_bulk_transition(initial, result)
    if result.material is not None:
        _check_bulk_parent(result.input_material, result.material.input_material)
        if result.material.to_ase() != terminal:
            raise ValueError("Bulk terminal geometry differs from the optimized Material.")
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
        "terminal_structure": _structure_encode(terminal, bulk=True),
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
    if not isinstance(snapshot.payload, Mapping) or set(snapshot.payload) - {"retained"} != _BULK_RESULT_FIELDS:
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
    terminal_atoms = _bulk_structure_decode(snapshot.payload["terminal_structure"])
    initial = input_material.to_ase()
    terminal_atoms.info = initial.info
    _check_bulk_properties(initial, terminal_atoms)
    if output_material is not None:
        _check_bulk_parent(input_material, output_material.input_material)
        if output_material.to_ase() != terminal_atoms:
            raise ValueError("Bulk terminal geometry differs from the optimized Material.")
    result = BulkOptimizationResult(
        input_material=input_material,
        material=output_material,
        terminal_atoms=terminal_atoms,
        retained=_retained(snapshot.payload, len(terminal_atoms), snapshot.payload["n_steps"],
                           snapshot.payload["final_energy_eV"]),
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
    _check_bulk_transition(initial, result)
    if output_material is not None and (
        output_material.state != "optimized_bulk"
        or output_material.optimization.get("input_material_scientific_id") != input_material.scientific_id
    ):
        raise ValueError("Optimized Material output does not preserve input lineage.")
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
    if not isinstance(snapshot.payload, Mapping) or set(snapshot.payload) - {"retained"} != _RELAX_RESULT_FIELDS:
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
    from calm.interface.settings import RelaxSettings

    settings = RelaxSettings(**_tree_decode(snapshot.payload["settings"]))
    result = RelaxationResult(
        input_interface=input_interface,
        interface=terminal_interface if converged else None,
        terminal_interface=terminal_interface,
        retained=_retained(snapshot.payload, terminal_interface.n_atoms, snapshot.payload["n_steps"]),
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
    from calm.bulk.relaxation_contract import validate_relaxed_structure_transition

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


def encode_energy_result(result: EnergyResult, *, interface_content_id: str) -> StoredSnapshot:
    if not isinstance(result, EnergyResult) or result.status != "completed":
        raise ValueError("EnergyResult codec requires a completed raw-energy result.")
    if result.interface.candidate is None or result.interface.stage not in {"built", "relaxed"}:
        raise ValueError("EnergyResult requires an exact candidate-built or relaxed Interface.")
    return StoredSnapshot(
        kind="energy_result", codec_version=CODEC_VERSION, scientific_id=None,
        payload={
            "total_energy_eV": float(result.total_energy_eV),
            "settings": _tree_encode(result.settings.to_dict()),
            "calculator_evidence": _identity_encode(result.calculator_evidence),
            "status": result.status,
        },
        dependencies=(("interface", 0, interface_content_id),),
    )


def decode_energy_result(snapshot: StoredSnapshot, interface: Interface, *, allow_unknown: bool = False) -> EnergyResult:
    if snapshot.kind not in {"energy_result", "strain_scan_raw_energy"} or snapshot.codec_version != CODEC_VERSION:
        raise ValueError("Unsupported EnergyResult snapshot kind or version.")
    if not isinstance(snapshot.payload, Mapping) or set(snapshot.payload) - {"retained"} != _ENERGY_RESULT_FIELDS:
        raise ValueError("EnergyResult payload fields are invalid.")
    if snapshot.scientific_id is not None or snapshot.dependencies[0][:2] != ("interface", 0):
        raise ValueError("EnergyResult identity or target Interface dependency is invalid.")
    if not isinstance(interface, Interface) or interface.candidate is None:
        raise ValueError("EnergyResult target must be an exact standalone Interface.")
    settings = EnergySettings(**_tree_decode(snapshot.payload["settings"]))
    settings.validate()
    evidence = _identity_decode(snapshot.payload["calculator_evidence"])
    identified = evidence.get("status") == "identified" and bool(evidence.get("calculator_uid"))
    if not identified and not (allow_unknown and evidence.get("status") == "unknown"):
        raise ValueError("EnergyResult calculator identity evidence is invalid.")
    result = EnergyResult(
        interface=interface,
        total_energy_eV=_finite_number(snapshot.payload["total_energy_eV"], "total_energy_eV"),
        _measurement=_retained(snapshot.payload, interface.n_atoms, 0, snapshot.payload["total_energy_eV"]),
        settings=settings,
        calculator_evidence=evidence,
        status=snapshot.payload["status"],
    )
    if result.interface.scientific_id != interface.scientific_id:
        raise ValueError("EnergyResult exact target Interface identity changed during decode.")
    return result


def _reference_geometry(reference: Any) -> dict[str, Any]:
    atoms = reference.atoms
    if atoms.constraints or set(atoms.arrays) - {"numbers", "positions"}:
        raise ValueError("Energetic reference contains unsupported ASE state.")
    return {
        "structure": _structure_encode(atoms),
        "structure_fingerprint": reference.structure_fingerprint,
    }


def _reference_entry(reference: Any) -> dict[str, Any]:
    geometry = _reference_geometry(reference)
    if isinstance(reference, StrainedBulkReference):
        return {
            "kind": "strained_bulk", "side": reference.side,
            "total_energy_eV": reference.total_energy_eV,
            "energy_eV_per_formula_unit": reference.energy_eV_per_formula_unit,
            "n_formula_units": reference.n_formula_units,
            "reference_formula_units": reference.reference_formula_units,
            "reduced_composition": _identity_encode(reference.reduced_composition),
            "deformation_gradient_conventional": _array(
                reference.deformation_gradient_conventional, dtype="<f8"
            ),
            "deformation_evidence": _identity_encode(reference.deformation_evidence),
            **geometry,
            "calculator_evidence": _identity_encode(reference.calculator_evidence),
            "vacuum_padding_A": None,
            "cell_height_A": None,
            "relaxation_settings": None,
            "convergence_evidence": None,
        }
    if isinstance(reference, SurfaceReference):
        return {
            "kind": "surface", "side": reference.side,
            "total_energy_eV": reference.total_energy_eV,
            "energy_eV_per_formula_unit": None,
            "n_formula_units": None,
            "reference_formula_units": None,
            "reduced_composition": None,
            "deformation_gradient_conventional": None,
            "deformation_evidence": None,
            "vacuum_padding_A": reference.vacuum_padding_A,
            "cell_height_A": reference.cell_height_A,
            "relaxation_settings": _tree_encode(reference.relaxation_settings),
            "convergence_evidence": _identity_encode(reference.convergence_evidence),
            **geometry,
            "calculator_evidence": _identity_encode(reference.calculator_evidence),
        }
    raise TypeError(f"Unsupported energetic reference value {type(reference).__name__}.")


def _decode_reference_entry(row: Mapping[str, Any]) -> Any:
    if not isinstance(row, Mapping) or set(row) != _REFERENCE_FIELDS or row.get("kind") not in {"strained_bulk", "surface"}:
        raise ValueError("Energetic reference kind is unsupported.")
    atoms = _structure_decode(row["structure"])
    fingerprint = row["structure_fingerprint"]
    if _structure_fingerprint(atoms) != fingerprint:
        raise ValueError("Energetic reference geometry fingerprint is inconsistent.")
    calculator_evidence = _identity_decode(row["calculator_evidence"])
    if row["kind"] == "strained_bulk":
        gradient = _decode_array(row["deformation_gradient_conventional"], dtype="<f8", shape=(3, 3))
        return StrainedBulkReference(
            side=row["side"], total_energy_eV=_finite_number(row["total_energy_eV"], "reference energy"),
            energy_eV_per_formula_unit=_finite_number(row["energy_eV_per_formula_unit"], "energy per formula unit"),
            n_formula_units=_exact_positive_int(row["n_formula_units"], "n_formula_units"),
            reference_formula_units=_exact_positive_int(row["reference_formula_units"], "reference_formula_units"),
        reduced_composition=_identity_decode(row["reduced_composition"]),
            deformation_gradient_conventional=tuple(tuple(float(v) for v in line) for line in gradient),
            deformation_evidence=_identity_decode(row["deformation_evidence"]),
            structure_fingerprint=fingerprint, calculator_evidence=calculator_evidence,
            _atoms=atoms,
        )
    if any(row[key] is not None for key in (
        "energy_eV_per_formula_unit", "n_formula_units", "reference_formula_units",
        "reduced_composition", "deformation_gradient_conventional", "deformation_evidence",
    )):
        raise ValueError("Surface reference contains fields belonging to strained-bulk reference state.")
    return SurfaceReference(
        side=row["side"], total_energy_eV=_finite_number(row["total_energy_eV"], "surface reference energy"),
        structure_fingerprint=fingerprint, calculator_evidence=calculator_evidence,
        vacuum_padding_A=_finite_number(row["vacuum_padding_A"], "vacuum_padding_A"),
        cell_height_A=_finite_number(row["cell_height_A"], "cell_height_A"),
        relaxation_settings=_tree_decode(row["relaxation_settings"]),
        convergence_evidence=_identity_decode(row["convergence_evidence"]), _atoms=atoms,
    )


def encode_reference_snapshots(references: ReferenceEnergySet) -> tuple[StoredSnapshot, StoredSnapshot]:
    """Encode ordered reference geometries as shared content-addressed nodes."""
    return tuple(
        StoredSnapshot(
            kind="energetic_reference", codec_version=CODEC_VERSION,
            scientific_id=None, payload=_reference_geometry_payload(reference), dependencies=(),
        )
        for reference in references.references
    )


def encode_reference_set_graph(
    references: ReferenceEnergySet, *, target_interface: StoredSnapshot
) -> tuple[StoredSnapshot, ...]:
    """Return target, ordered A/B geometry nodes and result snapshot as one closure."""
    if target_interface.kind != "interface" or target_interface.scientific_id != references.target_interface_id:
        raise ValueError("Reference graph target snapshot does not match ReferenceEnergySet target.")
    reference_nodes = encode_reference_snapshots(references)
    reference_ids = tuple(_normalize(node)[2] for node in reference_nodes)
    result_node = encode_reference_energy_set(
        references, dependency_content_ids=(_normalize(target_interface)[2], *reference_ids)
    )
    return (target_interface, *reference_nodes, result_node)


def _reference_content_id(reference: Any) -> str:
    row = StoredSnapshot(
        kind="energetic_reference", codec_version=CODEC_VERSION,
        scientific_id=None, payload=_reference_geometry_payload(reference), dependencies=(),
    )
    return _normalize(row)[2]


def _reference_summary(reference: Any) -> dict[str, Any]:
    entry = _reference_entry(reference)
    entry.pop("structure")
    entry.pop("structure_fingerprint")
    return entry


def _decode_reference_geometry(
    summary: Mapping[str, Any], geometry_node: Any
) -> Any:
    if not isinstance(geometry_node, tuple) or len(geometry_node) != 3:
        raise ValueError("Energetic reference geometry dependency is malformed.")
    kind, atoms, fingerprint = geometry_node
    if kind != summary.get("kind") or _structure_fingerprint(atoms) != fingerprint:
        raise ValueError("Reference geometry dependency kind or fingerprint is inconsistent.")
    payload = dict(summary)
    payload["structure"] = _structure_encode(atoms)
    payload["structure_fingerprint"] = fingerprint
    return _decode_reference_entry(payload)


def _reference_geometry_payload(reference: Any) -> dict[str, Any]:
    encoded = _reference_entry(reference)
    return {
        "kind": encoded["kind"],
        "structure": encoded["structure"],
        "structure_fingerprint": encoded["structure_fingerprint"],
    }


def decode_reference_snapshot(snapshot: StoredSnapshot) -> Any:
    if snapshot.kind != "energetic_reference" or snapshot.codec_version != CODEC_VERSION:
        raise ValueError("Unsupported energetic reference snapshot kind or version.")
    if snapshot.scientific_id is not None:
        raise ValueError("Energetic reference state does not declare independent scientific identity.")
    if snapshot.dependencies:
        raise ValueError("Energetic reference snapshot must be self-contained.")
    payload = snapshot.payload
    if not isinstance(payload, Mapping) or set(payload) != {
        "kind", "structure", "structure_fingerprint"
    }:
        raise ValueError("Energetic reference payload fields are invalid.")
    atoms = _structure_decode(payload["structure"])
    fingerprint = payload["structure_fingerprint"]
    if _structure_fingerprint(atoms) != fingerprint:
        raise ValueError("Energetic reference geometry fingerprint is inconsistent.")
    return (payload["kind"], atoms, fingerprint)


def _encode_manual_evidence(evidence: ManualReferenceEvidence) -> dict[str, Any]:
    return {
        "target_interface_id": evidence.target_interface_id,
        "target_structure_fingerprint": evidence.target_structure_fingerprint,
        "normal_contact_convention": evidence.normal_contact_convention,
        "area_A2": evidence.area_A2,
        "calculator_uid": evidence.calculator_uid,
        "calculator_status": evidence.calculator_status,
        "reference_kind": evidence.reference_kind,
        "reference_atoms": tuple(_structure_encode(atoms) for atoms in evidence.reference_atoms),
        "vacuum_padding_A": evidence.vacuum_padding_A,
        "interface_formula_units": evidence.interface_formula_units,
        "reference_formula_units": evidence.reference_formula_units,
        "reference_geometry_fingerprints": evidence.reference_geometry_fingerprints,
        "deformation_gradients": _tree_encode(evidence.deformation_gradients),
        "source_formula_counts": _identity_encode(evidence.source_formula_counts),
        "interface_relaxation": _identity_encode(evidence.interface_relaxation),
        "surface_relaxations": _identity_encode(evidence.surface_relaxations),
    }


def _decode_manual_evidence(payload: Mapping[str, Any]) -> ManualReferenceEvidence:
    fields = {
        "target_interface_id", "target_structure_fingerprint", "normal_contact_convention",
        "area_A2", "calculator_uid", "calculator_status", "reference_kind", "reference_atoms",
        "vacuum_padding_A", "interface_formula_units", "reference_formula_units",
        "reference_geometry_fingerprints", "deformation_gradients", "source_formula_counts",
        "interface_relaxation", "surface_relaxations",
    }
    if not isinstance(payload, Mapping) or set(payload) != fields:
        raise ValueError("Manual reference typed evidence fields are invalid.")
    return ManualReferenceEvidence(
        target_interface_id=payload["target_interface_id"],
        target_structure_fingerprint=payload["target_structure_fingerprint"],
        normal_contact_convention=payload["normal_contact_convention"],
        area_A2=_finite_number(payload["area_A2"], "manual evidence area"),
        calculator_uid=payload["calculator_uid"],
        calculator_status=payload["calculator_status"],
        reference_kind=payload["reference_kind"],
        reference_atoms=tuple(_structure_decode(item) for item in payload["reference_atoms"]),
        vacuum_padding_A=payload["vacuum_padding_A"],
        interface_formula_units=payload["interface_formula_units"],
        reference_formula_units=payload["reference_formula_units"],
        reference_geometry_fingerprints=payload["reference_geometry_fingerprints"],
        deformation_gradients=_tree_decode(payload["deformation_gradients"]),
        source_formula_counts=_identity_decode(payload["source_formula_counts"]),
        interface_relaxation=_identity_decode(payload["interface_relaxation"]),
        surface_relaxations=_identity_decode(payload["surface_relaxations"]),
    )


def encode_reference_energy_set(
    references: ReferenceEnergySet, *, dependency_content_ids: tuple[str, ...]
) -> StoredSnapshot:
    if not isinstance(references, ReferenceEnergySet):
        raise TypeError("encode_reference_energy_set requires ReferenceEnergySet.")
    if not dependency_content_ids:
        raise ValueError("ReferenceEnergySet requires its target Interface dependency.")
    target_dependency_id = dependency_content_ids[0]
    if references.target_interface_id != getattr(references.interface, "scientific_id", None):
        raise ValueError("ReferenceEnergySet target Interface identity is inconsistent.")
    if len(references.references) != 2 or tuple(
        item.side for item in references.references
    ) != ("a", "b"):
        raise ValueError("ReferenceEnergySet must preserve exactly ordered A/B constituents.")
    if any(not isinstance(item, (StrainedBulkReference, SurfaceReference)) for item in references.references):
        raise ValueError("ReferenceEnergySet contains an unsupported reference state.")
    entries = tuple(_reference_summary(reference) for reference in references.references)
    dependency_content_ids = tuple(dependency_content_ids)
    expected_dependency_count = 1 + len(entries)
    if len(dependency_content_ids) != expected_dependency_count:
        raise ValueError("ReferenceEnergySet requires one target and two ordered reference content IDs.")
    expected_reference_ids = tuple(_reference_content_id(reference) for reference in references.references)
    if dependency_content_ids[1:] != expected_reference_ids:
        raise ValueError("Reference dependency IDs do not match the encoded A/B reference states.")
    manual_evidence = None
    if references.origin == "manual_reference_settings":
        manual_evidence = _manual_evidence_from_reference_set(references)
    kind = "strained_bulk" if all(isinstance(ref, StrainedBulkReference) for ref in references.references) else "surface"
    return StoredSnapshot(
        kind="reference_energy_set", codec_version=CODEC_VERSION, scientific_id=None,
        payload={
            "target_interface_id": references.target_interface_id,
            "convention": references.convention.to_dict(),
            "reference_kind": kind,
            "origin": references.origin,
            "status": references.status,
            "references": entries,
            "calculator_evidence": _identity_encode(references.calculator_evidence),
            "compatibility": _identity_encode(references.compatibility),
            "manual_evidence": manual_evidence,
        },
        dependencies=(
            ("interface", 0, target_dependency_id),
            ("reference_a", 0, dependency_content_ids[1]),
            ("reference_b", 0, dependency_content_ids[2]),
        ),
    )


def _manual_evidence_from_reference_set(
    references: ReferenceEnergySet,
) -> dict[str, Any]:
    original = references._manual_evidence
    if not isinstance(original, tuple) or len(original) != 2 or not isinstance(
        original[0], ManualReferenceEvidence
    ):
        raise ValueError("Manual reference set lacks its original typed evidence.")
    return {
        "typed_evidence": _encode_manual_evidence(original[0]),
        "declared_settings": _identity_encode(original[1]),
    }


def decode_reference_energy_set(
    snapshot: StoredSnapshot,
    target: Interface | RelaxationResult,
    references: tuple[Any, ...] = (),
) -> ReferenceEnergySet:
    if snapshot.kind != "reference_energy_set" or snapshot.codec_version != CODEC_VERSION:
        raise ValueError("Unsupported ReferenceEnergySet snapshot kind or version.")
    if not isinstance(snapshot.payload, Mapping) or set(snapshot.payload) != _REFERENCE_SET_FIELDS:
        raise ValueError("ReferenceEnergySet payload fields are invalid.")
    if tuple((role, ordinal) for role, ordinal, _ in snapshot.dependencies) != (
        ("interface", 0), ("reference_a", 0), ("reference_b", 0)
    ):
        raise ValueError("ReferenceEnergySet requires ordered target and reference dependencies.")
    if len(references) != 2:
        raise ValueError("ReferenceEnergySet requires its two ordered energetic-reference dependencies.")
    interface = target.interface if isinstance(target, RelaxationResult) else target
    if not isinstance(interface, Interface):
        raise TypeError("Reference target dependency must be an Interface or RelaxationResult.")
    if interface.scientific_id != snapshot.payload["target_interface_id"]:
        raise ValueError("Reference set target Interface identity is inconsistent.")
    if snapshot.payload["status"] != "completed":
        raise ValueError("Incomplete ReferenceEnergySet state is not supported by codec v1.")
    kind = snapshot.payload["reference_kind"]
    expected_kinds = {
        "strained_bulk": StrainedBulkReference,
        "surface": SurfaceReference,
    }
    if kind not in expected_kinds:
        raise ValueError("Reference set has an unsupported reference kind.")
    convention_payload = _tree_decode(snapshot.payload["convention"])
    if not isinstance(convention_payload, Mapping) or set(convention_payload) != {
        "formula", "quantity", "n_interfaces", "area_source"
    }:
        raise ValueError("Reference EnergyConvention fields are invalid.")
    convention = EnergyConvention(
        formula=convention_payload["formula"],
        n_interfaces=convention_payload["n_interfaces"],
        area_source=convention_payload["area_source"],
    )
    if len(references) != 2:
        raise ValueError("ReferenceEnergySet geometry dependency count is invalid.")
    reference_values = []
    for entry, geometry_node in zip(snapshot.payload["references"], references, strict=True):
        geometry_reference = _decode_reference_geometry(entry, geometry_node)
        if canonical_json(_reference_summary(geometry_reference)) != canonical_json(entry):
            raise ValueError("ReferenceEnergySet metadata does not match its geometry dependency.")
        reference_values.append(geometry_reference)
    reference_values = tuple(reference_values)
    if len(reference_values) != 2 or tuple(ref.side for ref in reference_values) != ("a", "b"):
        raise ValueError("Reference set must preserve ordered A/B reference states.")
    if any(not isinstance(item, expected_kinds[kind]) for item in reference_values):
        raise ValueError("Reference states do not match the declared reference kind.")
    compatibility = _identity_decode(snapshot.payload["compatibility"])
    origin = snapshot.payload["origin"]
    manual_payload = snapshot.payload["manual_evidence"]
    result = ReferenceEnergySet(
        interface=target,
        target_interface_id=snapshot.payload["target_interface_id"],
        convention=convention,
        references=reference_values,
        calculator_evidence=_identity_decode(snapshot.payload["calculator_evidence"]),
        compatibility=compatibility,
        origin=origin,
        status=snapshot.payload["status"],
        _manual_evidence=(
            (
                _decode_manual_evidence(manual_payload["typed_evidence"]),
                _identity_decode(manual_payload["declared_settings"]),
            )
            if origin == "manual_reference_settings"
            and isinstance(manual_payload, Mapping)
            and set(manual_payload) == {"typed_evidence", "declared_settings"}
            else None
        ),
    )
    if origin == "manual_reference_settings":
        if not isinstance(manual_payload, Mapping):
            raise ValueError("Manual references require their typed external geometry evidence.")
        if set(manual_payload) != {"typed_evidence", "declared_settings"}:
            raise ValueError("Manual evidence payload fields are invalid.")
        evidence, declared_settings = result._manual_evidence
        if compatibility.get("manual_reference_evidence", {}).get(
            "independent_energy_verification"
        ) is not False:
            raise ValueError("Manual reference evidence must retain unverified-energy status.")
        _validate_manual_reference_set(result, interface)
    elif origin in {"calculated_strained_bulk", "calculated_isolated_surfaces"}:
        if manual_payload is not None:
            raise ValueError("Calculated ReferenceEnergySet cannot carry manual evidence.")
    else:
        raise ValueError(f"Unsupported ReferenceEnergySet origin {origin!r}.")
    if kind == "strained_bulk" and convention.formula != "interface_excess_strained_bulk":
        raise ValueError("Strained-bulk reference kind conflicts with EnergyConvention.")
    if kind == "surface" and not convention.formula.startswith("work_of_"):
        raise ValueError("Surface reference kind conflicts with EnergyConvention.")
    _validate_reference_set_binding(result, interface)
    return result


def encode_interfacial_energy_result(
    result: InterfacialEnergyResult,
    *,
    energy_content_id: str,
    reference_content_id: str,
) -> StoredSnapshot:
    if not isinstance(result, InterfacialEnergyResult):
        raise TypeError("encode_interfacial_energy_result requires InterfacialEnergyResult.")
    if result.references.target_interface_id != result.energy.interface.scientific_id:
        raise ValueError("Derived energy raw result and reference target Interface differ.")
    if result.references.interface.scientific_id != result.energy.interface.scientific_id:
        raise ValueError("Derived energy reference target geometry differs from raw energy target.")
    if result.convention.to_dict() != result.references.convention.to_dict():
        raise ValueError("Derived energy convention differs from its reference set.")
    return StoredSnapshot(
        kind="interfacial_energy_result", codec_version=CODEC_VERSION,
        scientific_id=None,
        payload={
            "convention": result.convention.to_dict(),
            "quantity": result.quantity,
            "numerator_eV": result.numerator_eV,
            "normalization_area_A2": result.normalization_area_A2,
            "n_interfaces": result.n_interfaces,
            "denominator_A2": result.denominator_A2,
            "value_eV_per_A2": result.value_eV_per_A2,
            "value_J_per_m2": result.value_J_per_m2,
            "components": _identity_encode(result.components),
        },
        dependencies=(
            ("energy", 0, energy_content_id),
            ("references", 0, reference_content_id),
        ),
    )


def decode_interfacial_energy_result(
    snapshot: StoredSnapshot,
    energy: EnergyResult,
    references: ReferenceEnergySet,
) -> InterfacialEnergyResult:
    if snapshot.kind != "interfacial_energy_result" or snapshot.codec_version != CODEC_VERSION:
        raise ValueError("Unsupported InterfacialEnergyResult snapshot kind or version.")
    if snapshot.scientific_id is not None or not isinstance(snapshot.payload, Mapping) or set(
        snapshot.payload
    ) != _DERIVED_ENERGY_FIELDS:
        raise ValueError("InterfacialEnergyResult payload fields or identity are invalid.")
    if tuple((role, ordinal) for role, ordinal, _ in snapshot.dependencies) != (
        ("energy", 0), ("references", 0)
    ):
        raise ValueError("InterfacialEnergyResult dependencies are invalid.")
    if not isinstance(energy, EnergyResult) or not isinstance(references, ReferenceEnergySet):
        raise TypeError("InterfacialEnergyResult dependencies have invalid scientific types.")
    if snapshot.dependencies[0][2] == snapshot.dependencies[1][2]:
        raise ValueError("InterfacialEnergyResult cannot use one node for raw energy and references.")
    if energy.interface.scientific_id != references.target_interface_id:
        raise ValueError("Derived energy raw-energy and reference targets differ.")
    convention_payload = _tree_decode(snapshot.payload["convention"])
    if not isinstance(convention_payload, Mapping) or set(convention_payload) != {
        "formula", "quantity", "n_interfaces", "area_source"
    }:
        raise ValueError("Derived EnergyConvention fields are invalid.")
    convention = EnergyConvention(
        formula=convention_payload["formula"],
        n_interfaces=convention_payload["n_interfaces"],
        area_source=convention_payload["area_source"],
    )
    # The existing owner validator and calculator-free thermodynamic kernel
    # recompute exact quantities and reject inconsistent evidence.
    expected = derive_interfacial_energy(energy, references, convention=convention)
    for name in (
        "quantity", "numerator_eV", "normalization_area_A2", "n_interfaces",
        "denominator_A2", "value_eV_per_A2", "value_J_per_m2",
    ):
        observed = snapshot.payload[name]
        actual = getattr(expected, name)
        if isinstance(actual, str) or isinstance(actual, int):
            if type(observed) is not type(actual) or observed != actual:
                raise ValueError(f"Derived energy field {name!r} is inconsistent with validated inputs.")
        elif not np.isclose(_finite_number(observed, name), float(actual), rtol=1e-13, atol=1e-14):
            raise ValueError(f"Derived energy field {name!r} is inconsistent with validated inputs.")
    if canonical_json(_identity_decode(snapshot.payload["components"])) != canonical_json(
        _identity_decode(_identity_encode(expected.components))
    ):
        raise ValueError("Derived energy components are inconsistent with validated inputs.")
    # Preserve the exact encoded derived values after verifying them against
    # the authoritative calculator-free derivation kernel.
    return InterfacialEnergyResult(
        energy=energy,
        references=references,
        convention=convention,
        quantity=snapshot.payload["quantity"],
        numerator_eV=_finite_number(snapshot.payload["numerator_eV"], "numerator_eV"),
        normalization_area_A2=_finite_number(snapshot.payload["normalization_area_A2"], "normalization_area_A2"),
        n_interfaces=_exact_positive_int(snapshot.payload["n_interfaces"], "n_interfaces"),
        denominator_A2=_finite_number(snapshot.payload["denominator_A2"], "denominator_A2"),
        value_eV_per_A2=_finite_number(snapshot.payload["value_eV_per_A2"], "value_eV_per_A2"),
        value_J_per_m2=_finite_number(snapshot.payload["value_J_per_m2"], "value_J_per_m2"),
        components=_identity_decode(snapshot.payload["components"]),
    )


def _validate_reference_set_binding(reference_set: ReferenceEnergySet, interface: Interface) -> None:
    """Validate shared exact-target, convention, calculator and normalization bindings."""
    compatibility = reference_set.compatibility
    construction = interface.to_ase().info.get("calm:interface_construction", {})
    if construction.get("schema") != "calm.interface_construction.v2":
        raise ValueError("ReferenceEnergySet target is not corrected periodic Interface state.")
    reference_set.convention.validate()
    if reference_set.convention.area_source != "authoritative_interface_area":
        raise ValueError("Energetic codec supports only actual Interface area normalization.")
    if reference_set.convention.n_interfaces != 2:
        raise ValueError("Energetic codec requires two-contact normalization.")
    if compatibility.get("target_interface_id") != interface.scientific_id:
        raise ValueError("Reference compatibility target scientific identity is inconsistent.")
    if compatibility.get("normalization_area_A2") != interface.area_A2:
        raise ValueError("Reference normalization area differs from exact target Interface.")
    if compatibility.get("n_interfaces") != reference_set.convention.n_interfaces:
        raise ValueError("Reference interface multiplicity differs from its convention.")
    if compatibility.get("area_source") != reference_set.convention.area_source:
        raise ValueError("Reference area source differs from its convention.")
    if reference_set.origin == "manual_reference_settings":
        if compatibility.get("manual_reference_evidence", {}).get(
            "independent_energy_verification"
        ) is not False:
            raise ValueError("Manual reference status must remain unverified.")
        return
    if reference_set.origin == "manual_reference_settings":
        evidence = reference_set._manual_evidence
        if not isinstance(evidence, tuple) or len(evidence) != 2 or not isinstance(
            evidence[0], ManualReferenceEvidence
        ) or evidence[0].target_interface_id != interface.scientific_id:
            raise ValueError("Manual typed evidence is not bound to its exact target Interface.")
        if evidence[0].target_structure_fingerprint != _structure_fingerprint(interface.to_ase()):
            raise ValueError("Manual typed evidence target geometry fingerprint is inconsistent.")
        from calm.interface.energy.standalone import manual_reference_energies
        from calm.interface.settings import ReferenceEnergySettings
        rebuilt = manual_reference_energies(
            EnergyResult(
                interface=interface, total_energy_eV=0.0, settings=EnergySettings(),
                calculator_evidence=dict(reference_set.calculator_evidence),
            ),
            convention=reference_set.convention,
            settings=ReferenceEnergySettings(**evidence[1], reference_evidence=evidence[0]),
        )
        if canonical_json(tuple(_reference_entry(item) for item in rebuilt.references)) != canonical_json(
            tuple(_reference_entry(item) for item in reference_set.references)
        ):
            raise ValueError("Manual reference geometry or values differ from the original typed declaration.")
        return
    if reference_set.origin == "calculated_strained_bulk":
        energy = EnergyResult(
            interface=interface,
            total_energy_eV=0.0,
            settings=EnergySettings(),
            calculator_evidence=dict(reference_set.calculator_evidence),
        )
        # The scientific derivation owns target, convention, area, composition,
        # deformation and reference geometry compatibility validation. Its
        # zero target is only a validation probe; no derived result is retained.
        derive_interfacial_energy(energy, reference_set, convention=reference_set.convention)
    elif reference_set.origin == "calculated_isolated_surfaces":
        energy = EnergyResult(
            interface=interface, total_energy_eV=0.0, settings=EnergySettings(),
            calculator_evidence=dict(reference_set.calculator_evidence),
        )
        from calm.interface.energy.standalone import _derive_surface_energy

        _derive_surface_energy(
            energy, reference_set, reference_set.convention
        )


def _validate_manual_reference_set(
    reference_set: ReferenceEnergySet, interface: Interface
) -> None:
    from calm.interface.refinement.relaxation import EnergyResult
    from calm.interface.energy.standalone import manual_reference_energies
    from calm.interface.settings import ReferenceEnergySettings

    evidence, declared_settings = reference_set._manual_evidence
    compatibility_evidence = reference_set.compatibility["manual_reference_evidence"]
    if reference_set.convention.formula == "interface_excess_strained_bulk":
        settings = ReferenceEnergySettings(
            bulk_a_eV_per_formula_unit=declared_settings["bulk_a_eV_per_formula_unit"],
            bulk_b_eV_per_formula_unit=declared_settings["bulk_b_eV_per_formula_unit"],
            n_formula_units_a=declared_settings["n_formula_units_a"],
            n_formula_units_b=declared_settings["n_formula_units_b"],
            metadata=compatibility_evidence.get("declared_metadata", {}),
            reference_evidence=evidence,
        )
    else:
        settings = ReferenceEnergySettings(
            surface_a_total_energy_eV=declared_settings["surface_a_total_energy_eV"],
            surface_b_total_energy_eV=declared_settings["surface_b_total_energy_eV"],
            metadata=compatibility_evidence.get("declared_metadata", {}),
            reference_evidence=evidence,
        )
    raw = EnergyResult(
        interface=interface,
        total_energy_eV=0.0,
        settings=EnergySettings(),
        calculator_evidence=dict(reference_set.calculator_evidence),
    )
    rebuilt = manual_reference_energies(
        raw, convention=reference_set.convention, settings=settings
    )
    if any(
        isinstance(original, StrainedBulkReference) and original.total_energy_eV != expected.total_energy_eV
        for original, expected in zip(reference_set.references, rebuilt.references, strict=True)
    ):
        raise ValueError(
            "Manual reference-cell total conflicts with the typed declaration. "
            "Recreate the references from the original per-formula-unit energies."
        )
    if canonical_json(_identity_encode(rebuilt.compatibility)) != canonical_json(
        _identity_encode(reference_set.compatibility)
    ):
        raise ValueError("Manual ReferenceEnergySet compatibility evidence is inconsistent.")




def decode_search_result(
    snapshot: StoredSnapshot,
    surface_a: Surface,
    surface_b: Surface,
    candidates: CandidateCollection,
):
    from calm.interface.results import InterfaceSearchResult
    from calm.interface.settings import SearchSettings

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
    # Construction has just checked each occurrence, the full population and
    # the search digest. Compare that digest to the independent stored ID.
    if result.scientific_id != snapshot.scientific_id:
        raise ValueError("Search result identity or population evidence is inconsistent.")
    if result.n_retained != payload["member_count"]:
        raise ValueError("Search result retained count differs from candidate dependency.")
    return result


def encode_strain_partition_scan(
    scan: Any, *, dependency_content_ids: tuple[str | None, ...]
) -> StoredSnapshot:
    """Encode a scan and its ordered Interface/thermodynamic dependencies.

    IDs are source Interface, sampled Interfaces, then for each sample with
    reference evidence its ReferenceEnergySet and, when derived, raw/derived
    energy IDs. Reference geometries remain separate graph nodes.
    """
    from calm.interface.refinement.scan import StrainPartitionScan

    if not isinstance(scan, StrainPartitionScan):
        raise TypeError("encode_strain_partition_scan requires StrainPartitionScan.")
    if len(dependency_content_ids) < 1 + len(scan.points):
        raise ValueError("Strain scan dependency IDs omit source or sampled Interfaces.")
    ids = iter(dependency_content_ids)
    source_id = next(ids)
    if source_id is None or scan.source_interface.candidate is None:
        raise ValueError("Strain scan requires its candidate-built source Interface snapshot.")
    sample_ids = tuple(next(ids) for _ in scan.points)
    edges = [("source_interface", 0, source_id)]
    sample_rows = []
    gamma_ids = iter(ids)
    for index, (point, interface_id) in enumerate(zip(scan.points, sample_ids, strict=True)):
        if (point.interface is None) != (interface_id is None):
            raise ValueError("Strain sample Interface dependency does not match sample state.")
        if point.interface is not None and point.interface.candidate is None:
            raise ValueError("Strain sample Interface must retain its candidate correspondence.")
        if point.interface is not None:
            edges.append(("sample_interface", index, interface_id))
        references_id = energy_id = derived_id = None
        if point.references is not None:
            references_id = next(gamma_ids)
            edges.append(("sample_reference_set", index, references_id))
            if point.interfacial_energy is not None:
                energy_id, derived_id = next(gamma_ids), next(gamma_ids)
                if energy_id is None or derived_id is None:
                    raise ValueError("Derived gamma sample is missing raw/derived energy IDs.")
                edges.append(("sample_raw_energy", index, energy_id))
        if point.interfacial_energy is not None:
            if point.references is None:
                raise ValueError("Derived gamma sample lacks its reference evidence IDs.")
            edges.append(("sample_interfacial_energy", index, derived_id))
        sample_rows.append({
            "alpha": point.alpha, "status": point.status,
            "total_energy_eV": point.total_energy_eV, "area_A2": point.area_A2,
            "objective_value": point.objective_value, "objective_units": point.objective_units,
            "scientific_state": _identity_encode(point.scientific_state),
            "failure": point.failure, "has_references": point.references is not None,
            "has_interfacial_energy": point.interfacial_energy is not None,
        })
    try:
        next(gamma_ids)
    except StopIteration:
        pass
    else:
        raise ValueError("Strain scan dependency ID list contains unused entries.")
    best_index = None if scan.best_point is None else next(
        (i for i, point in enumerate(scan.points) if point is scan.best_point), None
    )
    if scan.best_point is not None and best_index is None:
        raise ValueError("Strain scan best point is not one of its ordered samples.")
    return StoredSnapshot(
        kind="strain_partition_scan", codec_version=CODEC_VERSION, scientific_id=None,
        payload={
            "settings": _tree_encode(scan.settings.to_dict()),
            "calculator": _identity_encode(scan.calculator), "status": scan.status,
            "convention": None if scan.convention is None else _tree_encode(scan.convention.to_dict()),
            "samples": sample_rows, "best_index": best_index,
        }, dependencies=tuple([edges[0], *sorted(edges[1:], key=lambda edge: (edge[0], edge[1]))]),
    )


def decode_strain_partition_scan(snapshot: StoredSnapshot, dependencies: tuple[Any, ...]) -> Any:
    from calm.interface.refinement.scan import StrainPartitionSample, StrainPartitionScan
    from calm.interface.settings import StrainPartitionSettings

    _validate_snapshot(snapshot, kind="strain_partition_scan", fields=_STRAIN_SCAN_FIELDS)
    edges = snapshot.dependencies
    if len(dependencies) != len(edges):
        raise ValueError("Strain scan dependency values do not match its edge manifest.")
    by_edge = {(role, ordinal): value for (role, ordinal, _), value in zip(edges, dependencies, strict=True)}
    if snapshot.scientific_id is not None or ("source_interface", 0) not in by_edge:
        raise ValueError("Strain scan requires one source Interface and no scientific snapshot ID.")
    if len({(role, ordinal) for role, ordinal, _ in edges}) != len(edges):
        raise ValueError("Strain scan dependency edge roles are duplicated.")
    source = by_edge.get(("source_interface", 0))
    if source is None or not hasattr(source, "scientific_id"):
        raise ValueError("Strain scan source dependency is not an Interface.")
    payload = snapshot.payload
    settings_data = _tree_decode(payload["settings"])
    settings = StrainPartitionSettings(**settings_data)
    settings.validate()
    convention_data = None if payload["convention"] is None else _tree_decode(payload["convention"])
    convention = None if convention_data is None else EnergyConvention(
        formula=convention_data["formula"], n_interfaces=convention_data["n_interfaces"],
        area_source=convention_data["area_source"],
    )
    rows = payload["samples"]
    if not isinstance(rows, list) or len(rows) != len(settings.resolve_alphas()):
        raise ValueError("Strain scan samples do not match the resolved alpha grid.")
    if not isinstance(payload["calculator"], Mapping) or payload["calculator"].get("status") != "identified":
        raise ValueError("Strain scan calculator evidence is not identified.")
    if settings.resolve_metric() == "gamma_eV_per_A2":
        if convention is None or convention.formula != "interface_excess_strained_bulk":
            raise ValueError("Gamma strain scan requires its explicit strained-bulk convention.")
    elif convention is not None:
        raise ValueError("Raw energy-density scan cannot carry an EnergyConvention.")
    points = []
    for index, row in enumerate(rows):
        if not isinstance(row, Mapping) or set(row) != {
            "alpha", "status", "total_energy_eV", "area_A2", "objective_value",
            "objective_units", "scientific_state", "failure", "has_references",
            "has_interfacial_energy",
        }:
            raise ValueError("Strain scan sample payload fields are invalid.")
        if _finite_number(row["alpha"], "sample alpha") != settings.resolve_alphas()[index]:
            raise ValueError("Strain scan sample alpha order differs from canonical settings.")
        interface = by_edge.get(("sample_interface", index))
        refs = by_edge.get(("sample_reference_set", index))
        derived = by_edge.get(("sample_interfacial_energy", index))
        raw = by_edge.get(("sample_raw_energy", index))
        if bool(row["has_references"]) != (refs is not None) or bool(row["has_interfacial_energy"]) != (derived is not None):
            raise ValueError("Strain scan sample payload disagrees with its evidence edges.")
        if bool(row["has_interfacial_energy"]) != (raw is not None):
            raise ValueError("Strain scan raw-energy edge closure is incomplete.")
        if interface is None and row["status"] != "failed":
            raise ValueError("Completed strain sample lacks its sampled Interface dependency.")
        if refs is not None and refs.interface.scientific_id != interface.scientific_id:
            raise ValueError("Strain sample evidence is not bound to its exact sampled Interface.")
        if derived is not None and (derived.energy.interface.scientific_id != interface.scientific_id or derived.references.target_interface_id != interface.scientific_id):
            raise ValueError("Derived strain energy is not bound to its exact sampled Interface.")
        if settings.resolve_metric() == "gamma_eV_per_A2" and row["status"] == "completed" and derived is None:
            raise ValueError("Completed gamma sample lacks its derived thermodynamic result.")
        if row["status"] == "failed" and not isinstance(row["failure"], str):
            raise ValueError("Failed strain sample must retain a failure diagnostic.")
        points.append(StrainPartitionSample(
            alpha=_finite_number(row["alpha"], "sample alpha"), interface=interface,
            status=row["status"], total_energy_eV=None if row["total_energy_eV"] is None else _finite_number(row["total_energy_eV"], "sample energy"),
            area_A2=None if row["area_A2"] is None else _finite_number(row["area_A2"], "sample area"),
            objective_value=None if row["objective_value"] is None else _finite_number(row["objective_value"], "sample objective"),
            objective_units=row["objective_units"], _scientific_state=_identity_decode(row["scientific_state"]),
            failure=row["failure"], references=refs, interfacial_energy=derived,
        ))
    best_index = payload["best_index"]
    if best_index is not None and (isinstance(best_index, bool) or not isinstance(best_index, int) or not 0 <= best_index < len(points)):
        raise ValueError("Strain scan best-sample index is invalid.")
    valid = [point for point in points if point.status == "completed"]
    selected = None if best_index is None else points[best_index]
    if (selected is not None and (selected.status != "completed" or selected.objective_value is None)):
        raise ValueError("Strain scan best sample is not a valid completed objective.")
    if len(valid) == len(points) and payload["status"] != "completed":
        raise ValueError("Strain scan status conflicts with complete sample outcomes.")
    if len(valid) < len(points) and payload["status"] not in {"partial", "failed"}:
        raise ValueError("Strain scan status conflicts with failed sample outcomes.")
    expected_best = min(valid, key=lambda point: point.objective_value, default=None)
    if selected is not expected_best:
        raise ValueError("Strain scan best-sample selection is inconsistent with objectives.")
    return StrainPartitionScan(
        source_interface=source, settings=settings,
        points=tuple(points), best_point=selected,
        calculator=_identity_decode(payload["calculator"]), status=payload["status"], convention=convention,
    )


def _registry_float(value: Any) -> Any:
    if value == "positive_infinity":
        return float("inf")
    if value == "negative_infinity":
        return float("-inf")
    if value == "not_a_number":
        return float("nan")
    return value


def encode_registry_search_result(result: Any, *, dependency_content_ids: tuple[str | None, ...]) -> StoredSnapshot:
    from calm.interface.refinement.registry_search import RegistrySearchResult

    if not isinstance(result, RegistrySearchResult) or len(dependency_content_ids) != 1 + len(result.samples):
        raise ValueError("Registry result codec requires source plus one ID per ordered sample.")
    if dependency_content_ids[0] is None:
        raise ValueError("Registry result requires its source Interface snapshot.")
    source_id, *sample_ids = dependency_content_ids
    edges = [("source_interface", 0, source_id)]
    rows = []
    sample_ids = tuple(sample_ids)
    for index, (sample, content_id) in enumerate(zip(result.samples, sample_ids, strict=True)):
        if (sample.interface is None) != (content_id is None):
            raise ValueError("Registry sample Interface dependency does not match sample state.")
        if content_id is not None:
            if sample.interface.candidate is None:
                raise ValueError("Registry sample Interface must retain candidate correspondence.")
            edges.append(("sample_interface", index, content_id))
        rows.append({
            "translation": sample.translation, "status": sample.status,
            "objective_value": sample.objective_value, "objective_units": sample.objective_units,
            "total_energy_eV": sample.total_energy_eV, "area_A2": sample.area_A2,
            "failure": sample.failure,
        })
    best_index = None if result.best_point is None else next(
        (i for i, sample in enumerate(result.samples) if sample is result.best_point), None
    )
    if result.best_point is not None and best_index is None:
        raise ValueError("Registry best point is not one of its ordered samples.")
    sample_edge_ids = {ordinal: content_id for role, ordinal, content_id in edges if role == "sample_interface"}
    for record in result.proposal_trace:
        if record.step >= len(result.samples) or record.sample is not result.samples[record.step]:
            raise ValueError("Registry proposal record does not associate with its ordered evaluated sample.")
        if record.sample.interface is not None and sample_edge_ids.get(record.step) is None:
            raise ValueError("Registry proposal trace sample lacks its Interface dependency.")
    return StoredSnapshot(
        kind="registry_search_result", codec_version=CODEC_VERSION, scientific_id=None,
        payload={
            "settings": _tree_encode(result.settings.to_dict()),
            "requested_seed": result.requested_seed, "effective_seed": result.effective_seed,
            "seed_base_policy": result.seed_base_policy, "declaration_id": result.declaration_id,
            "operation_id": result.operation_id, "calculator": _identity_encode(result.calculator),
            "status": result.status, "n_accepted": result.n_accepted,
            "score_trace": _identity_encode(result.score_trace),
            "proposal_trace": [record.to_dict() for record in result.proposal_trace],
            "protocol": result.protocol, "samples": rows, "best_index": best_index,
            "objective": result.objective, "objective_units": result.objective_units,
        }, dependencies=tuple([edges[0], *sorted(edges[1:], key=lambda edge: (edge[0], edge[1]))]),
    )


def decode_registry_search_result(snapshot: StoredSnapshot, dependencies: tuple[Any, ...]) -> Any:
    from calm.interface.refinement.registry_search import RegistrySample, RegistrySearchResult, RegistryTraceRecord
    from calm.interface.refinement.registry import RegistryProposalRecord
    from calm.interface.settings import RegistrySettings

    _validate_snapshot(snapshot, kind="registry_search_result", fields=_REGISTRY_RESULT_FIELDS)
    if len(dependencies) != len(snapshot.dependencies):
        raise ValueError("Registry dependency values do not match edge manifest.")
    by_edge = {(role, ordinal): value for (role, ordinal, _), value in zip(snapshot.dependencies, dependencies, strict=True)}
    payload = snapshot.payload
    settings = RegistrySettings(**_tree_decode(payload["settings"]))
    settings.validate()
    rows = payload["samples"]
    if snapshot.scientific_id is not None or ("source_interface", 0) not in by_edge:
        raise ValueError("Registry result must begin with its source Interface dependency.")
    if not isinstance(rows, list) or not rows:
        raise ValueError("Registry result must retain its initial sampled state.")
    if not isinstance(payload["calculator"], Mapping) or payload["calculator"].get("status") != "identified":
        raise ValueError("Registry calculator evidence is not identified.")
    if payload["objective"] != "unrelaxed_total_energy_density_eV_per_A2" or payload["objective_units"] != "eV/angstrom^2":
        raise ValueError("Registry objective identity or units are unsupported.")
    samples = []
    for index, row in enumerate(rows):
        if not isinstance(row, Mapping) or set(row) != {
            "translation", "status", "objective_value", "objective_units",
            "total_energy_eV", "area_A2", "failure",
        }:
            raise ValueError("Registry sample payload fields are invalid.")
        interface = by_edge.get(("sample_interface", index))
        sample_has_interface = any(role == "sample_interface" and ordinal == index for role, ordinal, _ in snapshot.dependencies)
        if sample_has_interface != (interface is not None):
            raise ValueError("Registry sample Interface presence disagrees with its dependency edge.")
        if interface is None and row["status"] != "failed":
            raise ValueError("Completed registry sample lacks its sampled Interface dependency.")
        if row["status"] == "failed" and not isinstance(row["failure"], str):
            raise ValueError("Failed registry sample must retain a failure diagnostic.")
        samples.append(RegistrySample(
            translation=tuple(_finite_number(x, "registry translation") for x in row["translation"]),
            interface=by_edge.get(("sample_interface", index)), status=row["status"],
            objective_value=None if row["objective_value"] is None else _finite_number(row["objective_value"], "registry objective"),
            objective_units=row["objective_units"],
            total_energy_eV=None if row["total_energy_eV"] is None else _finite_number(row["total_energy_eV"], "registry energy"),
            area_A2=_finite_number(row["area_A2"], "registry area"), failure=row["failure"],
        ))
    proposal_trace = []
    for row in payload["proposal_trace"]:
        if not isinstance(row, Mapping):
            raise ValueError("Registry proposal trace entry must be a mapping.")
        p = {key: _registry_float(value) for key, value in row.items() if key not in {
            "raw_proposed_translation", "evaluated_translation", "evaluated_score", "evaluation_status",
            "raw_current_translation", "realized_current_translation", "realized_best_translation", "realized_state_translation",
        }}
        p["translation_increment"] = None if p["translation_increment"] is None else tuple(p["translation_increment"])
        for key in ("proposed_translation", "current_translation", "best_translation"):
            p[key] = tuple(p[key])
        proposal = RegistryProposalRecord(**p)
        sample_index = proposal.step
        if sample_index >= len(samples):
            raise ValueError("Registry proposal trace references a missing sample.")
        sample = samples[sample_index]
        if proposal.step != len(proposal_trace) + 1 or tuple(row["evaluated_translation"]) != sample.translation:
            raise ValueError("Registry proposal sequence does not match its evaluated sample.")
        if row["evaluation_status"] != sample.status:
            raise ValueError("Registry proposal outcome differs from its sample record.")
        proposal_trace.append(RegistryTraceRecord(
            proposal=proposal,
            evaluated_translation=tuple(row["evaluated_translation"]),
            evaluated_score=_registry_float(row["evaluated_score"]),
            evaluation_status=row["evaluation_status"],
            current_translation=tuple(row["realized_current_translation"]),
            raw_current_translation=tuple(row["raw_current_translation"]),
            best_translation=tuple(row["realized_best_translation"]), sample=sample,
            state_translation=tuple(row["realized_state_translation"]),
        ))
    score_trace = _identity_decode(payload["score_trace"])
    if len(score_trace) != len(proposal_trace):
        raise ValueError("Registry score trace length differs from proposal trace.")
    for index, (score_row, record) in enumerate(zip(score_trace, proposal_trace, strict=True), start=1):
        if len(score_row) != 3 or score_row[0] != index:
            raise ValueError("Registry score trace step ordering is invalid.")
        if not np.isclose(float(score_row[1]), float(record.current_score), rtol=0, atol=0, equal_nan=True):
            raise ValueError("Registry score trace current score disagrees with proposal record.")
        if not np.isclose(float(score_row[2]), float(record.best_score), rtol=0, atol=0, equal_nan=True):
            raise ValueError("Registry score trace best score disagrees with proposal record.")
    best_index = payload["best_index"]
    if best_index is not None and (isinstance(best_index, bool) or not isinstance(best_index, int) or not 0 <= best_index < len(samples)):
        raise ValueError("Registry best-sample index is invalid.")
    best = None if best_index is None else samples[best_index]
    valid = [sample for sample in samples if sample.objective_value is not None]
    if best is not None and (best.objective_value is None or best.status != "completed"):
        raise ValueError("Registry best sample is not a completed evaluation.")
    if best is None and valid:
        raise ValueError("Registry result omits best selection despite valid evaluations.")
    status = payload["status"]
    if status not in {"completed", "partial", "failed"}:
        raise ValueError("Registry result status is unsupported.")
    if status == "completed" and len(valid) != len(samples) or status == "partial" and len(valid) == len(samples) or status == "failed" and valid:
        raise ValueError("Registry result status conflicts with sample outcomes.")
    if status == "failed" and (len(samples) != 1 or proposal_trace):
        raise ValueError("Failed registry result must contain only its failed initial evaluation.")
    if len(proposal_trace) != max(0, len(samples) - 1) and status != "failed":
        raise ValueError("Registry proposal trace does not align with initial and proposal samples.")
    expected_best = min(valid, key=lambda sample: sample.objective_value, default=None)
    if best is not expected_best:
        raise ValueError("Registry best-sample selection is inconsistent with objective values.")
    if sum(record.accepted for record in proposal_trace) != payload["n_accepted"]:
        raise ValueError("Registry acceptance count differs from proposal trace.")
    return RegistrySearchResult(
        source_interface=by_edge[("source_interface", 0)], settings=settings,
        requested_seed=payload["requested_seed"], effective_seed=payload["effective_seed"],
        seed_base_policy=payload["seed_base_policy"], declaration_id=payload["declaration_id"],
        operation_id=payload["operation_id"], calculator=_identity_decode(payload["calculator"]),
        samples=tuple(samples), best_point=best, status=status,
        n_accepted=_exact_nonnegative_int(payload["n_accepted"], "n_accepted"),
        score_trace=tuple(tuple(_registry_float(x) for x in row) for row in score_trace),
        proposal_trace=tuple(proposal_trace), protocol=payload["protocol"],
    )


@suspended()
def decode_stored_record(record: Mapping[str, Any], *, allow_unknown_raw: bool = False) -> Any:
    """Decode a validated M06A record graph using this explicit codec dispatch."""
    graph = record.get("graph")
    if not isinstance(graph, Mapping):
        raise ValueError("Stored record lacks a validated dependency graph.")
    memo: dict[str, Any] = {}
    candidate_sources: dict[tuple[str, Surface], _CandidateSource] = {}
    root = graph.get(record["content_id"], {})
    raw_dataset = (root.get("kind") == "dataset_declaration"
                   and root["payload"].get("settings", {}).get("schema_version") == "calm.raw_energy.v1")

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
        # Dataset selections attest to source order. Their query and history
        # links are metadata and must not trigger scientific reconstruction.
        dependencies = tuple(
            decode_node(dep_id) for role, _, dep_id in snapshot.dependencies
            if snapshot.kind != "dataset_declaration" or role == "source"
        )
        if snapshot.kind == "dataset_declaration":
            from calm.project.snapshot_dataset import decode_dataset

            value = decode_dataset(snapshot, dependencies, content_id, graph)
        elif snapshot.kind == "learning_sample":
            from calm.project.learning_projection import decode_sample

            value = decode_sample(snapshot, dependencies, graph)
        elif snapshot.kind in {"surface_collection", "candidate_collection"}:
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
        elif snapshot.kind == "interface_candidate":
            value = decode_candidate(snapshot, dependencies, _sources=candidate_sources)
        elif snapshot.kind == "interface_search_result":
            if len(snapshot.dependencies) != 3:
                raise ValueError("InterfaceSearchResult must reference ordered surfaces A/B and candidate collection.")
            collection, surface_a, surface_b = dependencies
            if not isinstance(collection, CandidateCollection) or not all(
                isinstance(surface, Surface) for surface in (surface_a, surface_b)
            ):
                raise ValueError("Search result dependencies must be a CandidateCollection and two Surfaces.")
            # The memoized traversal already validated and decoded the
            # collection, its candidates, and their shared source surfaces.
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
        elif snapshot.kind == "energy_result":
            if len(snapshot.dependencies) != 1 or snapshot.dependencies[0][:2] != ("interface", 0):
                raise ValueError("EnergyResult target Interface dependency is invalid.")
            value = decode_energy_result(snapshot, dependencies[0], allow_unknown=(
                raw_dataset or (allow_unknown_raw and content_id == record["content_id"])))
        elif snapshot.kind == "strain_scan_raw_energy":
            if len(snapshot.dependencies) != 1 or snapshot.dependencies[0][:2] != ("interface", 0):
                raise ValueError("Strain-sample raw EnergyResult requires one Interface dependency.")
            value = decode_energy_result(snapshot, dependencies[0])
        elif snapshot.kind == "energetic_reference":
            value = decode_reference_snapshot(snapshot)
        elif snapshot.kind == "reference_energy_set":
            if len(snapshot.dependencies) != 3 or tuple(
                (role, ordinal) for role, ordinal, _ in snapshot.dependencies
            ) != (("interface", 0), ("reference_a", 0), ("reference_b", 0)):
                raise ValueError("ReferenceEnergySet target/reference dependencies are invalid.")
            if any(graph[dep_id]["kind"] != "energetic_reference" for _role, _ordinal, dep_id in snapshot.dependencies[1:]):
                raise ValueError("ReferenceEnergySet constituent dependency is not an energetic reference.")
            ordered_references = tuple(
                decode_reference_snapshot(_snapshot_from_row(graph[dep_id]))
                for _role, _ordinal, dep_id in snapshot.dependencies[1:]
            )
            value = decode_reference_energy_set(snapshot, dependencies[0], ordered_references)
        elif snapshot.kind == "strain_scan_reference_set":
            if len(snapshot.dependencies) != 3 or tuple(
                (role, ordinal) for role, ordinal, _ in snapshot.dependencies
            ) != (("interface", 0), ("reference_a", 0), ("reference_b", 0)):
                raise ValueError("Strain sample ReferenceEnergySet dependency roles are invalid.")
            if any(graph[dep_id]["kind"] != "energetic_reference" for _role, _ordinal, dep_id in snapshot.dependencies[1:]):
                raise ValueError("Strain sample reference dependency is not geometry node.")
            ref_geometry = tuple(
                decode_reference_snapshot(_snapshot_from_row(graph[dep_id]))
                for _role, _ordinal, dep_id in snapshot.dependencies[1:]
            )
            reference_node = StoredSnapshot(
                kind="reference_energy_set", codec_version=snapshot.codec_version,
                scientific_id=None, payload=snapshot.payload,
                dependencies=tuple(("interface" if role == "interface" else "reference_a" if ordinal == 0 else "reference_b", ordinal, dep_id)
                                   for role, ordinal, dep_id in snapshot.dependencies),
            )
            value = decode_reference_energy_set(reference_node, dependencies[0], ref_geometry)
        elif snapshot.kind == "interfacial_energy_result":
            if len(snapshot.dependencies) != 2 or tuple(
                (role, ordinal) for role, ordinal, _ in snapshot.dependencies
            ) != (("energy", 0), ("references", 0)):
                raise ValueError("InterfacialEnergyResult dependencies are invalid.")
            value = decode_interfacial_energy_result(snapshot, dependencies[0], dependencies[1])
        elif snapshot.kind == "strain_partition_scan":
            edge_values = []
            for role, ordinal, dep_id in snapshot.dependencies:
                if role == "sample_raw_energy":
                    row_energy = graph.get(dep_id)
                    if not isinstance(row_energy, Mapping) or row_energy.get("kind") != "strain_scan_raw_energy":
                        raise ValueError("Strain scan raw-energy edge points to the wrong snapshot kind.")
                    edge_values.append(decode_node(dep_id))
                else:
                    edge_values.append(decode_node(dep_id))
            value = decode_strain_partition_scan(snapshot, tuple(edge_values))
        elif snapshot.kind == "registry_search_result":
            value = decode_registry_search_result(snapshot, dependencies)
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
