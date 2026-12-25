"""Check separate processes, exact model handoffs and the changing comparison population."""

import csv
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile, copytree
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
import calm
def forbid_registry(*args, **kwargs):
    raise AssertionError("Unexpected registry refinement")
if not sys.argv[1].startswith("06_"):
    calm.search_registry = forbid_registry
search = importlib.import_module("calm.interface.search")
original = search.find_prototypes
def count(*args, **kwargs):
    print("ENUMERATION", flush=True)
    return original(*args, **kwargs)
search.find_prototypes = count
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""


def lesson(root, step, *, track=PROJECT, calls=0, fail=None, edit=None, scanned=False):
    script = TRACKS[track][step - 1] + ".py"
    directory = root if track == MEMORY else root.parent
    directory.mkdir(exist_ok=True)
    source = (ROOT / track / script).read_text()
    if edit:
        old, new = edit
        assert source.count(old) == 1
        source = source.replace(old, new)
    (directory / script).write_text(source)
    if track == PROJECT:
        assert root.name == "outputs"
        helper = (ROOT / track / "_study.py").read_text()
        if scanned:
            helper = helper.replace("USE_SCAN = False", "USE_SCAN = True")
        (directory / "_study.py").write_text(helper)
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
    scaled = atoms.get_scaled_positions(wrap=False)
    assert np.all((scaled >= -1e-15) & (scaled < 1.0))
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
        # Matplotlib can report one slow cache build on a fresh installation.
        allowed = "Matplotlib is building the font cache; this may take a moment.\n"
        assert result.stderr in ("", allowed), result.stderr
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
    check_build(model.to_ase())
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
    for step in (4, 6, 7, 8):
        lesson(root, step)
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        before = {name: project.lineage(name).root_content_id for name in project.names()}
        attempts = project.history()
    assert "Mean excess" in lesson(root, 9)
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        assert before == {name: project.lineage(name).root_content_id for name in before}
        assert project.history()[:len(attempts)] == attempts
        assert [event["operation"] for event in project.history()[len(attempts):]] == [
            "evaluate_reference_energies", "derive_interfacial_energy",
        ]
    assert initial_state(root) == initial
    return root


def test_preserved_pick_and_saved_scopes(completed):
    with calm.open_project(completed / "cu-ni.calm", read_only=True) as project:
        history = project.history()
        assert not any(event["operation"] == "scan_strain_partition" for event in history)
        registry, = [event for event in history if event.get("requested_name") == "registry"]
        assert registry["saved_name"] == "registry"
        assert project.check_reuse(project.load("built"), operation="search_registry", name="registry",
                                   settings=project.load("registry").settings)["decision"] == "verified"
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


@pytest.fixture(scope="module")
def scanned(completed, tmp_path_factory):
    root = tmp_path_factory.mktemp("scanned-cu-ni") / "outputs"
    copytree(completed, root)
    lesson(root, 6, scanned=True, fail="python 05_scan_strain_partition.py")
    lesson(root, 5, edit=('rows = scan.to_rows()', 'raise SystemExit("paused")'), fail="paused")
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        attempt = project.history()[-1]["attempt_id"]
        original = project.lineage("strain-scan").root_content_id
    assert "Lowest sampled total energy at α = 0." in lesson(root, 5)
    lesson(root, 5, fail="Preserving")
    for step in (6, 7, 8, 9):
        assert "outputs/scanned" in lesson(root, step, scanned=True)
    lesson(root, 9, scanned=True, fail="Preserving")
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        scan = project.load("strain-scan")
        assert project.lineage(scan).root_content_id == original
        assert project.history(scan)[-1]["reuse"]["attempt_id"] == attempt
        with calm.open_project(completed / "cu-ni.calm", read_only=True) as fixed:
            for name in fixed.names():
                assert project.lineage(name).root_content_id == fixed.lineage(name).root_content_id
    for path in completed.rglob("*"):
        if path.is_file() and "cu-ni.calm" not in path.parts:
            assert (root / path.relative_to(completed)).read_bytes() == path.read_bytes()
    return root


