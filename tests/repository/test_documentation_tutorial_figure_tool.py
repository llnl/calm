"""Contracts for the public figures owned by the greenfield Learn tutorials."""

from __future__ import annotations

from collections import Counter
import importlib.util
from math import log, sqrt
from pathlib import Path
import xml.etree.ElementTree as ET
import sys

import pytest


ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "engineering" / "documentation" / "figures" / "generate_tutorial_figures.py"
PUBLIC_ROOT = ROOT / "docs" / "assets" / "figures" / "tutorials"
SVG_NAMESPACE = "http://www.w3.org/2000/svg"


@pytest.fixture
def tool(monkeypatch):
    # Match Python's script directory lookup for the generator's sibling imports.
    monkeypatch.syspath_prepend(TOOL.parent)
    spec = importlib.util.spec_from_file_location("calm_tutorial_figures", TOOL)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


def test_tutorial_figure_inventory_and_page_ownership_are_exact(tool) -> None:
    assert {figure.filename for figure in tool.FIGURES} == {
        "first-interface-cell.svg",
        "first-interface-contacts.svg",
        "candidate-repeats.svg",
        "candidate-selection.svg",
        "adhesion-structures.svg",
        "refine-relax-evaluate.svg",
    }
    assert {path.name for path in PUBLIC_ROOT.glob("*.svg")} == {
        figure.filename for figure in tool.FIGURES
    }

    owners = {
        "first-interface-cell.svg": ROOT / "docs" / "learn" / "first-interface.md",
        "first-interface-contacts.svg": ROOT / "docs" / "learn" / "first-interface.md",
        "candidate-repeats.svg": ROOT / "docs" / "learn" / "compare-candidates.md",
        "candidate-selection.svg": ROOT / "docs" / "learn" / "compare-candidates.md",
        "adhesion-structures.svg": ROOT / "docs" / "learn" / "refine-relax-evaluate.md",
        "refine-relax-evaluate.svg": ROOT / "docs" / "learn" / "refine-relax-evaluate.md",
    }
    for filename, owner in owners.items():
        text = owner.read_text(encoding="utf-8")
        assert text.count(filename) == 2
        assert "<figcaption>" in text
        assert '[![' in text
        assert '<img ' not in text


def test_tutorial_figures_are_deterministic_accessible_vector_assets(tmp_path: Path, tool) -> None:
    first = tool.rendered_figures()
    second = tool.rendered_figures()
    assert first == second

    assert tool.main(["--output-dir", str(tmp_path)]) == 0
    assert tool.main(["--check", "--output-dir", str(tmp_path)]) == 0
    assert tool.main(["--check"]) == 0

    namespace = {"svg": SVG_NAMESPACE}
    for figure in tool.FIGURES:
        path = tmp_path / figure.filename
        root = ET.parse(path).getroot()
        assert root.attrib["role"] == "img"
        assert root.attrib["aria-labelledby"] == "title desc"
        assert root.find("svg:title", namespace).text == figure.title
        assert root.find("svg:desc", namespace).text == figure.description
        assert root.find(".//svg:image", namespace) is None


def test_projection_keeps_both_ordered_contacts_at_the_same_scale():
    root = ET.parse(PUBLIC_ROOT / "first-interface-contacts.svg")
    panels = root.findall(".//*[@data-contact]")
    assert len(panels) == 2
    mixed = {"Li", "F"}
    for panel, expected in zip(panels, (
        [mixed, mixed, {"O"}, {"Li"}],
        [{"O"}, {"Li"}, mixed, mixed],
    ), strict=True):
        planes = {}
        for atom in panel.findall(".//*[@data-element]"):
            planes.setdefault(float(atom.get("cy")), set()).add(atom.get("data-element"))
        heights = sorted(planes, reverse=True)
        assert [planes[y] for y in heights] == expected
        assert (heights[1] - heights[2]) / 33 == pytest.approx(1.5)


def test_ase_views_keep_the_complete_cell_and_the_two_separate_references() -> None:
    for filename, populations in (
        ("first-interface-cell", [{"Li": 52, "F": 20, "O": 16}]),
        # Four by three in-plane images of a Cu₂Ni₂ cell and of each two-atom slab.
        ("adhesion-structures", [{"Cu": 24, "Ni": 24}, {"Ni": 24}, {"Cu": 24}]),
    ):
        root = ET.parse(PUBLIC_ROOT / f"{filename}.svg").getroot()
        layers = root.findall(f"{{{SVG_NAMESPACE}}}g")
        assert [
            Counter(atom.get("data-element") for atom in layer.findall(".//*[@data-element]"))
            for layer in layers
        ] == populations

    # Compare the labels in both figures with one calculation cell per energy.
    for name in ("adhesion-structures", "refine-relax-evaluate"):
        root = ET.parse(PUBLIC_ROOT / f"{name}.svg").getroot()
        labels = [" ".join(node.text.split()) for node in root.iter(f"{{{SVG_NAMESPACE}}}text")]
        for expected in ("Cu/Ni 0.6922", "Cu 0.8840", "Ni 1.3709"):
            assert any(label.startswith(expected) for label in labels)
        if name == "refine-relax-evaluate":
            assert "Difference 1.5627 eV" in labels


def test_pareto_square_edges_and_cell_distances_follow_the_bulk_lattice_constants() -> None:
    import calm

    root = ET.parse(PUBLIC_ROOT / "candidate-repeats.svg")
    labels = [node.text for node in root.findall(f".//{{{SVG_NAMESPACE}}}text")]
    # A (100) primitive square of either cubic F lattice has area a² / 2.
    lif, oxide = (calm.tutorial_structure(key).cell.lengths()[0] for key in ("lif", "li2o"))
    for k_a, k_b in ((1, 1), (5, 4), (13, 10)):
        a = lif * sqrt(k_a / 2)
        b = oxide * sqrt(k_b / 2)
        assert f"{a:.4f} Å" in labels
        assert f"{b:.4f} Å" in labels
        assert f"{2 * sqrt(2) * abs(log(b / a)):.5f}" in labels


def test_legacy_figure_generators_do_not_publish_into_the_tutorial_tree() -> None:
    scientific = ROOT / "engineering" / "documentation" / "figures" / "generate_scientific_figures.py"
    lattice = ROOT / "engineering" / "documentation" / "figures" / "generate_lattice_figures.py"
    for path in (scientific, lattice):
        text = path.read_text(encoding="utf-8")
        assert "docs/assets/figures/tutorials" not in text
