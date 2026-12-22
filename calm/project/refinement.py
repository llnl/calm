"""Fixed positions and validated progress for the coherent refinement sequence."""

from __future__ import annotations

from dataclasses import dataclass
import json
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
    StrainPartitionSettings,
    RegistrySettings,
    RelaxSettings,
)
from calm.project.storage import history
from calm.project.storage.store import (
    PLAN_KIND,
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
        """Return detached build, scan and relaxation settings shared by the positions."""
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


def progress(project, plan):
    """Count positions only after checking every saved predecessor and the terminal state."""
    if plan is None:
        return dict(planned=None, outstanding=None, completed=None, rows=[])
    if isinstance(plan, str):
        plan = project.load(plan)
    elif isinstance(plan, RefinementPlan):
        plan._snapshot(project)
    if not isinstance(plan, RefinementPlan):
        raise TypeError("Supply a refinement plan or its saved name.")
    names = set(project.names())
    controls = plan.settings
    rows = plan.to_rows()
    for row in rows:
        previous = None
        for stage, kind in zip(
            _STAGES,
            (
                Interface,
                StrainPartitionScan,
                RegistrySearchResult,
                RelaxationResult,
                EnergyResult,
            ),
            strict=True,
        ):
            name = f"{row['label']}-{stage}"
            if name not in names:
                later = _STAGES[_STAGES.index(stage) + 1 :]
                if any(f"{row['label']}-{suffix}" in names for suffix in later):
                    raise ValueError(f"Missing predecessor checkpoint {name}.")
                row["next_stage"] = stage
                break
            result = project.load(name)
            if not isinstance(result, kind):
                raise ValueError(f"Wrong checkpoint type for {name}.")
            if stage == "built":
                if (
                    result.stage != "built"
                    or project._inspection_id(result.candidate) != row["candidate_id"]
                    or canonical_json(result.settings.to_dict()) != canonical_json(controls["build"])
                ):
                    raise ValueError(f"Incompatible build for {name}.")
                previous = result
                continue
            result.require_source(previous, calculator_uid=row["calculator_uid"])
            evidence = (
                result.calculator
                if stage in ("strain", "registry")
                else result.calculator_evidence
            )
            project._store.scope.check_evidence(evidence)
            source = (
                result.source_interface
                if stage in ("strain", "registry")
                else result.input_interface
                if stage == "relaxation"
                else result.interface
            )
            if project._inspection_id(source) != project._inspection_id(previous):
                raise ValueError(f"Wrong input evidence for {name}.")
            expected = {
                "strain": controls["scan"],
                "registry": row["registry"],
                "relaxation": controls["relaxation"],
            }.get(stage)
            if expected is not None and canonical_json(
                result.settings.to_dict()
            ) != canonical_json(expected):
                raise ValueError(f"Incompatible settings for {name}.")
            if stage == "registry" and row["effective_seed"] != result.effective_seed:
                raise ValueError(f"Registry seed changed for {name}.")
            if result.status != "completed" or (
                stage == "relaxation" and not result.converged
            ):
                row.update(next_stage=stage, status=result.status)
                break
            if stage == "strain":
                row["effective_seed"] = next(
                    s["seed"]
                    for s in row["effective_seeds"]
                    if s["alpha"] == result.best_point.alpha
                )
            if stage in ("strain", "registry"):
                previous = result.require_best_interface()
            elif stage == "relaxation":
                previous = result.require_converged()
        else:
            row["next_stage"] = None
    complete = sum(row["next_stage"] is None for row in rows)
    return dict(
        planned=len(rows),
        completed=complete,
        outstanding=len(rows) - complete,
        rows=rows,
    )