def test_scan_keeps_correspondence_and_reproduces_total_energy(scanned):
    from ase.calculators.emt import EMT

    with calm.open_project(scanned / "cu-ni.calm", read_only=True) as project:
        built = project.load("built")
        scan = project.load("strain-scan")
        assert project.lineage(scan.source_interface).root_content_id == project.lineage("built").root_content_id
        assert project.load("pick").one().occurrence_id == built.candidate.occurrence_id
        assert built.alpha == 0.5
    grid = rows(scanned / "partition/samples.csv")
    values = []
    for alpha, point, row in zip(np.linspace(0, 1, 5), scan.points, grid, strict=True):
        model = point.interface
        assert model.alpha == point.alpha == float(row["alpha"]) == alpha
        assert model.candidate.occurrence_id == built.candidate.occurrence_id
        assert model.translation == built.translation
        atoms = model.to_ase()
        check_build(atoms)
        for side, weight in (("F_A", alpha), ("F_B", alpha - 1)):
            stretch = np.linalg.svd(model.strain_state[side][:2, :2], compute_uv=False)
            expected = weight * built.candidate.principal_strains
            np.testing.assert_allclose(np.sort(np.log(stretch)), np.sort(expected), rtol=0, atol=1e-10)
        atoms.calc = EMT()
        area = np.linalg.norm(np.cross(*atoms.cell[:2]))
        energy = atoms.get_potential_energy()
        # The two unstrained fcc surface supercells have 4 and 3 primitive repeats.
        cu_area, ni_area = 2 * 3.61**2, 3 * 3.52**2 / np.sqrt(2)
        assert area == pytest.approx(cu_area**(1 - alpha) * ni_area**alpha, abs=1e-10)
        values.append(energy)
        assert row["objective"] == "total_energy_eV" and row["objective_units"] == "eV"
        assert float(row["area_A2"]) == pytest.approx(area, abs=1e-10)
        assert float(row["total_energy_eV"]) == pytest.approx(energy, abs=1e-10)
        assert float(row["objective_value"]) == pytest.approx(values[-1], abs=1e-10)
    assert np.argmin(values) == 0 and scan.require_best_interface().alpha == 0
    check_poscar(scanned / "partition", scan.require_best_interface())


@pytest.mark.parametrize("problem", ["partial", "shift", "fixed registry", "legacy density"])
def test_scanned_route_refuses_incompatible_predecessor(completed, tmp_path, monkeypatch, problem):
    from dataclasses import replace

    from ase.calculators.emt import EMT

    root = tmp_path / "outputs"
    copytree(completed, root)
    with calm.open_project(root / "cu-ni.calm", create=False) as project:
        source = project.load("built")
        if problem == "partial":
            original = EMT.get_potential_energy

            def fail_midpoint(self, atoms, *args, **kwargs):
                if atoms.info["calm:interface_construction"]["settings"]["alpha"] == 0.5:
                    raise calm.CalculationError("midpoint failed")
                return original(self, atoms, *args, **kwargs)

            monkeypatch.setattr(EMT, "get_potential_energy", fail_midpoint)
        elif problem == "shift":
            source = source.candidate.build(settings=replace(source.settings, translation=(.1, .25)))
        elif problem == "fixed registry":
            for name in ("registry", "refined"):
                project.save(project.load(name), name="scanned-" + name)
        settings = calm.StrainPartitionSettings(
            target_metric=("potential_energy_density_eV_per_A2" if problem == "legacy density" else "total_energy_eV"),
            alphas=(0., .25, .5, .75, 1.),
        )
        scan = calm.scan_strain_partition(source, potential=project.potential, settings=settings)
        project.save(scan, name="strain-scan")
        before = project.history()
    message = {
        "partial": "4 of 5 samples usable",
        "shift": "Saved geometry or occurrence differs",
        "fixed registry": "Saved geometry or occurrence differs",
        "legacy density": "Preserving the saved potential_energy_density_eV_per_A2 scan",
    }[problem]
    lesson(root, 7 if problem == "fixed registry" else 6, scanned=True, fail=message)
    if problem == "legacy density":
        lesson(root, 5, fail=message)
        assert not (root / "partition").exists()
    assert not (root / "scanned").exists()
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        assert project.history() == before


