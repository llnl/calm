"""Scheduler-independent batch worker. No project connection or shared writer."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from math import isfinite
import os
from pathlib import Path
from time import monotonic
from zipfile import ZipFile, BadZipFile

from calm.interface.refinement.relaxation import evaluate_energy, relax_interface
from calm.operations.files import external_directory
from calm.operations.implementation import runtime
from calm.operations.observation import suspended
from calm.project.batch.checkpoints import Writer
from calm.project.batch.plan import Inputs, TYPES, digest, encode, read_plan
from calm.project.scope import ProjectScope
from calm.serialization.json import canonical_json


def output_name(plan_id, job):
    return f"{plan_id[:16]}-{job:06d}.calmjob"


def run_one(item, operation, settings, potential, retention, trajectory):
    if operation == "characterize":
        return item.characterize()
    if operation == "build":
        result = item.build(settings=settings)
    elif operation == "evaluate_energy":
        result = evaluate_energy(item, settings=settings, potential=potential)
    else:
        result = relax_interface(
            item,
            settings=settings,
            potential=potential,
            retention=retention,
            trajectory=trajectory,
        )
    return result


def _evidence(result, operation, input_ids, scope):
    if operation == "characterize":
        return dict(status="completed", descriptors=result)
    root, graph = encode(result)
    for key in input_ids:
        graph.pop(key, None)
    for node in graph.values():
        scope.check_node(node["kind"], node["payload"])
    return dict(
        status="completed" if getattr(result, "converged", True) else "unconverged",
        result=root,
        graph=graph,
    )


def _time():
    return datetime.now(timezone.utc).isoformat()


def run_job(
    plan: str | Path,
    job: int,
    *,
    checkpoint: str = "periodic",
    every: int = 20,
    seconds: float = 30.0,
    output_directory: str | Path | None = None,
    scratch: str | Path | None = None,
) -> dict:
    """Execute one zero-based job in order without opening a project.

    Write one exclusive results file beside the plan or in output_directory.
    Choose periodic (every items or seconds, checked between items), end or
    result. Large pending frames can spill to local scratch. Each committed
    frame is flushed and synced. Return the path, counts and checkpoint bytes.
    Failed items are recorded. Infrastructure errors propagate and earlier
    complete checkpoints remain readable. Use a new plan to retry.
    """
    path, work, plan_id = read_plan(plan)
    if type(job) is not int or not 0 <= job < len(work["jobs"]):
        raise ValueError("Job index outside the work list.")
    if (
        checkpoint not in ("periodic", "end", "result")
        or type(every) is not int
        or every < 1
        or isinstance(seconds, bool)
        or not isfinite(seconds)
        or seconds <= 0
    ):
        raise ValueError(
            "Choose periodic, end or result and positive checkpoint intervals."
        )
    directory = (
        path.parent
        if output_directory is None
        else Path(output_directory).expanduser().absolute()
    )
    external_directory(directory)
    directory.mkdir(exist_ok=True, parents=True)
    target = directory / output_name(plan_id, job)
    config = work["controls"]
    if config["software"] != runtime():
        raise ValueError("Worker implementation or software differs from the plan.")
    scope = ProjectScope(canonical_json(config["scope"]))
    potential = scope.potential
    if ProjectScope.create(potential) != scope:
        raise ValueError("Worker potential resources differ from the plan.")
    operation = config["operation"]
    cls = TYPES[operation][0]
    settings = cls(**config["settings"]) if cls else None
    retention = config["retention"]
    metadata = {
        k: os.environ[k]
        for k in (
            "SLURM_JOB_ID",
            "SLURM_ARRAY_JOB_ID",
            "SLURM_ARRAY_TASK_ID",
            "SLURM_PROCID",
        )
        if k in os.environ
    }
    statuses = {}
    satisfied = {int(i) for i in work.get("satisfied", {})}
    with (
        suspended(),
        ZipFile(path.parent / "inputs.zip") as archive,
        target.open("xb") as stream,
    ):
        inputs = Inputs(archive)
        writer = Writer(stream, plan_id, job, scratch)
        last = monotonic()
        previous = None
        with writer.buffer:
            for index in work["jobs"][job]:
                cid = work["catalog"][work["inputs"][index]]
                attempt = digest([plan_id, index])
                row = dict(
                    index=index,
                    input=cid,
                    attempt_id=attempt,
                    started_at=_time(),
                    scheduler=metadata,
                )
                blocked = [
                    i
                    for i in work["requires"].get(str(index), [])
                    if i not in satisfied and statuses.get(i) != "completed"
                ]
                if blocked:
                    row.update(status="blocked", blocked_by=blocked)
                else:
                    try:
                        if previous != cid:
                            item, input_ids = inputs.load(cid)
                            previous = cid
                    except (KeyError, BadZipFile, ValueError, TypeError) as exc:
                        row.update(
                            status="missing",
                            failure=dict(type=type(exc).__name__, message=str(exc)),
                        )
                    else:
                        trajectory = (
                            directory / (attempt + ".traj")
                            if retention == "trajectory"
                            else None
                        )
                        try:
                            output = run_one(
                                item,
                                operation,
                                settings,
                                potential,
                                retention,
                                trajectory,
                            )
                        except (OSError, MemoryError):
                            raise
                        except Exception as exc:
                            cause = exc.__cause__
                            while cause is not None:
                                if isinstance(cause, (OSError, MemoryError)):
                                    raise
                                cause = cause.__cause__
                            row.update(
                                status="failed",
                                failure=dict(type=type(exc).__name__, message=str(exc)),
                            )
                        else:
                            row.update(_evidence(output, operation, input_ids, scope))
                row["ended_at"] = _time()
                writer.append(row)
                statuses[index] = row["status"]
                if checkpoint == "result" or (
                    checkpoint == "periodic"
                    and (writer.count >= every or monotonic() - last >= seconds)
                ):
                    writer.flush()
                    last = monotonic()
            writer.flush()
    return dict(
        path=target,
        job=job,
        counts=dict(Counter(statuses.values())),
        checkpoint_bytes=tuple(writer.sizes),
    )
