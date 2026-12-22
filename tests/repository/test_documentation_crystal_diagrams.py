"""Check the geometric and energy relationships drawn in the Theory figures."""

import json
from math import dist, hypot, log, sqrt
from pathlib import Path
import xml.etree.ElementTree as ET

import pytest


ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT / "docs/assets/figures/understand"
SVG = "{http://www.w3.org/2000/svg}"


def panels(name):
    return ET.parse(PUBLIC / f"{name}.svg").getroot().findall(SVG + "g")


def sites(panel, symbol):
    return [
        (float(node.get("cx")), float(node.get("cy")))
        for node in panel.findall(f".//*[@data-element='{symbol}']")
    ]


def test_lif_half_diagonals_connect_fluorines_with_positive_100_normal():
    cube, face = panels("lif-100-plane")
    assert (len(sites(cube, "Li")), len(sites(cube, "F"))) == (14, 13)
    p, u, opposite, v = [
        tuple(map(float, s.split(",")))
        for s in face.find(SVG + "polygon").get("points").split()
    ]
    assert set(sites(face, "F")) == {p, u, opposite, v}
    assert len(sites(face, "Li")) == 5
    # A right-handed face view has +[010] to the right and +[001] upward.
    uy, uz = u[0] - p[0], p[1] - u[1]
    vy, vz = v[0] - p[0], p[1] - v[1]
    side = float(face.find(SVG + "rect").get("width"))
    assert uy * vz - uz * vy == pytest.approx(side**2 / 2, rel=2e-5)
    assert uy * vy + uz * vz == pytest.approx(0, abs=0.1)
    assert dist(p, u) / 41 == pytest.approx(4.08342715 / sqrt(2), abs=3e-5)
    assert dist(p, v) == pytest.approx(dist(p, u), abs=0.002)


def test_probe_distances_and_two_faces_of_the_cut():
    bulk, top, bottom = panels("oxide-neighbours")
    (origin,) = sites(bulk, "O")
    above, below = sorted(sites(bulk, "Li"), key=lambda p: p[1])
    for probe in (above, below):
        assert dist(origin, probe) / 65 == pytest.approx(2.0151, abs=5e-5)
    assert above[1] < origin[1] < below[1]
    for panel, sign in ((top, 1), (bottom, -1)):
        ((_, oxygen),) = sites(panel, "O")
        ((_, kept),) = sites(panel, "Li")
        omitted = float(panel.find(f"{SVG}circle[@class='line-red']").get("cy"))
        cut = float(panel.find(f"{SVG}line[@class='line-red dash']").get("y1"))
        assert sign * (kept - oxygen) > 0 > sign * (omitted - oxygen)
        assert cut == pytest.approx((oxygen + omitted) / 2, abs=0.001)
        assert abs(omitted - oxygen) / 65 == pytest.approx(1.1634, abs=0.00005)


def test_square_and_rectangle_components_follow_the_drawn_unstrained_lengths():
    for panel, expected in zip(
        panels("equal-count-mismatch"), (0.05418, 0.32019), strict=True
    ):
        lif, oxide, *bars = panel.findall(SVG + "rect")
        x, y = [
            log(float(oxide.get(k)) / float(lif.get(k))) for k in ("width", "height")
        ]
        assert 2 * hypot(x, y) == pytest.approx(expected, abs=2e-5)
        area, shape = sqrt(2) * abs(x + y), sqrt(2) * abs(x - y)
        assert area == pytest.approx(0.05418, abs=2e-5)
        lengths = [float(r.get("width")) * 0.35 / 164 for r in bars]
        assert lengths == pytest.approx(
            [v for v in (area, shape, hypot(area, shape)) if v > 1e-6], abs=2e-5
        )
        labels = [t.text.replace("−", "-") for t in panel.findall(SVG + "text")]
        assert [float(value) for value in labels[1:]] == pytest.approx(
            [x, y, area, shape, hypot(area, shape)], abs=2e-5
        )


def test_cu_ni_cleavage_and_relaxation_use_one_composition_and_target():
    data = json.loads(
        (ROOT / "engineering/documentation/figures/cu_ni.json").read_text()
    )
    bulk, joined, frozen, relaxed = panels("cu-ni-reference-states")
    cells = data["reference_structures"]
    for side, symbol in (("a", "Cu"), ("b", "Ni")):
        crystal = cells["interface_excess_strained_bulk"][side]
        assert crystal["symbols"] == [symbol] * 4
        assert len(sites(bulk, symbol)) == 14  # includes boundary images
        assert (
            len(sites(joined, symbol))
            == len(sites(frozen, symbol))
            == len(sites(relaxed, symbol))
            == 6
        )

        def spacing(panel):
            heights = sorted({y for _, y in sites(panel, symbol)})
            assert len(heights) == 2
            return (heights[1] - heights[0]) / 21

        assert spacing(joined) == pytest.approx(spacing(frozen), abs=0.0001)
        assert spacing(frozen) - spacing(relaxed) == pytest.approx(
            0.16028 if side == "a" else 0.16303, abs=0.0001
        )
    totals = []
    for panel in (bulk, joined, frozen, relaxed):
        (total,) = [
            t.text for t in panel.findall(SVG + "text") if t.text.endswith(" eV")
        ]
        totals.append(float(total.replace("−", "-").split()[0]))
    e_bulk, e_joined, e_frozen, e_relaxed = totals
    assert e_frozen - e_relaxed == pytest.approx(0.1598)
    # The reference arrows use the same two contacts and 6.1952 Å² per contact.
    factor = 16.02176634 / (2 * 6.1952)
    assert [
        (e_joined - e_bulk) * factor,
        (e_frozen - e_joined) * factor,
        (e_relaxed - e_joined) * factor,
    ] == pytest.approx([0.9187, 2.2273, 2.0207], abs=0.00015)