def test_incomplete_managed_scan_is_recoverable(completed, tmp_path):
    root = tmp_path / "outputs"
    copytree(completed, root)
    interrupt = ("import calm", """import calm
from ase.calculators.emt import EMT
original = EMT.get_potential_energy
def fail_midpoint(self, atoms, *args, **kwargs):
    if atoms.info["calm:interface_construction"]["settings"]["alpha"] == 0.5:
        raise calm.CalculationError("midpoint failed")
    return original(self, atoms, *args, **kwargs)
EMT.get_potential_energy = fail_midpoint""")
    report = lesson(root, 5, edit=interrupt, fail="4 of 5 samples usable")
    assert "strain-scan-attempt-1" in report and "4/5 usable" in report
    assert "α = 0.5" in report and "midpoint failed" in report
    assert not (root / "partition").exists()
    lesson(root, 6, scanned=True, fail="python 05_scan_strain_partition.py")
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        assert "strain-scan" not in project.names()
        failed = project.history()[-1]
        assert failed["requested_name"] == "strain-scan"
    lesson(root, 5)
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        assert failed in project.history()
        assert project.load("strain-scan").require_best_interface().alpha == 0


def test_scanned_energies_reject_fixed_relaxation(completed, tmp_path):
    root = tmp_path / "outputs"
    copytree(completed, root)
    lesson(root, 5)
    lesson(root, 6, scanned=True)
    with calm.open_project(root / "cu-ni.calm", create=False) as project:
        for name in ("relaxation", "relaxed"):
            project.save(project.load(name), name="scanned-" + name)
        before = project.history()
    for step in (8, 9):
        lesson(root, step, scanned=True, fail="Saved geometry or occurrence differs")
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        assert "scanned-raw" not in project.names()
        assert project.history() == before


@pytest.fixture(params=["fixed", "scanned"])
def route(request, completed):
    if request.param == "scanned":
        root = request.getfixturevalue("scanned")
        return root, root / "scanned", "scanned-"
    return completed, completed, ""


def test_energy_handoffs_and_normalization(route):
    from ase.calculators.emt import EMT

    root, output, prefix = route
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        built = project.load("strain-scan").require_best_interface() if prefix else project.load("built")
        registry, refined, relaxation, relaxed, raw, refs, adhesion = [
            project.load(prefix + name) for name in ("registry", "refined", "relaxation", "relaxed",
                                            "raw", "refs", "adhesion")]
        for actual, expected in ((registry.source_interface, built), (registry.require_best_interface(), refined),
                                 (relaxation.input_interface, refined), (relaxed, raw.interface),
                                 (refs.interface, relaxed), (adhesion.energy, raw)):
            assert project.lineage(actual).root_content_id == project.lineage(expected).root_content_id
        bulk = project.load(prefix + "strained-bulks")
    uid = raw.calculator_evidence["calculator_uid"]
    fixed = calm.RelaxSettings(fmax=0.05, steps=200, relax_cell=False)
    request = dict(convention=refs.convention, calculator_uid=uid, reference_vacuum=8.0, surface_relaxation=fixed)
    assert refs.require_source(relaxation, **request) is refs
    assert bulk.require_source(relaxation, convention=bulk.convention, calculator_uid=uid) is bulk
    assert len(repr(refs)) < 200
    for change in (dict(reference_vacuum=10), dict(convention=bulk.convention), dict(calculator_uid="other"),
                   dict(surface_relaxation=calm.RelaxSettings(fmax=.04, steps=200, relax_cell=False)),
                   dict(surface_relaxation=calm.RelaxSettings(fmax=.05, steps=201, relax_cell=False))):
        with pytest.raises(ValueError):
            refs.require_source(relaxation, **(request | change))
    with pytest.raises(ValueError):
        bulk.require_source(relaxation, convention=bulk.convention, calculator_uid=uid, reference_vacuum=8)
    assert registry.status == "completed" and registry.source_interface.scientific_id == built.scientific_id
    samples = rows(output / "registry/samples.csv")
    assert len(samples) == 17
    best = min(samples, key=lambda r: float(r["objective_value"]))
    np.testing.assert_allclose(json.loads(best["translation"]), refined.translation, rtol=0, atol=1e-8)
    assert refined.scientific_id == registry.best_interface.scientific_id == relaxation.input_interface.scientific_id
    assert relaxation.converged and relaxation.max_force_eV_per_A <= 0.05
    assert relaxed.scientific_id == relaxation.interface.scientific_id == raw.interface.scientific_id
    for folder, model in (("registry", refined), ("relaxed", relaxed)):
        assert model.candidate.occurrence_id == built.candidate.occurrence_id
        exported = check_poscar(output / folder, model)
        np.testing.assert_allclose(exported.cell, built.to_ase().cell, rtol=0, atol=1e-10)
    assert sorted(ref.side for ref in refs.references) == ["a", "b"]
    assert all(ref.convergence_evidence["converged"] and ref.convergence_evidence["cell_fixed"]
               and ref.vacuum_padding_A == 8 for ref in refs.references)
    area = np.linalg.norm(np.cross(*relaxed.to_ase().cell[:2]))
    isolated = []
    for ref in refs.references:
        atoms = ref.atoms.copy()
        atoms.calc = EMT()
        isolated.append(atoms.get_potential_energy())
        assert ref.total_energy_eV == pytest.approx(isolated[-1], abs=1e-10)
    expected = (sum(isolated) - raw.total_energy_eV) / (2 * area)
    assert adhesion.value_J_per_m2 == pytest.approx(1.939364 if prefix else 1.846904, abs=1e-6)
    assert adhesion.n_interfaces == 2 and adhesion.value_eV_per_A2 == pytest.approx(expected, abs=1e-12)
    summary, = rows(output / "adhesion.csv")
    excess, = rows(output / "interfacial-energy.csv")
    for key in ("interface_id", "occurrence_id", "calculator_uid", "area_A2", "contacts", "joined_eV"):
        assert summary[key] == excess[key]
    assert summary["interface_id"] == relaxed.scientific_id
    assert summary["occurrence_id"] == relaxed.candidate.occurrence_id
    assert summary["formula"] == refs.convention.formula
    assert float(summary["reference_vacuum_A"]) == 8
    assert summary["surfaces_converged"] == summary["joined_converged"] == "True"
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
    lesson(tmp_path / "outputs", 7, fail="Saved geometry or occurrence differs")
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


