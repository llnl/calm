"""Prepare deliberate retries without changing earlier work or results."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable
from uuid import uuid4

from calm.operations.files import staged_files
from calm.project.batch.collection import batch_status
from calm.project.batch.plan import digest, read_plan
from calm.project.manifest import _line


def restart_batch(
    plan: str | Path,
    *,
    statuses: Iterable[str] = ("missing", "interrupted"),
    indices: Iterable[int] | None = None,
    reason: str | None = None,
    output_directory: str | Path | None = None,
) -> Path | None:
    """Freeze a new plan for selected original positions, or return None.

    By default retry only missing or interrupted work. Explicit categories
    also include failed, blocked, unconverged and completed. Optionally
    narrow to exact zero-based positions. Keep job boundaries, original
    settings, predecessor evidence and a retry reason. Pass the returned
    path to run_job, with jobs numbered from zero again. Never modify
    the old plan, inputs or results.
    """
    path, work, key = read_plan(plan)
    categories = set(statuses)
    if not categories or categories - {
        "completed",
        "interrupted",
        "missing",
        "failed",
        "blocked",
        "unconverged",
    }:
        raise ValueError("Choose one or more retry categories.")
    if reason is not None and (not isinstance(reason, str) or not reason.strip()):
        raise ValueError("Provide a nonempty retry reason.")
    if not (path.parent / "inputs.zip").is_file():
        raise ValueError("Restore the missing inputs.zip before retrying.")
    status = batch_status(path, output_directory=output_directory)
    if status["plan_id"] != key:
        raise ValueError("Plan changed while preparing restart.")
    items = {item["index"]: item for item in status["items"]}
    chosen = set(indices) if indices is not None else set(items)
    if any(type(i) is not int or i not in items for i in chosen):
        raise ValueError("Unknown restart position.")
    chosen = {i for i in chosen if items[i]["status"] in categories}
    if not chosen:
        return None
    jobs = [[i for i in job if i in chosen] for job in work["jobs"]]
    previous = {
        str(i): dict(
            plan_id=key,
            status=items[i]["status"],
            attempt_id=items[i].get("attempt_id"),
        )
        for i in chosen
    }
    satisfied = {}
    for i in chosen:
        for dep in work["requires"].get(str(i), []):
            if dep not in chosen:
                previous_id = work.get("satisfied", {}).get(str(dep))
                if dep in items and items[dep]["status"] == "completed":
                    previous_id = items[dep]["attempt_id"]
                if previous_id:
                    satisfied[str(dep)] = previous_id
    work.update(
        jobs=[job for job in jobs if job],
        retry_id=uuid4().hex,
        previous=previous,
        reason=reason or "Retry " + ", ".join(sorted(categories)),
        satisfied=satisfied,
    )
    name = f"retry-{work['retry_id']}.json"
    with staged_files(path.parent) as (stage, publish, _):
        stage(name).write_bytes(_line(dict(work=work, sha256=digest(work))))
        publish()
    return path.parent / name
