"""Verify recorded attempts against immutable work and typed scientific codecs."""

from __future__ import annotations

from datetime import datetime
from functools import lru_cache

from calm.project.batch.plan import digest, node_record, pack, TYPES
from calm.project.scope import ProjectScope
from calm.project.storage.codecs import decode_stored_record
from calm.project.storage.history import ATTEMPT
from calm.project.storage.store import StoredSnapshot
from calm.serialization.json import canonical_json

_OUTPUTS = {
    "build": "interface",
    "evaluate_energy": "energy_result",
    "relax_interface": "relaxation_result",
}
_COMMON = {"attempt_id", "index", "input", "scheduler", "started_at", "ended_at"}


def _check_envelope(row, work, plan_id, blocked):
    index = row["index"]
    if (
        row["attempt_id"] != digest([plan_id, index])
        or row["input"] != work["catalog"][work["inputs"][index]]
    ):
        raise ValueError("Conflicting attempt or input identity.")
    status = row["status"]
    extra = set(row) - _COMMON - {"status"}
    for field in ("started_at", "ended_at"):
        if datetime.fromisoformat(row[field]).tzinfo is None:
            raise ValueError("Missing attempt time zone.")
    if not isinstance(row["scheduler"], dict):
        raise ValueError("Invalid scheduler metadata.")
    if blocked or status == "blocked":
        if (
            not blocked
            or status != "blocked"
            or extra != {"blocked_by"}
            or row["blocked_by"] != blocked
        ):
            raise ValueError("Prerequisite status disagrees with earlier work.")
    elif status in ("failed", "missing"):
        if (
            extra != {"failure"}
            or set(row["failure"]) != {"type", "message"}
            or not all(isinstance(v, str) for v in row["failure"].values())
        ):
            raise ValueError("Invalid failure record.")
    elif status not in ("completed", "unconverged"):
        raise ValueError("Invalid outcome.")
    elif work["controls"]["operation"] == "characterize":
        if status != "completed" or extra != {"descriptors"}:
            raise ValueError("Invalid characterization outcome.")
    elif extra != {"result", "graph"}:
        raise ValueError("Missing or unexpected scientific data.")


def _check_result(row, graph, config, scope):
    operation = config["operation"]
    if operation == "characterize":
        item = decode_stored_record(dict(content_id=row["input"], graph=graph))
        if pack(item.characterize()) != pack(row["descriptors"]):
            raise ValueError("Descriptors disagree with the frozen input.")
        return
    root = row["result"]
    if not isinstance(row["graph"], dict) or graph.keys() & row["graph"].keys():
        raise ValueError("Conflicting output dependencies.")
    pending = set()

    def visit(cid):
        if cid in graph:
            return
        if cid in pending:
            raise ValueError("Cyclic result graph.")
        pending.add(cid)
        node = node_record(cid, row["graph"][cid])
        scope.check_node(node["kind"], node["payload"])
        for _, _, dep in node["dependencies"]:
            visit(dep)
        graph[cid] = node

    visit(root)
    if (
        pending != set(row["graph"])
        or root not in pending
        or graph[root]["kind"] != _OUTPUTS[operation]
    ):
        raise ValueError("Unexpected result graph.")
    if graph[root]["dependencies"][0][2] != row["input"]:
        raise ValueError("Result has a different input.")
    value = decode_stored_record(dict(content_id=root, graph=graph))
    if pack(value.settings.to_dict()) != pack(config["settings"]):
        raise ValueError("Result settings disagree with plan.")
    if (row["status"] == "completed") != getattr(value, "converged", True):
        raise ValueError("Convergence disagrees with result.")
    if operation != "build":
        evidence = value.retained
        if (
            evidence is None
            or evidence.level != config["retention"]
            or not evidence.software
            or any(config["software"].get(k) != v for k, v in evidence.software)
        ):
            raise ValueError("Missing or incompatible retained evidence.")


class MissingInput(ValueError):
    """A staged input required by a job is unavailable."""


class Validator:
    def __init__(self, inputs, work, plan_id):
        self.work = work
        self.plan_id = plan_id
        self.config = config = work["controls"]
        scope = ProjectScope(canonical_json(config["scope"]))
        self.scope = scope
        self.previous = None

        @lru_cache(maxsize=8)
        def frozen(root):
            try:
                graph = inputs.graph(root)
            except KeyError as exc:
                raise MissingInput(f"Missing archived input {exc}") from exc
            if graph[root]["kind"] not in TYPES[config["operation"]][1]:
                raise ValueError("Wrong type of scientific input.")
            for node in graph.values():
                scope.check_node(node["kind"], node["payload"])
            # Publish children before their parents, including shared dependencies.
            ordered = {}

            def visit(cid):
                if cid not in ordered:
                    for _, _, child in graph[cid]["dependencies"]:
                        visit(child)
                    ordered[cid] = graph[cid]

            visit(root)
            return ordered

        self.frozen = frozen

    def validate(self, row, blocked):
        _check_envelope(row, self.work, self.plan_id, blocked)
        root = row["input"]
        graph = self.frozen(root)
        if row["status"] in ("completed", "unconverged"):
            key = digest(
                [
                    root,
                    row["status"],
                    row.get("result"),
                    row.get("graph"),
                    row.get("descriptors"),
                ]
            )
            if self.previous is None or self.previous[0] != key:
                graph = graph.copy()
                _check_result(row, graph, self.config, self.scope)
                self.previous = key, graph
            graph = self.previous[1]
        return graph

    def attempt(self, row, graph, job):
        index = row["index"]
        links = [("input:source", 0, row["input"])]
        if "result" in row:
            links.append(("output:result", 0, row["result"]))
            for role, ordinal, dep in graph[row["result"]]["dependencies"]:
                if role == "terminal_interface":
                    links.append(("output:terminal_interface", ordinal, dep))
        data = {k: v for k, v in row.items() if k not in ("graph", "result", "input")}
        data.update(
            self.config,
            batch_id=self.work["batch_id"],
            job=job,
            plan_id=self.plan_id,
            edge_count=len(links),
            work_id=digest([row["input"], self.config]),
            requires=self.work["requires"].get(str(index), []),
            prerequisite_attempts=[
                self.work.get("satisfied", {}).get(
                    str(dep), digest([self.plan_id, dep])
                )
                for dep in self.work["requires"].get(str(index), [])
            ],
            reason=self.work.get("reason"),
            previous=self.work.get("previous", {}).get(str(index)),
        )
        return StoredSnapshot(
            ATTEMPT,
            data,
            "batch-attempt:" + row["attempt_id"],
            dependencies=tuple(links),
        )
