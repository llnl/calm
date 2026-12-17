"""Console results, exact work order and shell exit codes match Python."""

import csv
import json
from pathlib import Path
import subprocess
import sys

import pytest

pytest.importorskip("sqlalchemy")

import calm
from calm.project.batch import worker
from calm.project.batch.plan import read_plan
from calm.project.cli import main
from tests.unit import test_batch_worker_p08 as workers

from tests.unit import test_plots_p09 as plots

material = workers.material
candidate = workers.candidate
search = plots.search


@pytest.fixture
def invoke(capsys):
    def call(*args, code=0):
        status = main(list(map(str, args)))
        out = capsys.readouterr()
        assert status == code, out
        assert not (out.out if code == 2 else out.err)
        return json.loads(out.err if code == 2 else out.out)

    return call


def test_shell_help_and_usage():
    cli = [sys.executable, "-m", "calm.project.cli"]
    help_text = subprocess.run(
        cli + ["--help"], capture_output=True, text=True, check=True
    ).stdout
    for name in (
        "summary",
        "inspect",
        "validate",
        "export",
        "prepare",
        "run",
        "status",
        "collect",
        "restart",
    ):
        assert name in help_text
    fail = subprocess.run(cli + ["run"], capture_output=True, text=True)
    assert fail.returncode == 2 and "job" in fail.stderr


def test_inspection_validation_and_exports(tmp_path, material, invoke):
    directory = tmp_path / "study"
    with calm.open_project(directory) as project:
        project.save(material, name="Cu")
        counts = project.summary()
        page = project.materials().page()
    assert invoke("summary", directory) == counts
    view = invoke("inspect", directory, "materials", "--limit", 1)
    assert view["rows"] == json.loads(json.dumps(page.to_rows()))
    assert not view["has_more"]
    assert invoke("validate", directory)["status"] == "verified"
    target = tmp_path / "POSCAR"
    paths = invoke("export", directory, target, "--name", "Cu", "--metadata", "json")[
        "paths"
    ]
    assert (
        paths[0] == str(target)
        and len(paths) == 2
        and all(Path(p).is_file() for p in paths)
    )
    assert (
        invoke("export", directory, target, "--name", "Cu", code=2)["error"]
        == "FileExistsError"
    )
    path = tmp_path / "snapshot.jsonl"
    assert invoke("export", directory, path, "--manifest")["paths"] == [str(path)]
    report = invoke("validate", "--manifest", path)
    assert report == calm.verify_manifest(path)
    path.write_bytes(path.read_bytes()[:-80])
    assert invoke("validate", "--manifest", path, code=2)["error"]
    assert invoke("inspect", directory, "materials", "--search", "x", code=2)["message"]


def test_collection_never_creates_missing_project(tmp_path, invoke):
    missing = tmp_path / "typo"
    for command in (("summary", missing), ("collect", missing, "plan")):
        assert invoke(*command, code=2)["error"] == "FileNotFoundError"
    assert not missing.exists()


def test_mixed_failures_explicit_retry_and_reimport(
    tmp_path, material, invoke, monkeypatch
):
    project = tmp_path / "study"
    with calm.open_project(project) as p:
        p.save(material, name="Cu")
    work = tmp_path / "work"
    plan = invoke(
        "prepare",
        project,
        work,
        "Cu",
        "Cu",
        "Cu",
        "Cu",
        "--operation",
        "characterize",
        "--jobs",
        2,
    )
    assert plan["indices"] == [0, 1, 2, 3] and plan["jobs"] == 2
    outputs = tmp_path / "results"
    opts = ("--output-directory", outputs)
    execute = ("run", plan["plan"], 0, *opts, "--checkpoint", "result")
    real = worker.run_one

    def run(*args):
        if not getattr(run, "failed", False):
            run.failed = True
            raise ValueError("synthetic failure")
        return real(*args)

    with monkeypatch.context() as m:
        m.setattr(worker, "run_one", run)
        failed = invoke(*execute, code=1)
    assert Path(failed["path"]).is_file()
    assert failed["items"][0]["failure"]["message"] == "synthetic failure"
    report = invoke("status", work, *opts, code=1)
    assert report == json.loads(
        json.dumps(calm.batch_status(work, output_directory=outputs))
    )
    assert report["counts"] == {"completed": 1, "failed": 1, "missing": 2}
    assert invoke("collect", project, work, *opts, code=1)["imported"] == 2
    assert (
        invoke("collect", project, work, *opts, "--job", 0, code=1)["duplicates"] == 2
    )
    retry = invoke("restart", work, *opts)
    assert retry["indices"] == [2, 3]
    explicit = invoke(
        "restart",
        work,
        *opts,
        "--status",
        "failed",
        "--index",
        0,
        "--reason",
        "restored",
    )
    assert explicit["indices"] == [0]
    for path in [retry["plan"], explicit["plan"]]:
        invoke("run", path, 0, *opts)
        assert invoke("collect", project, path, *opts)["imported"] > 0
        assert invoke("restart", path, *opts)["plan"] is None
    assert invoke("summary", project)["attempts"] == {"completed": 4, "failed": 1}
    assert invoke(*execute, code=2)["error"] == "FileExistsError"


