"""Recovery and integrity boundaries of the P01 scratch transport."""

from contextlib import closing
from dataclasses import replace
from io import BytesIO
from unittest.mock import patch

import pytest

from benchmarks.project_storage import batch, batch_study, collection
from benchmarks.project_storage.layouts import connect_readonly


@pytest.fixture
def plan(tmp_path):
    job = batch.jobs(100)[0]
    db = tmp_path / "project.sqlite"
    collection.initialize(db, [job])
    return job, db


@pytest.mark.parametrize(
    ("policy", "frames", "recovered"),
    [
        ("end", 1, 0),
        ("result", 100, 86),
        ("periodic", 8, 80),
    ],
)
def test_short_write_and_recollection(tmp_path, plan, policy, frames, recovered):
    job, db = plan
    complete = tmp_path / "all.bin"
    torn = tmp_path / "torn.bin"
    log = batch.execute(job, complete, policy)
    assert len(log["frames"]) == frames
    assert sum(log["frames"]) + len(job.binding) == complete.stat().st_size
    batch.torn_copy(complete, torn, job, 87)
    with closing(collection.connect(db)) as writer:
        assert collection.collect(writer, job, torn) == dict(
            accepted=recovered, duplicates=0, remaining=100 - recovered
        )
    with closing(connect_readonly(db)) as reader:
        expected = tuple(
            i for i in job.items if i >= recovered or 80 <= i * 37 % 100 < 90
        )
        assert collection.select_restart(reader) == expected
    with closing(collection.connect(db)) as writer:
        assert collection.collect(writer, job, complete) == dict(
            accepted=100 - recovered, duplicates=recovered, remaining=0
        )
    first = batch_study.database_digest(db)
    with closing(collection.connect(db)) as writer:
        assert collection.collect(writer, job, complete)["duplicates"] == 100
        assert collection.select_restart(writer) == (
            5,
            13,
            24,
            32,
            40,
            51,
            59,
            78,
            86,
            97,
        )
    assert batch_study.database_digest(db) == first


@pytest.mark.parametrize("change", ["length", "body", "trailing"])
def test_corrupt_late_frame_rolls_back_new_rows(tmp_path, plan, change):
    job, db = plan
    path = tmp_path / "result"
    log = batch.execute(job, path, "periodic")
    data = bytearray(path.read_bytes())
    if change == "length":
        start = len(data) - log["frames"][-1]
        pos, n, length = batch.HEADER.unpack_from(data, start)
        batch.HEADER.pack_into(data, start, pos, n, length + 1)
    elif change == "body":
        data[-33] ^= 1
    else:
        data.extend(b"x")
    path.write_bytes(data)
    with closing(collection.connect(db)) as writer:
        with pytest.raises(
            ValueError, match="header checksum|checksum mismatch|Unexpected data"
        ):
            collection.collect(writer, job, path)
    with closing(connect_readonly(db)) as reader:
        assert reader.execute("SELECT count(*) FROM attempts").fetchone() == (0,)


@pytest.mark.parametrize(
    "change",
    [
        dict(model="other"),
        dict(settings="other"),
        dict(revision="other"),
        dict(seed=0),
        dict(attempt=2),
        dict(index=2),
        dict(items=(1, 0)),
    ],
)
def test_foreign_and_unregistered_work_rejected(tmp_path, plan, change):
    job, db = plan
    other = replace(job, **change)
    path = tmp_path / "other"
    batch.execute(other, path, "end")
    with closing(collection.connect(db)) as writer:
        with pytest.raises(ValueError, match="Foreign"):
            collection.collect(writer, job, path)
        with pytest.raises(ValueError, match="Unregistered"):
            collection.collect(writer, other, path)
        assert collection.select_restart(writer) == job.items


def test_valid_checksum_cannot_hide_conflicting_attempt(tmp_path, plan):
    job, db = plan
    path = tmp_path / "first"
    batch.execute(job, path, "end")
    with closing(collection.connect(db)) as writer:
        collection.collect(writer, job, path)
    baseline = batch_study.database_digest(db)
    with path.open("rb") as stream:
        records = next(batch.checkpoints(stream, job))
    packed = [
        batch.ITEM.pack(i, a, batch.STATUSES.index(s)) + data
        for i, a, s, data in records
    ]
    packed[0] = packed[0][:-1] + bytes([packed[0][-1] ^ 1])
    path.write_bytes(job.binding + batch.frame(job, 0, packed))
    with closing(collection.connect(db)) as writer:
        with pytest.raises(ValueError, match="Conflicting attempt"):
            collection.collect(writer, job, path)
    assert batch_study.database_digest(db) == baseline


@pytest.mark.parametrize(
    "record",
    [
        batch.ITEM.pack(1, 1, 1),
        batch.ITEM.pack(0, 2, 1),
        batch.ITEM.pack(0, 1, 4),
        batch.ITEM.pack(0, 1, 0),
        batch.ITEM.pack(0, 1, 2) + b"x",
    ],
)
def test_integrity_alone_does_not_prove_membership_or_shape(record):
    job = batch.Job(0, (0,))
    with pytest.raises(ValueError):
        list(
            batch.checkpoints(BytesIO(job.binding + batch.frame(job, 0, [record])), job)
        )


def test_isolated_worker_and_explicit_retry(tmp_path, plan):
    job, db = plan
    batch_study.prepare(tmp_path / "in", [job])
    with patch("sqlite3.connect", side_effect=AssertionError("worker opened SQLite")):
        batch_study.worker_jobs(tmp_path, "periodic")
    with closing(collection.connect(db)) as writer:
        collection.collect(writer, job, tmp_path / "out" / "0.bin")
        failed = next(i for i, s in collection.latest(writer).items() if s == "failed")
        assert failed not in collection.select_restart(writer)
        retry = batch.Job(1, (failed,), attempt=2)
        with writer:
            collection.declare(writer, retry)
        second = tmp_path / "second"
        batch.execute(retry, second, "periodic")
        collection.collect(writer, retry, second)
        assert collection.latest(writer)[failed] == "completed"
        assert writer.execute(
            "SELECT attempt,status FROM attempts WHERE item=? ORDER BY attempt",
            (failed,),
        ).fetchall() == [(1, "failed"), (2, "completed")]
        assert (
            collection.collect(writer, job, tmp_path / "out" / "0.bin")["duplicates"]
            == 100
        )
        assert collection.latest(writer)[failed] == "completed"


def test_short_final_job_and_refusal_to_overwrite(tmp_path):
    job = batch.Job(1, (1, 2, 3))
    path = tmp_path / "out"
    batch.execute(job, path, "periodic")
    original = path.read_bytes()
    with pytest.raises(FileExistsError):
        batch.execute(job, path, "periodic")
    assert path.read_bytes() == original
    with pytest.raises(ValueError):
        replace(job, version=True)
    with pytest.raises(ValueError):
        replace(job, items=(1, 1))
    assert len(list(batch.checkpoints(BytesIO(original), job))) == 1
