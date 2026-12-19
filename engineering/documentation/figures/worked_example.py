"""Follow the selected LiF/Li₂O pair from lesson 01 through a single build."""

from __future__ import annotations

from itertools import product
from math import atan2, cos, degrees, radians, sin, sqrt

import numpy as np
from ase import Atoms

import calm
from calm.math2d.normal_forms import enumerate_hnf_2d_by_index
from generate_scientific_figures import SVG
from interface_views import lesson_search
from theory_views import INK, _canvas, _frame

# Radii distinguish elements. They are not physical ionic radii.
PALETTE = {
    "Li": (6.5, "#8ae6d8", "#20aca2", "#006e70"),
    "F": (10, "#91b2ca", "#2c5675", "#102c45"),
    "O": (11, "#ffceb0", "#ee743b", "#a03815"),
}
CENTERS = (153, 447)
SCALE = 25  # SVG units per Å in the plan views


def _site(svg: SVG, x: float, y: float, element: str, size: float = 1) -> None:
    radius, _, _, edge = PALETTE[element]
    svg.circle(
        x,
        y,
        radius * size,
        "",
        extra=(
            f'data-site="{element}" fill="url(#{element})" stroke="{edge}" stroke-width="1.1"'
        ),
    )


def _finish_atomic_frame(svg: SVG) -> None:
    svg.line(25, 317, 575, 317, "rule")
    svg.add('<g data-key="elements">')
    for x, element in zip((164, 284, 394), PALETTE):
        _site(svg, x, 341, element)
        svg.text(x + 19, 347, element, "note")
    svg.add("</g></g>")


def _block(svg: SVG, atoms: Atoms, cx: int, *, bulk: bool, top: bool) -> None:
    """Orthographic projection including periodic images on lateral edges."""
    # With (100) up, the cubic axes read [010], [001], [100]. CALM already
    # supplies the slab frame with the chosen normal along its third axis.
    order = [1, 2, 0] if bulk else [0, 1, 2]
    lengths = atoms.cell.lengths()[order]
    fractional = atoms.get_scaled_positions()[:, order].round(8) % 1
    scale = 32 if bulk else 23
    if not bulk:
        # Show two adjacent primitive repeats in each surface direction, omitting vacuum.
        fractional[:, 2] -= fractional[:, 2].min()
        lengths[2] *= fractional[:, 2].max()
        fractional[:, 2] /= fractional[:, 2].max()
    repeats = np.array([1, 1, 1] if bulk else [2, 2, 1])
    sides = lengths * repeats
    yaw, pitch = radians(29), radians(16 if bulk else 6)
    projection = np.array(
        [
            [cos(yaw), sin(yaw), 0],
            [sin(yaw) * sin(pitch), -cos(yaw) * sin(pitch), -cos(pitch)],
            [sin(yaw) * cos(pitch), -cos(yaw) * cos(pitch), sin(pitch)],
        ]
    )

    def project(point):
        return projection @ (point - sides / 2) * scale + [cx, 159, 0]

    corners = {p: project(sides * p)[:2] for p in product((0, 1), repeat=3)}
    for p, q in product(corners, repeat=2):
        if p < q and sum(a != b for a, b in zip(p, q)) == 1:
            svg.line(*corners[p], *corners[q], "line-muted")
    face = [corners[i, j, int(top)] for i, j in ((0, 0), (1, 0), (1, 1), (0, 1))]
    svg.polygon(face, "fill-a" if top else "fill-red")
    sites = []
    for symbol, f in zip(atoms.get_chemical_symbols(), fractional):
        for image in product(
            range(repeats[0] + 1), range(repeats[1] + 1), range(2 if bulk else 1)
        ):
            if np.all(f + image <= repeats):
                x, y, depth = project((f + image) * lengths)
                sites.append((depth, x, y, symbol))
    for _, x, y, symbol in sorted(sites):
        _site(svg, x, y, symbol, 1.27 if bulk else 0.77)


