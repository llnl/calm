"""Content contracts for the greenfield documentation home and install pages."""

from __future__ import annotations

import json
from math import log, sqrt
import re
from pathlib import Path
import sys
try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib

import numpy as np

from calm.calculators.registry import default_registry


ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
HOME = DOCS / "index.md"
INSTALL = DOCS / "install.md"
CONTRACT = ROOT / "engineering" / "architecture" / "historical-markdown-site.json"
STUB_MARKER = "Greenfield reconstruction:"


def _headings(path: Path) -> list[str]:
    return [
        line[3:].strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.startswith("## ")
    ]


def _contract() -> dict[str, object]:
    return json.loads(CONTRACT.read_text(encoding="utf-8"))


def test_home_and_install_pages_are_complete_and_follow_the_contract() -> None:
    contract = _contract()
    assert _headings(HOME) == contract["page_anatomy"]["home"]
    assert _headings(INSTALL) == contract["page_anatomy"]["install"]
    for path in (HOME, INSTALL):
        text = path.read_text(encoding="utf-8")
        assert STUB_MARKER not in text
        assert "calm-lede" in text
    assert "```" in INSTALL.read_text(encoding="utf-8")
    intro = HOME.read_text(encoding="utf-8")
    assert "```" not in intro and "coherent-supercell-matching.svg" in intro
    assert "LiF" not in intro and "Li₂O" not in intro


def test_home_routes_every_reader_mode_and_states_scientific_boundaries() -> None:
    text = HOME.read_text(encoding="utf-8")
    for target in (
        "learn/first-interface.md",
        "use/projects.md",
        "use/build-refine.md#construct-one-candidate",
        "use/searches.md#diagnose-an-empty-or-incomplete-search",
        "reference/troubleshooting-geometry.md",
        "understand/overview.md",
        "reference/public-api.md",
        "reference/supported-scope.md",
        "install.md",
    ):
        assert target in text
    introduction = " ".join(text.split()).split("## Using CALM")[0]
    for phrase in (
        "two independent in-plane translations",
        "misfit dislocations",
        "supercell index, atom count and strain",
        "unrelaxed",
        "machine-learning interatomic potentials (MLIPs)",
        "Atomic Simulation Environment (ASE) calculators",
        "preferred termination",
        "thermodynamic stability",
    ):
        assert phrase in introduction


