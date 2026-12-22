"""Fixed positions and validated progress for the coherent refinement sequence."""

from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import json
from math import isclose
from typing import Any

from calm.exceptions import ProjectPersistenceError
from calm.interface.model import Interface
from calm.interface.results import InterfaceSearchResult
from calm.interface.refinement.scan import StrainPartitionScan
from calm.interface.refinement.registry_search import (
    RegistrySearchResult,
    _planned_seeds,
)
from calm.interface.refinement.relaxation import RelaxationResult, EnergyResult
from calm.interface.settings import (
    BuildSettings,
    EnergySettings,
    StrainPartitionSettings,
    RegistrySettings,
    RelaxSettings,
)
from calm.project.storage import codecs, history
from calm.project.storage.store import (
    PLAN_KIND,
    RETIRED_KIND,
    StoredSnapshot,
    _normalize,
    _validate_name,
)
from calm.serialization.json import canonical_json

_STAGES = ("built", "strain", "registry", "relaxation", "terminal-energy")


@dataclass(frozen=True)
class RefinementPlan:
    """Ordered occurrence references, fixed settings and per-partition registry seeds."""

    _document: str

    def __repr__(self) -> str:
        return f"RefinementPlan(positions={len(self.to_rows())})"

    @property
    def settings(self) -> dict:
        """Return detached build, scan and relaxation defaults. Revised rows override relaxation."""
        return json.loads(self._document)["settings"]

    def to_rows(self) -> list[dict[str, Any]]:
        """Return detached positions. Multiple positions may refer to the same occurrence."""
        return json.loads(self._document)["positions"]

    def _snapshot(self, project) -> StoredSnapshot:
        with project._store._reader() as conn:
            return self._bound_snapshot(project, conn)

    def _bound_snapshot(self, project, conn) -> StoredSnapshot:
        data = json.loads(self._document)
        if data["scope"] != project._store.scope.digest or data["version"] != 1:
            raise ProjectPersistenceError(
                "Refinement plan requires the original potential and version."
            )
        edges = []
        if "parent" in data:
            edges.append(("parent", 0, data["parent"]))
        seen = {}
        for i, row in enumerate(data["positions"]):
            name = row["search_name"]
            if name not in seen:
                seen[name] = project._store.resolve_name(conn, name)["content_id"]
            if seen[name] != row["search_uid"]:
                raise ProjectPersistenceError(
                    f"Refinement plan input changed for {name}."
                )
            edges.append(("search", i, seen[name]))
        return StoredSnapshot(PLAN_KIND, data, dependencies=tuple(edges))


def read_plan(project, conn, cid):
    row = conn.exec_driver_sql(
        "SELECT * FROM snapshots WHERE content_id=?", (cid,)
    ).one()
    data, _ = history._metadata(conn, row)
    plan = RefinementPlan(canonical_json(data))
    if _normalize(plan._bound_snapshot(project, conn))[2] != cid:
        raise ProjectPersistenceError("Invalid refinement plan dependencies.")
    return plan


def preview(project, picks, *, build, scan, registry, relaxation, labels=None):
    """Bind exact search positions without constructing an interface or a calculator."""
    from calm.interface.pipeline import _effective_candidate_build_settings

    build = _effective_candidate_build_settings(build)
    picks = tuple(picks)
    if isinstance(labels, str):
        raise TypeError("Supply a sequence of labels, one per position.")
    controls = (
        (registry,) * len(picks)
        if isinstance(registry, RegistrySettings)
        else tuple(registry)
    )
    labels = (
        tuple(labels)
        if labels is not None
        else tuple(f"item-{i}" for i in range(len(picks)))
    )
    if (
        not picks
        or len(labels) != len(picks)
        or len(controls) != len(picks)
        or len(set(labels)) != len(labels)
    ):
        raise ValueError(
            "Supply one registry setting and a distinct label for each ordered pick."
        )
    for control, kind in (
        (build, BuildSettings),
        (scan, StrainPartitionSettings),
        (relaxation, RelaxSettings),
    ):
        if not isinstance(control, kind):
            raise TypeError(f"Expected {kind.__name__}.")
        control.validate()
    if scan.resolve_metric() != "potential_energy_density_eV_per_A2":
        raise ValueError(
            "The refinement plan requires a potential energy density scan."
        )
    rows = []
    searches = {}
    source_uids = {}
    for i, ((name, occurrence), settings, label) in enumerate(
        zip(picks, controls, labels, strict=True)
    ):
        if not isinstance(settings, RegistrySettings):
            raise TypeError("Expected RegistrySettings per position.")
        settings.validate()
        if name not in searches:
            search = project.load(name)
            if not isinstance(search, InterfaceSearchResult):
                raise TypeError(f"{name!r} must name a saved interface search.")
            search.require_complete()
            searches[name] = (
                project.lineage(name, direction="upstream").root_content_id,
                {c.occurrence_id: c for c in search},
            )
        root, members = searches[name]
        if occurrence not in members or not members[occurrence].buildable:
            raise ValueError(f"Choose an exact buildable occurrence of {name}.")
        candidate = members[occurrence]
        if root not in source_uids:
            evidence = [
                (s.material.optimization or {}).get("calculator")
                for s in (candidate.surface_a, candidate.surface_b)
            ]
            for item in evidence:
                project._store.scope.check_evidence(item)
            if evidence[0]["calculator_uid"] != evidence[1]["calculator_uid"]:
                raise ValueError("Source bulk calculator identities differ.")
            source_uids[root] = evidence[0]["calculator_uid"]
        uid = source_uids[root]
        rows.append(
            dict(
                position=i,
                label=_validate_name(label),
                search_name=name,
                search_uid=root,
                occurrence_id=occurrence,
                candidate_id=project._inspection_id(candidate),
                registry=settings.to_dict(),
                calculator_uid=uid,
                effective_seeds=_planned_seeds(candidate, build, scan, settings, uid),
            )
        )
    return RefinementPlan(
        canonical_json(
            dict(
                version=1,
                scope=project._store.scope.digest,
                positions=rows,
                settings=dict(
                    build=build.to_dict(),
                    scan=scan.to_dict(),
                    relaxation=relaxation.to_dict(),
                ),
            )
        )
    )