def _sublattices(svg: SVG, candidate: calm.InterfaceCandidate) -> None:
    """All column HNFs at the selected indices before surface symmetry."""
    for side, k, label, y in (
        ("A", candidate.k_a, "LiF", 91),
        ("B", candidate.k_b, "Li₂O", 241),
    ):
        hnfs = list(enumerate_hnf_2d_by_index(k))
        source = candidate.source_provenance[f"representative_source_H_{side}"]
        svg.text(
            300,
            y - 57,
            f"{label}    ·    Index {k}    ·    {len(hnfs)} sublattices",
            "heading",
            anchor="middle",
        )
        for i, h in enumerate(hnfs):
            x = 300 + (i - (len(hnfs) - 1) / 2) * 81
            selected = np.array_equal(h, source)
            if selected:
                svg.rect(
                    x - 36,
                    y - 36,
                    72,
                    72,
                    "panel-a" if side == "A" else "panel-red",
                    rx=5,
                )
            # A point lies on the sublattice iff H^{-1}p is integral.
            for member in (False, True):
                marks = []
                for a, b in product(range(-3, 4), repeat=2):
                    belongs = (
                        b % h[1, 1] == 0
                        and (a - h[0, 1] * (b // h[1, 1])) % h[0, 0] == 0
                    )
                    if belongs == member:
                        marks.append(f"M{x + 10 * a:g} {y - 10 * b:g}h.01")
                stroke = INK if member else "#bfced6"
                svg.path(
                    "".join(marks),
                    "",
                    extra=f'fill="none" stroke="{stroke}" stroke-width="{6 if member else 3}" stroke-linecap="round"',
                )
            svg.text(x, y + 57, str(i + 1), "note", anchor="middle")


def _square_sites(surface: calm.Surface, matrix: np.ndarray, top: bool):
    """Find the contact motif in a closed square with all boundary images."""
    atoms = surface.to_ase()
    heights = atoms.positions[:, 2]
    face = heights.max() if top else heights.min()
    corners = np.array([[0, 0], matrix[:, 0], matrix[:, 1], matrix.sum(axis=1)])
    ranges = [range(int(min(row)), int(max(row)) + 1) for row in corners.T]
    for atom, frac in zip(atoms, atoms.get_scaled_positions()):
        if abs(atom.z - face) > 1e-6:
            continue
        for offset in product(*ranges):
            uv = np.linalg.solve(matrix, (frac[:2].round(8) % 1) + offset).round(8)
            if np.all((0 <= uv) & (uv <= 1)):
                yield atom.symbol, uv


def _plan(
    svg: SVG,
    surface: calm.Surface,
    matrix: np.ndarray,
    cx: int,
    *,
    top: bool,
    aligned: bool,
    common: float | None = None,
) -> None:
    """Draw the cut plane in the chosen integer basis, then align its first edge."""
    step = sqrt(surface.area)
    side = step * np.linalg.norm(matrix[:, 0])
    angle = degrees(atan2(matrix[1, 0], matrix[0, 0]))
    basis = (
        np.diag([1.0, -1.0])
        @ (np.eye(2) * (common or side) if aligned else step * matrix)
        * SCALE
    )
    center = np.array([cx, 159])
    origin = center - basis.sum(axis=1) / 2
    u, v = basis.T
    if common is not None:
        transform = f"translate({(CENTERS[0 if top else 1] - cx)}px,0) scale({side / common:.8f})"
    elif aligned:
        transform = f"rotate({-angle:g}deg)"
    else:
        transform = ""
    svg.add(f'<g data-from="{transform}" data-pivot="{cx}px 159px">')
    if common is None:
        svg.polygon(
            [origin, origin + u, origin + u + v, origin + v],
            "fill-a" if top else "fill-red",
        )
        for edge in (u, v):
            svg.line(
                *origin,
                *(origin + edge),
                "line-a" if top else "line-red",
                marker_end="arrow-a" if top else "arrow-red",
            )
    for element, uv in _square_sites(surface, matrix, top):
        x, y = origin + basis @ uv
        _site(svg, x, y, element)
    svg.add("</g>")


def _assembly(svg: SVG, model: calm.Interface) -> None:
    """Project along an oblique in-plane direction so the normal remains horizontal."""
    atoms = model.to_ase()
    height = atoms.cell.lengths()[2]
    scale = 27
    left = 56
    # Choose a sight line that separates columns in both materials.
    angle = radians(-32.5)
    transverse = atoms.positions[:, :2] @ [cos(angle), -sin(angle)]
    center = (transverse.min() + transverse.max()) / 2

    def point(index):
        x, y, z = atoms.positions[index]
        return (
            x * sin(angle) + y * cos(angle),
            left + z * scale,
            157 + (transverse[index] - center) * scale,
        )

    spans = []
    for side, ids, offset in (
        ("A", model.side_a_indices, -34),
        ("B", model.side_b_indices, 34),
    ):
        sites = sorted((*point(i), i) for i in ids)
        spans.append((min(r[1] for r in sites), max(r[1] for r in sites)))
        svg.add(f'<g data-side="{side}" data-from="translateX({offset}px)">')
        for _, x, y, i in sites:
            _site(svg, x, y, atoms[i].symbol, 0.72)
        svg.add("</g>")
    svg.add('<g data-after="stack">')
    # Only the first plane of the next repeat is needed to see the second gap.
    svg.add('<g opacity=".32" data-image="next">')
    for i in model.side_a_indices:
        if abs(atoms[i].z) < 1e-6:
            _, x, y = point(i)
            _site(svg, x + height * scale, y, atoms[i].symbol, 0.72)
    svg.add("</g>")
    end = left + height * scale
    for x1, x2, gap in (
        (spans[0][1], spans[1][0], model.gap),
        (spans[1][1], end, model.periodic_gap),
    ):
        mid = (x1 + x2) / 2
        svg.line(mid, 50, mid, 260, "guide")
        svg.text(mid, 32, f"{gap:.1f} Å", "heading", anchor="middle")
    for (x1, x2), name in zip(spans, ("LiF", "Li₂O")):
        svg.text((x1 + x2) / 2, 32, name, "heading", anchor="middle")
    svg.line(left, 273, end, 273, "line")
    for x in (left, end):
        svg.line(x, 265, x, 281, "line")
    svg.text(
        (left + end) / 2,
        302,
        f"One repeat    ·    {height:.3f} Å    ·    {model.n_atoms} atoms",
        "heading",
        anchor="middle",
    )
    svg.add("</g>")


def build_sequence() -> SVG:
    """Use one exact search occurrence for all views of this construction."""
    search = lesson_search()
    match = search.top(1)[0]
    model = match.build(alpha=0.5, gap=1.5, translation=(0.0, 0.0))
    a, b = match.surface_a, match.surface_b
    edge = sqrt(model.area_A2)
    if (match.k_a, match.k_b) != (5, 4) or not np.allclose(
        model.cell[:2, :2], np.eye(2) * edge
    ):
        raise ValueError("The worked example needs the square five-to-four match.")
    svg = _canvas(
        "From bulk LiF and Li₂O to a periodic interface",
        "Follow two cubic cells through (100) cleavage, enumeration of sublattices, "
        "alignment of a five-to-four match, strain partitioning and the final 88-atom repeat.",
        365,
    )
    for name, (_, highlight, base, edge_color) in PALETTE.items():
        svg.add_def(
            f'<radialGradient id="{name}" cx=".32" cy=".26" r=".76">'
            f'<stop stop-color="{highlight}"/><stop offset=".56" stop-color="{base}"/>'
            f'<stop offset="1" stop-color="{edge_color}"/></radialGradient>'
        )
    _frame(
        svg,
        "1 / 8   Bulk",
        "Start with the cubic LiF and Li₂O cells. The shaded (100) faces are perpendicular to the first crystal axis. Atoms on the boundaries also appear in neighboring cells.",
        visible=True,
    )
    for cx, formula, name in zip(CENTERS, ("LiF", "Li₂O"), ("lif", "li2o")):
        atoms = calm.tutorial_structure(name)
        _block(svg, atoms, cx, bulk=True, top=True)
        svg.text(cx, 31, formula + "   ·   (100)", "heading", anchor="middle")
        svg.text(
            cx, 302, f"Edge   {atoms.cell.lengths()[0]:.4f} Å", "note", anchor="middle"
        )
    _finish_atomic_frame(svg)
    _frame(
        svg,
        "2 / 8   Cut",
        "Keep four stacking steps on each side. LiF exposes a mixed top plane. On Li₂O choose shift 1 so oxygen faces down. Each slab is repeated laterally for clarity.",
    )
    for cx, s, top, label in zip(
        CENTERS, (a, b), (True, False), ("LiF   ·   top", "Li₂O   ·   bottom")
    ):
        _block(svg, s.to_ase(), cx, bulk=False, top=top)
        svg.text(cx, 31, label, "heading", anchor="middle")
        planes = len(np.unique(s.to_ase().positions[:, 2].round(6)))
        svg.text(
            cx,
            302,
            f"{planes} planes   ·   {s.thickness:.3f} Å",
            "note",
            anchor="middle",
        )
    _finish_atomic_frame(svg)
    _frame(
        svg,
        "3 / 8   Surface cells",
        "Look down the same normal at both contact planes. One square on each side would require a logarithmic strain of 0.13073. Can larger repeats fit more closely?",
    )
    for cx, s, top, label in zip(CENTERS, (a, b), (True, False), ("LiF", "Li₂O")):
        svg.text(cx, 31, label + "   ·   1 cell", "heading", anchor="middle")
        step = sqrt(s.area) * SCALE
        for n in (-0.5, 0.5):
            svg.line(cx + n * step, 59, cx + n * step, 259, "rule")
            svg.line(cx - 103, 159 + n * step, cx + 103, 159 + n * step, "rule")
        svg.add('<g opacity=".33">')
        for el, uv in _square_sites(s, np.eye(2, dtype=int), top):
            if np.any(uv == 1):
                continue
            for i, j in product(range(-1, 3), repeat=2):
                dx, dy = (uv + [i, j] - 0.5) * step
                if max(abs(dx), abs(dy)) < 122 and max(abs(dx), abs(dy)) > 0.51 * step:
                    _site(svg, cx + dx, 159 - dy, el)
        svg.add("</g>")
        _plan(svg, s, np.eye(2, dtype=int), cx, top=top, aligned=False)
        svg.text(cx, 302, f"Edge   {sqrt(s.area):.4f} Å", "note", anchor="middle")
    _finish_atomic_frame(svg)
    _frame(
        svg,
        "4 / 8   Enumerate",
        "Each grid shows one possible repeat at the selected index. The search pairs the fourth LiF pattern with the second Li₂O pattern. Dots now mark lattice points.",
    )
    _sublattices(svg, match)
    svg.line(25, 317, 575, 317, "rule")
    svg.circle(73, 341, 5, "", extra=f'fill="{INK}"')
    svg.text(88, 347, "On sublattice", "note")
    svg.circle(297, 341, 4, "", extra='fill="#bfced6"')
    svg.text(312, 347, "Other lattice points", "note")
    svg.add("</g>")
    for aligned, label, summary in (
        (
            False,
            "5 / 8   Pair",
            "Return to the atoms. The short LiF basis makes a tilted square of area five surface cells. The Li₂O basis makes a two-by-two square. Neither crystal has stretched.",
        ),
        (
            True,
            "6 / 8   Align",
            "Rotate the paired edges into the same directions. Their lengths differ by only 0.125 Å. This pair ranks first among the 60 distinct matches in the tutorial search.",
        ),
    ):
        _frame(svg, label, summary)
        for cx, s, h, top, name in zip(
            CENTERS,
            (a, b),
            (match.supercell_a, match.supercell_b),
            (True, False),
            ("LiF", "Li₂O"),
        ):
            k = round(np.linalg.det(h))
            svg.text(cx, 31, f"{name}   ·   {k} cells", "heading", anchor="middle")
            _plan(svg, s, h, cx, top=top, aligned=aligned)
            svg.text(
                cx, 302, f"Edge   {sqrt(k * s.area):.3f} Å", "note", anchor="middle"
            )
        _finish_atomic_frame(svg)
    _frame(
        svg,
        "7 / 8   Share strain",
        "At α = 0.5 both sides take equal and opposite log strains. The two planes now repeat in one common square. Their overlay shows the unshifted registry viewed from above.",
    )
    svg.text(300, 30, f"Common edge   {edge:.4f} Å", "heading", anchor="middle")
    svg.rect(
        300 - SCALE * edge / 2,
        159 - SCALE * edge / 2,
        SCALE * edge,
        SCALE * edge,
        "ink",
        rx=0,
    )
    for cx, s, h, top, name in zip(
        (100, 500),
        (a, b),
        (match.supercell_a, match.supercell_b),
        (True, False),
        ("LiF", "Li₂O"),
    ):
        _plan(svg, s, h, 300, top=top, aligned=True, common=edge)
        svg.add('<g data-after="strain">')
        svg.text(cx, 144, name, "heading", anchor="middle")
        strain = np.log(edge / sqrt(np.linalg.det(h) * s.area))
        svg.text(
            cx,
            178,
            f"{strain:+.5f}".replace("-", "−"),
            "heading green" if top else "heading rust",
            anchor="middle",
        )
        svg.add("</g>")
    svg.text(
        300, 302, f"Contact area   {model.area_A2:.2f} Å²", "note", anchor="middle"
    )
    _finish_atomic_frame(svg)
    _frame(
        svg,
        "8 / 8   Stack",
        "Turn the stacking direction to the right. The first gap separates LiF and oxygen. The second separates lithium and the pale LiF plane of the next repeat. The structure is unrelaxed.",
    )
    _assembly(svg, model)
    _finish_atomic_frame(svg)
    return svg
