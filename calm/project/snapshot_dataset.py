"""Explicit populations of detached scientific snapshots."""

from dataclasses import dataclass, replace
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping

from calm.interface.energy.standalone import InterfacialEnergyResult
from calm.interface.model import Interface
from calm.interface.refinement.relaxation import EnergyResult, RelaxationResult
from calm.project.learning_projection import assign_learning_splits, project_learning, validate_projection_settings
from calm.project.storage.store import CODEC_VERSION, QUERY_KIND, SELECTION_KIND, StoredSnapshot
from calm.serialization.json import canonical_json
from calm.project.dataset_settings import DatasetSettings
from calm.types import DatasetValidationIssue, LearningSample, ValidationReport

PROJECTION = "calm.dataset_projection.v1"
_SOURCE_TYPES = {
    "calm.interface.v1": (Interface, RelaxationResult),
    "calm.raw_energy.v1": (EnergyResult,),
    "calm.thermodynamic.v1": (InterfacialEnergyResult,),
    "calm.interface_learning.v1": (LearningSample,),
}


def check_settings(settings: DatasetSettings) -> None:
    if not isinstance(settings, DatasetSettings):
        raise TypeError("settings must be DatasetSettings.")
    settings.validate()
    if settings.is_learning_dataset:
        validate_projection_settings(settings)


def check_source(settings: DatasetSettings, source: Any) -> None:
    if settings.is_learning_dataset and isinstance(source, (EnergyResult, InterfacialEnergyResult)):
        raise TypeError("An explicit LearningSample is required: the energy result has no typed relaxation join.")
    if not isinstance(source, _SOURCE_TYPES[settings.schema]) or (
        isinstance(source, RelaxationResult) and source.converged
    ):
        raise TypeError(f"Unsupported dataset source {type(source).__name__} for {settings.schema}.")


def _calculator_id(evidence: Mapping[str, Any]) -> str | None:
    uid = evidence.get("calculator_uid")
    return uid if evidence.get("status") == "identified" and isinstance(uid, str) and uid else None


def _project_source(source: Any) -> tuple[dict[str, Any], str | None]:
    failed = isinstance(source, RelaxationResult)
    thermo = source if isinstance(source, InterfacialEnergyResult) else None
    raw = thermo.energy if thermo is not None else source if isinstance(source, EnergyResult) else None
    interface = None if failed else raw.interface if raw is not None else source
    row: dict[str, Any] = {"status": source.status if failed else "completed"}
    calculator = None
    limitation = None
    if interface is not None:
        candidate = interface.candidate
        row.update({
            "interface.scientific_id": interface.scientific_id, "interface.stage": interface.stage,
            "interface.formula": interface.formula, "interface.n_atoms": interface.n_atoms,
            "interface.area_A2": interface.area_A2, "interface.alpha": interface.alpha,
            # Candidate-built snapshots have two contacts, not external vacuum.
            "interface.gap_A": interface.gap, "interface.vacuum_A": 0.0,
            "lineage.prototype": candidate.prototype_group_key, "lineage.candidate": candidate.scientific_id,
            "lineage.occurrence": candidate.occurrence_id, "lineage.interface": interface.scientific_id,
            "lineage.material_a": interface.surface_a.material.scientific_id,
            "lineage.material_b": interface.surface_b.material.scientific_id,
        })
        if interface.stage == "relaxed":
            calculator = interface.history[-1].get("calculator_uid")
            if not calculator:
                limitation = "Relaxed Interface history lacks a calculator identity."
    row.update({"relaxation.converged": source.converged if failed else None,
                "relaxation.n_steps": source.n_steps if failed else None,
                "relaxation.max_force_eV_per_A": source.max_force_eV_per_A if failed else None})
    if failed:
        calculator = _calculator_id(source.calculator_evidence)
        if calculator is None:
            limitation = "RelaxationResult lacks an identified calculator."
        row["failure_reason"] = source.termination_reason
    if raw is not None:
        calculator = _calculator_id(raw.calculator_evidence)
        row.update({"raw_energy.total_energy_eV": raw.total_energy_eV, "raw_energy.calculator_id": calculator})
        if calculator is None:
            limitation = "EnergyResult lacks an identified calculator."
    if thermo is not None:
        row.update({
            "thermodynamic.quantity": thermo.quantity, "thermodynamic.formula": thermo.convention.formula,
            "thermodynamic.normalization_area_A2": thermo.normalization_area_A2,
            "thermodynamic.n_interfaces": thermo.n_interfaces, "thermodynamic.denominator_A2": thermo.denominator_A2,
            "thermodynamic.value_eV_per_A2": thermo.value_eV_per_A2,
            "thermodynamic.value_J_per_m2": thermo.value_J_per_m2,
            "thermodynamic.reference_origin": thermo.references.origin,
        })
        if thermo.references.origin == "manual_reference_settings":
            row["thermodynamic.independent_energy_verification"] = False
    row["lineage.calculator"] = calculator
    return row, limitation


