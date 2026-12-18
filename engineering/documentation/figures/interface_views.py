"""Reproduce the LiF/Li₂O lessons through the public API for the manual."""

from __future__ import annotations

from collections import Counter
from functools import lru_cache
from itertools import product
from math import hypot

import numpy as np

import calm
from generate_scientific_figures import SVG

CONTACT_TITLE = "LiF and lithium oxide along the stacking direction"
CONTACT_DESC = (
    "Side view of the unrelaxed bicrystal. The interior contact exposes oxygen "
    "to LiF. Lithium meets LiF in the next repeat. Both plane spacings are 1.5 Å."
)
PLOT_TITLE = "Size and mismatch for LiF and lithium oxide"
PLOT_DESC = (
    "Four Pareto matches occupy three positions. The 20-atom cell exceeds the "
    "strain cutoff. The shortlist contains one 88-atom and two 224-atom matches."
)


@lru_cache(maxsize=2)
def lesson_search(*, comparison: bool = False) -> calm.InterfaceSearchResult:
    """Match examples 01 and 02 without running their file or project operations."""
    a = calm.generate_surfaces(
        calm.tutorial_structure("lif"), miller=(1, 0, 0), layers=4
    ).one(termination_top="LiF", termination_shift=0)
    b = calm.generate_surfaces(
        calm.tutorial_structure("li2o"), miller=(1, 0, 0), layers=4
    ).one(termination_bottom="O", termination_shift=1)
    return calm.search_interfaces(
        a,
        b,
        max_principal_strain=0.15,
        max_supercell_index=20 if comparison else 12,
        max_atoms=1500 if comparison else 1000,
        max_candidates=1000 if comparison else 500,
        mismatch_weight=0.5,
    )


def _model() -> calm.Interface:
    model = lesson_search().top(1)[0].build(alpha=0.5, gap=1.5, translation=(0.0, 0.0))
    cell = model.to_ase().cell.array
    if not np.allclose(cell, np.diag([cell[0, 0], cell[0, 0], cell[2, 2]]), atol=1e-8):
        raise ValueError("The projection expects the square, axis-aligned lesson cell.")
    return model


def _layer(svg: SVG, name: str, **attrs: str) -> None:
    """Give a plane or annotation group an editable layer in Inkscape."""
    attributes = " ".join(f'{key}="{value}"' for key, value in attrs.items())
    svg.add(
        '<g xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" '
        f'inkscape:groupmode="layer" inkscape:label="{name}" {attributes}>'
    )


def _atom(svg: SVG, x: float, y: float, symbol: str, scale: float = 1.0) -> None:
    radius, fill, stroke, weight = {
        "Li": (8, "#32b6af", "#006d70", 1.6),
        "F": (14, "#163853", "#fff", 1.8),
        "O": (19, "none", "#ce4b20", 5.5),
    }[symbol]
    svg.circle(
        x,
        y,
        scale * radius,
        "",
        extra=(
            f'data-element="{symbol}" fill="{fill}" stroke="{stroke}" stroke-width="{scale * weight:g}"'
        ),
    )


def _key(svg: SVG, x: float, y: float, scale: float) -> None:
    for offset, symbol in enumerate(("Li", "F", "O")):
        cx = x + 77 * offset
        _atom(svg, cx, y, symbol, scale)
        svg.text(cx + 21, y + 6, symbol, "panel-title")


