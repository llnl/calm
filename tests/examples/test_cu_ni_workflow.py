"""Check the Cu/Ni budget recipe and nine-pair lesson."""

import csv
from decimal import Decimal, ROUND_HALF_EVEN
from itertools import product
import json
from pathlib import Path
from shutil import copyfile
import subprocess
import sys

from ase.io import read
import numpy as np
from PIL import Image

import calm


EXAMPLES = Path(__file__).resolve().parents[2] / "examples"


def _run(script, folder, *, success=True):
    for name in (script, "_support.py"):
        copyfile(EXAMPLES / "recipes" / name, folder / name)
    result = subprocess.run(
        [sys.executable, script],
        cwd=folder, text=True, capture_output=True, timeout=180,
    )
    assert (result.returncode == 0) == success, result.stdout + result.stderr
    assert "Traceback" not in result.stderr
    return result


def test_shortlist_and_exact_recovery_in_another_process(tmp_path):
    work = tmp_path / "outputs/cu-ni"

    def reopen(success=True):
        return _run("reopen_cu_ni.py", tmp_path, success=success)

    missing = reopen(False)
    assert "python build_without_project.py" in missing.stderr
    assert not work.exists()
    _run("build_without_project.py", tmp_path)
    with calm.open_project(work / "cu-ni.calm", read_only=True) as project:
        search = project.load("cu100-ni111")
    assert len(search) == 8 and search.complete and not search.truncated
    assert sorted(m.n_atoms for m in search.pareto) == [21, 27, 33]
    chosen, = [m for m in search.pareto if m.max_principal_strain <= 0.09 and m.n_atoms <= 30]
    assert chosen.n_atoms == 27
    original = work / "first-interface.vasp.json"
    data = json.loads(original.read_text(encoding="utf-8"))
    member, = data["members"]
    assert member["occurrence_id"] == chosen.occurrence_id
    model = read(work / "first-interface.vasp")
    assert len(model) == 27 and model.pbc.all()
    cu = model.positions[model.numbers == 29, 2]
    ni = model.positions[model.numbers == 28, 2]
    np.testing.assert_allclose([ni.min() - cu.max(), cu.min() + model.cell[2, 2] - ni.max()],
                               [2.0, 2.2], atol=1e-10, rtol=0)

    assert "Preserving" in _run("build_without_project.py", tmp_path, success=False).stderr
    original_text = original.read_text(encoding="utf-8")
    for invalid in ("{}", original_text.replace(chosen.occurrence_id, search.best.occurrence_id)):
        original.write_text(invalid, encoding="utf-8")
        assert "python build_without_project.py" in reopen(False).stderr
        assert not list(work.glob("reopened.*"))
    original.write_text(original_text, encoding="utf-8")
    reopen()
    saved, = json.loads((work / "reopened.vasp.json").read_text(encoding="utf-8"))["members"]
    for key in ("occurrence_id", "scientific_id", "output_to_source"):
        assert saved[key] == member[key]
    assert (work / "reopened.vasp").read_bytes() == (work / "first-interface.vasp").read_bytes()


def run_orientation_lesson(folder, *, empty=False):
    script = "04_compare_orientations.py"
    source = (EXAMPLES / "in_memory" / script).read_text()
    if empty:
        source = source.replace("max_atoms=1000", "max_atoms=1")
    (folder / script).write_text(source)
    return subprocess.run([sys.executable, script], cwd=folder, check=True, timeout=120,
                          text=True, capture_output=True)