def test_exact_selection_and_settings(tmp_path, invoke, search):
    result = search
    project = tmp_path / "project"
    with calm.open_project(project) as p:
        p.save(result, name="matches")
        rows = p.candidates(search="matches").page()
        p.create_selection("picked", [rows[3], rows[0], rows[3]])
    row = invoke(
        "inspect",
        project,
        "candidates",
        "--search",
        "matches",
        "--offset",
        3,
        "--limit",
        1,
    )
    assert row["rows"][0]["occurrence_id"] == result[3].occurrence_id
    csv_path = tmp_path / "picked.csv"
    invoke("export", project, csv_path, "--name", "picked")
    with csv_path.open() as f:
        assert [int(r["ordinal"]) for r in csv.DictReader(f)] == [3, 0, 3]
    args = (
        "prepare",
        project,
        tmp_path / "jobs",
        "picked",
        "--operation",
        "build",
        "--settings",
    )
    assert "Duplicate" in invoke(*args, '{"gap":2,"gap":3}', code=2)["message"]
    plan = invoke(*args, '{"gap":2.2}')["plan"]
    work = read_plan(plan)[1]
    assert work["inputs"] == [0, 1, 0]
    assert work["controls"]["settings"]["gap"] == 2.2
    assert invoke("run", plan, 0)["counts"] == {"completed": 3}


def test_energy_inherits_project_potential(tmp_path, candidate, invoke):
    project = tmp_path / "p"
    with calm.open_project(project, potential=workers.EMT) as p:
        p.save(candidate.build(), name="built")
    plan = invoke(
        "prepare", project, tmp_path / "work", "built", "--operation", "evaluate_energy"
    )
    assert invoke("run", plan["plan"], 0)["counts"] == {"completed": 1}
    assert invoke("collect", project, plan["plan"])["imported"] == 1


def test_changed_project_weights_are_rejected_before_preparing(
    tmp_path, candidate, invoke
):
    weights = tmp_path / "local.model"
    weights.write_bytes(b"first")
    project = tmp_path / "p"
    with calm.open_project(
        project, potential=calm.Potential("mace", str(weights))
    ) as p:
        p.save(candidate.build(), name="built")
    weights.write_bytes(b"changed")
    work = tmp_path / "work"
    response = invoke(
        "prepare", project, work, "built", "--operation", "evaluate_energy", code=2
    )
    assert "resource" in response["message"].lower()
    assert not work.exists()


def test_mixed_inventory_and_lazy_structure_export(
    tmp_path, candidate, invoke, monkeypatch
):
    from calm.operations import export
    from calm.project.snapshot_project import SnapshotProject

    project = tmp_path / "p"
    with calm.open_project(project, potential=workers.EMT) as p:
        a, b = [candidate.build(gap=gap) for gap in (1.8, 2.1)]
        p.save(a, name="a")
        p.save(b, name="b")
        first, second = p.structures().order_by("gap_A").page()
        p.create_selection("ordered", [second, first, second])
        p.save(calm.evaluate_energy(a, potential=p.potential), name="energy")
        p.save(calm.relax_interface(b, potential=p.potential, steps=1), name="relax")
        p.save(p.results(), name="all")
    out = tmp_path / "results.csv"
    invoke("export", project, out, "--name", "all")
    with out.open() as f:
        by_kind = {r["kind"]: r for r in csv.DictReader(f)}
    assert by_kind["energy_result"]["unit"] == "eV"
    assert by_kind["relaxation_result"]["comparison_label"] == ""
    events = []
    load = SnapshotProject.load
    poscar = export._poscar

    def read(self, key):
        if not isinstance(key, str):
            events.append("read")
        return load(self, key)

    def write(value, *args, **kwargs):
        events.append(value.settings.gap)
        return poscar(value, *args, **kwargs)

    monkeypatch.setattr(SnapshotProject, "load", read)
    monkeypatch.setattr(export, "_poscar", write)
    assert (
        len(
            invoke("export", project, tmp_path / "structures", "--name", "ordered")[
                "paths"
            ]
        )
        == 3
    )
    assert events == ["read", 2.1, "read", 1.8, "read", 2.1]
