"""Contracts for the canonical greenfield tutorial programs."""

from __future__ import annotations

import ast
from collections import Counter, defaultdict
import csv
import importlib.util
import json
import os
import runpy
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[2]
TUTORIAL_ROOT = ROOT / "examples" / "with_project"
EXPECTED_ROOT = TUTORIAL_ROOT / "expected"
SCRIPTS = {
    "first-interface": TUTORIAL_ROOT / "01_first_interface.py",
    "compare-candidates": TUTORIAL_ROOT / "02_compare_candidates.py",
    "refine-relax-evaluate": TUTORIAL_ROOT / "03_refine_relax_evaluate.py",
}
RUN_CALCULATOR_TUTORIAL = (
    os.environ.get("CALM_RUN_CALCULATOR_TUTORIAL") == "1"
)


def _expectation(name: str) -> dict[str, object]:
    return json.loads(
        (EXPECTED_ROOT / f"{name}.json").read_text(encoding="utf-8")
    )


def _run(script: Path, work_dir: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        filter(None, (str(ROOT), env.get("PYTHONPATH")))
    )
    env.setdefault("MPLBACKEND", "Agg")
    return subprocess.run(
        [
            sys.executable,
            str(script),
            "--work-dir",
            str(work_dir),
            "--reset",
            *extra,
        ],
        cwd=work_dir.parent,
        env=env,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=900,
        check=False,
    )



def _assert_section_spacing(stderr: str, *headings: str) -> None:
    lines = stderr.splitlines()
    positions = [lines.index(heading) for heading in headings]
    assert positions == sorted(positions)
    for index in positions:
        assert index > 0 and lines[index - 1] == ""


def _require_science_environment() -> None:
    for module in ("ase", "spglib", "scipy", "sqlalchemy"):
        if importlib.util.find_spec(module) is None:
            pytest.skip(f"greenfield tutorial execution requires {module}")


def _assert_summary(name: str, work_dir: Path) -> dict[str, object]:
    summary_path = work_dir / "outputs" / "run-summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    expected = _expectation(name)
    assert summary["schema_version"] == "calm.tutorial_run.v1"
    assert summary["tutorial"] == name
    assert summary["structures"] == expected["structures"]
    assert summary["calculator_required"] is expected["calculator_required"]
    artifacts = set(summary["artifacts"])
    assert set(expected["required_artifacts"]).issubset(artifacts)
    required_stage = expected.get("required_interface_stage")
    if required_stage is not None:
        assert summary["interface_stage"] == required_stage
    return summary


def test_greenfield_tutorial_inventory_and_expectations_are_exact() -> None:
    scripts = {
        path.name
        for path in TUTORIAL_ROOT.glob("*.py")
        if not path.name.startswith("_")
    }
    assert scripts == {
        "01_first_interface.py",
        "02_compare_candidates.py",
        "03_refine_relax_evaluate.py",
    }
    fixtures = {path.stem for path in EXPECTED_ROOT.glob("*.json")}
    assert fixtures == set(SCRIPTS)
    for name in SCRIPTS:
        expected = _expectation(name)
        assert expected["schema_version"] == "calm.tutorial_expectation.v1"
        assert expected["tutorial"] == name


def test_tutorial_sources_use_only_the_top_level_calm_api() -> None:
    for name, path in SCRIPTS.items():
        text = path.read_text(encoding="utf-8")
        tree = ast.parse(text, filename=str(path))
        imports = [
            node
            for node in ast.walk(tree)
            if isinstance(node, (ast.Import, ast.ImportFrom))
        ]
        for node in imports:
            if isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith("calm."), (name, node.module)
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("calm."), (name, alias.name)
        assert any(
            isinstance(node, ast.Import) and any(alias.name == "calm" and alias.asname is None for alias in node.names)
            for node in tree.body
        ), name
        assert "tutorial_structure" in text
        assert "examples/Structures" not in text
        assert "examples/in_memory/Structures" not in text
        assert "EXAMPLES_DIR" not in text
        assert "Material.from_file" not in text


def test_first_interface_reads_identity_from_the_saved_project_record() -> None:
    text = SCRIPTS["first-interface"].read_text(encoding="utf-8")
    assert "saved = project.load(name)" in text
    assert "write_interface_report(project_dir, search_name, len(search), saved)" in text
    assert "interface = interfaces.get(" not in text


