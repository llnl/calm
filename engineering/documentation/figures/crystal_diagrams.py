"""Static crystallographic and energy comparisons for the Theory chapters."""

from __future__ import annotations

from ase import Atoms
from ase.utils import rotate
import numpy as np

import calm
from atom_views import _atoms, _canvas, _sphere, center, closed_cell, wireframe
from generate_scientific_figures import SVG
from interface_views import _layer, lesson_search
from tutorial_structures import adhesion_record


def surface_plane() -> SVG:
    """Locate the primitive surface diamond on the positive x face of LiF."""
    svg = _canvas(
        "Primitive square on a conventional LiF (100) face",
        "The positive [100] normal points out of the shaded face. Two perpendicular half-diagonals from a fluorine site reach equivalent fluorine sites. The primitive square covers half the face.",
        430,
        ("Li", "F"),
    )
    unit = calm.tutorial_structure("lif")
    a = unit.cell[0, 0]
    cube = closed_cell(unit)
    offset = unit.cell.array.sum(axis=0) / 2
    cube.translate(-offset)
    face = np.isclose(cube.positions[:, 0], a / 2)
    angle = "-61z,-56x"
    scale = 41
    radii = {"Li": 0.235, "F": 0.334}
    projection = rotate(angle)[:, :2] * [scale, -scale]
    cx, cy = 153, 201
    center(svg, cx, 38, "LiF conventional cell")
    center(svg, 450, 38, "(100) face")
    _layer(svg, "Conventional cube")
    wireframe(svg, unit.cell.array, offset, cx, cy, scale, angle, "line")
    _atoms(svg, cube[~face], cx, cy, scale, angle, origin=True, radii=radii)
    corners = np.array([[1, 0, 0], [1, 1, 0], [1, 1, 1], [1, 0, 1]]) * a
    projected = (corners - offset) @ projection + [cx, cy]
    svg.polygon(
        projected,
        "",
        extra='fill="#c2ebe8" stroke="#007872" stroke-width="2"',
    )
    _atoms(svg, cube[face], cx, cy, scale, angle, origin=True, radii=radii)
    normal = projection[0]
    mid = projected.mean(axis=0)
    svg.line(
        *(mid + 0.42 * normal),
        *(mid + 2.95 * normal),
        "line-heavy",
        marker_end="arrow-ink",
    )
    svg.text(241, 325, "[100]", "head index")
    svg.add("</g>")

    _layer(svg, "Face along the normal")
    cx = 451
    side = a * scale
    svg.rect(
        cx - side / 2,
        cy - side / 2,
        side,
        side,
        "",
        rx=0,
        extra='fill="#e9f8f7" stroke="#007872" stroke-width="2"',
    )
    u, v = side / 2 * np.array([[1, -1], [-1, -1]])
    origin = np.array([cx, cy + side / 2])
    svg.polygon(
        (origin, origin + u, origin + u + v, origin + v),
        "",
        extra='fill="#b8e8e3" stroke="#007872" stroke-width="2"',
    )
    # View from +x with [010] to the right and [001] up.
    panel = cube[face]
    panel.positions = panel.positions[:, [1, 2, 0]]
    _atoms(svg, panel, cx, cy, scale, "", origin=True, radii=radii)
    svg.add(
        "<style>.vector {font: italic 600 23px Georgia,serif; fill:#15384e}</style>"
    )
    for vec, name, dx in ((u, "P u", 15), (v, "P v", -15)):
        svg.line(
            *(origin + 0.14 * vec),
            *(origin + 0.84 * vec),
            "line-heavy",
            marker_end="arrow-ink",
        )
        center(
            svg,
            origin[0] + vec[0] / 2 + dx,
            origin[1] + vec[1] / 2 + 29,
            name,
            "vector index",
        )
    center(svg, cx, 82, "[001] ↑    [010] →", "note")
    center(svg, cx, 334, f"Primitive edge  {a / np.sqrt(2):.4f} Å", "note")
    svg.add("</g>")
    svg.line(19, 361, 581, 361, "line-muted")
    for x, symbol in ((42, "Li"), (124, "F")):
        _sphere(svg, symbol, x, 395, radii[symbol] * scale)
        svg.text(x + 24, 402, symbol, "head")
    svg.text(211, 402, "Primitive area = ½ face area", "note")
    return svg


