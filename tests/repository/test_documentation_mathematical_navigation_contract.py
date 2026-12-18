"""Navigation and rendering contracts for greenfield scientific explanations."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
CONTRACT = ROOT / "engineering" / "architecture" / "current-documentation-site.json"


def _contract() -> dict[str, object]:
    return json.loads(CONTRACT.read_text(encoding="utf-8"))


def test_understand_navigation_is_ordered_by_user_interpretation() -> None:
    text = (ROOT / "mkdocs.yml").read_text(encoding="utf-8")
    ordered = (
        "understand/index.md",
        "understand/surface-models.md",
        "understand/molecular-cuts.md",
        "understand/surface-supercells.md",
        "understand/coherent-matching.md",
        "understand/strain-registry.md",
        "understand/oblique-matching.md",
        "understand/energetics.md",
    )
    positions = [text.index(path) for path in ordered]
    assert positions == sorted(positions)


def test_theory_overview_links_every_chapter_and_the_worked_example() -> None:
    overview = (DOCS / "understand/index.md").read_text(encoding="utf-8")
    for row in _contract()["navigation"]:
        if row["label"] == "Theory":
            for chapter in row["children"][1:]:
                assert f"({Path(chapter['path']).name}" in overview
    assert "../learn/first-interface.md" in overview
    assert "../reference/units-conventions.md" in overview
    assert "42.49" in overview and "0.01916" in overview


def test_math_rendering_support_remains_available() -> None:
    mkdocs = (ROOT / "mkdocs.yml").read_text(encoding="utf-8")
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
