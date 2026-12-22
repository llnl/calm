"""Console results, exact selection order and shell exit codes match Python."""

import csv
import json
from pathlib import Path
import subprocess
import sys

import pytest

pytest.importorskip("sqlalchemy")

import calm
from calm.project.cli import main
from tests.unit import project_inputs

from tests.unit import test_plots_p09 as plots

material = project_inputs.material
candidate = project_inputs.candidate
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
    ):
        assert name in help_text
    for cmd in ("prepare", "run", "status", "collect", "restart"):
        fail = subprocess.run(cli + [cmd, "--help"], capture_output=True, text=True)
        assert fail.returncode == 2 and "invalid choice" in fail.stderr


def test_inspection_never_creates_missing_project(tmp_path, invoke):
    missing = tmp_path / "typo"
    assert invoke("summary", missing, code=2)["error"] == "FileNotFoundError"
    assert not missing.exists()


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


def test_mixed_inventory_and_lazy_structure_export(
    tmp_path, candidate, invoke, monkeypatch
):
    from calm.operations import export
    from calm.project.snapshot_project import SnapshotProject

    project = tmp_path / "p"
    with calm.open_project(project, potential=project_inputs.EMT) as p:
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
