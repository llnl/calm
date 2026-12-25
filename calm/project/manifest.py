"""Stream checksummed project evidence and compare it with the local environment."""

from __future__ import annotations

from collections.abc import Mapping
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import zlib
from typing import Any

from calm.calculators.potential import Potential
from calm.calculators.spec import CalculatorSpec
from calm.operations.files import checksum, staged_files
from calm.operations.retention import software_versions, TrajectoryReference
from calm.project.scope import _effective
from calm.project.manifest_scope import diagnostic_ids, records
from calm.project.storage.store import (
    SCHEMA_ID,
    StoredSnapshot,
    _normalize,
    _strict_object,
)

_SCHEMA = "calm.manifest.v1"
_MEASUREMENTS = {
    "bulk_optimization_result",
    "relaxation_result",
    "energy_result",
    "strain_scan_raw_energy",
    "registry_search_result",
    "strain_partition_scan",
    "reference_energy_set",
}
_CREDENTIAL = re.compile(
    rb'(?:["?&\s]|^)(?:[a-z0-9_-]*?(?:password|authorization|api[-_]?key|token|secret(?:[-_]?access[-_]?key)?|private[-_]?key|credentials))["\s]*[:=]'
    rb'|://[^/"\s]+:[^/"\s]+@|-----BEGIN [ A-Z]*PRIVATE KEY-----|Bearer [a-z0-9._-]+',
    re.I,
)


def _open(path, mode):
    return (gzip.open if path.suffix == ".gz" else open)(path, mode)


def _line(record):
    data = (
        json.dumps(
            record, allow_nan=False, separators=(",", ":"), ensure_ascii=True
        ).encode()
        + b"\n"
    )
    if _CREDENTIAL.search(data):
        raise ValueError(
            "Possible credential in project evidence. Remove sensitive inputs before exporting."
        )
    return data


def write_manifest(conn, path, root, scope):
    path = path.expanduser().absolute()
    info = conn.exec_driver_sql("SELECT * FROM schema_info").one()
    if info.scope_digest != scope.digest or info.project_scope != scope.declaration:
        raise ValueError("Project scope changed during manifest export.")
    header = dict(
        record="manifest",
        schema=_SCHEMA,
        root=root,
        store=info.schema_id,
        writer_version=info.writer_version,
        scope=json.loads(scope.declaration),
        export_software=software_versions(),
    )
    digest = sha256()
    counts = Counter()
    with staged_files(path.parent) as (stage, publish, _):
        target = stage(path.name)
        with _open(target, "wb") as stream:
            data = _line(header)
            stream.write(data)
            digest.update(data)
            for item in records(conn, root):
                data = _line(item)
                digest.update(data)
                stream.write(data)
                counts[item["record"]] += 1
            stream.write(
                _line(dict(record="checksum", counts=counts, sha256=digest.hexdigest()))
            )
        publish()
    return path