def supercell_view() -> SVG:
    """Draw each unstrained supercell on its surface lattice at the same scale."""
    from worked_example import _square_sites

    model = _model()
    match = model.candidate
    svg = SVG(
        "Five LiF cells and four Li₂O cells before strain",
        "Each grid square is one surface cell. The arrows are the first and "
        "second columns of each supercell matrix, drawn from the same lattice point.",
        width=640,
        height=682,
    )
    svg.add('<rect width="640" height="682" fill="white"/>')
    for name, surface, matrix, cx, color in (
        ("LiF", model.surface_a, match.supercell_a, 160, "a"),
        ("Li₂O", model.surface_b, match.supercell_b, 480, "red"),
    ):
        _layer(svg, name)
        index = round(np.linalg.det(matrix))
        step = surface.area**0.5 * 25  # SVG units per grid interval at 25 units/Å.
        svg.text(cx, 30, f"{name}  ·  {index} cells", "panel-title", anchor="middle")
        # Center the parallelogram and point the second surface axis upward.
        u, v = matrix.T * [step, -step]
        origin = np.array([cx, 160]) - (u + v) / 2
        for offset in range(-3, 4):
            x, y = origin + offset * step
            if abs(x - cx) < 122:
                svg.line(x, 40, x, 280, "grid-strong")
            if abs(y - 160) < 122:
                svg.line(cx - 120, y, cx + 120, y, "grid-strong")
        corners = [origin, origin + u, origin + u + v, origin + v]
        svg.polygon(corners, f"fill-{color}")
        rotation = match.rotation_a if name == "LiF" else match.rotation_b
        for row, turn in enumerate((np.eye(2), rotation)):
            basis = np.diag([step, -step]) @ turn @ matrix
            start = np.array([cx, 160 + 317 * row]) - basis.sum(axis=1) / 2
            if row:
                svg.polygon(
                    [
                        start,
                        start + basis[:, 0],
                        start + basis.sum(axis=1),
                        start + basis[:, 1],
                    ],
                    f"fill-{color}",
                )
            sites = list(_square_sites(surface, matrix, name == "LiF"))
            for symbol, uv in sites:
                _atom(svg, *(start + basis @ uv), symbol, 0.54)
            marked = min(
                (uv for species, uv in sites if species in ("F", "O")),
                key=lambda uv: tuple(uv),
            )
            svg.circle(
                *(start + basis @ marked),
                15,
                "",
                extra='stroke="#aa621b" stroke-width="2" fill="none"',
            )
            for k, edge in enumerate(basis.T):
                svg.line(
                    *start,
                    *(start + edge),
                    f"line-{color}",
                    marker_end=f"arrow-{color}",
                )
                offset = np.array([edge[1], -edge[0]]) * (1 if k == 0 else -1)
                point = start + 0.6 * edge - offset * 18 / np.linalg.norm(edge)
                svg.text(*point, str(k + 1), "panel-title", anchor="middle")
            svg.circle(*start, 5, "", extra='fill="#163853"')
            direction = np.diag([1, -1]) @ turn[:, 0]
            pivot = np.array([cx - 86 + 151 * row, 620])
            svg.text(
                pivot[0], 598, ("Initial", "Aligned")[row], "body", anchor="middle"
            )
            svg.line(*pivot, *(pivot + 42 * direction), "line", marker_end="arrow-ink")
        svg.text(
            cx,
            341,
            "26.565° clockwise" if name == "LiF" else "180° turn",
            "panel-title",
            anchor="middle",
        )
        svg.text(cx, 670, "Primitive direction 1 · +x → +y ↑", "body", anchor="middle")
        length = hypot(*u) / 25
        svg.text(
            cx, 306, f"Edge length  {length:.3f} Å", "panel-title", anchor="middle"
        )
        svg.add("</g>")
    return svg


