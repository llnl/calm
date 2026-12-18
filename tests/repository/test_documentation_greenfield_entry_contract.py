"""Content contracts for the greenfield documentation home and install pages."""

from __future__ import annotations

import json
from math import log, sqrt
import re
from pathlib import Path
import sys
import tomllib

from calm.calculators.registry import default_registry


ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
HOME = DOCS / "index.md"
INSTALL = DOCS / "install.md"
CONTRACT = ROOT / "engineering" / "architecture" / "current-documentation-site.json"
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
    assert "```" not in intro and "<figure" not in intro


def test_home_routes_every_reader_mode_and_states_scientific_boundaries() -> None:
    text = HOME.read_text(encoding="utf-8")
    for target in (
        "learn/first-interface.md",
        "use/projects.md",
        "understand/overview.md",
        "understand/index.md",
        "understand/strain-registry.md",
        "reference/public-api.md",
        "reference/supported-scope.md",
        "install.md",
    ):
        assert target in text
    introduction, example = " ".join(text.split()).split("## A match for LiF and Li₂O")
    for phrase in (
        "two independent in-plane translations",
        "misfit dislocations",
        "supercell index, atom count and strain",
        "unrelaxed",
        "preferred termination",
        "thermodynamic stability",
    ):
        assert phrase in introduction
    assert "maximum absolute principal logarithmic mismatch before strain partitioning" in example
    assert "understand/strain-registry.md#follow-an-oxygen-across-the-boundary" in example


def test_registry_setup_reproduces_both_home_matches_and_partition(capsys) -> None:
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
    home = " ".join(HOME.read_text(encoding="utf-8").split())
    pairs = sorted(namespace["search"].pareto, key=lambda pair: pair.n_atoms_estimate)
    assert [(pair.k_a, pair.k_b) for pair in pairs] == [(1, 1), (5, 4)]
    assert model.candidate.occurrence_id == pairs[1].occurrence_id
    for pair in pairs:
        a = sqrt(pair.k_a * model.surface_a.area)
        b = sqrt(pair.k_b * model.surface_b.area)
        mismatch = log(b / a)
        assert all(abs(e - mismatch) < 1e-10 for e in pair.principal_strains)
        size = pair.build(alpha=0.5, gap=1.5).n_atoms
        assert f"| {pair.k_a} | {pair.k_b} | {size} | {mismatch:.3f} |" in home
    strain_a = 0.5 * log(model.area_A2 / (5 * model.surface_a.area))
    strain_b = 0.5 * log(model.area_A2 / (4 * model.surface_b.area))
    assert f"+{strain_a:.5f} in LiF and −{-strain_b:.5f} in Li₂O" in home

    # The standalone setup must also work as the input to the adjacent lesson.
    shift, output = re.search(r"```python\n(.*?)\n```\s+```text\n(.*?)\n```", follow, re.S).groups()
    exec(compile(shift, str(registry), "exec"), namespace)
    assert capsys.readouterr().out.strip() == output


def test_install_page_matches_supported_python_and_dependency_layers() -> None:
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    text = INSTALL.read_text(encoding="utf-8")
    assert pyproject["project"]["requires-python"] == ">=3.10,<3.13"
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
    assert "examples/work/first-interface" in text
    assert "examples/work/refine-relax-evaluate" in text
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