def test_registry_setup_reproduces_both_worked_matches_and_partition(capsys) -> None:
    registry = DOCS / "understand/strain-registry.md"
    lesson = registry.read_text(encoding="utf-8").split("### Follow an oxygen across the boundary")[1]
    setup, follow = lesson.split("</details>", 1)
    assert "without a calculator or project" in setup
    code, = re.findall(r"```python\n(.*?)\n```", setup, flags=re.S)
    namespace = {}
    exec(compile(code, str(registry), "exec"), namespace)
    assert capsys.readouterr().out.strip() == "88 42.49"
    assert "`88 42.49`" in setup
    model = namespace["interface"]
    assert (model.candidate.k_a, model.candidate.k_b) == (5, 4)
    assert model.stage == "built"
    assert model.gap == model.periodic_gap == 1.5
    assert model.n_atoms == 5 * model.surface_a.n_atoms + 4 * model.surface_b.n_atoms
    expected_area = (5 * model.surface_a.area * 4 * model.surface_b.area) ** 0.5
    assert abs(model.area_A2 - expected_area) < 1e-8

    # For a square match the unstrained edges follow from the two areas.
    # Equal stretches distinguish the square from the other 88-atom match.
    derivation = (DOCS / "understand/index.md").read_text(encoding="utf-8")
    pairs = sorted(namespace["search"].pareto, key=lambda pair: pair.n_atoms_estimate)
    assert [(pair.k_a, pair.k_b) for pair in pairs] == [(1, 1), (5, 4)]
    assert model.candidate.occurrence_id == pairs[1].occurrence_id
    for pair in pairs:
        a = sqrt(pair.k_a * model.surface_a.area)
        b = sqrt(pair.k_b * model.surface_b.area)
        mismatch = log(b / a)
        assert all(abs(e - mismatch) < 1e-10 for e in pair.principal_strains)
        size = pair.build(alpha=0.5, gap=1.5).n_atoms
        row, = (
            line.split("|")
            for line in derivation.splitlines()
            if line.startswith(f"| {pair.k_a} ∶ {pair.k_b} |")
        )
        assert (float(row[4]), int(row[5])) == (round(mismatch, 5), size)
    strain_a = 0.5 * log(model.area_A2 / (5 * model.surface_a.area))
    strain_b = 0.5 * log(model.area_A2 / (4 * model.surface_b.area))
    assert f"strain of +{strain_a:.5f} while Li₂O compresses by −{-strain_b:.5f}" in derivation

    # The skew example fixes both ordered integer maps, even off the front.
    skew, = (candidate for candidate in namespace["search"]
             if candidate.supercell_a.tolist() == [[1, -3], [2, 2]]
             and candidate.supercell_b.tolist() == [[-2, -1], [0, -3]])
    assert not skew.is_pareto
    for candidate in (model.candidate, skew):
        # Both primitive nets are square. Rigid alignment leaves singular values unchanged.
        sa = sqrt(model.surface_a.area) * candidate.supercell_a
        sb = sqrt(model.surface_b.area) * candidate.supercell_b
        mismatch = np.log(np.linalg.svd(sb @ np.linalg.inv(sa), compute_uv=False))
        for alpha in (0.0, 0.5, 1.0):
            built = candidate.build(alpha=alpha, gap=1.5)
            common = built.to_ase().cell.array[:2, :2].T
            for initial, share in ((sa, alpha), (sb, alpha - 1)):
                strains = np.log(np.linalg.svd(common @ np.linalg.inv(initial), compute_uv=False))
                np.testing.assert_allclose(
                    np.sort(strains), np.sort(share * mismatch), rtol=0, atol=1e-10
                )

    # The standalone setup must also work as the input to the adjacent lesson.
    shift, output = re.search(r"```python\n(.*?)\n```\s+```text\n(.*?)\n```", follow, re.S).groups()
    exec(compile(shift, str(registry), "exec"), namespace)
    assert capsys.readouterr().out.strip() == output


def test_live_install_page_matches_supported_python_and_spglib() -> None:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    text = (ROOT / "sphinx-manual/source/install.rst").read_text(encoding="utf-8")
    assert pyproject["project"]["requires-python"] == ">=3.11,<3.13"
    assert "Python 3.11–3.12" in text
    assert "spglib==2.8.0" in pyproject["project"]["dependencies"]
    assert "spglib==2.8.0" in text


def test_historical_install_page_preserves_dependency_layers() -> None:
    text = INSTALL.read_text(encoding="utf-8")
    for token in (
        "Python 3.10–3.12",
        "**Base**",
        "**Science extra**",
        "**Project extra**",
        "Calculator provider",
        "conda activate calm",
        "python -m pip install -e .",
        'python -m pip install -e ".[science]"',
        'python -m pip install -e ".[science,project]"',
        "environments/calm.yml",
        "--profile science",
    ):
        assert token in text
    assert "pip install calm" in text
    assert "not yet a supported installation instruction" in text
    assert "conda-recipe/" not in text


def test_install_page_tracks_every_registered_provider_and_work_directory_rule() -> None:
    text = INSTALL.read_text(encoding="utf-8")
    families = default_registry().families()
    assert families == ("ase", "chgnet", "grace", "lammps", "mace")
    for family in families:
        assert f"`{family}`" in text
        assert f"--provider {family}" in text
    assert "examples/recipes/outputs/first-interface" in text
    assert "examples/recipes/outputs/refine-relax-evaluate" in text
    assert "--work-dir calm-" not in text


def test_public_entry_pages_contain_no_phase_or_reconstruction_language() -> None:
    combined = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (ROOT / "README.md", HOME, INSTALL, DOCS / "reference/calculator-support.md")
    )
    lowered = combined.lower()
    for phrase in (
        "greenfield reconstruction",
        "final g8",
        "remain the final g8 writing scope",
        "will provide the final user installation paths",
    ):
        assert phrase not in lowered


def test_install_commands_use_the_active_python_interpreter() -> None:
    text = INSTALL.read_text(encoding="utf-8")
    assert "python -m pip" in text
    assert "pip install -e" not in text.replace("python -m pip install -e", "")
    assert sys.version_info.major == 3