def test_orientation_budget_and_front_membership(tmp_path):
    result = run_orientation_lesson(tmp_path)
    assert "9 pairs complete, 189 matches retained" in result.stdout
    assert "Cu(100) / Ni(111), (110)" in result.stdout
    assert "6 matches at 3 distinct points" in result.stdout
    output = tmp_path / "outputs/orientations"
    with (output / "pairs.csv").open(newline="") as stream:
        counts = list(csv.DictReader(stream))
    with (output / "front.csv").open(newline="") as stream:
        records = list(csv.DictReader(stream))

    # Enumerate each pair directly, then compare the exported choices with
    # dominance over all admitted points, independent of sweep.pareto().
    x, y, z = (1, 0, 0), (1, 1, 0), (1, 1, 1)
    pairs = list(product((x, y, z), repeat=2))
    searches = {}
    cu, ni = calm.tutorial_structure("cu"), calm.tutorial_structure("ni")
    for (a, b), row in zip(pairs, counts, strict=True):
        result = calm.search_interfaces(
            calm.generate_surfaces(cu, miller=a, layers=3).one(termination_shift=0),
            calm.generate_surfaces(ni, miller=b, layers=3).one(termination_shift=0),
            max_supercell_index=8, max_principal_strain=0.15, max_atoms=1000, max_candidates=250,
        )
        assert json.loads(row["pair"]) == [list(a), list(b)]
        assert row["status"] == "complete" and result.complete and not result.truncated
        assert int(row["n_retained"]) == int(row["n_admitted"]) == len(result)
        searches[a, b] = result

    swapped = calm.CandidateCollection(m for pair in [(x, z), (z, x)] for m in searches[pair])
    assert len(swapped) == 21 and len(swapped.pareto(scope="collection")) == 3

    def distance(value):
        return Decimal(str(value)).quantize(Decimal("1e-12"), rounding=ROUND_HALF_EVEN)

    for name, scope, total, front_count, atoms, ties in (
        ("one", [(x, z)], 8, 3, 27, 1),
        ("two", [(x, z), (x, y)], 36, 4, 21, 2),
        ("all", pairs, 189, 6, 6, 4),
    ):
        points = {m.occurrence_id: (m.n_atoms, distance(m.d_cell)) for pair in scope for m in searches[pair]}
        assert len(points) == total
        expected = {key: (n, d) for key, (n, d) in points.items()
                    if not any(i <= n and j <= d and (i < n or j < d) for i, j in points.values())}
        actual = [r for r in records if r["scope"] == name]
        assert len(actual) == len(expected) == front_count
        assert {r["occurrence_id"]: (int(r["n_atoms"]), distance(r["d_cell"])) for r in actual} == expected
        assert len(set(expected.values())) == 3
        best = min((d, n) for n, d in points.values() if n <= 30)
        chosen = {r["occurrence_id"] for r in actual if r["budget_choice"] == "True"}
        assert best[1] == atoms and len(chosen) == ties
        assert chosen == {key for key, (n, d) in points.items() if (d, n) == best}
        with Image.open(output / f"{name}.png") as image:
            assert image.format == "PNG"
            image.verify()


def test_orientation_completed_empty_search(tmp_path):
    empty = run_orientation_lesson(tmp_path, empty=True)
    assert "9 pairs complete, 0 matches retained" in empty.stdout
    assert empty.stdout.count("No matches within bounds") == 1
    assert "Pooled front" not in empty.stdout
    output = tmp_path / "outputs/orientations"
    assert list(output.iterdir()) == [output / "pairs.csv"]
    with (output / "pairs.csv").open(newline="") as stream:
        assert [row["status"] for row in csv.DictReader(stream)] == ["empty"] * 9


def test_partial_comparison_stops_before_writing_results(tmp_path):
    script = "04_compare_orientations.py"
    source = (EXAMPLES / "in_memory" / script).read_text()
    (tmp_path / script).write_text(source.replace("max_candidates=250", "max_candidates=1"))
    run = subprocess.run([sys.executable, script], cwd=tmp_path, text=True, capture_output=True, timeout=120)
    assert run.returncode and "Traceback" not in run.stderr
    detail = " ".join(run.stderr.split())
    assert "truncated" in detail and "Retained 1 of 21" in detail
    assert "max_candidates to at least 51" in detail and "9 affected pairs" in detail
    assert "No matches" not in run.stdout and "Pooled front" not in run.stdout
    assert not (tmp_path / "outputs").exists()


def test_build_only_recipe_respects_script_settings_and_location(tmp_path):
    scripts = tmp_path / "recipes"
    scripts.mkdir()
    script = scripts / "build_without_project.py"
    script.write_text((EXAMPLES / "recipes" / script.name).read_text().replace("save_search = True", "save_search = False"))
    support = EXAMPLES / "recipes/_support.py"
    (scripts / support.name).write_text(support.read_text().replace('/ "outputs"', '/ "second-run"'))
    result = subprocess.run([sys.executable, str(script)], cwd=tmp_path, text=True, capture_output=True, timeout=120)
    assert result.returncode == 0, result.stderr
    folder = scripts / "second-run/cu-ni"
    assert {p.name for p in folder.iterdir()} == {"first-interface.vasp", "first-interface.vasp.json"}
    assert set(tmp_path.iterdir()) == {scripts}
