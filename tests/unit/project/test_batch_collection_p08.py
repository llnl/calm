"""Trusted staged evidence can arrive out of order, more than once or incomplete."""

import shutil
from zipfile import ZipFile

import pytest

pytest.importorskip("sqlalchemy")

import calm
from calm.exceptions import ProjectPersistenceError
from calm.project.batch import worker
from calm.project.batch.checkpoints import Writer
from calm.project.batch.plan import read_plan
from tests.unit import test_batch_worker_p08 as workers

material = workers.material
candidate = workers.candidate
EMT = workers.EMT


def rewrite(plan, output, mutate):
    rows = list(workers.rows(plan, output))
    _, _, key = read_plan(plan)
    mutate(rows[0][0])
    with output["path"].open("wb") as stream:
        writer = Writer(stream, key, output["job"], None)
        with writer.buffer:
            for batch in rows:
                for row in batch:
                    writer.append(row)
                writer.flush()


def test_partial_collection_and_reimport(tmp_path, material):
    plan = calm.prepare_batch(
        tmp_path / "work", [material] * 12, operation="characterize", jobs=3
    )
    one = calm.run_job(plan, 0, every=2)
    two = calm.run_job(plan, 1, checkpoint="end")
    data = one["path"].read_bytes()
    one["path"].write_bytes(data[:-3])
    with calm.open_project(tmp_path / "project") as p:
        first = p.collect_batch(plan, jobs=[1, 0, 2])
        assert first["counts"] == {"completed": 6, "missing": 4, "interrupted": 2}
        assert first["imported"] == 6 and len(p.history()) == 6
        assert [r["index"] for r in first["items"]] == list(range(12))
        assert read_plan(calm.restart_batch(plan))[1]["jobs"] == [
            [2, 3],
            [8, 9, 10, 11],
        ]
        one["path"].write_bytes(data)
        calm.run_job(plan, 2)
        retry = p.collect_batch(plan)
        assert retry["imported"] == 6 and retry["duplicates"] == 6
        assert p.summary()["attempts"] == {"completed": 12}
        assert p.collect_batch(plan)["imported"] == 0
        assert calm.restart_batch(plan) is None
        rewrite(plan, two, lambda row: row.update(scheduler={"SLURM_JOB_ID": "other"}))
        conflict = p.collect_batch(plan)
        assert conflict["counts"] == {"conflict": 1, "completed": 11}
        assert conflict["duplicates"] == 11 and conflict["issues"][0]["index"] == 4
        assert len(p.history()) == 12
    with (
        calm.open_project(tmp_path / "project", read_only=True) as p,
        pytest.raises(ProjectPersistenceError),
    ):
        p.collect_batch(plan)


def test_foreign_corrupt_missing_and_bad_identity(tmp_path, material):
    p = calm.prepare_batch(
        tmp_path / "work", [material] * 3, operation="characterize", jobs=3
    )
    foreign = calm.prepare_batch(
        tmp_path / "foreign", [material], operation="characterize"
    )
    a, b, c = [calm.run_job(p, i) for i in range(3)]
    shutil.copyfile(calm.run_job(foreign, 0)["path"], a["path"])
    buf = bytearray(b["path"].read_bytes())
    buf[-1] ^= 1
    b["path"].write_bytes(buf)
    rewrite(p, c, lambda row: row.update(attempt_id="bad"))
    with calm.open_project(tmp_path / "project") as project:
        report = project.collect_batch(p)
        assert report["counts"] == {"invalid": 3} and len(report["issues"]) == 3
        assert not project.history() and not project.materials().page()
    assert calm.restart_batch(p) is None
    archive = p.parent / "inputs.zip"
    archive.rename(p.parent / "moved")
    assert calm.batch_status(p)["counts"] == {"missing": 3}
    with pytest.raises(ValueError, match="missing"):
        calm.restart_batch(p)


@pytest.mark.parametrize("operation", ["build", "relax_interface", "evaluate_energy"])
def test_scientific_reconstruction_and_consistency(tmp_path, candidate, operation):
    item = candidate if operation == "build" else candidate.build(gap=1.9)
    kwargs = (
        {"settings": calm.RelaxSettings(fmax=0.001, steps=1)}
        if operation == "relax_interface"
        else {}
    )
    plan = calm.prepare_batch(
        tmp_path / "work", [item] * 2, operation=operation, potential=EMT, **kwargs
    )
    result = calm.run_job(plan, 0, checkpoint="result")
    with (
        calm.open_project(
            tmp_path / "other", potential=calm.Potential("ase", "LJ")
        ) as project,
        pytest.raises(ProjectPersistenceError),
    ):
        project.collect_batch(plan)
    with calm.open_project(tmp_path / "project", potential=EMT) as project:
        first = project.collect_batch(plan)
        assert first["imported"] == 2 and first["counts"] == result["counts"]
        assert project.collect_batch(plan)["duplicates"] == 2
        entry = (
            project.structures() if operation == "build" else project.results()
        ).page()[0]
        value = project.load(entry)
        if operation == "build":
            assert value.candidate.occurrence_id == candidate.occurrence_id
        elif operation == "evaluate_energy":
            assert value.total_energy_eV == pytest.approx(
                calm.evaluate_energy(item, potential=EMT).total_energy_eV
            )
        else:
            assert not value.converged and calm.restart_batch(plan) is None
        assert len(project.history(entry)) == 2
        manifest = project.export_manifest(tmp_path / "one", result=entry)
        assert calm.verify_manifest(manifest, potential=EMT)["status"] == "match"
        rewrite(
            plan,
            result,
            lambda row: row.update(
                status="completed" if row["status"] == "unconverged" else "unconverged"
            ),
        )
        assert project.collect_batch(plan)["counts"]["invalid"] == 1
        assert len(project.history()) == 2


