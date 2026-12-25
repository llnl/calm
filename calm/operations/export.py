"""Optional portable output for structures, plot figures and tabular values."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from contextlib import contextmanager, ExitStack
import csv
from datetime import datetime, timezone
import json
import re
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
    return _poscar_metadata(value, atoms, sorted_atoms, order)


def _poscar_metadata(value, atoms, sorted_atoms, order):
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


def read_export_metadata(path: str | Path) -> dict[str, Any]:
    """Read a CALM JSON or YAML companion. Reading alone does not verify the files."""
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".yaml":
        lines = text.splitlines()
        if (lines[:3] != ["---", 'schema: "calm.export.v1"', "members:"]
                or any(not line.startswith("  - ") for line in lines[3:])):
            raise ValueError("Expected a CALM YAML export companion.")
        document = {"schema": "calm.export.v1", "members": [json.loads(line[4:]) for line in lines[3:]]}
    else:
        document = json.loads(text)
    if (not isinstance(document, dict) or document.get("schema") != "calm.export.v1"
            or not isinstance(document.get("members"), list)
            or not all(isinstance(item, dict) for item in document["members"])):
        raise ValueError("Invalid CALM export companion.")
    return document


def verify_export(path: str | Path, *, source: Any) -> bool:
    """Verify POSCAR exports against their exact sources.

    Parameters
    ----------
    path : str or Path
        POSCAR with an adjacent companion, or numbered batch directory with
        shared or per-member companions in JSON or YAML.
    source : structure or sequence of structures
        Original structure for one POSCAR, or the original nonempty ordered
        sequence for a batch. Include repeated occurrences at their positions.

    Returns
    -------
    bool
        True after checking file bytes, identity, atom permutation, cell and
        Cartesian positions (absolute tolerance 1e-10 Å). Check Selective
        Dynamics constraints separately.

    Raises
    ------
    FileNotFoundError
        The single POSCAR companion is missing.
    ValueError
        Verification found a mismatch. A batch mismatch reports the member
        index and path.
    """
    path = Path(path)
    if path.is_dir():
        return _verify_batch(path, source)
    companions = [p for p in (Path(f"{path}.json"), Path(f"{path}.yaml")) if p.is_file()]
    if not companions:
        raise FileNotFoundError(f"Export {path} with metadata='json' or metadata='yaml' for verification.")
    if len(companions) != 1:
        raise ValueError("Ambiguous POSCAR companions. Supply a single JSON or YAML companion.")
    members = read_export_metadata(companions[0])["members"]
    if len(members) != 1 or members[0].get("path") != path.name:
        raise ValueError("Expected a single POSCAR record with the matching file name.")
    try:
        return _verify_poscar(path, source, members[0])
    except ValueError as exc:
        raise ValueError(f"POSCAR index 0 at {path}: {exc}") from exc


def _verify_batch(directory, sources):
    if not isinstance(sources, Sequence) or isinstance(sources, (str, bytes)) or not sources:
        raise TypeError("A structure batch must be a nonempty ordered sequence.")
    shared = [directory / f"metadata.{ext}" for ext in ("json", "yaml")
              if (directory / f"metadata.{ext}").is_file()]
    if len(shared) > 1:
        raise ValueError(f"Ambiguous batch companions at index 0 in {directory}.")
    try:
        members = read_export_metadata(shared[0])["members"] if shared else None
    except (ValueError, OSError) as exc:
        raise ValueError(f"Invalid batch companion at {shared[0]}: {exc}") from exc
    indexed = {p.name for p in directory.iterdir() if re.fullmatch(r"[0-9]+\.POSCAR(?:\.json|\.yaml)?", p.name)}
    suffix = None
    for index, source in enumerate(sources):
        path = directory / f"{index:06d}.POSCAR"
        try:
            if path.name not in indexed:
                raise FileNotFoundError("Missing POSCAR.")
            indexed.remove(path.name)
            adjacent = [ext for ext in ("json", "yaml") if f"{path.name}.{ext}" in indexed]
            if members is None:
                if len(adjacent) != 1 or suffix not in (None, adjacent[0]):
                    raise ValueError("Missing, mixed or ambiguous member companions.")
                suffix = adjacent[0]
                companion = f"{path.name}.{suffix}"
                indexed.remove(companion)
                records = read_export_metadata(directory / companion)["members"]
                if len(records) != 1:
                    raise ValueError("Expected exactly one member record.")
                item = records[0]
            else:
                if adjacent or index >= len(members):
                    raise ValueError("Ambiguous companions or missing member record.")
                item = members[index]
            if type(item.get("index")) is not int or item["index"] != index or item.get("path") != path.name:
                raise ValueError("Wrong member index or path.")
            _verify_poscar(path, source, item)
        except (ValueError, OSError) as exc:
            raise ValueError(f"Batch index {index} at {path}: {exc}") from exc
    if indexed:
        extra = min(indexed)
        raise ValueError(f"Extra batch index {int(extra.split('.')[0])} at {directory / extra}")
    if members is not None and len(members) > len(sources):
        raise ValueError(f"Extra batch index {len(sources)} in {shared[0]}")
    return True


def _verify_poscar(path, source, item):
    import numpy as np
    from ase.io import read
    from calm.structure.io import _ordered_poscar

    if item.get("sha256") != checksum(path) or item.get("bytes") != path.stat().st_size:
        raise ValueError("POSCAR checksum or byte count differs from its companion.")
    atoms = source.to_ase()
    ordered, permutation = _ordered_poscar(atoms)
    expected = json_native(_poscar_metadata(source, atoms, ordered, permutation))
    order = item.get("output_to_source")
    if type(order) is not list or any(type(index) is not int for index in order):
        raise ValueError("Expected output_to_source to be a list of integer site indices.")
    for field, value in expected.items():
        if field not in item or item[field] != value:
            if field in ("scientific_id", "occurrence_id"):
                raise ValueError("The companion identifies a different geometry or search occurrence.")
            if field == "output_to_source":
                raise ValueError("Companion output_to_source differs from the expected site permutation.")
            raise ValueError(f"POSCAR companion differs from source at {field}.")
    actual = read(path, format="vasp", parallel=False, do_not_split_by_at_sign=True)
    if len(actual) != len(atoms) or actual.get_chemical_symbols() != expected["species"]:
        raise ValueError("POSCAR atom count or species order differs from source.")
    for field, observed, target in (("cell", actual.cell, ordered.cell),
                                    ("positions", actual.positions, ordered.positions)):
        if not np.allclose(observed, target, rtol=0, atol=1e-10):
            raise ValueError(f"POSCAR {field} differ from source.")
    return True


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