@dataclass(frozen=True)
class Dataset:
    """An immutable, ordered dataset with no live project or calculator binding.

    selection_id identifies the frozen input selection before dataset policies
    were applied. It is None for directly supplied sources.
    """

    name: str
    settings: DatasetSettings
    members: tuple[Any, ...]
    declared_count: int
    content_id: str
    _rows: tuple[Mapping[str, Any], ...]
    _validation: ValidationReport
    _ml_validation: ValidationReport | None = None
    _source_graph: tuple[tuple[Any, ...], ...] = ()
    selection_id: str | None = None
    _selection_evidence: str | None = None

    def to_rows(self) -> tuple[dict[str, Any], ...]:
        """Return detached scalar projections of the retained population."""
        return tuple(_copy_mappings(row, dict) for row in self._rows)

    def validate(self) -> ValidationReport:
        """Return the validation of the exact detached source graph."""
        return self._validation

    def validate_ml(self) -> ValidationReport:
        """Check whether this learning population is ready for its declared splits."""
        if self._ml_validation is None:
            raise NotImplementedError("ML readiness is only supported for learning datasets.")
        return self._ml_validation

    def export(self, path: str | Path, *, include_structures: bool = False,
               structure_format: str = "extxyz") -> None:
        """Export a validated dataset to a new directory, optionally with ASE geometries.

        An existing destination is never replaced. The manifest carries the
        scientific provenance; extxyz files carry only the realized geometry.
        """
        from calm.project.snapshot_dataset_export import export_dataset

        export_dataset(self, path, include_structures=include_structures, structure_format=structure_format)


def _copy_mappings(value, factory):
    if isinstance(value, Mapping):
        return factory({key: _copy_mappings(item, factory) for key, item in value.items()})
    return value


def declaration(
    name: str, settings: DatasetSettings, source_ids: tuple[str, ...], *,
    selection_id: str | None = None,
) -> StoredSnapshot:
    selection = () if selection_id is None else (("selection", 0, selection_id),)
    return StoredSnapshot(kind="dataset_declaration", codec_version=CODEC_VERSION, scientific_id=None, payload={
        "name": name, "settings": settings.to_dict(), "projection_version": PROJECTION,
        "declared_count": len(source_ids),
    }, dependencies=selection + tuple(("source", i, cid) for i, cid in enumerate(source_ids)))


