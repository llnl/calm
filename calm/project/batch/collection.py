"""Inspect staged work independently, or commit verified attempts with one writer."""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from pathlib import Path
from typing import Iterable
from zipfile import ZipFile, BadZipFile

from calm.exceptions import ProjectPersistenceError
from calm.operations.observation import suspended
from calm.project.batch.checkpoints import Incomplete, frames
from calm.project.batch.plan import Inputs, read_plan
from calm.project.batch.validation import MissingInput, Validator
from calm.project.batch.worker import output_name
from calm.project.storage.store import StoredSnapshot, _normalize
from calm.serialization.json import canonical_json


def _publish(store, items, conflicts):
    """Check conflicting attempt IDs under the same lock as publication."""
    committed = []
    with store._writer() as conn, store._publication(conn) as publish:
        published = set()

        def verify(cid):
            if cid not in published:
                node = conn.exec_driver_sql(
                    "SELECT * FROM snapshots WHERE content_id=?", (cid,)
                ).first()
                if node is None:
                    raise ProjectPersistenceError(
                        "Missing dependency of an imported attempt."
                    )
                store._verified_node(conn, cid, node)
                published.add(cid)

        for report, graph, attempt in items:
            if any(i in conflicts for i in attempt.payload["requires"]):
                report.update(
                    status="conflict", problem="Conflicting prerequisite evidence."
                )
                conflicts.add(report["index"])
                continue
            normalized = _normalize(attempt)
            existing = conn.exec_driver_sql(
                "SELECT content_id FROM snapshots WHERE scientific_id=? AND kind='operation_attempt'",
                (attempt.scientific_id,),
            ).all()
            if existing:
                if existing != [(normalized[2],)]:
                    conflicts.add(report["index"])
                    report.update(
                        status="conflict",
                        problem="Attempt already has different evidence.",
                    )
                    continue
                verify(normalized[2])
                for cid in graph:
                    verify(cid)
                committed.append((report, False))
                continue
            for cid, node in graph.items():
                if cid not in published:
                    record = StoredSnapshot(
                        node["kind"],
                        node["payload"],
                        node["scientific_id"],
                        node["codec_version"],
                        node["dependencies"],
                    )
                    # Candidate block packing consumes its working copy. The
                    # verifier reuses the frozen graph across later frames.
                    body = (
                        deepcopy(node["payload"])
                        if node["kind"] == "interface_candidate"
                        else node["payload"]
                    )
                    publish(record, body, node["dependencies"], cid)
                    published.add(cid)
            publish(attempt, *normalized)
            committed.append((report, True))
    for report, added in committed:
        report.update(imported=added)


def _job(job, work, plan_id, directory, validator, store, items, issues):
    indices = work["jobs"][job]
    path = directory / output_name(plan_id, job)
    current = {i: dict(job=job, index=i, status="missing") for i in indices}
    items.extend(current.values())
    if not path.exists():
        return
    done = {int(i) for i in work.get("satisfied", {})}
    processed = set()
    conflicts = set()
    with path.open("rb") as stream:
        batches = frames(stream, plan_id, job, indices)
        while True:
            try:
                rows = next(batches)
            except StopIteration:
                break
            except (KeyError, ValueError, TypeError) as exc:
                status = "interrupted" if isinstance(exc, Incomplete) else "invalid"
                issues.append(dict(job=job, status=status, problem=str(exc)))
                for i in current.keys() - processed:
                    current[i].update(status=status)
                break
            accepted = []
            for row in rows:
                i = row["index"]
                report = current[i]
                blocked = [p for p in work["requires"].get(str(i), []) if p not in done]
                try:
                    graph = validator.validate(row, blocked)
                except MissingInput as exc:
                    report.update(
                        status="blocked" if blocked else "missing", problem=str(exc)
                    )
                except (
                    TypeError,
                    ValueError,
                    KeyError,
                    IndexError,
                    AttributeError,
                    ProjectPersistenceError,
                    BadZipFile,
                ) as exc:
                    report.update(status="invalid", problem=str(exc))
                else:
                    report.update(status=row["status"], attempt_id=row["attempt_id"])
                    for k in ("failure", "result", "blocked_by"):
                        if k in row:
                            report[k] = row[k]
                    if row["status"] == "completed":
                        done.add(i)
                    if store is not None:
                        accepted.append(
                            (report, graph, validator.attempt(row, graph, job))
                        )
                processed.add(i)
            if accepted:
                _publish(store, accepted, conflicts)
    for report in current.values():
        if report["index"] in processed and "problem" in report:
            issues.append(report.copy())


def inspect_batch(plan, output_directory, jobs, store=None):
    path, work, plan_id = read_plan(plan)
    directory = (
        path.parent if output_directory is None else Path(output_directory).expanduser()
    )
    job_ids = list(range(len(work["jobs"]))) if jobs is None else list(jobs)
    if any(
        type(j) is not int or not 0 <= j < len(work["jobs"]) for j in job_ids
    ) or len(set(job_ids)) != len(job_ids):
        raise ValueError("Choose distinct zero-based jobs in this plan.")
    if store is not None:
        store.ensure_writable()
        scope = work["controls"]["scope"]
        if (
            scope["potential"] is not None
            and canonical_json(scope) != store.scope.declaration
        ):
            raise ProjectPersistenceError(
                "Batch has a different project potential or resource identity."
            )
    items = []
    issues = []
    try:
        archive = ZipFile(path.parent / "inputs.zip")
    except (FileNotFoundError, BadZipFile) as exc:
        if store is not None:
            raise ValueError("Missing or damaged inputs.zip.") from exc
        issues.append(dict(status="missing", problem="Missing or damaged inputs.zip."))
        items.extend(
            dict(job=j, index=i, status="missing")
            for j in job_ids
            for i in work["jobs"][j]
        )
    else:
        with suspended(), archive:
            validator = Validator(Inputs(archive), work, plan_id)
            for j in job_ids:
                _job(j, work, plan_id, directory, validator, store, items, issues)
    items.sort(key=lambda item: item["index"])
    report = dict(
        plan_id=plan_id,
        counts=dict(Counter(row["status"] for row in items)),
        items=tuple(items),
        issues=tuple(issues),
    )
    if store is not None:
        report.update(
            imported=sum(row.get("imported") is True for row in items),
            duplicates=sum(row.get("imported") is False for row in items),
        )
    return report


def batch_status(
    plan: str | Path,
    *,
    output_directory: str | Path | None = None,
    jobs: Iterable[int] | None = None,
) -> dict:
    """Validate trusted worker files and return counts, ordered items and issues.

    Use a batch plan or its directory. Jobs are zero-based. Results default
    to the plan directory. Short files retain all verified earlier records.
    No project, provider, scheduler or write access is required.
    """
    return inspect_batch(plan, output_directory, jobs)