def oxide_probes() -> SVG:
    """Project the O–Li vectors in their common [100], [011] plane."""
    oxide = calm.tutorial_structure("li2o")
    probes = {"above": [(8, 5, (0, 0, 0))], "below": [(8, 6, (-1, 0, 0))]}
    slabs = calm.generate_surfaces(oxide, miller=(1, 0, 0), layers=4)
    svg = _canvas(
        "Lithium neighbors retained at each Li₂O cut",
        "O site 8 has two equally distant probes. Shift zero removes the upper Li 5 partner of a top oxygen. Shift one removes the lower periodic image of Li 6 at a bottom oxygen.",
        430,
        ("O", "Li"),
    )
    center(svg, 300, 30, "Li₂O (100)   ·   [100] points up")
    y, scale = 206, 65
    for cx, shift in ((95, None), (300, 0), (505, 1)):
        label = "Bulk" if shift is None else f"Shift {shift}"
        _layer(svg, label)
        center(svg, cx, 72, label)
        missing = None
        if shift is not None:
            slab = slabs.one(termination_shift=shift)
            report = slab.diagnose_molecular_cut(source=oxide, groups=probes)
            (loss,) = report["breaks"]
            (entry,) = loss["declarations"]
            missing = entry["group"]
            upper = entry["source_face"] == "top"
            gap = oxide.cell[0, 0] * scale / 8
            cut = y - gap if upper else y + gap
            left = cx - 91
            svg.rect(
                left,
                cut if upper else 89,
                182,
                117 + gap,
                "",
                rx=0,
                extra='fill="#e7f4f3"',
            )
            svg.line(left, cut, left + 182, cut, "line-red dash")
        start = np.array([cx - 53, y])
        for group, ((source, target, image),) in probes.items():
            d = (
                oxide.positions[target]
                + image @ oxide.cell.array
                - oxide.positions[source]
            )
            end = start + scale * np.array([(d[1] + d[2]) / np.sqrt(2), -d[0]])
            lost = group == missing
            svg.line(*start, *end, "line-muted dash" if lost else "line-heavy")
            if lost:
                svg.circle(*end, 14, "line-red")
                for sign in (-1, 1):
                    svg.line(
                        end[0] - 10,
                        end[1] - sign * 10,
                        end[0] + 10,
                        end[1] + sign * 10,
                        "line-red",
                    )
            else:
                _sphere(svg, "Li", *end, 13)
            svg.text(
                end[0] - 24,
                end[1] + 6,
                "Li 5" if target == 5 else "Li 6′",
                "head index",
                anchor="end",
            )
        _sphere(svg, "O", *start, 17)
        center(svg, cx - 53, y + 7, "8", "head")
        message = {
            None: "Both present",
            "above": "Li 5 missing",
            "below": "Li 6′ missing",
        }
        center(svg, cx, 354, message[missing], "head")
        svg.add("</g>")
    _sphere(svg, "O", 39, 397, 15)
    svg.text(64, 404, "O 8", "head")
    svg.line(154, 397, 202, 397, "line-red dash")
    svg.text(215, 404, "Cut", "note")
    svg.rect(296, 385, 32, 24, "", rx=0, extra='fill="#e7f4f3" stroke="#91bdbb"')
    svg.text(340, 404, "Retained slab", "note")
    return svg


def two_matches() -> SVG:
    """Resolve the two distances independently using unstrained edge ratios."""
    pairs = sorted(
        (p for p in lesson_search().candidates if (p.k_a, p.k_b) == (5, 4)),
        key=lambda p: p.d_cell,
    )
    svg = _canvas(
        "Two matches with 88 atoms",
        "The square and rectangle have the same area mismatch. The rectangle is compressed horizontally and extended vertically, so its shape contribution increases the cell distance to 0.32019.",
        534,
    )
    center(svg, 300, 33, "88 atoms  ·  Unstrained supercells")
    svg.line(133, 65, 175, 65, "line-a")
    svg.text(188, 72, "LiF", "head")
    svg.line(321, 65, 374, 65, "line-red dash")
    svg.text(386, 72, "Li₂O", "head")
    for cx, label, pair in zip((222, 459), ("Square", "Rectangle"), pairs, strict=True):
        _layer(svg, label)
        center(svg, cx, 111, label)
        edges = []
        for surface, matrix, style in (
            (pair.surface_a, pair.supercell_a, "line-a"),
            (pair.surface_b, pair.supercell_b, "line-red dash"),
        ):
            basis = surface.to_ase().cell.array[:2, :2].T @ matrix
            lengths = np.linalg.norm(basis, axis=0)
            if not np.isclose(basis[:, 0] @ basis[:, 1], 0):
                raise ValueError("This drawing requires orthogonal edges.")
            # Display the long direction horizontally in both rectangles.
            edges.append(lengths[::-1])
            w, h = lengths[::-1] * 16
            svg.rect(cx - w / 2, 182 - h / 2, w, h, style, rx=0)
        ex, ey = np.log(edges[1] / edges[0])
        for y, value in ((278, ex), (312, ey)):
            center(svg, cx, y, f"{value:+.5f}".replace("-", "−"), "head")
        for row, value, color in (
            (363, pair.d_area, "#007872"),
            (424, pair.d_shape, "#964312"),
            (485, pair.d_cell, "#173b55"),
        ):
            center(svg, cx, row, f"{value:.5f}")
            svg.line(cx - 82, row + 17, cx + 82, row + 17, "line-muted")
            if value > 1e-9:
                svg.rect(
                    cx - 82,
                    row + 12,
                    164 * value / 0.35,
                    10,
                    "",
                    rx=0,
                    extra=f'fill="{color}"',
                )
        svg.add("</g>")
    for y, text in (
        (278, "Horizontal ε"),
        (312, "Vertical ε"),
        (363, "d_area"),
        (424, "d_shape"),
        (485, "d_cell"),
    ):
        svg.text(12, y, text, "note")
    svg.line(15, 330, 585, 330, "line-muted")
    return svg


