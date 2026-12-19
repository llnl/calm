"""Codec for the ordered energetic-reference geometry leaves of a snapshot graph."""

from __future__ import annotations

from typing import Any, Mapping

from calm.interface.energy.standalone import (
    ReferenceEnergySet,
    StrainedBulkReference,
    SurfaceReference,
    _structure_fingerprint,
)
from calm.project.storage._wire import (
    _array,
    _decode_array,
    _exact_positive_int,
    _finite_number,
    _identity_decode,
    _identity_encode,
    _structure_decode,
    _structure_encode,
    _tree_decode,
    _tree_encode,
)
from calm.project.storage.store import CODEC_VERSION, StoredSnapshot, _normalize


_REFERENCE_FIELDS = {
    "side", "kind", "total_energy_eV", "energy_eV_per_formula_unit",
    "n_formula_units", "reference_formula_units", "reduced_composition",
    "deformation_gradient_conventional", "deformation_evidence", "structure",
    "structure_fingerprint", "calculator_evidence", "vacuum_padding_A",
    "cell_height_A", "relaxation_settings", "convergence_evidence",
}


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
