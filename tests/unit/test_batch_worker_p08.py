"""P08 worker controls without project access."""

import sqlite3
from zipfile import ZipFile

import pytest

import calm
from calm.project.batch import worker
from calm.project.batch.checkpoints import Incomplete, frames
from calm.project.batch.plan import Inputs, node_record, read_plan
from calm.project.storage.codecs import decode_stored_record

EMT = calm.Potential("ase", "EMT")


@pytest.fixture(scope="module")
def material():
    return calm.Material.from_ase(calm.tutorial_structure("cu"))


@pytest.fixture(scope="module")
def candidate():
    a, b = [
        calm.generate_surfaces(
            calm.tutorial_structure(element), miller=(1, 0, 0), layers=2
        ).one()
        for element in ("cu", "ni")
    ]
    return calm.search_interfaces(
        a, b, max_supercell_index=2, max_principal_strain=0.1, max_candidates=3
    )[-1]


def rows(plan, output):
    _, work, key = read_plan(plan)
    with output["path"].open("rb") as stream:
        yield from frames(stream, key, output["job"], work["jobs"][output["job"]])


@pytest.mark.parametrize(
    "policy,counts", [("end", [7]), ("result", [1] * 7), ("periodic", [3, 3, 1])]
)
def test_checkpoints_without_database(tmp_path, monkeypatch, material, policy, counts):
    def forbidden(*args, **kwargs):
        pytest.fail("worker accessed SQLite")

    monkeypatch.setattr(sqlite3, "connect", forbidden)
    monkeypatch.setenv("SLURM_ARRAY_TASK_ID", "7")
    plan = calm.prepare_batch(
        tmp_path, [material] * 14, operation="characterize", jobs=2
    )
    with ZipFile(tmp_path / "inputs.zip") as archive:
        assert len(archive.namelist()) == 1
    output = calm.run_job(plan, 1, checkpoint=policy, every=3)
    batches = list(rows(plan, output))
    assert [len(batch) for batch in batches] == counts
    assert output["path"].stat().st_size == 40 + sum(output["checkpoint_bytes"])
    assert len(list(tmp_path.glob("*.calmjob"))) == 1
    assert [r["index"] for batch in batches for r in batch] == list(range(7, 14))
    assert batches[0][0]["scheduler"] == {"SLURM_ARRAY_TASK_ID": "7"}
    assert batches[0][0]["descriptors"]["n_atoms"] == material.characterize()["n_atoms"]
    with pytest.raises(FileExistsError):
        calm.run_job(plan, 1)


def test_timed_and_torn(tmp_path, monkeypatch, material):
    ticks = iter(range(30))
    monkeypatch.setattr(worker, "monotonic", lambda: next(ticks))
    plan = calm.prepare_batch(tmp_path, [material] * 7, operation="characterize")
    result = calm.run_job(plan, 0, every=20, seconds=3)
    assert [len(batch) for batch in rows(plan, result)] == [3, 3, 1]
    path = result["path"]
    data = path.read_bytes()
    path.write_bytes(data[:-15])
    iterator = rows(plan, result)
    assert [len(next(iterator)) for _ in range(2)] == [3, 3]
    with pytest.raises(Incomplete):
        next(iterator)
    for offset in (50, -3):
        changed = bytearray(data)
        changed[offset] ^= 1
        path.write_bytes(changed)
        with pytest.raises(ValueError, match="checksum"):
            list(rows(plan, result))


def test_execution_interrupt_and_dependencies(tmp_path, monkeypatch, material):
    plan = calm.prepare_batch(
        tmp_path, [material] * 6, operation="characterize", requires={1: [0]}
    )
    run = worker.run_one
    calls = iter(range(6))

    def fail(*args):
        n = next(calls)
        if n == 0:
            raise ValueError("failed")
        if n == 4:
            raise KeyboardInterrupt
        return run(*args)

    monkeypatch.setattr(worker, "run_one", fail)
    with pytest.raises(KeyboardInterrupt):
        calm.run_job(plan, 0, every=2)
    result = dict(job=0, path=next(tmp_path.glob("*.calmjob")))
    iterator = rows(plan, result)
    assert [r["status"] for r in next(iterator)] == ["failed", "blocked"]
    assert [r["status"] for r in next(iterator)] == ["completed"] * 2
    with pytest.raises(Incomplete):
        next(iterator)


