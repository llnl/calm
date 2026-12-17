"""Immutable shared inputs and deterministic, zero-based batch partitions."""

from __future__ import annotations

from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Iterable, Mapping
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from calm.calculators.potential import Potential
from calm.interface.settings import BuildSettings, EnergySettings, RelaxSettings
from calm.operations.files import staged_files
from calm.operations.retention import software_versions
from calm.project.manifest import _line
from calm.serialization.json import canonical_json
from calm.project.scope import ProjectScope
from calm.project.snapshot_project import SnapshotProject
from calm.project.storage import codecs
from calm.project.storage.store import StoredSnapshot, _normalize, _strict_object

FORMAT = "calm.batch.v1"
TYPES = {
    "build": (BuildSettings, ("interface_candidate",)),
    "evaluate_energy": (EnergySettings, ("interface",)),
    "relax_interface": (RelaxSettings, ("interface",)),
    "characterize": (None, ("material", "surface", "interface")),
}


def pack(data):
    return json.dumps(
        data, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def digest(data):
    return sha256(pack(data)).hexdigest()


@lru_cache(maxsize=1)
def runtime():
    """Fail closed on implementation changes, including editable checkouts."""
    import scipy
    import spglib

    root = Path(__file__).resolve().parents[2]
    files = {
        p.relative_to(root).as_posix(): sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*.py"))
    }
    return dict(
        **software_versions(),
        scipy=scipy.__version__,
        spglib=spglib.__version__,
        implementation=digest(files),
    )


def controls(operation, settings, potential, retention):
    if operation not in TYPES:
        raise ValueError(f"Choose an operation from {tuple(TYPES)}.")
    cls, _ = TYPES[operation]
    if cls is not None:
        if settings is None:
            settings = cls()
        if not isinstance(settings, cls):
            raise TypeError(f"Expected {cls.__name__} settings.")
        settings.validate()
    elif settings is not None:
        raise ValueError("characterize accepts no settings.")
    if operation in ("evaluate_energy", "relax_interface") and not isinstance(
        potential, Potential
    ):
        raise TypeError("Supply a Potential for calculator work.")
    if retention not in ("final", "history", "trajectory") or (
        operation != "relax_interface" and retention != "final"
    ):
        raise ValueError(
            "Use final, history or trajectory for relaxation, final otherwise."
        )
    scope = ProjectScope.create(potential)
    return dict(
        operation=operation,
        settings=None if settings is None else settings.to_dict(),
        scope=json.loads(scope.declaration),
        retention=retention,
        software=runtime(),
    )


def partition(indices, jobs):
    n = len(indices)
    if type(jobs) is not int or jobs < 1 or jobs > n:
        raise ValueError("Choose between one and the number of work items for jobs.")
    return [indices[j * n // jobs : (j + 1) * n // jobs] for j in range(jobs)]


def validate_dependencies(groups, requires):
    previous = set()
    for group in groups:
        local = set()
        for idx in group:
            deps = requires.get(str(idx), [])
            if any(type(x) is not int or x not in local for x in deps) or len(
                deps
            ) != len(set(deps)):
                raise ValueError(
                    "Each prerequisite must be a distinct earlier item in the same job."
                )
            local.add(idx)
        previous.update(local)
    if set(requires) - {str(i) for i in previous}:
        raise ValueError("Unknown dependent item.")


def encode(obj):
    graph = {}

    def add(snapshot, body, edges, cid):
        graph[cid] = dict(
            kind=snapshot.kind,
            scientific_id=snapshot.scientific_id,
            codec_version=snapshot.codec_version,
            payload=body,
            dependencies=edges,
        )

    _, root = SnapshotProject._scientific_closure(obj, publish=add)
    return root, graph


def prepare_batch(
    directory: str | Path,
    items: Iterable[Any],
    *,
    operation: str,
    jobs: int = 1,
    settings: BuildSettings | RelaxSettings | EnergySettings | None = None,
    potential: Potential | None = None,
    retention: str = "final",
    requires: Mapping[int, Iterable[int]] | None = None,
) -> Path:
    """Freeze ordered scientific inputs and return an independent batch plan.

    Choose build for candidates, evaluate_energy or relax_interface for
    interfaces, or characterize for materials, surfaces or interfaces. Pass
    the corresponding CALM settings and the original Potential when needed.
    Preserve repeats as distinct positions. Jobs have contiguous zero-based
    ranges. Optional requires maps a position to earlier positions in its
    job that must succeed. The plan and shared inputs must travel together.
    No project or calculator is opened. Existing outputs are protected.
    """
    directory = Path(directory).expanduser().absolute()
    config = controls(operation, settings, potential, retention)
    scope = ProjectScope(canonical_json(config["scope"]))
    dependencies = {}
    for i, parents in (requires or {}).items():
        if type(i) is not int:
            raise TypeError("Expected zero-based integer positions.")
        dependencies[str(i)] = list(parents)
    with staged_files(directory) as (stage, publish, _):
        roots = []
        catalog = {}
        previous = None
        with ZipFile(stage("inputs.zip"), "w", compression=ZIP_DEFLATED) as z:
            for item in items:
                if previous is None or item is not previous:
                    root, graph = encode(item)
                    if graph[root]["kind"] not in TYPES[operation][1]:
                        raise TypeError(f"Invalid scientific input for {operation}.")
                    for cid, node in graph.items():
                        if cid not in z.NameToInfo:
                            scope.check_node(node["kind"], node["payload"])
                            z.writestr(cid, _line(node))
                    previous = item
                roots.append(catalog.setdefault(root, len(catalog)))
        groups = partition(list(range(len(roots))), jobs)
        validate_dependencies(groups, dependencies)
        work = dict(
            schema=FORMAT,
            batch_id=uuid4().hex,
            controls=config,
            catalog=list(catalog),
            inputs=roots,
            requires=dependencies,
            jobs=groups,
        )
        stage("plan.json").write_bytes(_line(dict(work=work, sha256=digest(work))))
        publish()
    return directory / "plan.json"


def read_plan(path):
    path = Path(path).expanduser().absolute()
    if path.is_dir():
        path = path / "plan.json"
    data = json.loads(path.read_bytes(), object_pairs_hook=_strict_object)
    work = data["work"]
    if work["schema"] != FORMAT or data["sha256"] != digest(work):
        raise ValueError("Invalid batch version or checksum.")
    return path, work, data["sha256"]


def node_record(cid, node):
    snapshot = StoredSnapshot(**node)
    payload, edges, computed = _normalize(snapshot)
    if computed != cid:
        raise ValueError("Input or result fingerprint mismatch.")
    return dict(node, payload=payload, dependencies=edges, content_id=cid)


class Inputs:
    """Read only referenced nodes and keep a bounded per-job cache."""

    def __init__(self, archive):
        @lru_cache(maxsize=64)
        def node(cid):
            return node_record(
                cid, json.loads(archive.read(cid), object_pairs_hook=_strict_object)
            )

        self.node = node

    def graph(self, root):
        graph = {}

        def visit(cid):
            if cid not in graph:
                graph[cid] = self.node(cid)
                for _, _, child in graph[cid]["dependencies"]:
                    visit(child)

        visit(root)
        return graph

    def load(self, root):
        graph = self.graph(root)
        return codecs.decode_stored_record(
            dict(content_id=root, graph=graph)
        ), graph.keys()