def test_retry_relaxation_retains_terminal_evidence(tmp_path):
    root = tmp_path / "outputs"
    lesson(root, 1, calls=2)
    lesson(root, 2)
    lesson(root, 6)
    short = ("steps=200", "steps=1")
    lesson(root, 7, edit=short, fail="python 07_relax_interface.py")
    assert not (root / "relaxed").exists()
    lesson(root, 8, fail="python 07_relax_interface.py")
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        assert {"relaxed", "relaxation", "adhesion"}.isdisjoint(project.names())
        before = {name: project.lineage(name).root_content_id
                  for name in (*NAMES[:2], "registry", "refined", "relaxation-attempt-1")}
        first = project.load("relaxation-attempt-1")
        assert not first.converged and first.n_steps == 1 and first.max_force_eV_per_A > 0.05
    lesson(root, 7, edit=short, fail="Saved relaxation-attempt-2")
    lesson(root, 7)
    lesson(root, 8)
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        for name, identity in before.items():
            assert project.lineage(name).root_content_id == identity
        for name in ("relaxation-attempt-1", "relaxation-attempt-2"):
            attempt = project.load(name)
            assert not attempt.converged and attempt.interface is None
            assert attempt.terminal_interface.scientific_id == first.terminal_interface.scientific_id
        accepted = project.load("relaxation")
        assert accepted.input_interface.scientific_id == first.input_interface.scientific_id
        assert accepted.settings.steps == 200 and accepted.max_force_eV_per_A <= 0.05
        assert accepted.require_converged().scientific_id == project.load("relaxed").scientific_id
        assert project.load("adhesion").value_J_per_m2 == pytest.approx(1.846904, abs=1e-6)


def test_mixed_sweeps_reuse_complete_pairs_and_refuse_partial_front(tmp_path):
    root = tmp_path / "outputs"
    # An unavailable shift fails only Ni(110). The second search must survive.
    bad_shift = ("shifts_b={NI110: 0,", "shifts_b={NI110: 999,")
    lesson(root, 1, edit=bad_shift, calls=1, fail="python 01_start_study.py")
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        assert set(project.names()) == {"cu-prep", "ni-prep", "100-111"}
        saved = project.lineage("100-111").root_content_id
    lesson(root, 2, fail="python 01_start_study.py")
    assert "Reusing 100-111" in lesson(root, 1, calls=1)
    assert initial_state(root)[1][0] == saved
    lesson(root, 2)
    # Ni(110) is already prepared. Simulate a failed enumeration without changing its shift.
    fail_one = ("import calm", """import calm
import calm.interface.orientations as orientations
real_search = orientations.search_interfaces
def fail_first(a, b, **kwargs):
    if tuple(b.miller) == (1, 1, 0):
        raise calm.UnsupportedOperationError("Enumeration unavailable")
    return real_search(a, b, **kwargs)
orientations.search_interfaces = fail_first""")
    lesson(root, 3, edit=fail_one, calls=1, fail="python 03_add_orientations.py")
    lesson(root, 4, fail="python 03_add_orientations.py")
    assert not (root / "comparison").exists()
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        assert "110-110" not in project.names()
        assert project.load("110-111").require_complete().n_admitted == 0
        empty = project.lineage("110-111").root_content_id
    assert "Added 1 search" in lesson(root, 3, calls=1)
    assert "Added 0 searches" in lesson(root, 3)
    lesson(root, 4)
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        assert project.lineage("110-111").root_content_id == empty


