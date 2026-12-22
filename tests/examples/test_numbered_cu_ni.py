"""Check separate processes, exact model handoffs and the changing comparison population."""

import csv
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile
import subprocess
import sys

from ase.io import read
import numpy as np
from PIL import Image
import pytest

import calm
from engineering.qualification.run_numbered_examples import TRACKS


ROOT = Path(__file__).resolve().parents[2] / "examples"
PROJECT = "with_project"
MEMORY = "in_memory"
NAMES = ("100-110", "100-111", "110-110", "110-111")

# Count the actual matcher calls, including those dispatched by search_orientations.
# Guard against a repeated search even when its result would be identical.
OBSERVE = """
import importlib, runpy, sys
search = importlib.import_module("calm.interface.search")
original = search.find_prototypes
def count(*args, **kwargs):
    print("ENUMERATION", flush=True)
    return original(*args, **kwargs)
search.find_prototypes = count
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def lesson(root, step, *, track=PROJECT, calls=0, fail=None):
    script = TRACKS[track][step - 1] + ".py"
    directory = root if track == MEMORY else root.parent
    directory.mkdir(exist_ok=True)
    copyfile(ROOT / track / script, directory / script)
    if track == PROJECT:
        assert root.name == "outputs"
        copyfile(ROOT / track / "_study.py", directory / "_study.py")
    result = subprocess.run(
        [sys.executable, "-c", OBSERVE, script],
        cwd=directory, capture_output=True, text=True, timeout=120,
    )
    assert result.stdout.count("ENUMERATION") == calls, result.stdout + result.stderr
    if fail:
        assert result.returncode and fail in result.stderr and "Traceback" not in result.stderr, result.stderr
    else:
        assert result.returncode == 0, result.stdout + result.stderr
        assert result.stdout.startswith(script[:2] + "  ")
        assert "outputs/" in result.stdout
    return result.stdout


def rows(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def check_poscar(folder, obj):
    file = folder / "POSCAR"
    member, = json.loads((folder / "POSCAR.json").read_text(encoding="utf-8"))["members"]
    assert member["path"] == file.name
    assert member["sha256"] == sha256(file.read_bytes()).hexdigest()
    assert member["scientific_id"] == obj.scientific_id
    original = obj.to_ase()
    exported = read(file, format="vasp")
    order = member["output_to_source"]
    assert sorted(order) == list(range(len(original)))
    assert exported.get_chemical_symbols() == member["species"] == original[order].get_chemical_symbols()
    assert member["pbc"] == original.pbc.tolist()
    np.testing.assert_allclose(exported.cell, original.cell, rtol=0, atol=1e-10)
    np.testing.assert_allclose(exported.positions, original.positions[order], rtol=0, atol=1e-10)
    if isinstance(obj, calm.Interface):
        assert member["occurrence_id"] == obj.candidate.occurrence_id
    else:
        assert member["termination_shift"] == obj.termination_shift == 0
    return exported


def check_build(atoms):
    a, b, c = atoms.cell
    normal = np.cross(a, b)
    normal /= np.linalg.norm(normal)
    assert atoms.pbc.all() and c @ normal > 0
    heights = atoms.positions @ normal
    cu, ni = heights[atoms.numbers == 29], heights[atoms.numbers == 28]
    assert (len(cu), len(ni), len(atoms)) == (16, 12, 28)
    np.testing.assert_allclose([ni.min() - cu.max(), c @ normal + cu.min() - ni.max()],
                               [2.1, 2.3], rtol=0, atol=1e-10)


def test_memory_default_outputs_beside_scripts(tmp_path):
    scripts = tmp_path / MEMORY
    scripts.mkdir()
    names = [f"{name}.py" for name in TRACKS[MEMORY]]
    for name in names:
        copyfile(ROOT / MEMORY / name, scripts / name)
        assert "argparse" not in (scripts / name).read_text()

    def run(name, cwd=scripts):
        return subprocess.run([sys.executable, str(scripts / name)], cwd=cwd,
                              capture_output=True, text=True, timeout=120)

    for name in names:
        result = run(name)
        assert result.returncode == 0, result.stdout + result.stderr
        assert not result.stderr
        assert result.stdout.startswith(name[:2] + "  ")
        assert result.stdout.endswith("\n\n")
        assert "\x1b" not in result.stdout
        assert max(map(len, result.stdout.splitlines())) <= 54
        assert "outputs/" in result.stdout

    output = scripts / "outputs"
    original = {p.relative_to(output).as_posix(): p.read_bytes() for p in output.rglob("*") if p.is_file()}
    assert original.keys() == {
        "cu-100/POSCAR", "cu-100/POSCAR.json", "ni-110/POSCAR", "ni-110/POSCAR.json",
        "selected/POSCAR", "selected/POSCAR.json", "matches.csv",
        "orientations/pairs.csv", "orientations/front.csv",
        "orientations/one.png", "orientations/two.png", "orientations/all.png",
    }
    assert set(tmp_path.iterdir()) == {scripts}
    for name in names:
        result = run(name, cwd=tmp_path)
        assert result.returncode and "Set output to a fresh directory" in result.stderr
    script = scripts / names[1]
    script.write_text(script.read_text().replace('/ "outputs"', '/ "outputs-2"'))
    result = run(names[1])
    assert result.returncode == 0, result.stdout + result.stderr
    assert (scripts / "outputs-2/matches.csv").read_bytes() == original["matches.csv"]
    assert {p.relative_to(output).as_posix(): p.read_bytes()
            for p in output.rglob("*") if p.is_file()} == original
    assert set(tmp_path.iterdir()) == {scripts}


def test_memory_lessons_are_independent(tmp_path):
    # Run the build first. Even a missing inspection directory must not change its inputs.
    for step, calls in ((3, 1), (2, 1), (1, 0), (4, 9)):
        lesson(tmp_path / str(step), step, track=MEMORY, calls=calls)
    assert not list(tmp_path.rglob("*.calm"))
    surfaces = []
    for name, hkl, directory in (("cu", (1, 0, 0), "cu-100"), ("ni", (1, 1, 0), "ni-110")):
        bulk = calm.tutorial_structure(name)
        inspection = calm.generate_surfaces(bulk, miller=hkl, layers=4, vacuum=8.0).one(termination_shift=0)
        assert len(check_poscar(tmp_path / "1/outputs" / directory, inspection)) == 4
        surfaces.append(calm.generate_surfaces(bulk, miller=hkl, layers=4).one(termination_shift=0))
    search = calm.search_interfaces(*surfaces, max_supercell_index=6, max_principal_strain=0.05,
                                    max_atoms=48, max_candidates=25)
    assert [r["occurrence_id"] for r in rows(tmp_path / "2/outputs/matches.csv")] == [m.occurrence_id for m in search]
    assert len(search.pareto) == 2
    diagonal, = [m for m in search if np.array_equal(m.supercell_a, np.diag([1, 4]))
                 and np.array_equal(m.supercell_b, np.diag([-1, -3]))]
    assert diagonal.rank == 1 and diagonal.n_atoms == 28
    model = diagonal.build(alpha=0.5, gap=2.1, periodic_gap=2.3, translation=(0.2, 0.35))
    check_build(check_poscar(tmp_path / "3/outputs/selected", model))
    lesson(tmp_path / "3", 3, track=MEMORY, fail="exists")
    check_poscar(tmp_path / "3/outputs/selected", model)


def initial_state(root):
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        return [(project.lineage(name).root_content_id, [m.occurrence_id for m in project.load(name)])
                for name in NAMES[:2]]


@pytest.fixture(scope="module")
def completed(tmp_path_factory):
    root = tmp_path_factory.mktemp("saved-cu-ni") / "outputs"
    lesson(root, 1, calls=2)
    initial = initial_state(root)
    lesson(root, 2)
    lesson(root, 4, fail="python 03_add_orientations.py")
    assert not (root / "comparison").exists()
    assert "Added 2 searches" in lesson(root, 3, calls=2)
    assert "Added 0 searches" in lesson(root, 3)
    for step in (4, 5, 6, 7):
        lesson(root, step)
    assert initial_state(root) == initial
    return root


def test_preserved_pick_and_saved_scopes(completed):
    with calm.open_project(completed / "cu-ni.calm", read_only=True) as project:
        searches = [project.load(name) for name in NAMES]
        row, = project.load("pick").page()
        chosen = project.load(row)
        built = project.load("built")
    assert all(s.complete and not s.truncated and s.n_admitted == s.n_retained for s in searches)
    assert [len(s) for s in searches] == [2, 1, 2, 0]
    assert chosen.occurrence_id == searches[0][1].occurrence_id == built.candidate.occurrence_id
    np.testing.assert_array_equal(chosen.supercell_a, np.diag([1, 4]))
    np.testing.assert_array_equal(chosen.supercell_b, np.diag([-1, -3]))
    assert built.alpha == 0.5 and built.translation == (0.2, 0.35)
    for side, sign in (("F_A", 1), ("F_B", -1)):
        stretches = np.linalg.svd(built.strain_state[side][:2, :2], compute_uv=False)
        np.testing.assert_allclose(np.sort(np.log(stretches)), np.sort(sign * chosen.principal_strains / 2),
                                   rtol=0, atol=1e-10)
    check_build(check_poscar(completed / "selected", built))
    for size, number in ((1, 2), (2, 3), (4, 2)):
        table = rows(completed / f"comparison/scope-{size}.csv")
        pool = [m for search in searches[:size] for m in search]
        assert [r["occurrence_id"] for r in table] == [m.occurrence_id for m in pool]
        assert [r["is_pareto"] for r in table] == [str(m.is_pareto) for m in pool]
        # Independent dominance check at CALM's 12-decimal comparison precision.
        points = [(m.n_atoms, round(m.d_cell, 12)) for m in pool]
        flags = [not any(a <= x and b <= y and (a < x or b < y) for a, b in points) for x, y in points]
        assert sum(flags) == number
        assert [r["pooled_pareto"] for r in table] == list(map(str, flags))
        pick, = [r for r in table if r["chosen"] == "True"]
        assert pick["occurrence_id"] == chosen.occurrence_id and pick["pooled_pareto"] == str(size < 4)
        with Image.open(completed / f"comparison/scope-{size}.png") as image:
            assert image.format == "PNG"
            image.verify()


def test_energy_handoffs_and_normalization(completed):
    with calm.open_project(completed / "cu-ni.calm", read_only=True) as project:
        built, registry, refined, relaxation, relaxed, raw, refs, adhesion = [
            project.load(name) for name in ("built", "registry", "refined", "relaxation", "relaxed",
                                            "raw", "refs", "adhesion")]
    assert registry.status == "completed" and registry.source_interface.scientific_id == built.scientific_id
    samples = rows(completed / "registry/samples.csv")
    assert len(samples) == 17
    best = min(samples, key=lambda r: float(r["objective_value"]))
    np.testing.assert_allclose(json.loads(best["translation"]), refined.translation, rtol=0, atol=1e-8)
    assert refined.scientific_id == registry.best_interface.scientific_id == relaxation.input_interface.scientific_id
    assert relaxation.converged and relaxation.max_force_eV_per_A <= 0.05
    assert relaxed.scientific_id == relaxation.interface.scientific_id == raw.interface.scientific_id
    for folder, model in (("registry", refined), ("relaxed", relaxed)):
        assert model.candidate.occurrence_id == built.candidate.occurrence_id
        exported = check_poscar(completed / folder, model)
        np.testing.assert_allclose(exported.cell, built.to_ase().cell, rtol=0, atol=1e-10)
    assert sorted(ref.side for ref in refs.references) == ["a", "b"]
    assert all(ref.convergence_evidence["converged"] and ref.convergence_evidence["cell_fixed"]
               and ref.vacuum_padding_A == 8 for ref in refs.references)
    area = np.linalg.norm(np.cross(*relaxed.to_ase().cell[:2]))
    expected = (sum(ref.total_energy_eV for ref in refs.references) - raw.total_energy_eV) / (2 * area)
    assert adhesion.n_interfaces == 2 and adhesion.value_eV_per_A2 == pytest.approx(expected, abs=1e-12)
    summary, = rows(completed / "adhesion.csv")
    assert float(summary["mean_J_per_m2"]) == pytest.approx(expected * 16.02176634, rel=1e-7)


def test_missing_and_partially_extended_study(completed, tmp_path):
    root = tmp_path / "outputs"
    lesson(root, 2, fail="python 01_start_study.py")
    assert not root.exists()
    lesson(root, 1, calls=2)
    lesson(root, 3, fail="python 02_reopen_and_select.py")
    lesson(root, 2)
    with calm.open_project(completed / "cu-ni.calm", read_only=True) as source:
        one = source.load("110-110")
    with calm.open_project(root / "cu-ni.calm") as project:
        project.save(one, name="110-110")
    before = initial_state(root)
    assert "Added 1 search" in lesson(root, 3, calls=1)
    assert "Added 0 searches" in lesson(root, 3)
    assert initial_state(root) == before
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        assert project.load("110-110").scientific_id == one.scientific_id
        empty = project.load("110-111")
        assert empty.complete and empty.n_admitted == 0 and not empty.truncated
    lesson(root, 1, fail="Preserving")
    lesson(root, 2, fail="Preserving")


@pytest.mark.parametrize("problem", ["wrong pair", "truncated"])
def test_refuse_incompatible_saved_population(completed, tmp_path, problem):
    lesson(tmp_path / "outputs", 1, calls=2)
    lesson(tmp_path / "outputs", 2)
    with calm.open_project(completed / "cu-ni.calm", read_only=True) as source:
        search = source.load("100-111" if problem == "wrong pair" else "110-110")
    message = "Incompatible surface"
    if problem == "truncated":
        search = calm.search_interfaces(search.surface_a, search.surface_b, max_supercell_index=6,
                                        max_principal_strain=0.05, max_atoms=48, max_candidates=1)
        assert search.complete and search.truncated and search.n_retained == 1
        message = "incomplete or truncated"
    with calm.open_project(tmp_path / "outputs/cu-ni.calm") as project:
        project.save(search, name="110-110")
    lesson(tmp_path / "outputs", 3, fail=message)
    with calm.open_project(tmp_path / "outputs/cu-ni.calm", read_only=True) as project:
        assert "110-111" not in project.names()


def test_wrong_shift_of_same_occurrence_is_rejected(completed, tmp_path):
    # Build another small study with the original build saved in place of the refined result.
    lesson(tmp_path / "outputs", 1, calls=2)
    lesson(tmp_path / "outputs", 2)
    with calm.open_project(completed / "cu-ni.calm", read_only=True) as source:
        registry = source.load("registry")
    with calm.open_project(tmp_path / "outputs/cu-ni.calm") as project:
        built = project.load("built")
        assert built.candidate.occurrence_id == registry.best_interface.candidate.occurrence_id
        assert built.scientific_id != registry.best_interface.scientific_id
        project.save(registry, name="registry")
        project.save(built, name="refined")
    lesson(tmp_path / "outputs", 6, fail="Saved geometry or occurrence differs")
    assert not (tmp_path / "outputs/relaxed").exists()


def test_study_setting_follows_scripts_from_another_directory(tmp_path):
    scripts = tmp_path / "with_project"
    scripts.mkdir()
    helper = ROOT / PROJECT / "_study.py"
    (scripts / helper.name).write_text(helper.read_text().replace('/ "outputs"', '/ "second-run"'))
    for name in TRACKS[PROJECT][:2]:
        script = scripts / f"{name}.py"
        copyfile(ROOT / PROJECT / script.name, script)
        result = subprocess.run([sys.executable, str(script)], cwd=tmp_path, text=True, capture_output=True, timeout=120)
        assert result.returncode == 0, result.stderr
        assert "with_project/second-run/cu-ni.calm" in result.stdout
    assert (scripts / "second-run/selected/POSCAR").is_file()
    assert not (scripts / "outputs").exists()
    assert set(tmp_path.iterdir()) == {scripts}