def test_each_tutorial_is_independently_runnable_by_contract(tmp_path: Path) -> None:
    _require_science_environment()
    for name, script in SCRIPTS.items():
        result = _run(script, tmp_path / name, "--help")
        assert result.returncode == 0, result.stderr
        assert not result.stderr
        assert "--work-dir" in result.stdout and "--reset" in result.stdout
        assert ("--plot" in result.stdout) == (name == "compare-candidates")
        assert not (tmp_path / name).exists()


def test_first_interface_tutorial_executes_without_calculator(tmp_path: Path) -> None:
    _require_science_environment()
    work_dir = tmp_path / "first"
    work_dir.mkdir()
    previous = work_dir / "previous-run"
    previous.touch()
    result = _run(SCRIPTS["first-interface"], work_dir)
    assert not previous.exists()
    assert result.returncode == 0, (
        f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
    _assert_section_spacing(result.stderr, "Prepare bulk surfaces", "Match and build",
                            "Save and reload the project", "Result")
    summary = _assert_summary("first-interface", work_dir)
    assert summary["interface_stage"] == "built"
    assert summary["candidate_count"] == 60
    assert sum(line.startswith("Search ") for line in result.stderr.splitlines()) == 1
    assert result.stderr.count("60 of 60 matches retained") == 1
    assert result.stderr.count("88 atoms · 42.49 Å²") == 1
    assert "initial A/B gap 1.5 Å · periodic B/A gap 1.5 Å" in result.stderr
    assert result.stderr.count("Interface saved") == 1
    assert "Reloaded first-interface_0000 at stage 'built'" in result.stdout
    assert "first-interface_0000.vasp" in result.stdout
    for checkpoint in (
        "(1, 0, 0) bottom LiF top LiF", "(1, 0, 0) bottom O top Li₂",
        "60 admitted, 60 retained", "5 4 surface cells, mismatch 0.01916",
        "Gaps 1.5 1.5 Å",
    ):
        assert checkpoint in result.stdout
    from ase.io import read

    atoms = read(work_dir / "outputs/first-interface_0000.vasp", format="vasp")
    assert len(atoms) == 5 * 8 + 4 * 12
    assert atoms.cell.cellpar() == pytest.approx(
        [6.5186, 6.5186, 17.2691, 90, 90, 90], abs=0.00005
    )
    # Measure the actual contacts along the stacking normal in this POSCAR.
    planes = defaultdict(Counter)
    for atom in atoms:
        planes[round(float(atom.z), 6)][atom.symbol] += 1
    heights = sorted(planes)
    assert [planes[z] for z in heights] == (
        [{"Li": 5, "F": 5}] * 4 + [{"O": 4}, {"Li": 8}] * 4
    )
    assert heights[4] - heights[3] == pytest.approx(1.5, abs=1e-6)
    assert heights[0] + atoms.cell[2, 2] - heights[-1] == pytest.approx(1.5, abs=1e-6)
    assert "matches retained" not in result.stdout and "Reloaded" not in result.stderr


@pytest.fixture(scope="module")
def comparison(tmp_path_factory):
    _require_science_environment()
    work_dir = tmp_path_factory.mktemp("compare")
    result = _run(SCRIPTS["compare-candidates"], work_dir)
    assert result.returncode == 0, (
        f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
    _assert_section_spacing(result.stderr, "Search surface matches", "Save and filter matches", "Results")
    assert result.stderr.count("index ≤ 20") == 1
    assert result.stderr.count("429 of 429 matches retained") == 1
    assert "4 retained on front" in result.stderr
    assert not any(
        line.startswith(("Surfaces", "Project", "Build", "Export"))
        for line in result.stderr.splitlines()
    )
    assert "matches retained" not in result.stdout and "Shortlisted" not in result.stderr
    return work_dir, result.stdout


def test_compare_candidates_tutorial_executes_independently(comparison) -> None:
    work_dir, stdout = comparison
    summary = _assert_summary("compare-candidates", work_dir)
    assert int(summary["candidate_count"]) >= int(summary["pareto_count"]) >= 1
    assert int(summary["shortlist_count"]) >= 1
    output = work_dir / "outputs"
    with (output / "candidates-all.csv").open(newline="", encoding="utf-8") as stream:
        expected = sum(float(row["max_principal_strain"]) <= 0.08 for row in csv.DictReader(stream))
    assert expected == 52
    assert "Shortlisted 3 of 4 Pareto matches." in stdout.splitlines()
    assert "Built 88 atoms at maximum strain 0.01916." in stdout.splitlines()
    assert f"{expected} saved matches meet the strain limit." in stdout.splitlines()
    assert "candidate-pareto.png" not in summary["artifacts"]


def test_optional_pareto_plot_uses_the_same_shortlist(tmp_path: Path, comparison) -> None:
    plain, _ = comparison
    pytest.importorskip("matplotlib")
    work_dir = tmp_path / "plot"
    result = _run(SCRIPTS["compare-candidates"], work_dir, "--plot")
    assert result.returncode == 0, result.stderr
    summary = _assert_summary("compare-candidates", work_dir)
    output = work_dir / "outputs"
    for artifact in (
        "candidates-all.csv", "candidates-pareto.csv", "candidates-shortlist.csv",
        "selected.vasp", "selected.vasp.json",
    ):
        assert (output / artifact).read_bytes() == (plain / "outputs" / artifact).read_bytes()
    with (output / "candidates-shortlist.csv").open(newline="", encoding="utf-8") as stream:
        assert next(csv.DictReader(stream))["occurrence_id"] == summary["selected_candidate"]
    assert "candidate-pareto.png" in summary["artifacts"]
    assert (output / "candidate-pareto.png").read_bytes().startswith(b"\x89PNG\r\n\x1a\n")


@pytest.mark.skipif(
    not RUN_CALCULATOR_TUTORIAL,
    reason=(
        "The ASE EMT tutorial is opt-in. Set "
        "CALM_RUN_CALCULATOR_TUTORIAL=1 to execute it."
    ),
)
def test_refine_relax_evaluate_tutorial_executes(tmp_path: Path) -> None:
    _require_science_environment()
    work_dir = tmp_path / "advanced"
    result = _run(SCRIPTS["refine-relax-evaluate"], work_dir)
    assert result.returncode == 0, (
        f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    )
    _assert_section_spacing(result.stderr, "Prepare Cu and Ni surfaces", "Match and build",
                            "Refine strain and registry", "Relax at fixed cell",
                            "Evaluate energy and references", "Results")
    summary = _assert_summary("refine-relax-evaluate", work_dir)
    assert summary["calculator"] == "ase:EMT"
    assert summary["reference_convention"] == (
        "work_of_adhesion_relaxed_surfaces"
    )
    assert summary["refinement_ok"] is True
    assert result.stderr.count("3/3 valid · best sampled alpha=1.0") == 1
    assert "initial + 16 proposals" in result.stderr
    assert "best sampled fractional shift" in result.stderr
    with (work_dir / "outputs" / "relaxation-results.csv").open(newline="", encoding="utf-8") as stream:
        relaxation, = csv.DictReader(stream)
    assert f"Converged · {relaxation['n_steps']} steps" in result.stderr and "target 0.5 eV/Å" in result.stderr
    assert "Project" not in result.stderr
    assert "best sampled" not in result.stdout
    assert f"Maximum force = {float(relaxation['max_force_eV_per_A']):.4f} eV/Å" in result.stdout
    assert "EMT demonstration work of adhesion = 2.0207 J/m²" in result.stdout
    for field, filename in (
        ("relaxation_results", "relaxation-results.csv"),
        ("raw_energy_results", "raw-energies.csv"),
        ("thermodynamic_results", "work-of-adhesion.csv"),
    ):
        with (work_dir / "outputs" / filename).open(newline="", encoding="utf-8") as stream:
            assert summary[field] == len(list(csv.DictReader(stream))) == 1


def test_canonical_tutorial_work_directories_live_under_examples() -> None:
    for name, script in SCRIPTS.items():
        assert f'parse_args("{name}",' in script.read_text(encoding="utf-8")
    helper = runpy.run_path(str(TUTORIAL_ROOT / "_support.py"))
    assert helper["WORK_ROOT"] == ROOT / "examples" / "work"
    support = (TUTORIAL_ROOT / "_support.py").read_text(encoding="utf-8")
    assert 'WORK_ROOT = EXAMPLES_ROOT / "work"' in support
    assert "default=WORK_ROOT / lesson" in support

    public_text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (ROOT / "docs" / "learn").glob("*.md")
    )
    public_text += (ROOT / "README.md").read_text(encoding="utf-8")
    public_text += (ROOT / "examples" / "README.md").read_text(encoding="utf-8")
    for name in SCRIPTS:
        assert f"--work-dir examples/work/{name}" in public_text
    assert "--work-dir calm-first-interface" not in public_text
    assert "--work-dir calm-compare-candidates" not in public_text
    assert "--work-dir calm-refine-relax-evaluate" not in public_text
    assert "work/" in (ROOT / "examples" / ".gitignore").read_text(encoding="utf-8")
