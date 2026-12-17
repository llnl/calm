"""Single-writer collection into one disposable P01 project per trial."""

from __future__ import annotations

from contextlib import closing
from hashlib import sha256
from pathlib import Path
import sqlite3

from .batch import Job, checkpoints

SCHEMA = """
CREATE TABLE jobs(
    job INTEGER PRIMARY KEY, declaration BLOB NOT NULL
);
CREATE TABLE scheduled(
    item INTEGER NOT NULL, attempt INTEGER NOT NULL,
    job INTEGER NOT NULL REFERENCES jobs(job),
    PRIMARY KEY(item,attempt)
);
CREATE TABLE attempts(
    item INTEGER NOT NULL, attempt INTEGER NOT NULL, status TEXT NOT NULL,
    payload BLOB NOT NULL, digest BLOB NOT NULL,
    PRIMARY KEY(item,attempt),
    FOREIGN KEY(item,attempt) REFERENCES scheduled(item,attempt)
);
"""


def connect(path: Path):
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True)
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA synchronous=FULL")
    return db


def declare(db, job: Job):
    """Freeze each permitted item and attempt before accepting any output."""
    db.execute("INSERT INTO jobs VALUES (?,?)", (job.index, job.data()))
    db.executemany(
        "INSERT INTO scheduled VALUES (?,?,?)",
        ((i, job.attempt, job.index) for i in job.items),
    )


def initialize(path: Path, plan: list[Job]):
    path.touch(exist_ok=False)
    with closing(connect(path)) as db:
        db.execute("PRAGMA journal_mode=DELETE")
        db.executescript(SCHEMA)
        with db:
            for job in plan:
                declare(db, job)
        return {
            key: db.execute(f"PRAGMA {key}").fetchone()[0]
            for key in (
                "page_size",
                "journal_mode",
                "synchronous",
                "foreign_keys",
                "cache_size",
            )
        }


def collect(db, job: Job, path: Path) -> dict:
    """One transaction per file. A corrupt frame rolls back this import."""
    expected = db.execute(
        "SELECT declaration FROM jobs WHERE job=?", (job.index,)
    ).fetchone()
    if expected != (job.data(),):
        raise ValueError("Unregistered or changed job")
    accepted = duplicates = 0
    with path.open("rb") as stream, db:
        for records in checkpoints(stream, job):
            for item, attempt, status, data in records:
                row = db.execute(
                    "SELECT status,payload,digest FROM attempts WHERE item=? AND attempt=?",
                    (item, attempt),
                ).fetchone()
                digest = sha256(data).digest()
                if row is not None:
                    if row != (status, data, digest):
                        raise ValueError(f"Conflicting attempt {item}/{attempt}")
                    duplicates += 1
                    continue
                db.execute(
                    "INSERT INTO attempts VALUES (?,?,?,?,?)",
                    (item, attempt, status, data, digest),
                )
                accepted += 1
    return dict(
        accepted=accepted,
        duplicates=duplicates,
        remaining=len(job.items) - accepted - duplicates,
    )


def latest(db) -> dict[int, str]:
    """A declared but unreported attempt is missing, including an explicit retry."""
    return dict(
        db.execute("""
        SELECT s.item,coalesce(a.status,'missing')
        FROM (SELECT item,max(attempt) AS attempt FROM scheduled GROUP BY item) s
        LEFT JOIN attempts a USING(item,attempt) ORDER BY s.item
    """)
    )


def select_restart(db) -> tuple[int, ...]:
    return tuple(
        i for i, status in latest(db).items() if status in ("interrupted", "missing")
    )