def test_comparisons_without_plots_keep_identical_tables(completed, tmp_path):
    no_plots = ("make_plots = True", "make_plots = False")
    for track, folder, calls in ((MEMORY, "orientations", 9), (PROJECT, "comparison", 0)):
        if track == MEMORY:
            reference = tmp_path / "plotted"
            lesson(reference, 4, track=MEMORY, calls=calls)
            baseline = reference / "outputs" / folder
            destination = tmp_path / "tables"
            output = destination / "outputs" / folder
        else:
            baseline = completed / folder
            destination = tmp_path / "outputs"
            output = destination / folder
            lesson(destination, 1, calls=2)
            lesson(destination, 2)
            lesson(destination, 3, calls=2)
        report = lesson(destination, 4, track=track, calls=calls, edit=no_plots)
        assert ".png" not in report
        expected = {p.name: p.read_bytes() for p in baseline.glob("*.csv")}
        assert expected and {p.name: p.read_bytes() for p in output.iterdir()} == expected


def test_recorded_calculations_have_verifiable_software_evidence(completed, tmp_path):
    with calm.open_project(completed / "cu-ni.calm", read_only=True) as project:
        for result in ("registry", "refs", "adhesion", "strained-bulks", "interface-excess", None):
            manifest = project.export_manifest(tmp_path / f"{result}.jsonl", result=result)
            assert calm.verify_manifest(manifest, potential=project.potential)["status"] == "match"


@pytest.mark.parametrize("completed_pairs", [0, 1])
def test_preparation_survives_interrupted_search(completed, tmp_path, completed_pairs):
    root = tmp_path / "outputs"
    interrupt = ("import calm", f"""import calm
import calm.interface.orientations as orientations
original = orientations.search_interfaces
remaining = {completed_pairs}
def stop(a, b, **kwargs):
    global remaining
    if not remaining:
        raise SystemExit("interrupted before next pair")
    remaining -= 1
    return original(a, b, **kwargs)
orientations.search_interfaces = stop""")
    lesson(root, 1, edit=interrupt, calls=completed_pairs, fail="interrupted before next pair")
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        first = project.history()
        assert [event["saved_name"] for event in first] == ["cu-prep", "ni-prep"]
        saved = {name: project.lineage(name).root_content_id for name in project.names()}
        assert set(saved) == {"cu-prep", "ni-prep", *NAMES[:completed_pairs]}
    lesson(root, 1, calls=2 - completed_pairs)
    lesson(root, 2)
    assert initial_state(root) == initial_state(completed)
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        for name, cid in saved.items():
            assert project.lineage(name).root_content_id == cid
        reused = [e for e in project.history()[len(first):] if e["operation"] == "optimize_bulk"]
        assert [event["reuse"]["attempt_id"] for event in reused] == [event["attempt_id"] for event in first]
        assert project.load("pick").one().occurrence_id == project.load("100-110")[1].occurrence_id


def test_resume_pair_only_study(completed, tmp_path):
    root = tmp_path / "outputs"
    with calm.open_project(completed / "cu-ni.calm", read_only=True) as project:
        seed = project.load("100-111")
    with calm.open_project(root / "cu-ni.calm", potential=calm.Potential("ase", "EMT")) as project:
        project.save(seed, name="100-111")
    lesson(root, 1, calls=1)
    assert initial_state(root) == initial_state(completed)
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        assert not project.history()
        assert set(project.names()) == set(NAMES[:2])


def test_corrupt_project_is_preserved(tmp_path):
    root = tmp_path / "outputs"
    path = root / "cu-ni.calm"
    path.mkdir(parents=True)
    database = path / "calm.sqlite"
    database.write_bytes(b"not a CALM project")
    lesson(root, 1, fail="Preserving")
    lesson(root, 2, fail="fresh directory")
    assert database.read_bytes() == b"not a CALM project"


