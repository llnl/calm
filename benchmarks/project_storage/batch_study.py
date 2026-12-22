"""P01 checkpoint, local transfer and restart comparison. No cluster access."""

from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

from .batch import POLICIES, WIDTH, Job, execute, jobs, outcome, result, torn_copy
from .collection import collect, connect, declare, initialize, latest, select_restart
from .layouts import connect_readonly, one
from .measure import samples


def prepare(path: Path, plan: list[Job]):
    path.mkdir()
    for job in plan:
        with (path / f"{job.index}.json").open("xb") as stream:
            stream.write(job.data())


def transfer(source: Path, dest: Path):
    """Count actual data copied to another local directory, including a file sync."""
    dest.mkdir()
    total = files = 0
    start = perf_counter()
    for p in sorted(source.iterdir()):
        target = dest / p.name
        with p.open("rb") as reader, target.open("xb") as writer:
            shutil.copyfileobj(reader, writer, length=256 * 1024)
            writer.flush()
            os.fsync(writer.fileno())
        total += target.stat().st_size
        files += 1
    return dict(files=files, bytes=total, seconds=perf_counter() - start)


def worker_jobs(folder: Path, policy: str):
    """Operate only on staged job files and scratch. The project path is absent."""
    outputs = folder / "out"
    outputs.mkdir()
    records = []
    for file in sorted((folder / "in").glob("*.json")):
        job = Job.read(file)
        records.append(execute(job, outputs / f"{job.index}.bin", policy))
    return records


def stage(root: Path, plan: list[Job], policy: str):
    from .__main__ import fresh

    root.mkdir()
    scratch = root / "scratch"
    scratch.mkdir()
    prepare(root / "input", plan)
    outbound = transfer(root / "input", scratch / "in")
    worker = fresh(worker_jobs, scratch, policy)
    inbound = transfer(scratch / "out", root / "received")
    if outbound["files"] != len(plan) or inbound["files"] != len(plan):
        raise ValueError("Missing staged files")
    if inbound["bytes"] != sum(r["bytes"] for r in worker["result"]):
        raise ValueError("Transfer length mismatch")
    return dict(outbound=outbound, worker=worker, inbound=inbound)