def decode_dataset(snapshot: StoredSnapshot, sources: tuple[Any, ...], content_id: str, graph: Mapping[str, Any]) -> Dataset:
    payload = snapshot.payload
    source_edges = snapshot.dependencies
    selection_id = None
    selection_evidence = None
    if source_edges and source_edges[0][:2] == ("selection", 0):
        selection_id = source_edges[0][2]
        source_edges = source_edges[1:]
        node = graph.get(selection_id)
        if not isinstance(node, Mapping) or node.get("kind") != SELECTION_KIND:
            raise ValueError("Dataset requires a frozen selection snapshot.")
        from calm.project.storage.selections import decode_membership

        population = decode_membership(node["payload"], tuple(node["dependencies"]))
        if population.members != tuple(cid for _, _, cid in source_edges):
            raise ValueError("Dataset sources disagree with the frozen selection membership.")
        evidence = {selection_id: node["payload"]}
        if population.query_id is not None:
            query = graph.get(population.query_id)
            if not isinstance(query, Mapping) or query["kind"] != QUERY_KIND:
                raise ValueError("Missing originating selection query.")
            evidence[population.query_id] = query["payload"]
        selection_evidence = canonical_json(evidence)
    if (snapshot.codec_version != CODEC_VERSION or snapshot.scientific_id is not None
            or set(payload) != {"name", "settings", "projection_version", "declared_count"}
            or payload["projection_version"] != PROJECTION
            or type(payload["declared_count"]) is not int or payload["declared_count"] != len(sources)
            or tuple(edge[:2] for edge in source_edges) != tuple(("source", i) for i in range(len(sources)))):
        raise ValueError("Invalid dataset declaration or ordered source dependencies.")
    from calm.project.storage.store import _validate_name

    name = _validate_name(payload["name"])
    settings = DatasetSettings(**payload["settings"])
    check_settings(settings)
    seen = set()
    raw_lineages = {}
    members, rows, issues = [], [], []
    signature = None
    valid = 0
    for index, (source, (_, _, cid)) in enumerate(zip(sources, source_edges, strict=True)):
        check_source(settings, source)
        duplicate = cid in seen
        if isinstance(source, LearningSample):
            edges = graph[cid]["dependencies"]
            raw = source.raw_energy
            raw_key = (raw.interface.scientific_id, _calculator_id(raw.calculator_evidence),
                       raw.settings.mode, raw.total_energy_eV)
            joined = tuple(edge for edge in edges if edge[0] != "raw_energy")
            if raw_key in raw_lineages:
                if raw_lineages[raw_key] != joined:
                    raise ValueError(f"Conflicting joined evidence for raw-energy lineage at index {index}.")
                duplicate = True
            else:
                raw_lineages[raw_key] = joined
        if duplicate:
            if settings.duplicate_policy == "error":
                raise ValueError(f"Duplicate dataset source at index {index}: {cid}")
            issues.append(DatasetValidationIssue("duplicate_skipped", "Duplicate source skipped.", cid, index, "warning"))
            continue
        seen.add(cid)
        failed = isinstance(source, RelaxationResult)
        if failed:
            if settings.failure_policy == "error":
                raise ValueError(f"Nonconverged dataset source at index {index}: {cid}")
            included = settings.failure_policy == "include"
            issues.append(DatasetValidationIssue("failure_included" if included else "failure_excluded",
                source.termination_reason, cid, index, "warning"))
            if not included:
                continue
        terminal = (source.thermodynamic or source.raw_energy) if isinstance(source, LearningSample) else source
        if isinstance(terminal, InterfacialEnergyResult):
            current = (terminal.quantity, terminal.convention.formula, terminal.convention.area_source,
                       terminal.n_interfaces, terminal.references.origin,
                       _calculator_id(terminal.energy.calculator_evidence),
                       tuple(type(ref) for ref in terminal.references.references))
            if signature is not None and signature != current:
                raise ValueError("Incompatible thermodynamic quantities, conventions, or reference modes.")
            signature = current
        row, limitation = _project_source(terminal)
        if isinstance(source, LearningSample):
            for field in project_learning(source, row, settings, graph[cid]["dependencies"]):
                issues.append(DatasetValidationIssue("optional_value_missing",
                    f"Optional learning value {field!r} is unavailable.", cid, index, "warning"))
        if limitation:
            if settings.require_complete_provenance:
                raise ValueError(f"Incomplete dataset provenance at index {index}: {limitation}")
            issues.append(DatasetValidationIssue("incomplete_provenance", limitation, cid, index, "warning"))
        rows.append({"source_content_id": cid, "source_index": index, **row})
        members.append(source)
        valid += not failed and limitation is None
    fields = tuple(dict.fromkeys(key for row in rows for key in row))
    # Failure-only interface populations still expose their unavailable completed values.
    if settings.schema == "calm.interface.v1":
        fields = tuple(dict.fromkeys((*fields, *(f"interface.{key}" for key in (
            "scientific_id", "stage", "formula", "n_atoms", "area_A2", "alpha", "gap_A", "vacuum_A")))))
    ml_report = None
    if settings.is_learning_dataset:
        errors, split_counts, group_counts = assign_learning_splits(rows, settings)
        fields = tuple(dict.fromkeys((*fields, "group_by", "group_id", "split", "split_provenance",
                                     "split_threshold_ratios")))
    else:
        split_counts = group_counts = None
    report = ValidationReport(
        valid=True, errors=(), warnings=tuple(issue.message for issue in issues),
        n_requested=len(sources), n_included=len(members),
        n_excluded=sum(issue.code == "failure_excluded" for issue in issues),
        n_duplicates=sum(issue.code == "duplicate_skipped" for issue in issues),
        content_fingerprint=content_id, split_counts=split_counts, group_counts=group_counts,
        n_valid=valid, issues=tuple(issues),
    )
    if settings.is_learning_dataset:
        ml_report = replace(report, valid=not errors, errors=errors)
    source_graph = tuple((cid, node["kind"], node["scientific_id"], tuple(node["dependencies"]))
                         for cid, node in sorted(graph.items()) if cid != content_id)
    return Dataset(name, settings, tuple(members), len(sources), content_id,
                   tuple(_copy_mappings({key: row.get(key) for key in fields}, MappingProxyType) for row in rows),
                   report, ml_report, source_graph, selection_id=selection_id, _selection_evidence=selection_evidence)
