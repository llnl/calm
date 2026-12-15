"""Closed, typed projection for snapshot learning samples."""

from math import isfinite
from types import MappingProxyType

from calm.project.domain.contracts.relaxation import validate_relaxation_result
from calm.project.storage.store import CODEC_VERSION, StoredSnapshot
from calm.types import LearningSample


_FIELDS = {
    **dict.fromkeys(("interface.scientific_id", "interface.stage", "interface.formula",
        "raw_energy.calculator_id", "thermodynamic.quantity", "thermodynamic.formula",
        "lineage.prototype", "lineage.candidate", "lineage.occurrence", "lineage.interface",
        "lineage.material_a", "lineage.material_b", "lineage.calculator", "lineage.relaxed_interface",
        "lineage.relaxation_result", "lineage.raw_energy_result", "lineage.thermodynamic_result",
        "lineage.terminal_source"), ("str", None)),
    **dict.fromkeys(("interface.n_atoms", "relaxation.n_steps", "thermodynamic.n_interfaces"),
                    ("int", "dimensionless")),
    **dict.fromkeys(("interface.area_A2", "thermodynamic.normalization_area_A2", "thermodynamic.denominator_A2"),
                    ("float", "angstrom^2")),
    **dict.fromkeys(("interface.gap_A", "interface.periodic_gap_A"), ("float", "angstrom")),
    "interface.alpha": ("float", "dimensionless"),
    "relaxation.converged": ("bool", None),
    "relaxation.max_force_eV_per_A": ("float", "eV/angstrom"),
    "raw_energy.total_energy_eV": ("float", "eV"),
    "thermodynamic.value_eV_per_A2": ("float", "eV/angstrom^2"),
    "thermodynamic.value_J_per_m2": ("float", "J/m^2"),
}


def validate_projection_settings(settings):
    for path in settings.group_by:
        if path not in _FIELDS:
            raise ValueError(f"Unknown learning grouping path {path!r}.")
    for field in (*settings.features, *settings.targets):
        if not isinstance(field.name, str) or not field.name or field.name != field.name.strip():
            raise ValueError("Learning field names must be exact nonempty strings.")
        if not isinstance(field.source, str) or field.source not in _FIELDS:
            raise ValueError(f"Unknown learning projection path {field.source!r}.")
        dtype, units = _FIELDS[field.source]
        if field.units is not None and field.units != units:
            raise ValueError(f"Incompatible units for {field.source!r}: expected {units!r}.")
        if not (field.dtype == dtype or (dtype, field.dtype) == ("int", "float")):
            raise ValueError(f"Incompatible dtype for {field.source!r}: expected {dtype!r}.")


def sample_snapshot(relaxation_id, raw_id, thermo_id):
    edges = [("relaxation", 0, relaxation_id), ("raw_energy", 0, raw_id)]
    if thermo_id is not None:
        edges.append(("thermodynamic", 0, thermo_id))
    return StoredSnapshot(kind="learning_sample", payload={}, dependencies=tuple(edges))


