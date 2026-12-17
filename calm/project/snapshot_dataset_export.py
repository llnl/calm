"""Deterministic, detached snapshot dataset bundles."""

from __future__ import annotations

import ctypes
import errno
import hashlib
import json
import os
import sys
import uuid
from contextlib import ExitStack, contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from calm.interface.energy.standalone import InterfacialEnergyResult, StrainedBulkReference
from calm.interface.model import Interface
from calm.interface.refinement.relaxation import EnergyResult, RelaxationResult
from calm.project.dataset_contract import dataset_split_contract
from calm.project.snapshot_dataset import PROJECTION
from calm.serialization.json import canonical_json
from calm.types import LearningSample, ValidationReport

if TYPE_CHECKING:
    from calm.project.snapshot_dataset import Dataset


def _publish(parent_fd: int, temporary: str, destination: str) -> None:
    # Ordinary rename can replace an empty directory. Use the OS exclusive
    # operation or fail closed if it is unavailable (including on this FS).
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform == "darwin" and hasattr(libc, "renameatx_np"):
        rename = libc.renameatx_np
        flags = 0x00000004  # RENAME_EXCL
    elif sys.platform == "linux" and hasattr(libc, "renameat2"):
        rename = libc.renameat2
        flags = 1  # RENAME_NOREPLACE
    else:
        raise OSError(errno.ENOTSUP, "Atomic no-replace directory publication is unavailable", destination)
    rename.argtypes = (ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    rename.restype = ctypes.c_int
    if rename(parent_fd, os.fsencode(temporary), parent_fd, os.fsencode(destination), flags) != 0:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error), destination)


def _matches(fd: int, name, *, dir_fd=None, follow_symlinks=False) -> bool:
    try:
        entry = os.stat(name, dir_fd=dir_fd, follow_symlinks=follow_symlinks)
    except FileNotFoundError:
        return False
    return os.path.samestat(os.fstat(fd), entry)


def _remove_owned(parent_fd: int, name: str, fd: int, *, directory: bool = False) -> None:
    if _matches(fd, name, dir_fd=parent_fd):
        remove = os.rmdir if directory else os.unlink
        remove(name, dir_fd=parent_fd)


@contextmanager
def _stage(destination: Path):
    """Keep all writes and non-recursive cleanup relative to opened directories."""
    flags = os.O_RDONLY | os.O_DIRECTORY
    with ExitStack() as descriptors, ExitStack() as cleanup:
        parent_fd = os.open(destination.parent, flags)
        descriptors.callback(os.close, parent_fd)
        try:
            os.stat(destination.name, dir_fd=parent_fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise FileExistsError(errno.EEXIST, "Dataset destination already exists", destination)

        def directory(parent: int, name: str) -> int:
            os.mkdir(name, mode=0o700, dir_fd=parent)
            fd = os.open(name, flags | os.O_NOFOLLOW, dir_fd=parent)
            descriptors.callback(os.close, fd)
            cleanup.callback(_remove_owned, parent, name, fd, directory=True)
            return fd

        @contextmanager
        def output(parent: int, name: str):
            fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent)
            # Keep only the inode identity for cleanup, not one descriptor per file.
            identity = os.fstat(fd)

            def remove_file():
                try:
                    entry = os.stat(name, dir_fd=parent, follow_symlinks=False)
                except FileNotFoundError:
                    return
                if os.path.samestat(identity, entry):
                    os.unlink(name, dir_fd=parent)

            cleanup.callback(remove_file)
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
                yield stream

        temporary = f".{destination.name}.tmp-{uuid.uuid4().hex}"
        stage_fd = directory(parent_fd, temporary)
        yield stage_fd, directory, output
        if not _matches(parent_fd, destination.parent, follow_symlinks=True):
            raise OSError(errno.ESTALE, "Dataset destination parent changed during export", destination)
        if not _matches(stage_fd, temporary, dir_fd=parent_fd):
            raise OSError(errno.ESTALE, "Dataset staging directory changed during export", destination)
        _publish(parent_fd, temporary, destination.name)
        cleanup.pop_all()