@pytest.mark.parametrize("operation", ["build", "evaluate_energy", "relax_interface"])
def test_scientific_worker(tmp_path, candidate, operation):
    built = candidate.build(gap=1.7)
    kwargs = {}
    item = built
    if operation == "build":
        item = candidate
        kwargs.update(settings=calm.BuildSettings(gap=1.7))
    else:
        kwargs.update(potential=EMT)
    if operation == "relax_interface":
        kwargs.update(
            settings=calm.RelaxSettings(steps=1, fmax=0.001), retention="trajectory"
        )
    plan = calm.prepare_batch(tmp_path, [item], operation=operation, **kwargs)
    result = calm.run_job(plan, 0)
    [[row]] = list(rows(plan, result))
    assert row["status"] in ("completed", "unconverged"), row
    with ZipFile(tmp_path / "inputs.zip") as archive:
        graph = Inputs(archive).graph(row["input"])
    assert not graph.keys() & row["graph"].keys()
    graph.update({cid: node_record(cid, v) for cid, v in row["graph"].items()})
    value = decode_stored_record(dict(content_id=row["result"], graph=graph))
    if operation == "build":
        assert value.candidate.occurrence_id == candidate.occurrence_id
        assert value.scientific_id == built.scientific_id
    elif operation == "evaluate_energy":
        assert value.total_energy_eV == pytest.approx(
            calm.evaluate_energy(built, potential=EMT).total_energy_eV
        )
    else:
        assert row["status"] == "unconverged" and not value.converged
        assert len(list(tmp_path.glob("*.traj"))) == 1


def test_preparation_guards(tmp_path, material):
    for args in [dict(jobs=4), dict(jobs=True), dict(jobs=2, requires={2: [0]})]:
        with pytest.raises(ValueError):
            calm.prepare_batch(
                tmp_path, [material] * 3, operation="characterize", **args
            )
    with pytest.raises(TypeError):
        calm.prepare_batch(tmp_path, [material], operation="build")
    assert not list(tmp_path.iterdir())
    plan = calm.prepare_batch(tmp_path, [material], operation="characterize")
    for args in [dict(checkpoint="unknown"), dict(seconds=0), dict(every=0)]:
        with pytest.raises(ValueError):
            calm.run_job(plan, 0, **args)
    plan.write_bytes(plan.read_bytes().replace(b"characterize", b"build"))
    with pytest.raises(ValueError, match="checksum"):
        calm.run_job(plan, 0)


def test_large_checkpoint_spills_without_losing_order(tmp_path, material, monkeypatch):
    from calm.project.batch import checkpoints

    monkeypatch.setattr(checkpoints, "_LIMIT", 512)
    plan = calm.prepare_batch(tmp_path, [material] * 9, operation="characterize")
    result = calm.run_job(plan, 0, checkpoint="end")
    assert len(result["checkpoint_bytes"]) == 1
    batches = list(rows(plan, result))
    assert len(batches) > 1
    assert [r["index"] for batch in batches for r in batch] == list(range(9))


def test_io_failure_preserves_previous_frames(tmp_path, material, monkeypatch):
    plan = calm.prepare_batch(tmp_path, [material] * 2, operation="characterize")
    calls = iter(range(2))

    def fail(*args):
        if next(calls):
            raise OSError("no space")
        return material.characterize()

    monkeypatch.setattr(worker, "run_one", fail)
    with pytest.raises(OSError, match="no space"):
        calm.run_job(plan, 0, checkpoint="result")
    it = rows(plan, dict(path=next(tmp_path.glob("*.calmjob")), job=0))
    assert next(it)[0]["status"] == "completed"
    with pytest.raises(Incomplete):
        next(it)


def test_changed_evidence_refused_before_commit(tmp_path, candidate, monkeypatch):
    from calm.exceptions import ProjectPersistenceError

    plan = calm.prepare_batch(
        tmp_path, [candidate.build()] * 2, operation="evaluate_energy", potential=EMT
    )
    original = worker.encode
    calls = iter(range(2))

    def changed(result):
        root, graph = original(result)
        if next(calls):
            graph[root]["payload"]["calculator_evidence"]["resource_sha256"] = {
                "weight": "changed"
            }
        return root, graph

    monkeypatch.setattr(worker, "encode", changed)
    with pytest.raises(ProjectPersistenceError, match="conflicts"):
        calm.run_job(plan, 0, checkpoint="result")
    it = rows(plan, dict(path=next(tmp_path.glob("*.calmjob")), job=0))
    assert next(it)[0]["status"] == "completed"
    with pytest.raises(Incomplete):
        next(it)