def test_recover_between_registry_and_geometry_publication(tmp_path):
    root = tmp_path / "outputs"
    lesson(root, 1, calls=2)
    lesson(root, 2)
    lesson(root, 6, edit=('project.save(refined, name=stage("refined"))', 'raise SystemExit("interrupted")'),
           fail="interrupted")
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        original = project.lineage("registry").root_content_id
        attempt = project.history()[-1]["attempt_id"]
        assert "refined" not in project.names()
    lesson(root, 7, fail="python 06_refine_registry.py")
    lesson(root, 6)
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        assert project.lineage("registry").root_content_id == original
        registry = project.load("registry")
        assert project.history(registry)[-1]["reuse"]["attempt_id"] == attempt
        assert project.lineage("refined").root_content_id == project.lineage(registry.require_best_interface()).root_content_id


@pytest.mark.parametrize("stage", ["registry", "relaxation"])
def test_reject_wrong_result_source_even_with_matching_alias(tmp_path, stage):
    root = tmp_path / "outputs"
    lesson(root, 1, calls=2)
    lesson(root, 2)
    if stage == "relaxation":
        lesson(root, 6)
    with calm.open_project(root / "cu-ni.calm", create=False) as project:
        built = project.load("built")
        if stage == "registry":
            from dataclasses import replace

            shifted = built.candidate.build(settings=replace(built.settings, translation=(.1, .25)))
            settings = calm.RegistrySettings(steps=16, translation_step=.08, seed=20260801)
            result = project.calculate(shifted, settings=settings, operation="search_registry", name=stage)
            project.save(result.require_best_interface(), name="refined")
        else:
            assert built.translation != project.load("refined").translation
            settings = calm.RelaxSettings(fmax=.05, steps=200, relax_cell=False)
            result = project.calculate(built, settings=settings, operation="relax_interface", name=stage)
            project.save(result.require_converged(), name="relaxed")
        before = project.history()
    lesson(root, 7 if stage == "registry" else 8, fail="Saved geometry or occurrence differs")
    if stage == "relaxation":
        refused = lesson(root, 7, fail="Cannot reuse relaxation")
        assert "Reused the verified saved relaxation." not in refused
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        assert project.history() == before


def test_interfacial_energy_against_independent_emt_cells(route):
    from ase.build import bulk
    from ase.calculators.emt import EMT

    root, output, prefix = route
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        relaxed = project.load(prefix + "relaxation").require_converged()
        raw = project.load(prefix + "raw")
        refs = project.load(prefix + "strained-bulks")
        result = project.load(prefix + "interface-excess")
        assert project.lineage(result.energy).root_content_id == project.lineage(prefix + "raw").root_content_id
        assert project.lineage(result.references).root_content_id == project.lineage(prefix + "strained-bulks").root_content_id
        assert project.lineage(refs.interface).root_content_id == project.lineage(prefix + "relaxed").root_content_id
        assert project.check_reuse(relaxed, name=prefix + "raw", operation="evaluate_energy")["decision"] == "verified"
        assert project.load(prefix + "adhesion").convention.formula == "work_of_adhesion_relaxed_surfaces"
        uid = project.potential.identity()["calculator_uid"]

    atoms = relaxed.to_ase()
    assert atoms.symbols.formula.count() == {"Cu": 16, "Ni": 12}
    atoms.calc = EMT()
    joined = atoms.get_potential_energy()
    assert joined == pytest.approx(raw.total_energy_eV, abs=1e-10)
    area = np.linalg.norm(np.cross(*atoms.cell[:2]))
    x, y, _ = atoms.cell.lengths()
    # Independently stretch conventional fcc cells along the in-plane axes.
    # Cu(100) has 1 x 4 primitive repeats, Ni(110) has 1 x 3.
    cells = [
        ("a", "Cu", 16, 3.61, ((0, 1, 1), (0, 1, -1)), (x*np.sqrt(2), y*np.sqrt(2)/4)),
        ("b", "Ni", 12, 3.52, ((1, -1, 0), (0, 0, 1)), (x*np.sqrt(2), y/3)),
    ]
    totals = {}
    assert refs.origin == "calculated_strained_bulk"
    for ref, (side, symbol, count, edge, axes, lengths) in zip(refs.references, cells, strict=True):
        cell = bulk(symbol, "fcc", a=edge, cubic=True)
        for axis, length in zip(axes, lengths, strict=True):
            unit = np.asarray(axis) / np.linalg.norm(axis)
            cell.set_cell(cell.cell.array + (length - edge)*np.outer(unit, unit), scale_atoms=True)
        cell.calc = EMT()
        totals[symbol] = cell.get_potential_energy()
        assert ref.side == side and ref.n_formula_units == count and ref.reference_formula_units == 4
        assert ref.atoms.pbc.all() and ref.calculator_evidence["calculator_uid"] == uid
        assert ref.total_energy_eV == pytest.approx(totals[symbol], abs=1e-10)
        assert ref.energy_eV_per_formula_unit == pytest.approx(totals[symbol] / 4, abs=1e-10)
    excess = joined - 4 * totals["Cu"] - 3 * totals["Ni"]
    gamma = excess / (2 * area)
    assert result.convention.formula == "interface_excess_strained_bulk" and result.n_interfaces == 2
    assert result.numerator_eV == pytest.approx(excess, abs=1e-10)
    assert result.value_eV_per_A2 == pytest.approx(gamma, abs=1e-10)
    assert result.value_J_per_m2 == pytest.approx(gamma * 16.02176634, abs=1e-9)
    row, = rows(output / "interfacial-energy.csv")
    assert row["interface_id"] == relaxed.scientific_id
    assert row["occurrence_id"] == relaxed.candidate.occurrence_id and row["calculator_uid"] == uid
    assert (row["n_cu"], row["n_ni"], row["contacts"]) == ("16", "12", "2")
    assert float(row["area_A2"]) == pytest.approx(area)
    assert float(row["mean_J_per_m2"]) == pytest.approx(gamma * 16.02176634, abs=1e-9)


