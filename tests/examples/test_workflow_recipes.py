"""Exercise the task-oriented recipes through their documented commands."""

import ast
import csv
import json
from pathlib import Path
from shutil import copyfile
import subprocess
import sys

import numpy as np
import pytest


ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(params=["folder", "module"])
def run_recipe(tmp_path, request):
    pytest.importorskip("ase")
    pytest.importorskip("spglib")

    def run(module):
        folder = tmp_path / "examples/recipes"
        folder.mkdir(parents=True)
        for name in (f"{module}.py", "_support.py"):
            copyfile(ROOT / "examples/recipes" / name, folder / name)
        if request.param == "folder":
            command = [sys.executable, f"{module}.py"]
            cwd = folder
        else:
            command = [sys.executable, "-m", f"examples.recipes.{module}"]
            cwd = tmp_path
        result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=90)
        assert result.returncode == 0, result.stderr
        directory = folder / "outputs" / module.replace("_", "-")
        assert directory.is_dir()
        assert "outputs/" in result.stdout
        assert not (tmp_path / "examples/work").exists()
        return directory, result.stdout

    return run


def test_choose_slab_thickness(run_recipe):
    from ase.io import read

    root, text = run_recipe("choose_slab_thickness")
    shared = read(root / "shared.vasp")
    closing = read(root / "closing.vasp")
    assert len(shared) == 12 and len(closing) == 18
    assert 7.0 <= np.ptp(shared.positions[:, 2]) < np.ptp(closing.positions[:, 2])
    assert "Shared: 4 steps" in text and "Closing: 6 steps" in text


def test_diagnose_search_bounds(run_recipe):
    root, text = run_recipe("diagnose_search_bounds")
    cases = [line.split()[-3:] for line in text.split("Complete\n", 1)[1].splitlines()[:4]]
    assert cases == [["0", "0", "True"], ["2", "0", "True"], ["2", "1", "True"], ["2", "2", "True"]]
    with (root / "retained-matches.csv").open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    assert [int(row["rank"]) for row in rows] == [0, 1]
    assert [int(row["n_atoms_estimate"]) for row in rows] == [12, 12]
    assert len({row["occurrence_id"] for row in rows}) == 2
    for row in rows:
        assert row["is_pareto"] == "True"
        assert float(row["max_principal_strain"]) == pytest.approx(np.log(3.250 / 3.209))
    assert "Mg  3.209 × 3.209 Å  60.0°  4 atoms" in text
    assert "ZnO  3.250 × 3.250 Å  60.0°  8 atoms" in text
    # The search prints exact integer representatives, but the tutorial
    # does not depend on one choice of basis or the order of a tied pair.
    witnesses = [ast.literal_eval(line.split("ZnO columns ", 1)[1])
                 for line in text.splitlines() if "ZnO columns " in line]
    assert len(witnesses) == 2 and witnesses[0] != witnesses[1]
    for (a, b), (c, d) in witnesses:
        assert a * d - b * c == 1
    large, small = text.split("Index 8, at most 80 atoms, 2 admitted")
    assert "Index 8, at most 1000 atoms, 4 admitted" in large
    assert large.count("7 × 7 indices, 84 atoms, max log mismatch 0.01270, Pareto False") == 2
    assert small.count("1 × 1 indices, 12 atoms, max log mismatch 0.01270, Pareto True") == 2
    assert "Log mismatch precedes strain partition." in text

    import calm
    from ase.build import bulk
    from ase.geometry import find_mic
    from ase.io import read

    hollow_offset = np.sqrt(3.209 * 3.250 / 3)
    by_occurrence = {row["occurrence_id"]: row for row in rows}
    a = calm.generate_surfaces(bulk("Mg", "hcp", a=3.209, c=5.211), miller=(0, 0, 1), layers=2).one()
    b = calm.generate_surfaces(bulk("ZnO", "wurtzite", a=3.250, c=5.207, u=.382),
                               miller=(0, 0, 1), layers=2).one(termination_bottom="O", termination_shift=0)
    admitted = calm.search_interfaces(a, b, max_supercell_index=1,
                                      max_principal_strain=.035, max_candidates=5)
    tight = calm.search_interfaces(a, b, max_supercell_index=1, max_atoms=80,
                                   max_principal_strain=.01)
    assert tight.complete and tight.n_admitted == 0
    exported_ids = set()
    for name, lateral in (("selected-atop", 0.0), ("alternative-hollow", hollow_offset)):
        base = root / f"{name}.vasp"
        member, = json.loads(base.with_suffix(".vasp.json").read_text())["members"]
        exported_ids.add(member["occurrence_id"])
        assert sorted(member["output_to_source"]) == list(range(12))
        atoms = read(base)
        row = by_occurrence[member["occurrence_id"]]
        assert member["candidate_id"] == row["scientific_id"]
        assert np.asarray(member["supercell_b"]).T.tolist() == witnesses[int(row["rank"])]
        chosen = admitted.by_occurrence_id(member["occurrence_id"])
        assert calm.verify_export(base, source=chosen.build(alpha=.5, gap=2., periodic_gap=2.))
        assert member["settings"]["alpha"] == .5
        assert member["settings"]["translation"] == [0., 0.]
        edge = np.linalg.norm(atoms.cell[0])
        realized = np.log(edge / np.array([3.209, 3.250]))
        assert np.max(np.abs(realized)) < .01 < np.log(3.250 / 3.209)
        np.testing.assert_allclose(realized, [.5*np.log(3.250/3.209), -.5*np.log(3.250/3.209)],
                                   atol=1e-10, rtol=0)
        positions = {s: [a.position for a in atoms if a.symbol == s] for s in ("Mg", "O", "Zn")}
        mg_top = max(positions["Mg"], key=lambda xyz: xyz[2])
        mg_bottom = min(positions["Mg"], key=lambda xyz: xyz[2])
        oxygen = min(positions["O"], key=lambda xyz: xyz[2])
        zinc = max(positions["Zn"], key=lambda xyz: xyz[2])
        for delta in (oxygen - mg_top, mg_bottom + atoms.cell[2] - zinc):
            assert delta[2] == pytest.approx(2.0, abs=1e-9)
            _, xy = find_mic([*delta[:2], 0.0], atoms.cell, pbc=(True, True, False))
            assert xy == pytest.approx(lateral, abs=1e-8)
    assert exported_ids == {row["occurrence_id"] for row in rows}