def test_blocked_and_approved_retry(tmp_path, material, monkeypatch):
    plan = calm.prepare_batch(
        tmp_path / "work", [material] * 3, operation="characterize", requires={1: [0]}
    )
    original = worker.run_one
    calls = iter(range(2))

    def flaky(*args):
        if next(calls) == 0:
            raise ValueError("failed")
        return original(*args)

    with monkeypatch.context() as m:
        m.setattr(worker, "run_one", flaky)
        calm.run_job(plan, 0)
    with calm.open_project(tmp_path / "p") as project:
        report = project.collect_batch(plan)
        assert report["counts"] == {"completed": 1, "blocked": 1, "failed": 1}
        assert calm.restart_batch(plan) is None
        retry = calm.restart_batch(
            plan, statuses=["blocked", "failed"], reason="resolved"
        )
        assert calm.run_job(retry, 0)["counts"] == {"completed": 2}
        assert project.collect_batch(retry)["imported"] == 2
        assert project.collect_batch(retry)["duplicates"] == 2
        old, _, _, new, _ = project.history()
        assert old["attempt_id"] == new["previous"]["attempt_id"]
        assert old["work_id"] == new["work_id"] and new["reason"] == "resolved"


def test_missing_input_blocks_dependent(tmp_path, material):
    plan = calm.prepare_batch(
        tmp_path, [material] * 2, operation="characterize", requires={1: [0]}
    )
    archive = tmp_path / "inputs.zip"
    original = archive.read_bytes()
    with ZipFile(archive, "w"):
        pass
    assert calm.run_job(plan, 0)["counts"] == {"missing": 1, "blocked": 1}
    assert calm.batch_status(plan)["counts"] == {"missing": 1, "blocked": 1}
    archive.write_bytes(original)
    assert calm.batch_status(plan)["counts"] == {"missing": 1, "blocked": 1}
    assert read_plan(calm.restart_batch(plan))[1]["jobs"] == [[0]]


@pytest.mark.parametrize("period", [1, 3])
def test_conflicting_prerequisite_cannot_authorize_later_items(
    tmp_path, material, period
):
    plan = calm.prepare_batch(
        tmp_path / "work",
        [material] * 3,
        operation="characterize",
        requires={1: [0], 2: [1]},
    )
    output = calm.run_job(plan, 0, checkpoint="result")
    raw = output["path"].read_bytes()
    data = list(workers.rows(plan, output))
    output["path"].write_bytes(raw[: 40 + output["checkpoint_bytes"][0]])
    with calm.open_project(tmp_path / "project") as p:
        assert p.collect_batch(plan)["imported"] == 1
        data[0][0]["scheduler"] = {"SLURM_JOB_ID": "conflict"}
        with output["path"].open("wb") as stream:
            w = Writer(stream, read_plan(plan)[2], 0, None)
            with w.buffer:
                for (row,) in data:
                    w.append(row)
                    if w.count == period:
                        w.flush()
        report = p.collect_batch(plan)
        assert report["counts"] == {"conflict": 3}
        assert report["imported"] == 0 and len(p.history()) == 1


def test_failed_publication_rolls_back_frame(tmp_path, material, monkeypatch):
    from contextlib import contextmanager

    plan = calm.prepare_batch(
        tmp_path / "work", [material] * 4, operation="characterize"
    )
    calm.run_job(plan, 0, every=2)
    with calm.open_project(tmp_path / "project") as p:
        original = p._store._publication
        calls = iter(range(2))

        @contextmanager
        def broken(conn):
            with original(conn) as publish:
                yield publish
            if next(calls):
                raise ValueError("late publication failure")

        monkeypatch.setattr(p._store, "_publication", broken)
        with pytest.raises(ValueError, match="late publication"):
            p.collect_batch(plan)
    with calm.open_project(tmp_path / "project") as p:
        assert len(p.history()) == 2
        report = p.collect_batch(plan)
        assert report["imported"] == report["duplicates"] == 2


def test_successful_prerequisite_remains_proven_on_retry(tmp_path, material):
    plan = calm.prepare_batch(
        tmp_path / "work", [material] * 2, operation="characterize", requires={1: [0]}
    )
    calm.run_job(plan, 0)
    retry = calm.restart_batch(plan, statuses=["completed"], indices=[1])
    assert calm.run_job(retry, 0)["counts"] == {"completed": 1}
    with calm.open_project(tmp_path / "project") as p:
        p.collect_batch(plan)
        assert p.collect_batch(retry)["imported"] == 1
        first, _, new = p.history()
        assert new["prerequisite_attempts"] == [first["attempt_id"]]
