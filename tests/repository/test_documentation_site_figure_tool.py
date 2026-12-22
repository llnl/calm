"""Contracts for the diagram in the registry example."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "engineering" / "documentation" / "figures" / "generate_site_figures.py"
PUBLIC_ROOT = ROOT / "docs" / "assets" / "figures" / "site"
REGISTRY = ROOT / "docs" / "understand" / "strain-registry.md"
SVG_NAMESPACE = "http://www.w3.org/2000/svg"


def _load_tool():
    spec = importlib.util.spec_from_file_location("calm_site_figures", TOOL)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_site_figure_inventory_and_page_ownership_are_exact() -> None:
    tool = _load_tool()
    assert tool.FILENAME == "lif-li2o-registry.svg"
    assert ROOT / tool.OWNER == REGISTRY
    assert {path.name for path in PUBLIC_ROOT.glob("*.svg")} == {tool.FILENAME}
    text = REGISTRY.read_text(encoding="utf-8").split("### Follow an oxygen across the boundary")[1].split("## Strain scans")[0]
    assert text.count(tool.FILENAME) == 2
    assert 'id="registry-x"' in text
    assert "A shift of one cell width restores the original registry." in text
    assert "<figcaption>" in text
    assert '[![' in text
    assert '<img ' not in text


def test_site_figure_is_deterministic_accessible_and_vector_only(tmp_path: Path) -> None:
    tool = _load_tool()
    assert tool.rendered_figures() == tool.rendered_figures()
    assert tool.main(["--output-dir", str(tmp_path)]) == 0
    assert tool.main(["--check", "--output-dir", str(tmp_path)]) == 0
    assert tool.main(["--check"]) == 0

    path = tmp_path / tool.FILENAME
    namespace = {"svg": SVG_NAMESPACE}
    root = ET.parse(path).getroot()
    assert root.attrib["role"] == "img"
    assert root.attrib["aria-labelledby"] == "title desc"
    assert root.find("svg:title", namespace) is not None
    assert root.find("svg:desc", namespace) is not None
    assert root.find(".//svg:image", namespace) is None


def test_other_figure_generators_do_not_publish_into_the_site_tree() -> None:
    for name in (
        "generate_tutorial_figures.py",
        "generate_understand_figures.py",
        "generate_scientific_figures.py",
        "generate_lattice_figures.py",
    ):
        text = (TOOL.parent / name).read_text(encoding="utf-8")
        assert "docs/assets/figures/site" not in text


def test_registry_translation_wraps_the_selected_oxygen_plane() -> None:
    tool = _load_tool()
    root = ET.parse(PUBLIC_ROOT / tool.FILENAME).getroot()
    plane = root.find(".//*[@id='oxide']")
    assert plane is not None
    period = float(plane.attrib["data-period"])
    assert period > 0
    width, height = map(float, root.attrib["viewBox"].split()[2:])

    def visible_sites(shift):
        sites = set()
        for marker in plane.findall(f"{{{SVG_NAMESPACE}}}circle"):
            assert marker.attrib["data-element"] == "O"
            x = float(marker.attrib["cx"]) + shift * period
            y = float(marker.attrib["cy"])
            if 0 <= x < width and 0 <= y < height:
                sites.add((x, y))
        return sites

    start = visible_sites(0)
    assert start and start == visible_sites(1)
    assert start != visible_sites(0.25)
    # Two sites along each direction in the square common cell.
    assert len({(x % period, y % period) for x, y in start}) == 4
