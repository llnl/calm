"""Calculate project descriptors from stored geometry without loading scientific graphs."""

from __future__ import annotations

from functools import lru_cache
import json

from calm.structure import descriptors
from calm.structure.characterization import crystal_system_from_spacegroup

# Read only geometry and relevant fields, excluding large identity envelopes.
_CONTEXT = {
    "materials": (
        "structure",
        "state",
        "standardization.spacegroup_number",
        "standardization.international_symbol",
    ),
    "surfaces": (
        "structure",
        "miller.values",
        "termination_top",
        "termination_bottom",
        "termination_shift",
        "layers",
        "generation.thickness_A",
        "generation.total_vacuum_A",
    ),
    "structures": (
        "structure",
        "stage",
        "settings",
        "strain_state.E_A_rms",
        "strain_state.E_B_rms",
        "side_a_indices.values",
        "side_b_indices.values",
    ),
}


def _related(role: str, fields: str) -> str:
    return f"""(SELECT json_extract(f.payload,{fields}) FROM snapshot_edges e
        JOIN snapshots f ON e.dependency_id=f.content_id
        WHERE e.owner_id=s.content_id AND e.role='{role}' AND e.ordinal=0)"""


def arguments(family: str) -> str:
    paths = ",".join(f"'$.{key}'" for key in _CONTEXT[family])
    parts = [f"json_extract(s.payload,{paths})"]
    if family == "surfaces":
        parts.append(_related("material", "'$.structure.atomic_numbers.values'"))
    if family == "structures":
        for side in ("a", "b"):
            parts.append(
                _related(
                    "surface_" + side, "'$.termination_top','$.termination_bottom'"
                )
            )
    return ",".join(parts)


def expression(family: str) -> str:
    return f"calm_characterize('{family}',{arguments(family)})"


def scalar(family: str, key: str) -> str:
    """Read stored scalars directly for filtering, sorting and grouping."""
    if key == "n_atoms":
        return "json_array_length(s.payload,'$.structure.atomic_numbers.values')"
    if key == "reduced_formula":
        return (
            "calm_formula(json_extract(s.payload,'$.structure.atomic_numbers.values'))"
        )
    if family == "materials":
        number = "json_extract(s.payload,'$.standardization.spacegroup_number')"
        if key == "crystal_system":
            return f"calm_crystal_system({number})"
        if key == "spacegroup_number":
            return number
        if key == "spacegroup_symbol":
            return "json_extract(s.payload,'$.standardization.international_symbol')"
    if family == "structures":
        paths = {
            "gap_A": "settings.gap",
            "periodic_gap_A": "settings.periodic_gap",
            "alpha": "settings.alpha",
            "registry_u": "settings.translation[0]",
            "registry_v": "settings.translation[1]",
            "strain_a_rms": "strain_state.E_A_rms",
            "strain_b_rms": "strain_state.E_B_rms",
        }
        if key in paths:
            return f"json_extract(s.payload,'$.{paths[key]}')"
        if key in ("termination_b_top", "termination_a_bottom"):
            _, side, face = key.split("_")
            return _related("surface_" + side, f"'$.termination_{face}'")
    return f"json_extract({expression(family)},'$.{key}')"


def describe(family: str, data: str, *related: str) -> dict:
    from calm.project.storage.codecs import _bulk_structure_decode, _structure_decode

    geometry, *values = json.loads(data)
    if family == "materials":
        state, number, symbol = values
        return descriptors.material_data(
            _bulk_structure_decode(geometry),
            state,
            {"spacegroup_number": number, "international_symbol": symbol},
        )
    atoms = _structure_decode(geometry)
    if family == "surfaces":
        from ase import Atoms

        parent = Atoms(numbers=json.loads(related[0]))
        return descriptors.surface_data(atoms, parent, *values)
    stage, settings, a_rms, b_rms, a, b = values
    a_top, a_bottom = json.loads(related[0])
    b_top, b_bottom = json.loads(related[1])
    return descriptors.interface_data(
        atoms,
        stage,
        settings,
        {"E_A_rms": a_rms, "E_B_rms": b_rms},
        a,
        b,
        a_top,
        b_bottom,
        b_top,
        a_bottom,
    )


def register(db):
    # SELECT, WHERE and ORDER BY can request several descriptors of the same
    # input in succession. Keep at most the current row for this evaluation.
    @lru_cache(maxsize=1)
    def project(family, *args):
        row = describe(family, *args)
        return json.dumps(
            {key: row[key] for key in descriptors.FIELDS[family]}, allow_nan=False
        )

    db.create_function("calm_characterize", -1, project, deterministic=True)
    db.create_function(
        "calm_crystal_system", 1, crystal_system_from_spacegroup, deterministic=True
    )


def project_page(conn, family, details):
    if family not in _CONTEXT or not details:
        return
    marks = ",".join("?" for _ in details)
    for cid, *args in conn.exec_driver_sql(
        f"SELECT s.content_id,{arguments(family)} FROM snapshots s WHERE s.content_id IN ({marks})",
        tuple(details),
    ):
        row = describe(family, *args)
        # Preserve inventory formula (the parent for slabs) and kind. The
        # reduced formula in the projection describes the actual cell.
        for key in (
            *descriptors.FIELDS[family],
            "composition",
            "reduced_composition",
            "parent_composition",
            "parent_reduced_composition",
            "excess_composition",
            "composition_a",
            "composition_b",
            "contacts",
            "source_state",
            "definitions",
            "provenance",
            "frame",
            "reservoir_reason",
            "method_version",
            "units",
            "missing_reasons",
        ):
            if key in row:
                details[cid][key] = row[key]
