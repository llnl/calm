"""Scientific checks on the published ASE projections in the User guide."""

from collections import Counter
import json
from math import dist, sqrt
from pathlib import Path
import xml.etree.ElementTree as ET

import pytest


ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT / "docs/assets/figures/use"
SVG = "{http://www.w3.org/2000/svg}"


def panels(name):
    return ET.parse(PUBLIC / f"{name}.svg").getroot().findall(SVG + "g")


def points(panel, element=None):
    return [
        (float(c.get("cx")), float(c.get("cy")))
        for c in panel.findall(".//*[@data-element]")
        if element is None or c.get("data-element") == element
    ]


def test_guide_assets_match_their_owners_and_regenerate(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(ROOT / "engineering/documentation/figures")
    import generate_guide_figures as tool

    contract = json.loads(
        (ROOT / "engineering/architecture/current-documentation-site.json").read_text()
    )
    owners = {
        Path(f["path"]).name: f["owner"]
        for f in contract["use_visual_system"]["figures"]
    }
    assert {f.filename: f.owner for f in tool.FIGURES} == owners
    for name, page in owners.items():
        assert (ROOT / page).read_text().count(name) == 2
    assert tool.main(["--output-dir", str(tmp_path)]) == 0
    assert tool.main(["--check"]) == 0
    for path in tmp_path.glob("*.svg"):
        assert path.read_bytes() == (PUBLIC / path.name).read_bytes()


@pytest.mark.parametrize(
    ("delta", "expected"),
    [
        (0.0, ["Cu", "Ni"]),
        (2**-50, ["Cu", "Ni"]),
        (-2**-50, ["Cu", "Ni"]),
        (2**-24, ["Ni", "Cu"]),
    ],
    ids=["exact-tie", "positive-roundoff", "negative-roundoff", "separate-depths"],
)
def test_overlapping_unlike_sites_preserve_painter_order(monkeypatch, delta, expected):
    monkeypatch.syspath_prepend(ROOT / "engineering/documentation/figures")
    from ase import Atoms
    from atom_views import _atoms, _canvas

    scene = Atoms("CuNi", positions=[[0, 0, 1 + delta], [0.25, 0, 1]])
    svg = _canvas("Two sites", "Overlapping copper and nickel sites.", 200, ("Cu", "Ni"))
    _atoms(svg, scene, 100, 100, 25, "", origin=True)
    marks = ET.fromstring(svg.render()).findall(".//*[@data-element]")
    assert [mark.get("data-element") for mark in marks] == expected
    assert abs(float(marks[0].get("cx")) - float(marks[1].get("cx"))) < min(
        float(mark.get("r")) for mark in marks
    )


def test_depth_planes_do_not_chain_roundoff_ties(monkeypatch):
    monkeypatch.syspath_prepend(ROOT / "engineering/documentation/figures")
    from atom_views import _painter_order
    import numpy as np

    assert _painter_order(np.array([1.5, 0.75, 0.0]), budget=1.0) == [1, 2, 0]


def test_projection_accepts_ordered_occupancy_metadata(monkeypatch):
    monkeypatch.syspath_prepend(ROOT / "engineering/documentation/figures")
    from ase import Atoms
    from atom_views import _atoms, _canvas

    scene = Atoms("Cu", positions=[[0, 0, 0]], tags=[0])

    def render():
        svg = _canvas("One site", "An ordered copper site.", 200, ("Cu",))
        _atoms(svg, scene, 100, 100, 25, "", origin=True)
        return svg.render()

    unannotated = render()
    scene.info["occupancy"] = {"0": {"Cu": 1.0}}
    assert render() == unannotated
    scene.info["occupancy"] = {"0": {"Cu": 0.75, "Ni": 0.25}}
    with pytest.raises(ValueError, match="fully occupied, ordered sites"):
        render()


def test_cu_outlines_share_sites_and_have_eight_vertices_each():
    cube, primitive = panels("cu-cell-choices")
    assert len(points(cube)) == 14
    for (x, y), site in zip(points(cube), points(primitive), strict=True):
        assert (x + 300, y) == pytest.approx(site, abs=0.002)
    for panel in (cube, primitive):
        endpoints = Counter(
            (float(edge.get("x" + i)), float(edge.get("y" + i)))
            for edge in panel.findall(f"{SVG}line[@class='line-heavy']")
            for i in ("1", "2")
        )
        assert sorted(endpoints.values()) == [3] * 8
        assert set(endpoints) <= set(points(panel))


def test_oxide_outer_planes_and_normal_spans():
    # In units of a/(4 sqrt(3)), the three cuts span 15, 14 and 15 intervals.
    for panel, (top, bottom, n) in zip(
        panels("oxide-thickness"),
        (("O", "Li", 15), ("Li", "Li", 14), ("Li", "O", 15)),
        strict=True,
    ):
        planes = sorted(
            (y, element) for element in ("Li", "O") for x, y in points(panel, element)
        )
        assert len(planes) == 24
        assert (planes[0][1], planes[-1][1]) == (top, bottom)
        assert (planes[-1][0] - planes[0][0]) / 26 == pytest.approx(
            n * 4.65370876 / (4 * sqrt(3)), abs=0.0001
        )


def test_cu_stacking_holds_one_contact_and_recovers_the_other_every_three_planes():
    for panel, steps in zip(panels("cu-stacking"), (3, 4, 6), strict=True):
        copper = points(panel, "Cu")
        ni = points(panel, "Ni")
        assert (len(copper), len(ni)) == (3 * (steps + 1), 9)

        def left(rows):
            return [
                min(x for x, y in rows if y == height)
                for height in sorted({y for x, y in rows})
            ]

        c, n = left(copper), left(ni)
        # The three projected hollow-site positions are one third of a row apart.
        period = (max(x for x, y in ni) - min(x for x, y in ni)) * 3 / 8
        assert (c[1] - n[-1]) / period == pytest.approx(2 / 3, abs=1e-4)
        assert (c[0] - n[0]) / period == pytest.approx(
            0 if steps == 4 else -2 / 3, abs=1e-4
        )


def test_mg_zno_on_top_and_hollow_at_the_same_translation():
    atop, hollow = panels("mg-zno-pairings")
    assert set(points(atop, "Mg")) == set(points(atop, "O"))
    metals = points(hollow, "Mg")
    oxygen = min(points(hollow, "O"), key=lambda p: dist(p, (450, 201)))
    nearest = sorted(dist(oxygen, p) for p in metals)[:3]
    assert nearest == pytest.approx([22 * sqrt(3.209 * 3.250 / 3)] * 3, abs=0.002)


def test_gap_brackets_measure_the_atomic_planes_and_image_period():
    for panel, expected in zip(
        panels("contact-spacings"),
        ((1.5, 1.5, 17.26913), (2, 1.5, 17.76913), (10, 16.12514)),
        strict=True,
    ):
        ys = [y for _, y in points(panel)]
        lengths = []
        for edge in panel.findall(SVG + "line"):
            if edge.get("x1") != edge.get("x2"):
                continue
            a, b = map(float, (edge.get("y1"), edge.get("y2")))
            assert a in ys and b in ys
            lengths.append((b - a) / 23.5)
        assert lengths == pytest.approx(expected, abs=0.0001)


def test_relaxation_arrows_follow_the_recorded_normal_moves():
    left, right = panels("fixed-cell-relaxation")
    assert left.find(SVG + "rect").get("height") == right.find(SVG + "rect").get(
        "height"
    )
    tips = [
        float(p.get("points").split()[0].split(",")[1])
        for p in left.findall(SVG + "polygon")
    ]
    lines = left.findall(SVG + "line")
    assert len(tips) == len(lines) == 4
    for edge, tip in zip(lines, tips, strict=True):
        y = float(edge.get("y1"))
        assert any(row == y for _, row in points(left))
        actual = min((row - y for _, row in points(right)), key=abs)
        assert (tip - y) / 8 == pytest.approx(actual, abs=0.002)
    assert sorted(
        round((float(e.get("y1")) - t) / 256, 3)
        for e, t in zip(lines, tips, strict=True)
    ) == [-0.114, -0.094, 0.094, 0.114]