def _resolve_plan(project, conn, plan):
    if isinstance(plan, str):
        binding, kind = project._store.name_binding(conn, plan)
        if kind == PLAN_KIND:
            return read_plan(project, conn, binding["content_id"]), binding["content_id"]
    if isinstance(plan, RefinementPlan):
        return plan, _normalize(plan._bound_snapshot(project, conn))[2]
    raise TypeError("Supply a refinement plan or its saved name.")


def revise(project, plan, positions, relaxation):
    """Retain the parent as a dependency and fork only selected downstream stages."""
    if not isinstance(relaxation, RelaxSettings):
        raise TypeError("Expected RelaxSettings.")
    relaxation.validate()
    with project._store._reader() as conn:
        plan, parent = _resolve_plan(project, conn, plan)
        if not conn.exec_driver_sql("SELECT 1 FROM names WHERE content_id=?", (parent,)).first():
            raise ValueError("Save the parent plan before revising it.")
    data = json.loads(plan._document)
    rows = data["positions"]
    positions = tuple(positions)
    if (not positions or any(type(i) is not int or not 0 <= i < len(rows) for i in positions)
            or len(set(positions)) != len(positions)):
        raise ValueError("Choose distinct zero-based positions in the saved plan.")
    data["parent"] = parent
    controls = relaxation.to_dict()
    for i in positions:
        row = rows[i]
        if controls == row.get("relaxation", data["settings"]["relaxation"]):
            raise ValueError(f"Relaxation settings are unchanged at position {i}.")
        row["relaxation"] = controls
        row["revision"] = sha256(canonical_json([parent, i, controls]).encode()).hexdigest()
    return RefinementPlan(canonical_json(data))


def _attempts(conn, names):
    """Keep every candidate event in commit order until its predecessor is known."""
    events = history.attempts(conn, None, "both")
    # An anonymous repeat can produce identical bytes without owning the binding.
    bound = {event.get("saved_name") for event in events if event.get("requested_name")}
    by_name, aliases = {}, {}
    for saved, cid in names.items():
        if saved in bound:
            continue
        prefix, sep, index = saved.rpartition("-attempt-")
        name = prefix if sep and index.isdecimal() and prefix not in names else saved
        aliases.setdefault(cid, []).append((name, saved))
    for event in events:
        name = event.get("requested_name")
        if name:
            by_name.setdefault(name, []).append(event)
        else:
            # Older managed calls recorded only the result binding.
            for output in event["outputs"]:
                if output["role"] == "result":
                    for name, saved in aliases.get(output["content_id"], ()):
                        by_name.setdefault(name, []).append(dict(event, saved_name=saved))
    return by_name


def _stage(row, stage, names):
    label = row["label"]
    if "revision" in row and stage in ("relaxation", "terminal-energy"):
        label += "-revision-" + row["revision"]
    name = f"{label}-{stage}"
    cid = names.get(name)
    return dict(name=name, content_id=cid, last_attempt=None, status="completed" if cid else "not_started")