def _reference_block(
    svg: SVG, atoms: Atoms, cx: float, cy: float, scale: float
) -> None:
    """Show three in-plane repeats. Preserve the normal span at cleavage."""
    f = atoms.get_scaled_positions(wrap=False)
    f[:, :2] = (f[:, :2] + 0.25) % 1
    atoms.set_scaled_positions(f)
    atoms = atoms.repeat((3, 1, 1))
    _atoms(svg, atoms, cx, cy, scale, "-90x", radii={"Cu": 0.93, "Ni": 0.93})


def reference_states() -> SVG:
    record = adhesion_record()
    refs = record["references"]
    cells = record["reference_structures"]
    bulk = "interface_excess_strained_bulk"
    cleavage = "work_of_separation_unrelaxed_surfaces"
    adhesion = "work_of_adhesion_relaxed_surfaces"
    relaxed = record["relaxed_structures"]
    svg = _canvas(
        "Cu/Ni reference states for one relaxed interface",
        "The joined total exceeds the composition-matched strained bulks. Cleavage preserves each slab’s coordinates. Independent fixed-cell relaxation shortens both free slabs and lowers their combined energy.",
        638,
        ("Cu", "Ni"),
    )
    scale = 21
    _layer(svg, "Strained bulk")
    center(svg, 143, 35, "Strained bulks")
    for side, cx, name in (("a", 79, "Cu"), ("b", 209, "Ni")):
        unit = Atoms(**cells[bulk][side], pbc=True)
        cube = closed_cell(unit)
        offset = unit.cell.array.sum(axis=0) / 2
        cube.translate(-offset)
        angle = "15z,-74x"
        wireframe(svg, unit.cell.array, offset, cx, 136, scale, angle, "line")
        _atoms(svg, cube, cx, 136, scale, angle, origin=True, radii={name: 0.36})
        center(svg, cx, 217, f"½ × {name}₄", "note")
    total = refs[bulk]["components_eV"]["reference_total_eV"]
    center(svg, 143, 255, f"{total:.4f} eV".replace("-", "−"))
    svg.add("</g>")
    _layer(svg, "Joined")
    center(svg, 454, 35, "Relaxed Cu/Ni")
    joined = Atoms(**relaxed["joined"], pbc=True)
    _reference_block(svg, joined, 445, 136, scale)
    energy = refs[adhesion]["components_eV"]["interface_total_energy_eV"]
    center(svg, 454, 255, f"{energy:.4f} eV")
    svg.text(537, 104, "Ni", "head nickel")
    svg.text(537, 189, "Cu", "head copper")
    svg.add("</g>")
    svg.line(269, 135, 347, 135, "line-heavy", marker_end="arrow-ink")
    center(svg, 301, 111, "Excess", "note")
    svg.path("M454 267 V294 H420 M180 294 H146 V324", "line", extra='marker-end="url(#arrow-muted)"')
    center(svg, 300, 301, "Cleave both contacts", "head")
    for cx, label, source, formula in (
        (146, "Freshly cleaved", cells[cleavage], cleavage),
        (454, "Relaxed slabs", relaxed, adhesion),
    ):
        _layer(svg, label)
        center(svg, cx, 354, label)
        for side, cy, symbol, style in (
            ("b", 423, "Ni", "nickel"),
            ("a", 533, "Cu", "copper"),
        ):
            slab = Atoms(**source[side], pbc=True)
            _reference_block(svg, slab, cx - 46, cy, scale)
            span = np.ptp(slab.positions[:, 2])
            center(svg, cx + 86, cy - 6, symbol, "head " + style)
            center(svg, cx + 86, cy + 20, f"{span:.3f} Å", "note")
        c = refs[formula]["components_eV"]
        energy = c["surface_a_total_energy_eV"] + c["surface_b_total_energy_eV"]
        center(svg, cx, 614, f"{energy:.4f} eV")
        svg.add("</g>")
    svg.line(238, 478, 359, 478, "line-heavy", marker_end="arrow-ink")
    center(svg, 299, 455, "Relax", "note")
    return svg