def test_excess_without_adhesion_and_restart(tmp_path):
    root = tmp_path / "outputs"
    lesson(root, 9, fail="python 01_start_study.py")
    lesson(root, 1, calls=2)
    lesson(root, 2)
    lesson(root, 6)
    lesson(root, 9, fail="python 07_relax_interface.py")
    assert "Reused the verified saved relaxation." not in lesson(root, 7)
    lesson(root, 9, edit=('project.save(refs, name=stage("strained-bulks"))',
                          'project.save(refs, name=stage("strained-bulks"))\n            raise SystemExit("paused")'),
           fail="paused")
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        assert {"adhesion", "refs", "interface-excess"}.isdisjoint(project.names())
        before = project.history()
    lesson(root, 9)
    csv_path = root / "interfacial-energy.csv"
    original = csv_path.read_bytes()
    lesson(root, 9, fail="Preserving")
    csv_path.rename(root / "first.csv")
    lesson(root, 9)
    assert csv_path.read_bytes() == original
    lesson(root, 8)
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        assert project.history()[:len(before)] == before
        assert [e["operation"] for e in project.history()[len(before):]] == [
            "derive_interfacial_energy", "evaluate_reference_energies", "derive_interfacial_energy",
        ]
        assert project.load("adhesion").energy.total_energy_eV == project.load("interface-excess").energy.total_energy_eV


@pytest.mark.parametrize("problem", ["geometry", "calculator", "unverified"])
def test_excess_rejects_incompatible_total(tmp_path, problem):
    root = tmp_path / "outputs"
    lesson(root, 1, calls=2)
    for step in (2, 6, 7):
        lesson(root, step)
    edit = None
    with calm.open_project(root / "cu-ni.calm", create=False) as project:
        if problem == "calculator":
            edit = ('calm.Potential("ase", "EMT")', 'calm.Potential("ase", "EMT", options={"asap_cutoff": True})')
            project.calculate(project.load("relaxed"), name="raw")
            message = "Check the saved model and calculator"
        elif problem == "geometry":
            project.calculate(project.load("refined"), name="raw")
            message = "Cannot reuse raw (incompatible)"
        else:
            project.save(calm.evaluate_energy(project.load("relaxed"), potential=project.potential), name="raw")
            message = "Cannot reuse raw (unverifiable)"
        before = project.history()
    lesson(root, 9, edit=edit, fail=message)
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        assert project.history() == before
        assert {"strained-bulks", "interface-excess"}.isdisjoint(project.names())
    assert not (root / "interfacial-energy.csv").exists()


NO_EMT = ("import calm", """import calm
import sys
from ase.calculators.emt import EMT
def observe(frame, event, arg):
    if event == "call" and frame.f_code is EMT.calculate.__code__:
        raise AssertionError("unexpected EMT evaluation")
sys.setprofile(observe)""")


