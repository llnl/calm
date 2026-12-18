"""Typed values and ASE geometry in the v1 scientific snapshot wire format."""

from __future__ import annotations

from typing import Any, Mapping

import numpy as np
from ase import Atoms

from calm.serialization.json import json_native
from calm.structure import input_properties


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


def _exact_positive_int(value: Any, name: str) -> int:
    if type(value) is not int or value < 1:
        raise ValueError(f"{name} must be a positive integer.")
    return value


def _finite_number(value: Any, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not np.isfinite(value):
        raise ValueError(f"{name} must be a finite number.")
    return float(value)