def accept(root: Path, plan: list[Job], policy: str):
    """Interrupt the first file and withhold the second half of the remaining jobs."""
    path = root / "project.sqlite"
    incoming = root / "initial" / "received"
    cut = root / "torn.bin"
    torn_copy(incoming / "0.bin", cut, plan[0], 87)
    start = perf_counter()
    settings = initialize(path, plan)
    created = perf_counter()
    half = max(1, len(plan) // 2)
    with closing(connect(path)) as db:
        first = collect(db, plan[0], cut)
        for job in plan[1:half]:
            collect(db, job, incoming / f"{job.index}.bin")
    partial = perf_counter()
    kept = {"end": 0, "result": 86, "periodic": 80}[policy]
    if first != dict(accepted=kept, duplicates=0, remaining=WIDTH - kept):
        raise ValueError("Torn checkpoint recovery mismatch")
    with closing(connect_readonly(path)) as db:
        states = latest(db)
        for i, status in states.items():
            assigned = i < kept or WIDTH <= i < half * WIDTH
            if status != (outcome(i) if assigned else "missing"):
                raise ValueError("Partial collection mismatch")
        pending = select_restart(db)
        if pending != tuple(
            i for i, s in states.items() if s in ("interrupted", "missing")
        ):
            raise ValueError("Incorrect partial restart set")
    return dict(
        settings=settings,
        create_s=created - start,
        partial_s=partial - created,
        recovered=kept,
        partial_counts=dict(Counter(states.values())),
        pending=len(pending),
        torn_bytes=cut.stat().st_size,
        file_bytes=path.stat().st_size,
    )


def finish(root: Path, plan: list[Job]):
    """Resume after reopening, then plan the default restart and one explicit retry."""
    path = root / "project.sqlite"
    incoming = root / "initial" / "received"
    start = perf_counter()
    with closing(connect(path)) as db:
        for job in reversed(plan[max(1, len(plan) // 2) :]):
            collect(db, job, incoming / f"{job.index}.bin")
        first = collect(db, plan[0], incoming / "0.bin")
    seconds = perf_counter() - start
    with closing(connect_readonly(path)) as db:
        expected = {i: outcome(i) for job in plan for i in job.items}
        if latest(db) != expected:
            raise ValueError("Changed completion statuses")
        restart = tuple(i for i in expected if expected[i] == "interrupted")
        timing = samples(lambda: select_restart(db), restart, 21)
        failed = next(i for i in expected if expected[i] == "failed")
    return dict(
        finish_s=seconds,
        recovered_duplicates=first["duplicates"],
        counts=dict(Counter(expected.values())),
        selection=timing,
        restart=restart,
        explicit=failed,
        file_bytes=path.stat().st_size,
    )


def database_digest(path: Path) -> bytes:
    digest = sha256()
    with path.open("rb") as stream:
        while block := stream.read(1024 * 1024):
            digest.update(block)
    return digest.digest()


def repeat_import(root: Path, plan: list[Job]):
    path = root / "project.sqlite"
    digest = database_digest(path)
    start = perf_counter()
    duplicates = 0
    with closing(connect(path)) as db:
        for job in reversed(plan):
            stats = collect(db, job, root / "initial" / "received" / f"{job.index}.bin")
            if stats["accepted"] or stats["remaining"]:
                raise ValueError("Reimport changed attempts")
            duplicates += stats["duplicates"]
    elapsed = perf_counter() - start
    if database_digest(path) != digest:
        raise ValueError("Reimport changed database bytes")
    return dict(duplicates=duplicates, seconds=elapsed)


def verify_attempts(root: Path, plan: list[Job]):
    """Reopen and compare every item, attempt, status and payload with seeded inputs."""
    path = root / "project.sqlite"
    h = sha256()
    counts = Counter()
    with closing(connect_readonly(path)) as db:
        if (
            one(db, "PRAGMA integrity_check") != ("ok",)
            or db.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise ValueError("Invalid batch database")
        if one(db, "SELECT count(*) FROM attempts")[0] != sum(
            len(j.items) for j in plan
        ):
            raise ValueError("Changed attempt count")
        for job in plan:
            if one(db, "SELECT declaration FROM jobs WHERE job=?", job.index) != (
                job.data(),
            ):
                raise ValueError("Changed declaration")
            for item in job.items:
                status, data = result(job, item)
                stored = one(
                    db,
                    """SELECT s.job,a.status,a.payload,a.digest FROM attempts a
                            JOIN scheduled s USING(item,attempt)
                            WHERE a.item=? AND a.attempt=?""",
                    item,
                    job.attempt,
                )
                if stored != (job.index, status, data, sha256(data).digest()):
                    raise ValueError("Changed result or attempt identity")
                h.update(f"{item}/{job.attempt}/{status}/".encode())
                h.update(data)
                counts[status] += 1
        return dict(
            digest=h.hexdigest(),
            attempts=dict(counts),
            latest=dict(Counter(latest(db).values())),
            remaining=len(select_restart(db)),
            file_bytes=path.stat().st_size,
        )


def trial(root: Path, count: int, policy: str):
    from .__main__ import fresh

    plan = jobs(count)
    initial = stage(root / "initial", plan, policy)
    partial = fresh(accept, root, plan, policy)
    complete = fresh(finish, root, plan)
    repeated = fresh(repeat_import, root, plan)
    before = fresh(verify_attempts, root, plan)
    ids = complete["result"]["restart"]
    retry = [
        Job(len(plan) + i, ids[start : start + WIDTH], attempt=2)
        for i, start in enumerate(range(0, len(ids), WIDTH))
    ]
    retry.append(
        Job(len(plan) + len(retry), (complete["result"]["explicit"],), attempt=2)
    )
    with closing(connect(root / "project.sqlite")) as db, db:
        for job in retry:
            declare(db, job)
    followup = stage(root / "retry", retry, policy)
    started = perf_counter()
    with closing(connect(root / "project.sqlite")) as db:
        for job in reversed(retry):
            collect(db, job, root / "retry" / "received" / f"{job.index}.bin")
    followup["collection_s"] = perf_counter() - started
    after = fresh(verify_attempts, root, plan + retry)
    if after["result"]["remaining"]:
        raise ValueError("Restart missed interrupted items")
    return dict(
        policy=policy,
        initial=initial,
        partial=partial,
        complete=complete,
        reimport=repeated,
        before=before,
        retry=followup,
        after=after,
    )


def main():
    from .__main__ import environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, choices=(100, 1000), default=100)
    parser.add_argument("--trials", type=int, default=1)
    parser.add_argument("--trial-log", type=Path, required=True)
    args = parser.parse_args()
    if args.trials < 1:
        parser.error("positive trial count required")
    with args.trial_log.open("x", encoding="utf-8") as log:
        print(
            json.dumps(dict(environment=environment(), count=args.count)),
            file=log,
            flush=True,
        )
        digest = None
        for i in range(args.trials):
            offset = i % len(POLICIES)
            for policy in POLICIES[offset:] + POLICIES[:offset]:
                with TemporaryDirectory(prefix="calm-p01-batch-") as folder:
                    root = Path(folder)
                    if shutil.disk_usage(root).free < 512 * 2**20:
                        raise OSError("Insufficient space for batch qualification")
                    start = perf_counter()
                    results = trial(root, args.count, policy)
                    results.update(trial=i + 1, elapsed_s=perf_counter() - start)
                    pair = tuple(
                        results[stage]["result"]["digest"]
                        for stage in ("before", "after")
                    )
                    if digest is not None and pair != digest:
                        raise ValueError("Changed final evidence between trials")
                    digest = pair
                    print(json.dumps(results, allow_nan=False), file=log, flush=True)
                    print(
                        f"Verified {policy}, trial {i + 1}, {results['elapsed_s']:.2f} s",
                        file=sys.stderr,
                        flush=True,
                    )


if __name__ == "__main__":
    main()
