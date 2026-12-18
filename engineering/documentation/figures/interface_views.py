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
    model = _model()
    match = model.candidate
    svg = SVG(
        "Five LiF cells and four Li₂O cells before strain",
        "Each grid square is one surface cell. The arrows are the first and "
        "second columns of each supercell matrix, drawn from the same lattice point.",
        width=640,
        height=322,
    )
    svg.add('<rect width="640" height="322" fill="white"/>')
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
        for edge in (u, v):
            svg.line(
                *origin, *(origin + edge), f"line-{color}", marker_end=f"arrow-{color}"
            )
        svg.circle(*origin, 5, "", extra='fill="#163853"')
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
        height=442,
    )
    period = 320
    svg.add_def(
        '<clipPath id="field"><rect x="0" y="0" width="600" height="400"/></clipPath>'
    )
    svg.add('<rect width="600" height="442" fill="white"/>')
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
    svg.add("</g>")
    return svg


def contact_view() -> SVG:
    """Project along y. Show one repeat in x and the first plane of the next A."""
    model = _model()
    atoms = model.to_ase()
    a, _, c = atoms.cell.lengths()
    scale = 40
    svg = SVG(CONTACT_TITLE, CONTACT_DESC, width=800, height=415)
    svg.add('<rect width="800" height="415" fill="white"/>')
    left = 45
    start = 70
    top = max(atoms.positions[list(model.side_a_indices), 2])
    middle = left + scale * (top + model.gap / 2)
    boundary = left + scale * (c - model.periodic_gap / 2)
    _layer(svg, "Contacts")
    for cx, label in [(middle, "gap"), (boundary, "periodic_gap")]:
        svg.line(cx, start - 12, cx, start + a * scale + 12, "line dash")
        svg.text(cx, 37, label, "panel-title", anchor="middle")
        svg.text(cx, 371, "1.5 Å", "panel-title", anchor="middle")
    svg.text((left + middle) / 2, 38, "LiF (A)", "panel-title", anchor="middle")
    svg.text((middle + boundary) / 2, 38, "Li₂O (B)", "panel-title", anchor="middle")
    svg.add("</g>")
    projected = set()
    for atom in atoms:
        x = round(float(atom.x / a), 7) % 1
        projected.add((round(float(atom.z), 6), x, atom.symbol))
    for repeat in (0, 1):
        _layer(
            svg,
            "Next LiF plane" if repeat else "One repeat",
            opacity=".5" if repeat else "1",
        )
        for z, x, symbol in sorted(projected):
            if repeat and z > 1e-6:
                continue
            _atom(
                svg,
                left + scale * (z + c * repeat),
                start + (0.95 - x) * a * scale,
                symbol,
                0.68,
            )
        svg.add("</g>")
    _key(svg, 62, 364, 0.68)
    svg.line(423, 365, 423 + 2 * scale, 365, "line-heavy")
    svg.text(516, 371, "2 Å", "label")
    return svg


def comparison_plot() -> SVG:
    """Draw every retained result, annotating coincident Pareto points."""
    search = lesson_search(comparison=True)
    front = search.pareto
    selected = front.where(max_principal_strain=(None, 0.08)).top(5, by="score")
    selected_ids = {c.occurrence_id for c in selected}
    svg = SVG(PLOT_TITLE, PLOT_DESC, width=800, height=488)
    svg.add('<rect width="800" height="488" fill="white"/>')
    svg.text(82, 37, "Cell mismatch  d_cell", "panel-title")
    svg.text(754, 468, "Estimated atoms", "panel-title", anchor="end")
    for tick in range(5):
        y = 400 - tick * 82
        svg.line(82, y, 754, y, "grid-strong")
        svg.text(69, y + 6, f"{tick / 10:.1f}", "label", anchor="end")
        x = 82 + tick * 168
        svg.line(x, 72, x, 400, "grid")
        svg.text(x, 428, str(tick * 100), "label", anchor="middle")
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
        offset = -16 if count > 1 else 16
        svg.text(
            82 + 1.68 * size + offset,
            394 - 820 * mismatch,
            label,
            "label",
            anchor="end" if count > 1 else "start",
        )
    svg.text(734, 37, "◆  Shortlist", "panel-title a-text", anchor="end")
    svg.text(581, 37, "○  Other Pareto match", "panel-title red-text", anchor="end")
    return svg