def registry_view() -> SVG:
    """Look down +z onto the two contacting planes, including lateral images."""
    model = _model()
    atoms = model.to_ase()
    positions = atoms.get_scaled_positions()
    svg = SVG(
        "Registry at the LiF(100) and Li₂O(100) contact",
        "The outlined square is one common cell. Small lithium dots and large "
        "fluorine dots lie in the top LiF plane. Rings mark oxygen in the bottom "
        "oxide plane. Pale sites show neighboring cells.",
        width=600,
        height=490,
    )
    period = 320
    svg.add_def(
        '<clipPath id="field"><rect x="0" y="0" width="600" height="400"/></clipPath>'
    )
    svg.add('<rect width="600" height="490" fill="white"/>')
    svg.add('<g clip-path="url(#field)">')
    for is_b, indices in [(False, model.side_a_indices), (True, model.side_b_indices)]:
        z = atoms.positions[list(indices), 2]
        edge = min(z) if is_b else max(z)
        # Extra image at left lets B move one entire common period to the right.
        sites = []
        for index in indices:
            if abs(atoms[index].z - edge) > 1e-6:
                continue
            u, v = (round(float(value), 8) % 1 for value in positions[index, :2])
            for i, j in product(range(-2 if is_b else -1, 2), range(-1, 2)):
                x, y = 140 + period * (u + i), 360 - period * (v + j)
                if -180 - period * is_b <= x <= 780 and -180 <= y <= 580:
                    sites.append((x, y, atoms[index].symbol))
        if is_b:
            _layer(
                svg, "Li₂O · oxygen plane", id="oxide", **{"data-period": str(period)}
            )
        else:
            _layer(svg, "LiF · top plane", id="fluoride")
        # Join nearest sites within each plane to show the two square nets.
        distance = min(
            hypot(x - u, y - v)
            for (x, y, _), (u, v, _) in product(sites, repeat=2)
            if (x, y) != (u, v)
        )
        edges = []
        for k, (x, y, _) in enumerate(sites):
            for u, v, _ in sites[k + 1 :]:
                if abs(hypot(x - u, y - v) - distance) < 1e-5:
                    edges.append(f"M{x:g} {y:g}L{u:g} {v:g}")
        svg.path(
            " ".join(edges),
            "",
            extra='stroke="#ce764e" stroke-dasharray="7 5" stroke-width="2"'
            if is_b
            else 'stroke="#88b8c4" stroke-width="2"',
        )
        for x, y, symbol in sorted(sites):
            _atom(svg, x, y, symbol)
        svg.add("</g>")
    svg.add("</g>")
    _layer(svg, "Common cell and element key")
    svg.path(
        "M0 0H600V400H0Z M140 40H460V360H140Z",
        "",
        extra='fill="white" fill-opacity=".79" fill-rule="evenodd"',
    )
    svg.rect(
        140,
        40,
        period,
        period,
        "",
        rx=0,
        extra='stroke="#163853" stroke-width="3" fill="none"',
    )
    _key(svg, 204, 422, 0.66)
    svg.text(
        300,
        470,
        "Solid Li–F nearest neighbours · dashed O–O translations",
        "body",
        anchor="middle",
    )
    svg.add("</g>")
    return svg


def contact_view() -> SVG:
    """Compare two planes on either side of each gap along the same normal."""
    model = _model()
    atoms = model.to_ase()
    a, _, c = atoms.cell.lengths()
    scale = 33
    svg = SVG(CONTACT_TITLE, CONTACT_DESC, width=600, height=398)
    svg.add('<rect width="600" height="398" fill="white"/>')
    svg.add("<style>.panel-title {font-size:21px}</style>")
    top = atoms.positions[list(model.side_a_indices), 2].max()
    # In the second window the upper LiF slab is the next periodic image.
    for cx, label, upper, lower, center, gap in (
        (
            150,
            "Inside the cell",
            "O   ·   Li₂O bottom",
            "LiF top",
            top + model.gap / 2,
            model.gap,
        ),
        (
            450,
            "Across the boundary",
            "Next LiF bottom",
            "Li   ·   Li₂O top",
            c - model.periodic_gap / 2,
            model.periodic_gap,
        ),
    ):
        _layer(svg, label, **{"data-contact": label})
        svg.text(cx, 32, label, "panel-title", anchor="middle")
        svg.text(cx, 69, upper, "panel-title", anchor="middle")
        svg.text(cx, 320, lower, "panel-title", anchor="middle")
        for sign in (-1, 1):
            y = 194 + sign * scale * gap / 2
            svg.line(cx - 121, y, cx + 121, y, "line-muted")
        svg.text(cx, 201, f"{gap:g} Å", "panel-title", anchor="middle")
        # Keep the two nearest occupied planes on each side of the gap.
        projected = set()
        for atom in atoms:
            dz = (atom.z - center + c / 2) % c - c / 2
            if abs(dz) < 3:
                x = (round(float(atom.x / a), 7) + 0.05) % 1
                projected.add((round(float(dz), 6), x, atom.symbol))
        for dz, x, symbol in sorted(projected):
            _atom(svg, cx + (x - 0.5) * a * scale, 194 - dz * scale, symbol, 0.66)
        svg.add("</g>")
    svg.line(300, 48, 300, 330, "line-muted")
    _key(svg, 59, 365, 0.66)
    svg.line(374, 365, 374 + 2 * scale, 365, "line-heavy")
    svg.text(456, 372, "2 Å", "panel-title")
    return svg


