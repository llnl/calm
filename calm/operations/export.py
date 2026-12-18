"""Optional portable output for structures, plot figures and tabular values."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from contextlib import contextmanager, ExitStack
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from calm.operations.files import checksum, staged_files
from calm.operations.reporting import current, reported
from calm.serialization.json import json_native


def _surface_evidence(surface):
    return dict(
        scientific_id=surface.scientific_id,
        material_id=surface.material.scientific_id,
        miller=surface.miller,
        termination_top=surface.termination_top,
        termination_bottom=surface.termination_bottom,
        termination_shift=surface.termination_shift,
        layers=surface.layers,
        construction=surface._construction_evidence(),
    )


def _poscar(value, output, *, describe):
    from ase.io import write
    from calm.structure.io import _ordered_poscar, _prepare_atoms_for_write
    from calm.structure.validation import validate_atoms

    if not callable(getattr(value, "to_ase", None)):
        raise TypeError(
            "Export a Material, Surface or built Interface. Build candidates explicitly."
        )
    atoms = value.to_ase()
    validate_atoms(atoms, context="POSCAR export")
    if describe:
        sorted_atoms, order = _ordered_poscar(atoms)
    else:
        sorted_atoms = _prepare_atoms_for_write(atoms, format="vasp")
    write(output, sorted_atoms, format="vasp", sort=False, parallel=False)
    if not describe:
        return dict(
            format="POSCAR",
            scientific_id=value.scientific_id,
            occurrence_id=getattr(
                getattr(value, "candidate", None), "occurrence_id", None
            ),
        )
    item = dict(
        format="POSCAR",
        source_type=type(value).__name__,
        scientific_id=value.scientific_id,
        output_to_source=order,
        species=sorted_atoms.get_chemical_symbols(),
        pbc=atoms.pbc.tolist(),
        units={"cell": "Å", "positions": "Å"},
    )
    if hasattr(value, "candidate"):
        candidate = value.candidate
        item.update(
            settings=value.settings.to_dict(),
            stage=value.stage,
            occurrence_id=candidate.occurrence_id,
            candidate_id=candidate.scientific_id,
            surface_a=_surface_evidence(candidate._surface_a),
            surface_b=_surface_evidence(candidate._surface_b),
            supercell_a=candidate.supercell_a.tolist(),
            supercell_b=candidate.supercell_b.tolist(),
        )
    elif hasattr(value, "miller"):
        item.update(_surface_evidence(value))
    else:
        item["state"] = value.state
    return item


def _cell(value):
    value = json_native(value)
    return (
        json.dumps(value, ensure_ascii=False)
        if isinstance(value, (list, dict))
        else value
    )


def _table(value, output):
    tabular = callable(getattr(value, "to_rows", None))
    source = value.to_rows() if tabular else value
    if tabular:
        source = tuple(source)
        columns = tuple(dict.fromkeys(k for row in source for k in row))
    if isinstance(source, Mapping):
        raise TypeError("CSV export requires a sequence of records.")
    with output.open("w", encoding="utf-8", newline="") as stream:
        writer = None
        for index, row in enumerate(source):
            if (
                not isinstance(row, Mapping)
                or not row
                or any(not isinstance(k, str) for k in row)
            ):
                raise TypeError(
                    "CSV rows must be nonempty mappings with string column names."
                )
            if writer is None:
                if not tabular:
                    columns = tuple(row)
                writer = csv.DictWriter(stream, fieldnames=columns)
                writer.writeheader()
            if not tabular and row.keys() != set(columns):
                raise ValueError(f"CSV row {index} has different columns.")
            writer.writerow({k: _cell(v) for k, v in row.items()})
        if writer is None:
            raise ValueError("A CSV requires at least one row.")
    return dict(format="csv", columns=columns, rows=index + 1)


def _figure(value, output):
    fmt = output.suffix[1:].lower()
    if fmt not in value.canvas.get_supported_filetypes():
        raise ValueError(
            "Choose a supported plot file extension such as .png, .svg or .pdf."
        )
    value.savefig(output, format=fmt)
    return dict(
        format=fmt,
        axes=[
            dict(title=ax.get_title(), x=ax.get_xlabel(), y=ax.get_ylabel())
            for ax in value.axes
        ],
    )


@contextmanager
def _companion(path):
    """Stream indented JSON or YAML 1.2 flow records in input order."""
    yaml = path.suffix == ".yaml"
    with path.open("w", encoding="utf-8") as stream:
        if yaml:
            stream.write('---\nschema: "calm.export.v1"\nmembers:\n')
        else:
            stream.write('{\n  "schema": "calm.export.v1",\n  "members": [\n')
            encoder = json.JSONEncoder(indent=2, ensure_ascii=False, allow_nan=False)
        first = True

        def append(record):
            nonlocal first
            member = json_native(record)
            if yaml:
                stream.write("  - ")
                json.dump(member, stream, ensure_ascii=False, allow_nan=False)
                stream.write("\n")
                return

            stream.write("    " if first else ",\n    ")
            # The encoder starts at depth zero. Nest each member two levels in.
            for chunk in encoder.iterencode(member):
                stream.write(chunk.replace("\n", "\n    "))
            first = False

        yield append
        if not yaml:
            stream.write("\n  ]\n}\n")


@reported
def export(
    value: Any,
    path: str | Path,
    *,
    metadata: str | None = None,
    per_member: bool = False,
    track_in: Any = None,
) -> tuple[Path, ...]:
    """Write a POSCAR, ordered batch, figure or CSV and return all absolute paths.

    Use an explicit file for one Material, Surface, Interface, Matplotlib figure
    or CSV table. An ordered sequence of structures uses a directory. Existing
    files raise FileExistsError. Choose metadata="json" or "yaml" to include
    one companion, or set per_member=True for separate batch companions.
    POSCAR companions include the output-to-source atom order and each
    source slab's construction evidence. The exported cell is unchanged.
    All data files are published before their companions. After interruption,
    check every requested path and checksum or retry in a fresh directory.
    Pass an open writable project as track_in to save lightweight history.
    The default has no project interaction. Input objects stay unchanged.
    """
    if metadata not in (None, "json", "yaml"):
        raise ValueError("Use metadata='json', 'yaml' or None.")
    if type(per_member) is not bool:
        raise TypeError("per_member must be a boolean.")
    if track_in is not None:
        from calm.project.snapshot_project import SnapshotProject

        if not isinstance(track_in, SnapshotProject):
            raise TypeError("track_in must be an open writable project.")
        track_in._store.ensure_writable()
    path = Path(path).expanduser().absolute()
    if not path.name or path.name == "..":
        raise ValueError("Choose an explicit file or batch directory.")
    figure = callable(getattr(value, "savefig", None))
    table = not figure and path.suffix.lower() == ".csv"
    batch = not (figure or table or hasattr(value, "to_ase"))
    if batch and (
        not isinstance(value, Sequence)
        or isinstance(value, (str, bytes))
        or not len(value)
    ):
        raise TypeError("A structure batch must be a nonempty ordered sequence.")
    if per_member and (metadata is None or not batch):
        raise ValueError("per_member requires a structure batch and a metadata format.")
    directory = path if batch else path.parent
    started = datetime.now(timezone.utc).isoformat()
    records = []
    companions = []
    sources = []
    outputs = []
    report = current("export")
    with staged_files(directory) as (stage, publish, confirm):
        with ExitStack() as stack:
            append = None
            for index, obj in enumerate(value if batch else (value,)):
                if report is not None and index:
                    report.checkpoint("Export · {} structures staged", index)
                name = f"{index:06d}.POSCAR" if batch else path.name
                target = stage(name)
                outputs.append(directory / name)
                if figure:
                    entry = _figure(obj, target)
                elif table:
                    entry = _table(obj, target)
                else:
                    entry = _poscar(obj, target, describe=metadata is not None)
                    if track_in is not None:
                        sources.append(obj)
                if metadata is None and track_in is None:
                    continue
                record = dict(
                    index=index,
                    path=name,
                    sha256=checksum(target),
                    bytes=target.stat().st_size,
                    **entry,
                )
                if track_in is not None:
                    records.append(
                        {
                            key: record[key]
                            for key in (
                                "index",
                                "path",
                                "sha256",
                                "bytes",
                                "format",
                                "scientific_id",
                                "occurrence_id",
                            )
                            if key in record
                        }
                    )
                if metadata is not None:
                    if per_member:
                        companion = stage(f"{name}.{metadata}", companion=True)
                        companions.append(companion)
                        with _companion(companion) as write:
                            write(record)
                    else:
                        if append is None:
                            base = "metadata" if batch else name
                            companion = stage(f"{base}.{metadata}", companion=True)
                            companions.append(companion)
                            append = stack.enter_context(_companion(companion))
                        append(record)
        if report is not None:
            report.phase("Publishing staged files")
        publish()
        if track_in is not None:
            from calm.project.export_history import record_export

            documents = [
                dict(path=item.name, sha256=checksum(item)) for item in companions
            ]
            record_export(
                track_in, started, directory, records, documents, sources, confirm
            )
        return (*outputs, *(directory / item.name for item in companions))