def test_audit_geometry_project(run_recipe):
    pytest.importorskip("sqlalchemy")
    import calm

    root, text = run_recipe("audit_geometry_project")
    output = root
    assert "Manifest: match" in text
    with calm.open_project(root / "geometry.calm", read_only=True) as reader:
        geometry = reader.load("as-built")
        selection = reader.load("build-order")
        original, = selection.page()
        assert geometry.candidate.occurrence_id == reader.load(original).occurrence_id
        assert geometry.n_atoms == 4
        assert geometry.gap == 2.4 and geometry.periodic_gap == 3.0
    manifest = output / "study.jsonl.gz"
    assert calm.verify_manifest(manifest)["status"] == "match"
    # Corrupt only the test's disposable output, not the recorded structure.
    (output / "POSCAR").write_text("changed\n", encoding="utf-8")
    assert calm.verify_manifest(manifest)["status"] == "mismatch"


def test_inspect_relaxation_evidence(run_recipe):
    pytest.importorskip("sqlalchemy")
    import calm

    root, text = run_recipe("inspect_relaxation_evidence")
    assert "nonconverged: maximum_steps_reached (1/1 steps)" in text
    assert "Converged interface available: False" in text
    with calm.open_project(root / "attempt.calm", read_only=True) as reader:
        result = reader.load("one-step")
        assert not result.converged and result.interface is None
        assert result.optimizer_residual_eV_per_A > result.settings.fmax
        retained = result.retained
        assert len(retained.history) == 2
        assert retained.trajectory.verify() == "match"
        with retained.trajectory.open() as frames:
            assert len(frames) == 2
            assert len(frames[-1]) == result.terminal_interface.n_atoms