def _read_manifest(path):
    """Validate records before using any external paths from the document."""
    digest = sha256()
    counts = Counter()
    seen = set()
    dependencies = set()
    checkpoints = set()
    runs = set()
    software = set()
    trajectories = set()
    exports = set()
    header = None
    missing = set()
    documented = set()
    with _open(path, "rb") as stream:
        for line in stream:
            row = json.loads(line, object_pairs_hook=_strict_object)
            kind = row.pop("record")
            if kind == "checksum":
                if (
                    not header
                    or stream.read(1)
                    or row != {"counts": dict(counts), "sha256": digest.hexdigest()}
                ):
                    raise ValueError("Manifest checksum or record count mismatch.")
                break
            digest.update(line)
            if header is None:
                if (
                    kind != "manifest"
                    or row["schema"] != _SCHEMA
                    or set(row)
                    != {
                        "store",
                        "scope",
                        "export_software",
                        "writer_version",
                        "schema",
                        "root",
                    }
                    or row["store"] != SCHEMA_ID
                    or not isinstance(row["export_software"], dict)
                    or not isinstance(row["scope"], dict)
                    or "potential" not in row["scope"]
                    or (
                        row["scope"]["potential"] is not None
                        and (
                            not isinstance(row["scope"].get("resources"), dict)
                            or not isinstance(row["scope"].get("effective"), dict)
                            or "family" not in row["scope"]["effective"]
                        )
                    )
                ):
                    raise ValueError("Unknown manifest format.")
                header = row
                continue
            counts[kind] += 1
            if kind == "snapshot":
                cid = row.pop("content_id")
                snapshot = StoredSnapshot(**row)
                if cid in seen or _normalize(snapshot)[2] != cid:
                    raise ValueError("Duplicate or invalid snapshot fingerprint.")
                seen.add(cid)
                dependencies.update(dep for _, _, dep in snapshot.dependencies)
                payload = snapshot.payload
                if snapshot.kind == "reference_energy_set" and payload.get("origin") == "manual_reference_settings":
                    from calm.interface.settings import EnergyConvention, ReferenceEnergySettings
                    from calm.project.storage._wire import _identity_decode

                    declared = _identity_decode(payload["manual_evidence"]["declared_settings"])
                    convention = payload["convention"]
                    ReferenceEnergySettings(**declared).validate_for(EnergyConvention(
                        convention["formula"], convention["n_interfaces"], area_source=convention["area_source"],
                    ))
                if (
                    snapshot.kind in _MEASUREMENTS
                    and payload.get("origin") != "manual_reference_settings"
                ):
                    evidence = payload.get("retained", {})
                    if not evidence.get("software"):
                        missing.add(cid)
                    else:
                        software.add(tuple(sorted(evidence["software"].items())))
                    ref = evidence.get("trajectory")
                    if ref:
                        trajectories.add(TrajectoryReference(**ref))
                if snapshot.kind == "operation_attempt":
                    if payload.get("software"):
                        documented.update(
                            dep
                            for role, _, dep in snapshot.dependencies
                            if role.startswith("output:")
                        )
                        software.add(tuple(sorted(payload["software"].items())))
                    if payload.get("operation") == "export":
                        for item in (*payload["files"], *payload["companions"]):
                            exports.add(
                                (
                                    str(Path(payload["directory"]) / item["path"]),
                                    item["sha256"],
                                )
                            )
            elif kind == "context":
                cid = row["content_id"]
                if (
                    cid in seen
                    or not header["root"]
                    or row["kind"]
                    not in (
                        "campaign_declaration",
                        "selection_snapshot",
                        "interface_search_result",
                    )
                ):
                    raise ValueError("Invalid manifest context.")
                seen.add(cid)
                dependencies.update(
                    member for member, _ in row["evidence"].get("members", ())
                )
            elif kind == "name":
                dependencies.add(row["content_id"])
            elif kind == "run":
                runs.add(row["run_id"])
                dependencies.add(row["campaign_id"])
            elif kind == "checkpoint":
                checkpoints.add(row["run_id"])
                proof = row["diagnostics"].get("proof")
                if (
                    row["status"] == "completed"
                    and isinstance(proof, dict)
                    and proof.get("software")
                    and row["output_content_id"]
                ):
                    software.add(tuple(sorted(proof["software"].items())))
                    documented.add(row["output_content_id"])
                dependencies.update(diagnostic_ids(row["diagnostics"]))
                for key in (
                    "input_declaration_id",
                    "input_content_id",
                    "output_content_id",
                ):
                    if row[key] is not None:
                        dependencies.add(row[key])
            else:
                raise ValueError("Unknown manifest record type.")
        else:
            raise ValueError("Missing manifest checksum.")
    if header["root"] is not None:
        dependencies.add(header["root"])
    if dependencies - seen or checkpoints - runs:
        raise ValueError("Manifest contains a missing dependency.")
    return (
        header,
        dict(counts),
        software,
        len(missing - documented),
        trajectories,
        exports,
    )


def _location(value, remap):
    path = Path(value).expanduser()
    for old, new in (remap or {}).items():
        if path.parent.absolute() == Path(old).expanduser().absolute():
            return Path(new).expanduser() / path.name
    return path


def _compare_locations(expected, actual, resources, remap):
    """Accept relocated files only for the corresponding recorded path field."""

    def match(old, new):
        if isinstance(old, list) and isinstance(new, list) and len(old) == len(new):
            return [match(a, b) for a, b in zip(old, new, strict=True)]
        if isinstance(old, str) and old in resources and isinstance(new, str):
            relocated = _location(old, remap)
            if (
                relocated != Path(old).expanduser()
                and Path(new).expanduser().absolute() == relocated.absolute()
            ):
                return old
        return new

    from calm.calculators.identity import _model_is_file

    # A file can move, but a provider alias or worker content address cannot
    # become a local path merely because it names a file in the new directory.
    if all(
        "worker" not in spec["options"]
        and _model_is_file(spec["family"], spec["model"], spec["options"])
        for spec in (expected, actual)
    ):
        actual["model"] = match(expected["model"], actual["model"])
    for key in (
        "files",
        "parameters_file",
        "model_path",
        "model_paths",
        "weights",
        "weights_path",
    ):
        if key in actual["options"]:
            actual["options"][key] = match(
                expected["options"].get(key), actual["options"][key]
            )