def _sha256(parent: int, name: str) -> str:
    digest = hashlib.sha256()
    with os.fdopen(os.open(name, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=parent), "rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _validation_payload(report: ValidationReport) -> dict:
    return {"valid": report.valid, "errors": report.errors, "warnings": report.warnings,
            "n_requested": report.n_requested, "n_included": report.n_included,
            "n_excluded": report.n_excluded, "n_duplicates": report.n_duplicates,
            "content_fingerprint": report.content_fingerprint, "split_counts": report.split_counts,
            "group_counts": report.group_counts, "issues": [issue.to_dict() for issue in report.issues]}


def _provenance(member):
    relaxation = member.relaxation if isinstance(member, LearningSample) else member
    thermo = member.thermodynamic if isinstance(member, LearningSample) else member
    raw = member.raw_energy if isinstance(member, LearningSample) else (
        thermo.energy if isinstance(thermo, InterfacialEnergyResult) else member
    )
    interface = raw.interface if isinstance(raw, EnergyResult) else (
        relaxation.interface if isinstance(relaxation, RelaxationResult) else member
    )
    evidence = {"source_type": type(member).__name__}
    if isinstance(interface, Interface):
        evidence["interface"] = {
            "scientific_id": interface.scientific_id, "construction_settings": interface.settings.to_dict(),
            "surface_a_id": interface.surface_a.scientific_id, "surface_b_id": interface.surface_b.scientific_id,
            "relaxation_input_id": interface.history[-1].get("input_interface_id") if interface.stage == "relaxed" else None,
        }
        if interface.stage == "relaxed":
            evidence["interface"]["relaxation_history"] = tuple(
                entry for entry in interface.history if entry.get("operation") == "interface.relax"
            )
    if isinstance(relaxation, RelaxationResult):
        evidence["relaxation"] = {
            "input_interface_id": relaxation.input_interface.scientific_id,
            "terminal_interface_id": relaxation.terminal_interface.scientific_id,
            "settings": relaxation.settings.to_dict(), "calculator": relaxation.calculator_evidence,
            "converged": relaxation.converged, "termination_reason": relaxation.termination_reason,
            "optimizer_residual_eV_per_A": relaxation.optimizer_residual_eV_per_A,
        }
    if isinstance(raw, EnergyResult):
        evidence["raw_energy"] = {"settings": raw.settings.to_dict(), "calculator": raw.calculator_evidence}
    if isinstance(thermo, InterfacialEnergyResult):
        references = []
        for ref in thermo.references.references:
            values = {"side": ref.side, "total_energy_eV": ref.total_energy_eV,
                      "structure_fingerprint": ref.structure_fingerprint, "calculator": ref.calculator_evidence}
            if isinstance(ref, StrainedBulkReference):
                deformation = dict(ref.deformation_evidence)
                if "source_bulk_formula" in deformation:
                    # JSON object keys cannot retain exact atomic-number keys.
                    deformation["source_bulk_formula"] = sorted(deformation["source_bulk_formula"].items())
                values.update(energy_eV_per_formula_unit=ref.energy_eV_per_formula_unit,
                              n_formula_units=ref.n_formula_units, reference_formula_units=ref.reference_formula_units,
                              deformation_gradient_conventional=ref.deformation_gradient_conventional,
                              deformation_evidence=deformation)
            else:
                values.update(vacuum_padding_A=ref.vacuum_padding_A, cell_height_A=ref.cell_height_A,
                              relaxation_settings=ref.relaxation_settings, convergence=ref.convergence_evidence)
            references.append(values)
        evidence["thermodynamic"] = {
            "convention": thermo.convention.to_dict(), "numerator_eV": thermo.numerator_eV,
            "reference_origin": thermo.references.origin, "references": references,
            "manual_evidence": thermo.references.compatibility.get("manual_reference_evidence"),
            "target_relaxation": thermo.references.compatibility.get("target_relaxation"),
        }
    return interface, evidence


def export_dataset(dataset: Dataset, path: str | Path, *, include_structures: bool, structure_format: str) -> None:
    report = dataset.validate()
    report.raise_for_errors()
    ml_report = dataset.validate_ml() if dataset.settings.is_learning_dataset else None
    if ml_report is not None:
        ml_report.raise_for_errors()
    if not isinstance(include_structures, bool):
        raise TypeError("include_structures must be a bool.")
    if include_structures and structure_format != "extxyz":
        raise ValueError("Snapshot dataset structure export supports only extxyz.")
    with _stage(Path(path)) as (stage_fd, directory, output):
        rows = dataset.to_rows()
        files = {"manifest.json": (stage_fd, "manifest.json")}
        if include_structures:
            from ase.io import write

            structures_fd = directory(stage_fd, "structures")
        for index, (row, member) in enumerate(zip(rows, dataset.members, strict=True)):
            interface, row["provenance"] = _provenance(member)
            if include_structures:
                row["structure_file"] = None
                if isinstance(interface, Interface):
                    name = f"{index:06d}.xyz"
                    relative = f"structures/{name}"
                    with output(structures_fd, name) as stream:
                        write(stream, interface.to_ase(), format="extxyz", columns=["symbols", "positions"],
                              write_info=False, write_results=False)
                    row["structure_file"] = relative
                    files[relative] = (structures_fd, name)
                elif dataset.settings.is_learning_dataset or row["status"] == "completed":
                    raise ValueError(f"Dataset item {index} has no exportable structure.")
        settings = dataset.settings.to_dict()
        manifest = {
            "name": dataset.name, "declaration_content_id": dataset.content_id,
            "schema_version": dataset.settings.schema, "projection_version": PROJECTION, "settings": settings,
            "declared_count": dataset.declared_count, "items": rows,
            "source_graph": [{"content_id": cid, "kind": kind, "scientific_id": sid, "dependencies": edges}
                             for cid, kind, sid, edges in dataset._source_graph],
            "validation": _validation_payload(report),
            "ml_validation": None if ml_report is None else _validation_payload(ml_report),
            "split_contract": None if ml_report is None else dataset_split_contract(),
            "structure_format": structure_format if include_structures else None,
            "units": {"interface.area_A2": "angstrom^2", "interface.gap_A": "angstrom",
                      "interface.periodic_gap_A": "angstrom", "interface.vacuum_A": "angstrom",
                      "relaxation.max_force_eV_per_A": "eV/angstrom", "raw_energy.total_energy_eV": "eV",
                      "thermodynamic.normalization_area_A2": "angstrom^2", "thermodynamic.denominator_A2": "angstrom^2",
                      "thermodynamic.value_eV_per_A2": "eV/angstrom^2", "thermodynamic.value_J_per_m2": "J/m^2"},
        }
        if dataset._selection_evidence is not None:
            manifest["selection_id"] = dataset.selection_id
            evidence = json.loads(dataset._selection_evidence)
            for node in manifest["source_graph"]:
                if node["content_id"] in evidence:
                    node["definition"] = evidence[node["content_id"]]
        with output(stage_fd, "manifest.json") as stream:
            stream.write(canonical_json(manifest) + "\n")
        checksums = "".join(f"{_sha256(*files[relative])}  {relative}\n" for relative in sorted(files))
        with output(stage_fd, "checksums.sha256") as stream:
            stream.write(checksums)
