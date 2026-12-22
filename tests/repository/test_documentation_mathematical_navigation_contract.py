"""Navigation and rendering contracts for greenfield scientific explanations."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
CONTRACT = ROOT / "engineering" / "architecture" / "historical-markdown-site.json"


def _contract() -> dict[str, object]:
    return json.loads(CONTRACT.read_text(encoding="utf-8"))


def test_understand_navigation_is_ordered_by_user_interpretation() -> None:
    text = (ROOT / "archive/documentation-notes/mkdocs.yml.txt").read_text(encoding="utf-8")
    ordered = (
        "understand/overview.md",
        "understand/surface-models.md",
        "understand/molecular-cuts.md",
        "understand/surface-supercells.md",
        "understand/coherent-matching.md",
        "understand/strain-registry.md",
        "understand/oblique-matching.md",
        "understand/energetics.md",
        "understand/index.md",
    )
    positions = [text.index(path) for path in ordered]
    assert positions == sorted(positions)


def test_theory_overview_links_every_chapter_and_the_worked_example() -> None:
    theory = next(row for row in _contract()["navigation"] if row["label"] == "Theory")
    overview = (DOCS / "understand/overview.md").read_text(encoding="utf-8")
    assert "```python" not in overview
    for chapter in theory["children"][1:]:
        assert f"({Path(chapter['path']).name}" in overview


def test_worked_derivation_retains_chapter_checks_and_numerical_results() -> None:
    theory = next(row for row in _contract()["navigation"] if row["label"] == "Theory")
    derivation = (DOCS / "understand/index.md").read_text(encoding="utf-8")
    for chapter in theory["children"][1:-1]:
        assert f"({Path(chapter['path']).name}" in derivation
    assert "../learn/first-interface.md" in derivation
    assert "../reference/units-conventions.md" in derivation
    assert "42.49" in derivation and "0.01916" in derivation


def test_matching_and_partitioning_open_with_the_general_model() -> None:
    for name, concepts in (
        ("coherent-matching", ("correspondence", "translations", "mismatch")),
        ("strain-registry", ("mismatch", "deformation", "registry")),
    ):
        text = (DOCS / f"understand/{name}.md").read_text(encoding="utf-8")
        opening = text.split("\n## ", 1)[0].split("\n", 1)[1]
        assert all(concept in opening for concept in concepts)
        assert "?" not in opening and "LiF" not in opening


def test_math_rendering_support_remains_available() -> None:
    mkdocs = (ROOT / "archive/documentation-notes/mkdocs.yml.txt").read_text(encoding="utf-8")
    assert "pymdownx.arithmatex" in mkdocs
    assert "javascripts/mathjax.js" in mkdocs
    assert (DOCS / "javascripts" / "mathjax.js").is_file()


def test_energy_conversion_uses_mathjax_supported_angstrom() -> None:
    units = (DOCS / "reference/units-conventions.md").read_text(encoding="utf-8")
    assert r"1\ \mathrm{eV/Å^2}=16.02176634\ \mathrm{J/m^2}" in units


def test_implementation_math_trees_are_not_reintroduced() -> None:
    for path in (
        DOCS / "mathematics",
        DOCS / "scientific-background",
        DOCS / "concepts",
    ):
        assert not any(path.rglob("*.md"))
    for page in DOCS.rglob("*.md"):
        text = page.read_text(encoding="utf-8").lower()
        for phrase in (
            "exact hnf orbit",
            "canonical pair identity",
            "integer certificate",
            "canonical payload",
        ):
            assert phrase not in text