def verify_manifest(
    path: str | Path,
    *,
    potential: Potential | None = None,
    remap: Mapping | None = None,
) -> dict[str, Any]:
    """Verify a trusted local manifest against current software and resources.

    Supply a Potential for a calculator-backed study. Map exact old directories
    to new directories with remap. No provider is constructed. Returns status,
    record counts and per-item checks. A mismatch takes precedence over
    unverifiable evidence. A corrupt or truncated document raises ValueError.
    """
    if potential is not None and not isinstance(potential, Potential):
        raise TypeError("potential must be a CALM Potential.")
    try:
        header, counts, software, missing, trajectories, exports = _read_manifest(
            Path(path).expanduser()
        )
    except (
        KeyError,
        TypeError,
        AttributeError,
        EOFError,
        gzip.BadGzipFile,
        zlib.error,
    ) as exc:
        raise ValueError("Invalid or incomplete manifest.") from exc
    checks = []

    def check(item, expected, actual):
        status = (
            "unverifiable"
            if expected is None or actual is None
            else "match"
            if expected == actual
            else "mismatch"
        )
        checks.append(dict(item=item, status=status, expected=expected, actual=actual))

    local = software_versions()
    for key, version in local.items():
        check("export." + key, header["export_software"].get(key), version)
    for versions in sorted(software):
        recorded = dict(versions)
        for key, version in local.items():
            check("calculation." + key, recorded.get(key), version)
    if missing:
        check("missing calculation software", None, missing)
    scope = header["scope"]
    if scope["potential"] is not None:
        actual = (
            None
            if potential is None
            else _effective(CalculatorSpec.from_dict(potential.to_spec()))
        )
        expected = scope["effective"]
        resources = scope["resources"]
        if actual is not None and remap:
            _compare_locations(expected, actual, resources, remap)
        if expected["family"] == "ase":
            from calm.calculators.registry import _validate_ase_spec

            try:
                declared = scope["potential"]
                _validate_ase_spec(declared)
                if potential is not None and potential.family == "ase":
                    _validate_ase_spec(potential.to_spec())
            except ValueError:
                check("self-contained ASE settings", None, expected["model"])
                actual = None
        else:
            from calm.calculators.identity import _model_is_file, matching_resources

            recorded = {"spec": expected, "resource_sha256": resources}
            if not matching_resources(recorded, recorded):
                check("model resource identity", None, expected["model"])
                # Older manifests may have hashed an incidental namesake in the CWD.
                if expected["family"] != "lammps" and not _model_is_file(
                    expected["family"], expected["model"], expected["options"]
                ):
                    resources = {k: v for k, v in resources.items() if k != expected["model"]}
        check("potential", expected, actual)
        for resource, digest in sorted(resources.items()):
            if "worker" in expected["options"]:
                # Worker resources are content addresses, never paths from a manifest.
                binding = getattr(potential, "_binding", None)
                target = getattr(binding, "checkpoint", None)
                from calm.calculators._worker import digest as worker_digest

                try:
                    observed = worker_digest(target) if target is not None else None
                except (OSError, ValueError):
                    observed = None
            else:
                observed = _file_digest(_location(resource, remap))
            check("resource " + resource, digest, observed)
    elif potential is not None:
        check("scope", "geometry", "potential")
    for ref in sorted(trajectories, key=lambda item: item.owner):
        check(
            "trajectory " + ref.path,
            ref.sha256,
            _file_digest(ref.location(remap=remap)),
        )
    for filename, digest in sorted(exports):
        check("export " + filename, digest, _file_digest(_location(filename, remap)))
    statuses = {item["status"] for item in checks}
    status = (
        "mismatch"
        if "mismatch" in statuses
        else "unverifiable"
        if "unverifiable" in statuses
        else "match"
    )
    return dict(status=status, root=header["root"], counts=counts, checks=checks)


def _file_digest(path):
    try:
        if path.is_file():
            return checksum(path)
    except OSError:
        pass
    return None