_OPERATIONS = {
    "built": ("InterfaceCandidate.build", BuildSettings),
    "strain": ("scan_strain_partition", StrainPartitionSettings),
    "registry": ("search_registry", RegistrySettings),
    "relaxation": ("relax_interface", RelaxSettings),
    "terminal-energy": ("evaluate_energy", EnergySettings),
}


def _requested_settings(event, settings_type):
    """Recover effective controls even when the operation raised before returning."""
    request = dict(event["requested"])
    for key in ("calculator", "potential", "retention", "trajectory", "convention"):
        request.pop(key, None)
    settings = request.pop("settings", None)
    if settings is not None and request:
        return None
    try:
        return settings_type(**(request if settings is None else settings)).to_dict()
    except (TypeError, ValueError):
        return None


def _last_attempt(project, conn, row, stage, ref, names, events, previous, expected, kind):
    if not events:
        return None
    operation, settings_type = _OPERATIONS[stage]
    build = stage == "built"
    source_id = row["candidate_id"] if build else project._inspection_id(previous)
    inputs = (dict(role="candidate" if build else "interface", ordinal=0, content_id=source_id),)
    for event in reversed(events):
        if event["operation"] != operation or event["inputs"] != inputs:
            continue
        output = next((o["content_id"] for o in event["outputs"] if o["role"] == "result"), None)
        saved = event.get("saved_name")
        if output is None:
            if event["status"] != "failed" or expected is None:
                continue
            settings = _requested_settings(event, settings_type)
        else:
            settings = event.get("settings")
        if expected is not None and canonical_json(settings) != canonical_json(expected):
            continue
        if not build:
            evidence = event.get("calculator_evidence") or event.get("calculator")
            if not evidence or evidence.get("calculator_uid") != row["calculator_uid"]:
                continue
            project._store.scope.check_evidence(evidence)
        if output:
            if not saved or saved not in names:
                continue
            if names[saved] != output:
                raise ProjectPersistenceError(f"Attempt output differs from {saved}.")
            # The bound checkpoint is validated in the main stage walk.
            if output != ref["content_id"]:
                result = codecs.decode_stored_record(project._store._read_graph(conn, output))
                if not isinstance(result, kind) or canonical_json(result.settings.to_dict()) != canonical_json(settings):
                    continue
                if not build:
                    _validate_source(project, row, stage, result, previous, saved)
        return dict(
            attempt_id=event["attempt_id"], saved_name=saved, content_id=output,
            status=event.get("result_status", event["status"]),
            termination_reason=event.get("termination_reason") or event.get("failure", {}).get("message"),
        )
    return None


def _candidate(store, conn, row):
    ordinal = conn.exec_driver_sql(
        """SELECT m.ordinal FROM snapshot_edges h JOIN snapshot_edges m ON h.dependency_id=m.owner_id
           WHERE h.owner_id=? AND h.role='candidate_collection' AND m.role='candidate' AND m.dependency_id=?""",
        (row["search_uid"], row["candidate_id"]),
    ).scalar_one_or_none()
    if ordinal is None:
        raise ValueError("Plan position is absent from its saved search.")
    binding = dict(name=row["search_name"], content_id=row["search_uid"])
    member = store.read_member(conn, binding, ordinal)
    candidate = codecs.decode_stored_record(member)
    if member["content_id"] != row["candidate_id"] or candidate.occurrence_id != row["occurrence_id"]:
        raise ValueError("Plan position differs from the saved search occurrence.")
    return candidate


def _unplanned(store, conn, names):
    """Recover earlier named chains with an exact saved search, without inferring a total."""
    rows = []
    for name, cid in sorted(names.items()):
        if not name.endswith("-built") or name[:-6] + "-registry" not in names:
            continue
        source = conn.exec_driver_sql(
            """SELECT n.name,n.content_id,b.dependency_id FROM snapshot_edges b
               JOIN snapshot_edges m ON m.dependency_id=b.dependency_id AND m.role='candidate'
               JOIN snapshot_edges h ON h.dependency_id=m.owner_id AND h.role='candidate_collection'
               JOIN names n ON n.content_id=h.owner_id
               WHERE b.owner_id=? AND b.role='candidate' ORDER BY n.name LIMIT 1""", (cid,)
        ).first()
        if source is None:
            continue
        candidate = codecs.decode_stored_record(store._read_graph(conn, source.dependency_id))
        evidence = (candidate.surface_a.material.optimization or {}).get("calculator")
        if evidence:
            rows.append(dict(position=None, label=name[:-6], search_name=source.name,
                             search_uid=source.content_id, candidate_id=source.dependency_id,
                             occurrence_id=candidate.occurrence_id, calculator_uid=evidence["calculator_uid"]))
    return rows