@pytest.mark.parametrize("scanned", [False, True])
def test_restart_between_named_saves(tmp_path, scanned):
    root = tmp_path / "outputs"
    lesson(root, 1, calls=2)
    lesson(root, 2, edit=("built = chosen.build", 'raise SystemExit("paused")\n        built = chosen.build'),
           fail="paused")
    lesson(root, 2)
    if scanned:
        lesson(root, 5)
    lesson(root, 6, scanned=scanned, edit=("calm.export(refined,", 'raise SystemExit("paused")\n        calm.export(refined,'),
           fail="paused")
    folder = root / "scanned" if scanned else root
    table = folder / "registry/samples.csv"
    before = table.read_bytes()
    lesson(root, 6, scanned=scanned, edit=NO_EMT)
    assert table.read_bytes() == before
    lesson(root, 7, scanned=scanned, edit=('project.save(relaxed, name=stage("relaxed"))',
                                          'raise SystemExit("before alias")'), fail="before alias")
    lesson(root, 8, scanned=scanned, fail="python 07_relax_interface.py")
    pause = NO_EMT[1] + """
def pause(*args, **kwargs):
    raise SystemExit("after alias")
calm.export = pause"""
    lesson(root, 7, scanned=scanned, edit=("import calm", pause), fail="after alias")
    assert "Reused the verified saved relaxation." in lesson(root, 7, scanned=scanned, edit=NO_EMT)
    target = folder / "relaxed/POSCAR"
    original = target.read_bytes()
    target.with_suffix(".json").rename(folder / "first.json")
    assert "Reused the verified saved relaxation." in lesson(root, 7, scanned=scanned, edit=NO_EMT)
    assert target.read_bytes() == original
    lesson(root, 8, scanned=scanned, edit=('project.save(refs, name=stage("refs"))',
           'project.save(refs, name=stage("refs"))\n            raise SystemExit("paused")'), fail="paused")
    lesson(root, 8, scanned=scanned, edit=NO_EMT)
    prefix = "scanned-" if scanned else ""
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        model = project.load(prefix + "relaxed")
        assert calm.verify_export(target.parent / "retry-1/POSCAR", source=model)
        assert sum(e["operation"] == "relax_interface" for e in project.history()) == 1
        assert sum(e["operation"] == "evaluate_reference_energies" for e in project.history()) == 1


def test_retry_failed_first_preparation(tmp_path):
    root = tmp_path / "outputs"
    inject = ("import calm", """import calm
from ase.calculators.emt import EMT
def fail(*args, **kwargs):
    raise RuntimeError("stopped copper")
EMT.calculate = fail""")
    lesson(root, 1, edit=inject, fail="stopped copper")
    lesson(root, 1, calls=2)
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        assert project.history()[0]["status"] == "failed"
        assert set(project.names()) == {"cu-prep", "ni-prep", "100-110", "100-111"}


def test_retry_nonconverged_nickel_keeps_copper(tmp_path):
    root = tmp_path / "outputs"
    inject = ("import calm", """import calm
from ase.optimize import BFGS
original = BFGS.run
def halt(self, **kwargs):
    if self.atoms[0].symbol == "Ni":
        self.atoms.positions[0, 0] += 0.1
        return False
    return original(self, **kwargs)
BFGS.run = halt""")
    lesson(root, 1, edit=inject, fail="did not converge")
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        copper, stopped = project.history()
        assert not stopped["converged"]
    lesson(root, 1, calls=2)
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        assert project.history()[:2] == (copper, stopped)
        assert project.history()[2]["reuse"]["attempt_id"] == copper["attempt_id"]
        assert stopped["saved_name"] in project.names()


def test_refuse_unrelated_preparation(tmp_path):
    root = tmp_path / "outputs"
    with calm.open_project(root / "cu-ni.calm", potential=calm.Potential("ase", "EMT")) as project:
        source = calm.Material.from_ase(calm.tutorial_structure("ni"))
        settings = calm.BulkOptimizationSettings(relax_cell=False, steps=100)
        project.calculate(source, operation="optimize_bulk", settings=settings, name="cu-prep", reuse=True)
        before = project.history()
    lesson(root, 1, fail="Preserving unrelated bulk preparation")
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        assert project.history() == before
        assert set(project.names()) == {"cu-prep"}