def decode_sample(snapshot, dependencies, graph):
    from calm.interface.energy.standalone import InterfacialEnergyResult
    from calm.interface.refinement.relaxation import EnergyResult, RelaxationResult

    roles = tuple(edge[:2] for edge in snapshot.dependencies)
    base = (("raw_energy", 0), ("relaxation", 0))
    if (snapshot.codec_version != CODEC_VERSION or snapshot.scientific_id is not None or snapshot.payload != {}
            or roles not in (base, (*base, ("thermodynamic", 0)))):
        raise ValueError("Invalid learning sample snapshot dependencies.")
    raw, relaxation, *optional = dependencies
    thermo = optional[0] if optional else None
    if not isinstance(raw, EnergyResult) or not isinstance(relaxation, RelaxationResult):
        raise TypeError("LearningSample requires a typed relaxation and raw energy.")
    if optional and not isinstance(thermo, InterfacialEnergyResult):
        raise TypeError("LearningSample thermodynamic evidence must be InterfacialEnergyResult.")
    if not relaxation.converged or relaxation.status != "completed" or relaxation.interface is None:
        raise ValueError("LearningSample requires a converged relaxation.")
    raw_id, relaxation_id = (edge[2] for edge in snapshot.dependencies[:2])
    raw_target = graph[raw_id]["dependencies"][0][2]
    terminal = graph[relaxation_id]["dependencies"][1][2]
    if raw_target != terminal:
        raise ValueError("LearningSample raw energy and relaxation must use the same exact Interface snapshot.")
    evidence = (relaxation.calculator_evidence, raw.calculator_evidence)
    uid = evidence[0].get("calculator_uid")
    if not isinstance(uid, str) or not uid or any(
        item.get("status") != "identified" or item.get("calculator_uid") != uid for item in evidence
    ):
        raise ValueError("LearningSample requires matching identified calculator provenance.")
    certificate = validate_relaxation_result(
        final_energy_eV=raw.total_energy_eV, n_steps=relaxation.n_steps, max_steps=relaxation.settings.steps,
        converged=relaxation.converged, max_atomic_force_eV_per_A=relaxation.max_force_eV_per_A,
        max_optimizer_residual=relaxation.optimizer_residual_eV_per_A,
        force_tolerance_eV_per_A=relaxation.settings.fmax,
    )
    history = relaxation.interface.history[-1]
    from calm.serialization.json import canonical_json

    if (not certificate["converged"] or history.get("max_force_eV_per_A") != relaxation.max_force_eV_per_A
            or history.get("optimizer_residual_eV_per_A") != relaxation.optimizer_residual_eV_per_A
            or canonical_json(history.get("settings")) != canonical_json(relaxation.settings.to_dict())):
        raise ValueError("LearningSample relaxation certificate disagrees with terminal convergence evidence.")
    if thermo is not None:
        thermo_id = snapshot.dependencies[2][2]
        if graph[thermo_id]["dependencies"][0] != ("energy", 0, raw_id):
            raise ValueError("LearningSample thermodynamic result must retain the exact selected raw energy.")
        if thermo.references.origin == "manual_reference_settings":
            raise ValueError("LearningSample requires independently verified thermodynamic provenance.")
    return LearningSample(relaxation, raw, thermo)


def project_learning(sample, row, settings, edges):
    """Materialize only declared columns, retaining diagnostics for optional values."""
    row.pop("interface.vacuum_A", None)
    ids = {role: cid for role, _, cid in edges}
    row.update({
        "interface.periodic_gap_A": sample.raw_energy.interface.periodic_gap,
        "relaxation.converged": sample.relaxation.converged,
        "relaxation.n_steps": sample.relaxation.n_steps,
        "relaxation.max_force_eV_per_A": sample.relaxation.max_force_eV_per_A,
        "lineage.relaxed_interface": row["lineage.interface"],
        "lineage.relaxation_result": ids["relaxation"],
        "lineage.raw_energy_result": ids["raw_energy"],
        "lineage.thermodynamic_result": ids.get("thermodynamic"),
        "lineage.terminal_source": ids.get("thermodynamic", ids["raw_energy"]),
    })
    for path in settings.group_by:
        if row.get(path) is None:
            raise ValueError(f"Missing required learning grouping value {path!r}.")
    missing = []

    def materialize(fields):
        values = []
        for field in fields:
            value = row.get(field.source)
            if value is None:
                if field.required:
                    raise ValueError(f"Missing required learning value {field.name!r} ({field.source}).")
                missing.append(field.name)
            elif field.dtype == "float":
                if type(value) not in (int, float) or not isfinite(value):
                    raise ValueError(f"Learning value {field.name!r} must be a finite number.")
                value = float(value)
            elif type(value) is not {"int": int, "bool": bool, "str": str}[field.dtype]:
                raise ValueError(f"Learning value {field.name!r} must be {field.dtype}.")
            values.append((field.name, value))
        return MappingProxyType(dict(values))

    row["features"] = materialize(settings.features)
    row["targets"] = materialize(settings.targets)
    return missing