def _validate_source(project, row, stage, result, previous, name):
    result.require_source(previous, calculator_uid=row["calculator_uid"])
    sampled = stage in ("strain", "registry")
    project._store.scope.check_evidence(result.calculator if sampled else result.calculator_evidence)
    source = (result.source_interface if sampled else result.input_interface
              if stage == "relaxation" else result.interface)
    if project._inspection_id(source) != project._inspection_id(previous):
        raise ValueError(f"Wrong input evidence for {name}.")


def _inspect(project, conn, row, controls, names, attempts, include_results):
    store = project._store
    stages = row["stages"] = {stage: _stage(row, stage, names) for stage in _STAGES}
    if include_results:
        row["candidate"] = _candidate(store, conn, row)
    expected = {} if controls is None else {
        "terminal-energy": EnergySettings().to_dict(),
        "built": controls["build"], "strain": controls["scan"], "registry": row["registry"],
        "relaxation": row.get("relaxation", controls["relaxation"]),
    }
    previous = None
    kinds = (Interface, StrainPartitionScan, RegistrySearchResult, RelaxationResult, EnergyResult)
    for index, (stage, kind) in enumerate(zip(_STAGES, kinds, strict=True)):
        ref = stages[stage]
        name = ref["name"]
        cid = ref["content_id"]
        last = ref["last_attempt"] = _last_attempt(
            project, conn, row, stage, ref, names, attempts.get(name), previous, expected.get(stage), kind
        )
        if cid is None:
            if last:
                ref["status"] = last["status"]
            if any(stages[later]["content_id"] for later in _STAGES[index + 1:]):
                raise ValueError(f"Missing predecessor checkpoint {name}.")
            row.update(next_stage=stage, status=ref["status"])
            return
        result = codecs.decode_stored_record(store._read_graph(conn, cid))
        if not isinstance(result, kind):
            raise ValueError(f"Wrong checkpoint type for {name}.")
        if stage in expected and canonical_json(result.settings.to_dict()) != canonical_json(expected[stage]):
            what = "build" if stage == "built" else "settings"
            raise ValueError(f"Incompatible {what} for {name}.")
        if include_results:
            ref["result"] = result
        if stage == "built":
            if result.stage != "built" or project._inspection_id(result.candidate) != row["candidate_id"]:
                raise ValueError(f"Incompatible build for {name}.")
            previous = result
            continue
        _validate_source(project, row, stage, result, previous, name)
        sampled = stage in ("strain", "registry")
        if result.status != "completed" or (stage == "relaxation" and not result.converged):
            ref["status"] = result.status
            row.update(next_stage=stage, status=result.status)
            return
        if stage == "strain" and controls is not None:
            row["effective_seed"] = next(s["seed"] for s in row["effective_seeds"]
                                         if s["alpha"] == result.best_point.alpha)
        if stage == "registry":
            if controls is not None and row["effective_seed"] != result.effective_seed:
                raise ValueError(f"Registry seed changed for {name}.")
            selected = result.require_best_interface()
            initial = result.best_point.total_energy_eV
            atoms = selected.n_atoms
            if not isclose(initial, result.best_point.objective_value * selected.area_A2,
                           rel_tol=1e-10, abs_tol=1e-10):
                raise ValueError(f"Inconsistent registry energy for {name}.")
        if sampled:
            previous = result.require_best_interface()
        elif stage == "relaxation":
            previous = result.require_converged()
        elif include_results:
            row.update(registry_eV=initial, terminal_eV=result.total_energy_eV, n_atoms=atoms,
                       relaxation_energy_eV_per_atom=(result.total_energy_eV - initial) / atoms)
    row.update(next_stage=None, status="completed")


def progress(project, plan, include_results):
    """Read the plan, bindings, history and all stage graphs in one SQLite snapshot."""
    if type(include_results) is not bool:
        raise TypeError("Provide a Boolean include_results flag.")
    if plan is None and not include_results:
        return dict(planned=None, outstanding=None, completed=None, rows=[])
    store = project._store
    with store._reader() as conn:
        names = dict(conn.exec_driver_sql(
            "SELECT name,content_id FROM names JOIN snapshots USING(content_id) WHERE kind!=?", (RETIRED_KIND,)
        ).all())
        if plan is None:
            rows, controls = _unplanned(store, conn, names), None
        else:
            plan, _ = _resolve_plan(project, conn, plan)
            rows, controls = plan.to_rows(), plan.settings
        attempts = _attempts(conn, names)
        for row in rows:
            _inspect(project, conn, row, controls, names, attempts, include_results)
    if plan is None:
        return dict(planned=None, outstanding=None, completed=None, rows=rows)
    complete = sum(row["next_stage"] is None for row in rows)
    return dict(planned=len(rows), completed=complete, outstanding=len(rows) - complete, rows=rows)
