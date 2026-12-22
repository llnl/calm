"""Check the geometry encoded in the hand-authored theory diagrams."""

from math import hypot, isclose, sqrt
from pathlib import Path
import xml.etree.ElementTree as ET


FIGURES = Path(__file__).resolve().parents[2] / "docs/assets/figures/concepts"
SVG = {"s": "http://www.w3.org/2000/svg"}


def svg(name):
    root = ET.parse(FIGURES / name).getroot()
    assert root.get("role") == "img"
    for tag in ("title", "desc"):
        assert root.findtext(f"s:{tag}", namespaces=SVG).strip()
    assert root.find(".//s:image", SVG) is None
    assert root.find(".//s:animate", SVG) is None
    return root


def test_shear_preserves_area_but_changes_both_diagonals():
    root = svg("shear-diagonals.svg")
    for name, offset, diagonals in (
        ("rectangle", 0, (sqrt(13), sqrt(13))),
        ("parallelogram", 2, (5, 3)),
    ):
        p = root.find(f".//s:g[@id='{name}']/s:polygon", SVG)
        assert p is not None
        a, b, c, d = [tuple(map(float, point.split(","))) for point in p.get("points").split()]
        assert (b[0] - a[0], b[1] - a[1]) == (104, 0)
        assert (d[0] - a[0], d[1] - a[1]) == (52 * offset, -156)
        assert c == (b[0] + d[0] - a[0], d[1])
        assert isclose(hypot(c[0] - a[0], c[1] - a[1]) / 52, diagonals[0])
        assert isclose(hypot(d[0] - b[0], d[1] - b[1]) / 52, diagonals[1])


def test_registry_wraps_only_the_moving_plane():
    root = svg("registry-period.svg")
    origin_sites = {}
    for name, shift in (("start", 0), ("quarter", 0.25), ("full", 1.25)):
        group = root.find(f".//s:g[@id='{name}']", SVG)
        assert group is not None
        box = group.find("s:rect", SVG)
        assert box is not None
        x0, y0, w, h = (float(box.get(key)) for key in ("x", "y", "width", "height"))
        assert (w, h) == (151, 102)
        for plane in ("fixed", "moving"):
            sites = [
                ((float(node.get("cx")) - x0) / w, (float(node.get("cy")) - y0) / h)
                for node in group.findall(f"s:circle[@class='{plane}']", SVG)
            ]
            assert len(sites) == 2
            if name == "start":
                origin_sites[plane] = sites
            else:
                for (x, y), (u, v) in zip(sites, origin_sites[plane], strict=True):
                    assert isclose(x, (u + (shift if plane == "moving" else 0)) % 1)
                    assert isclose(y, v)