def comparison_plot() -> SVG:
    """Draw every retained result, annotating coincident Pareto points."""
    search = lesson_search(comparison=True)
    front = search.pareto
    selected = front.where(max_principal_strain=(None, 0.08)).top(5, by="score")
    selected_ids = {c.occurrence_id for c in selected}
    svg = SVG(PLOT_TITLE, PLOT_DESC, width=800, height=542)
    svg.add('<rect width="800" height="542" fill="white"/>')
    svg.add("""<style>
      .panel-title {font-size:26px}
      .label {font-size:24px;paint-order:stroke;stroke:white;stroke-width:4px}
    </style>""")
    svg.text(82, 39, "Cell mismatch  d_cell  (dimensionless)", "panel-title")
    svg.text(754, 473, "Estimated atoms", "panel-title", anchor="end")
    for tick in range(5):
        y = 400 - tick * 82
        svg.line(82, y, 754, y, "grid-strong")
        svg.text(69, y + 6, f"{tick / 10:.1f}", "label", anchor="end")
        x = 82 + tick * 168
        svg.line(x, 72, x, 400, "grid")
        svg.text(x, 434, str(tick * 100), "label", anchor="middle")
    counts = Counter((c.n_atoms_estimate, round(c.d_cell, 12)) for c in front)
    for c in sorted(search.candidates, key=lambda c: c.is_pareto):
        x = 82 + 1.68 * c.n_atoms_estimate
        y = 400 - 820 * c.d_cell
        if not (82 <= x <= 754 and 72 <= y <= 400):
            raise ValueError("A lesson candidate lies outside the plotted range.")
        if not c.is_pareto:
            svg.circle(x, y, 4, "", extra='fill="#476c87" opacity=".48"')
        elif c.occurrence_id in selected_ids:
            svg.path(
                f"M{x:g} {y - 10:g}l10 10 -10 10 -10 -10Z",
                "",
                extra='fill="#007872" stroke="white" stroke-width="1.5"',
            )
        else:
            svg.circle(
                x, y, 8, "", extra='stroke="#b34118" stroke-width="3" fill="white"'
            )
    for (size, mismatch), count in counts.items():
        label = f"{size} atoms" + (f" × {count}" if count > 1 else "")
        offset = -19 if count > 1 else 19
        svg.text(
            82 + 1.68 * size + offset,
            394 - 820 * mismatch,
            label,
            "label",
            anchor="end" if count > 1 else "start",
        )
    svg.circle(53, 508, 6, "", extra='fill="#476c87"')
    svg.text(72, 516, "Other matches", "label")
    svg.circle(278, 508, 8, "", extra='stroke="#b34118" stroke-width="3" fill="white"')
    svg.text(299, 516, "Excluded Pareto match", "label red-text")
    svg.path("M605 497l11 11 -11 11 -11 -11Z", "", extra='fill="#007872"')
    svg.text(626, 516, "Shortlist", "label a-text")
    return svg
