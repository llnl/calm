"""An oblique LiF/Li₂O match from the index-12 search in the theory overview."""

from __future__ import annotations

from collections.abc import Iterator
from itertools import product
from math import atan2, cos, degrees, log, radians, sin

import numpy as np

import calm
from generate_scientific_figures import SVG
from interface_views import _atom, _key, _layer, lesson_search
from theory_views import INK, RUST, TEAL, _canvas, _diamond, _dot, _frame


def _match() -> calm.InterfaceCandidate:
    """Select one ordered correspondence among the three eight-to-six pairs."""
    (match,) = (
        pair
        for pair in lesson_search().candidates
        if pair.supercell_a.tolist() == [[1, -3], [2, 2]]
        and pair.supercell_b.tolist() == [[-2, -1], [0, -3]]
    )
    return match


def _bases(match: calm.InterfaceCandidate) -> tuple[np.ndarray, np.ndarray]:
    """Return the two aligned, unstrained column bases in Å."""
    a = match.surface_a.to_ase().cell.array[:2, :2].T
    b = match.surface_b.to_ase().cell.array[:2, :2].T
    return (
        match.rotation_a @ a @ match.supercell_a,
        match.rotation_b @ b @ match.supercell_b,
    )


def _angle(vector: np.ndarray) -> float:
    return degrees(atan2(vector[1], vector[0])) % 180


def _signed(value: float) -> str:
    return f"{value:+.5f}".replace("-", "−") if abs(value) > 1e-12 else "0.00000"


def _corners(origin: np.ndarray, edges: np.ndarray) -> list[np.ndarray]:
    u, v = edges.T
    return [origin, origin + u, origin + u + v, origin + v]


def paired_lines() -> SVG:
    """Measure the same integer combinations on both unstrained nets."""
    a, b = _bases(_match())
    svg = _canvas(
        "Comparing the edges and diagonals of the oblique LiF and Li₂O supercells",
        "The included angle decreases from 82.875 to 71.565 degrees. "
        "The second edge changes by less than 0.005 Å while the difference diagonal shortens by 1.144 Å.",
        400,
    )
    cells = []
    scale = 23
    for cx, basis, name, style in (
        (150, a, "LiF", "fill-a"),
        (450, b, "Li₂O", "fill-red"),
    ):
        _layer(svg, name)
        edges = np.diag([scale, -scale]) @ basis
        origin = np.array([cx - edges[0].sum() / 2, 299])
        corners = _corners(origin, edges)
        cells.append(corners)
        theta = _angle(basis[:, 1])
        svg.text(cx, 32, f"{name}   ·   {theta:.3f}°", "heading", anchor="middle")
        svg.polygon(corners, style)
        # Fractional grid lines illustrate the affine map, not atomic positions.
        for u, v in (edges.T, edges.T[::-1]):
            for fraction in (0.25, 0.5, 0.75):
                start = origin + fraction * u
                svg.line(*start, *(start + v), "rule")
        x, y = origin
        svg.line(x, y - 12, x, corners[3][1], "guide")
        phi = radians(theta)
        svg.path(
            f"M{x + 39:g} {y:g} A39 39 0 0 0 {x + 39 * cos(phi):g} {y - 39 * sin(phi):g}",
            "ink",
        )
        for point in corners:
            _dot(svg, *point, 4.5, INK)
        svg.add("</g>")
    svg.line(300, 56, 300, 332, "rule")
    svg.line(32, 350, 568, 350, "rule")

    for label, start, stop, explanation in (
        (
            "First edge",
            0,
            1,
            "The first edges are horizontal after the two rigid rotations.",
        ),
        (
            "Second edge",
            0,
            3,
            "The lengths agree to within 0.005 Å, but the upper end moves almost 2 Å sideways.",
        ),
        (
            "Sum diagonal",
            0,
            2,
            "Adding the edge vectors gives the longer diagonal. Closing the angle lengthens it.",
        ),
        (
            "Difference diagonal",
            1,
            3,
            "Subtracting the first edge from the second gives the shorter diagonal. It contracts as the angle closes.",
        ),
    ):
        lengths = [np.linalg.norm(cell[stop] - cell[start]) / scale for cell in cells]
        strain = log(lengths[1] / lengths[0])
        _frame(
            svg,
            label,
            f"{explanation} Log length change {_signed(strain)}.",
            visible=label == "Difference diagonal",
        )
        for cx, cell, length in zip((150, 450), cells, lengths, strict=True):
            p, q = cell[start], cell[stop]
            svg.path(
                f"M{p[0]:g} {p[1]:g} L{q[0]:g} {q[1]:g}",
                "",
                extra=f'stroke="{INK}" stroke-width="5" data-length="{length:.8f}"',
            )
            _dot(svg, *p, 7, "white", INK)
            _dot(svg, *q, 7, INK)
            svg.text(cx, 332, f"{length:.4f} Å", "heading", anchor="middle")
        svg.text(32, 382, label, "heading")
        svg.text(
            568, 382, f"Log change   {_signed(strain)}", "heading green", anchor="end"
        )
        svg.add("</g>")
    return svg


def directional_strain() -> SVG:
    """Compare the action of the right stretch tensor to a unit circle in A."""
    a, b = _bases(_match())
    f = b @ np.linalg.inv(a)
    _, stretches, vt = np.linalg.svd(f)
    stretch = vt.T @ np.diag(stretches) @ vt
    major, minor = map(_angle, vt)
    svg = _canvas(
        "Logarithmic length change by direction in the LiF plane",
        "The right stretch maps the dashed unit circle to an ellipse. "
        "A positive peak at 38.546 degrees and negative trough at 128.546 degrees "
        "occur away from both cell edges.",
        362,
    )
    center = np.array([139, 161])
    scale = np.diag([105, -105])

    def vector(theta: float) -> np.ndarray:
        return np.array([cos(radians(theta)), sin(radians(theta))])

    def graph(theta: float, change: float) -> tuple[float, float]:
        return 336 + theta * 1.30, 149 - change * 860

    def strain(theta: float) -> float:
        return log(np.linalg.norm(f @ vector(theta)))

    _layer(svg, "Unit circle and right stretch")
    svg.text(139, 31, "Right stretch U · rotation removed", "tick", anchor="middle")
    svg.text(453, 31, "Log length change", "heading", anchor="middle")
    svg.line(16, 161, 263, 161, "rule")
    svg.line(139, 51, 139, 271, "rule")
    svg.add(
        f'<ellipse cx="139" cy="161" rx="{105 * stretches[0]:.6f}" '
        f'ry="{105 * stretches[1]:.6f}" transform="rotate({-major:.6f} 139 161)" class="fill-a"/>'
    )
    svg.circle(*center, 105, "guide")
    for radius, angle in zip(stretches, (major, minor), strict=True):
        axis = scale @ vector(angle) * radius
        svg.line(*(center - axis), *(center + axis), "line-muted dash")
    svg.add("</g>")

    _layer(svg, "Directions in the initial plane")
    for level in (0.10, 0.05, 0, -0.05, -0.10):
        x, y = graph(0, level)
        svg.line(x, y, *graph(180, level), "rule" if level else "line")
        text = f"{level:+.2f}".replace("-", "−") if level else "0"
        svg.text(x - 8, y + 5, text, "tick", anchor="end")
    for theta in (0, 45, 90, 135, 180):
        x, _ = graph(theta, 0)
        svg.line(x, 57, x, 258, "grid")
        svg.text(x, 280, f"{theta}°", "tick", anchor="middle")
    svg.path(
        "M"
        + "L".join(
            f"{x:g} {y:g}" for x, y in (graph(t, strain(t)) for t in range(181))
        ),
        "line-a",
    )
    for theta in (major, minor):
        _dot(svg, *graph(theta, strain(theta)), 5, TEAL)
    svg.line(28, 300, 572, 300, "rule")
    svg.add("</g>")

    # Include exact singular directions and all four lines from the previous figure.
    landmarks = {
        0.0: "First edge",
        _angle(a[:, 1]): "Second edge",
        _angle(a[:, 0] + a[:, 1]): "Sum diagonal",
        _angle(a[:, 1] - a[:, 0]): "Difference diagonal",
        major: "Largest extension",
        minor: "Largest contraction",
        180.0: "Reversed first edge",
    }
    for theta in sorted(set(range(0, 181, 5)).union(landmarks)):
        val = strain(theta)
        label = landmarks.get(theta, "LiF direction")
        _frame(
            svg,
            f"θ = {theta:.3f}°",
            f"{label}. The length ratio is {np.exp(val):.5f} and its logarithm is {_signed(val)}.",
            visible=theta == minor,
        )
        unit = vector(theta)
        initial = center + scale @ unit
        final = center + scale @ stretch @ unit
        svg.line(*center, *initial, "ink dash")
        svg.line(*center, *final, "line-red")
        _dot(svg, *center, 4, INK)
        _dot(svg, *initial, 5.5, "white", INK)
        _diamond(svg, *final, RUST)
        x, y = graph(theta, val)
        svg.line(x, 54, x, 259, "guide")
        _diamond(svg, x, y, RUST)
        svg.text(28, 337, f"{theta:.3f}°", "heading")
        svg.text(151, 337, label, "note")
        svg.text(569, 337, _signed(val), "heading rust", anchor="end")
        svg.add("</g>")
    return svg


def _partition_path(
    pair: calm.InterfaceCandidate,
) -> tuple[np.ndarray, list[tuple[calm.Interface, np.ndarray]]]:
    """Measure both sides in paired directions, preserving their order even at zero."""
    a, b = _bases(pair)
    left, _, vt = np.linalg.svd(b @ np.linalg.inv(a))
    samples = []
    for step in range(21):
        model = pair.build(alpha=step / 20, gap=1.5, translation=(0.0, 0.0))
        state = model.strain_state
        # Sorting each slab's singular values separately would swap B's axes.
        strains = np.array(
            [
                [log(np.linalg.norm(state[key][:2, :2] @ axis)) for axis in axes]
                for key, axes in (("F_A", vt), ("F_B", left.T))
            ]
        )
        samples.append((model, strains))
    return vt, samples


def _contact_sites(model: calm.Interface) -> Iterator[tuple[str, np.ndarray]]:
    """Yield the species and fractional position in the two facing planes."""
    atoms = model.to_ase()
    z = atoms.positions[:, 2]
    fractions = atoms.get_scaled_positions()[:, :2].round(9) % 1
    for side, edge in ((model.side_a_indices, max), (model.side_b_indices, min)):
        plane = edge(z[list(side)])
        for j in side:
            if abs(z[j] - plane) > 1e-6:
                continue
            yield atoms[j].symbol, fractions[j]


def _contact(
    svg: SVG, model: calm.Interface, origin: np.ndarray, scale: float, atom_scale: float
) -> None:
    """Draw the contacting planes at a fixed origin, including periodic edge copies."""
    edges = np.diag([scale, -scale]) @ model.cell[:2, :2]
    svg.polygon(_corners(origin, edges), "panel")
    for symbol, (u, v) in _contact_sites(model):
        for x in (u, 1) if u == 0 else (u,):
            for y in (v, 1) if v == 0 else (v,):
                _atom(svg, *(origin + edges @ [x, y]), symbol, atom_scale)


def partition() -> SVG:
    """Project each built contact and measure the two paired principal stretches."""
    vt, samples = _partition_path(_match())
    svg = _canvas(
        "Sharing shear between the two oblique cells",
        "Top LiF and bottom oxygen planes occupy one periodic parallelogram. "
        "The signed log strains in each principal direction are equal and opposite at the midpoint.",
        418,
    )
    svg.text(26, 33, "Shared cell", "heading")
    svg.text(324, 33, "Log strain", "heading")
    for row, axis in enumerate(vt):
        y = 80 + 134 * row
        svg.text(327, y, f"Along {_angle(axis):.3f}° in A", "note")
        svg.line(418, y + 12, 418, y + 93, "rule")
        for label, dy in (("A", 38), ("B", 80)):
            svg.text(330, y + dy, label, "heading", anchor="middle")
    svg.line(26, 342, 574, 342, "rule")
    _key(svg, 62, 380, 0.68)
    for step, (model, strains) in enumerate(samples):
        theta = _angle(model.cell[:2, 1])
        _frame(
            svg,
            f"α = {model.alpha:.2f}",
            f"Angle {theta:.3f} degrees. Area {model.area_A2:.4f} Å². "
            "The two bars in each row compare corresponding directions in LiF and Li₂O.",
            visible=step == 10,
        )
        svg.text(572, 33, f"α = {model.alpha:.2f}", "heading green", anchor="end")
        _contact(svg, model, np.array([32, 318]), 25, 0.59)
        svg.text(
            550,
            387,
            f"{theta:.3f}°   ·   {model.area_A2:.3f} Å²",
            "heading",
            anchor="end",
        )
        for side, values, dy, color in (
            ("A", strains[0], 38, TEAL),
            ("B", strains[1], 80, RUST),
        ):
            for row, value in enumerate(values):
                y = 80 + 134 * row + dy
                x = 418 + 510 * value if abs(value) > 1e-12 else 418
                svg.rect(
                    min(x, 418),
                    y - 14,
                    abs(x - 418),
                    14,
                    "",
                    rx=0,
                    extra=f'fill="{color}" data-side="{side}" data-mode="{row}"',
                )
                svg.text(582, y, _signed(value), "note", anchor="end")
        svg.add("</g>")
    return svg


_PLOT_WIDTH = 220
_STRAIN_SCALE = 500


def _strain_markers(
    svg: SVG,
    x: float,
    zero: float,
    cursor: float,
    values: np.ndarray,
    color: str,
    style: str,
) -> None:
    """Mark the selected sample on each curve and label it above the plot."""
    svg.line(cursor, zero - 59, cursor, zero + 59, "guide")
    if len(values) == 1:
        value = values[0]
        _dot(svg, cursor, zero - _STRAIN_SCALE * value, 6, color)
        svg.text(
            x + _PLOT_WIDTH / 2,
            zero - 73,
            f"{_signed(value)}   (both)",
            f"note {style}",
            anchor="middle",
        )
    else:
        # At the unstrained endpoint both modes occupy the same point.
        # Draw the larger open marker first so both remain visible.
        for mode in (1, 0):
            value = values[mode]
            svg.add(f'<g data-mode="{mode}">')
            key_x = x + 132 * mode - 3
            for mx, my in (
                (cursor, zero - _STRAIN_SCALE * value),
                (key_x, zero - 80),
            ):
                if mode:
                    _dot(svg, mx, my, 7, "white", color)
                else:
                    _dot(svg, mx, my, 4.7, color)
            svg.text(key_x + 13, zero - 73, _signed(value), f"note {style}")
            svg.add("</g>")


def _square_match() -> calm.InterfaceCandidate:
    """Select the five-to-four square by its ordered correspondence."""
    (square,) = (
        pair
        for pair in lesson_search().candidates
        if pair.supercell_a.tolist() == [[2, -1], [1, 2]]
        and pair.supercell_b.tolist() == [[-2, 0], [0, -2]]
    )
    return square


def compare_partitions() -> SVG:
    """Use a single alpha frame for two contacts and four strain plots."""
    _, squares = _partition_path(_square_match())
    _, obliques = _partition_path(_match())
    svg = _canvas(
        "Principal log strain in the square and oblique LiF/Li₂O cells at the same alpha",
        "Each column shows a contact and the signed strains of its two slabs. "
        "The square has equal principal strains on each slab. The oblique cell "
        "extends in one direction and contracts in the other. LiF starts "
        "unstrained at alpha zero and Li₂O ends unstrained at alpha one.",
        692,
    )
    # Each row uses the same range. Left and right share both strain and Å scales.
    rows = (("LiF", 408, TEAL, "green"), ("Li₂O", 576, RUST, "rust"))
    columns = (("Square", 65, squares), ("Oblique", 340, obliques))
    _layer(svg, "Contact planes and common scales")
    _key(svg, 81, 72, 0.52)
    svg.line(30, 274, 570, 274, "rule")
    svg.text(18, 304, "Principal log strain", "heading")
    svg.text(312, 680, "Strain partition   α", "note", anchor="middle")
    for material, zero, _, style in rows:
        svg.text(15, zero - 73, material, f"heading {style}")
        for tick in (0.1, 0, -0.1):
            label = f"{tick:+.2f}".replace("-", "−") if tick else "0"
            svg.text(56, zero - tick * _STRAIN_SCALE + 5, label, "tick", anchor="end")
    for name, x, samples in columns:
        svg.text(
            x + _PLOT_WIDTH / 2,
            31,
            f"{name}   ·   {samples[0][0].n_atoms} atoms",
            "heading",
            anchor="middle",
        )
        for _, zero, _, _ in rows:
            for tick in (0.1, 0, -0.1):
                y = zero - tick * _STRAIN_SCALE
                svg.line(x, y, x + _PLOT_WIDTH, y, "rule" if tick else "line")
            for alpha in (0, 0.5, 1):
                cx = x + _PLOT_WIDTH * alpha
                svg.line(cx, zero - 58, cx, zero + 58, "grid")
        for alpha in (0, 0.5, 1):
            svg.text(
                x + alpha * _PLOT_WIDTH, 655, f"{alpha:g}", "note", anchor="middle"
            )
    svg.add("</g>")

    for name, x, samples in columns:
        _layer(svg, f"{name} strain paths")
        for side, (_, zero, _, _) in enumerate(rows):
            style = "line-a" if side == 0 else "line-red"
            for mode in range(1 if name == "Square" else 2):
                points = [
                    (
                        x + _PLOT_WIDTH * model.alpha,
                        zero - _STRAIN_SCALE * strains[side, mode],
                    )
                    for model, strains in samples
                ]
                svg.path(
                    "M" + "L".join(f"{px:g} {py:g}" for px, py in points),
                    style + (" dash" if mode else ""),
                )
        svg.add("</g>")

    for (sq, equal), (ob, split) in zip(squares, obliques, strict=True):
        if sq.alpha != ob.alpha or not np.allclose(
            equal[:, 0], equal[:, 1], atol=1e-12, rtol=0
        ):
            raise ValueError(
                "Expected synchronized builds and isotropic square-cell strains."
            )
        angle = _angle(ob.cell[:2, 1])
        summary = " ".join(
            f"{material} in the square {_signed(equal[i, 0])} along both axes, "
            f"in the oblique cell {_signed(split[i, 0])} and {_signed(split[i, 1])}."
            for i, (material, *_) in enumerate(rows)
        )
        _frame(
            svg,
            f"α = {sq.alpha:.2f}",
            f"Oblique angle {angle:.2f} degrees. {summary}",
            visible=sq.alpha == 0.5,
        )
        svg.text(570, 304, f"α = {sq.alpha:.2f}", "heading", anchor="end")
        for (name, x, _), model, strains, origin in zip(
            columns, (sq, ob), (equal, split), (119, 370), strict=True
        ):
            svg.add(f'<g data-cell="{name.lower()}">')
            _contact(svg, model, np.array([origin, 226]), 17, 0.46)
            svg.text(
                x + _PLOT_WIDTH / 2,
                260,
                f"{_angle(model.cell[:2, 1]):.2f}°   ·   {model.area_A2:.2f} Å²",
                "note",
                anchor="middle",
            )
            cursor = x + _PLOT_WIDTH * model.alpha
            for side, (material, zero, color, style) in enumerate(rows):
                svg.add(f'<g data-material="{material}">')
                values = strains[side, :1] if name == "Square" else strains[side]
                _strain_markers(svg, x, zero, cursor, values, color, style)
                svg.add("</g>")
            svg.add("</g>")
        svg.add("</g>")
    return svg


def _registry_field(
    svg: SVG,
    model: calm.Interface,
    cx: int,
    name: str,
    shift: np.ndarray,
    *,
    scale: int = 25,
    cy: int = 200,
    height: int = 306,
) -> None:
    """Tile the two contact planes over the visible field for every q in [0,1]²."""
    top = cy - height // 2
    edges = np.diag([scale, -scale]) @ model.cell[:2, :2]
    origin = np.array([cx, cy]) - edges.sum(axis=1) / 2
    corners = _corners(origin, edges)
    svg.add_def(
        f'<clipPath id="{name}-field"><rect x="{cx - 141}" y="{top}" width="282" height="{height}"/></clipPath>'
    )
    svg.add(f'<g clip-path="url(#{name}-field)">')
    # Invert the window corners, allowing for the ring radius and one
    # complete additional period of motion along each lattice vector.
    window = np.array(
        list(product((cx - 157, cx + 157), (top - 16, top + height + 16)))
    )
    bounds = np.linalg.solve(edges, (window - origin).T)
    lower = np.floor(bounds.min(axis=1)).astype(int)
    upper = np.ceil(bounds.max(axis=1)).astype(int)
    sites = list(_contact_sites(model))
    for moving in (False, True):
        attrs = {}
        if moving:
            attrs = {
                "data-oxide-scale": str(scale),
                "transform": f"translate({scale * shift[0]:.8f} {-scale * shift[1]:.8f})",
            }
        _layer(svg, "Li₂O · bottom" if moving else "LiF · top", **attrs)
        for image in product(
            *(range(i - int(moving), j) for i, j in zip(lower, upper, strict=True))
        ):
            for symbol, site in sites:
                if (symbol == "O") == moving:
                    _atom(
                        svg,
                        *(origin + edges @ (site + image)),
                        symbol,
                        0.7 * scale / 25,
                    )
        svg.add("</g>")
    outline = "M" + "L".join(f"{x:g} {y:g}" for x, y in corners) + "Z"
    svg.path(
        f"M{cx - 141} {top}h282v{height}h-282Z " + outline,
        "",
        extra='fill="white" fill-opacity=".78" fill-rule="evenodd"',
    )
    svg.polygon(corners, "ink")
    svg.add("</g>")


def _shift_diagram(svg: SVG, basis: np.ndarray, cx: int, shift: np.ndarray) -> None:
    """Show the unwrapped shift on a smaller copy of the cell, in the same axes."""
    scale = 10
    edges = np.diag([scale, -scale]) @ basis
    start = np.array([cx - 72, 515]) - edges.sum(axis=1) / 2
    svg.add(f'<g transform="translate({start[0]:g} {start[1]:g})">')
    svg.polygon(_corners(np.zeros(2), edges), "panel")
    for u, v in (edges.T, edges.T[::-1]):
        for fraction in (0.25, 0.5, 0.75):
            point = fraction * u
            svg.line(*point, *(point + v), "rule")
    x, y = shift * [scale, -scale]
    svg.add(f'<g data-vector-scale="{scale}">')
    svg.line(0, 0, x, y, "line-red")
    _dot(svg, 0, 0, 4, INK)
    _dot(svg, x, y, 6, RUST)
    svg.add("</g></g>")
    for axis, value, baseline in zip(("x", "y"), shift, (503, 540), strict=True):
        svg.text(cx - 13, baseline, f"Δ{axis}", "note")
        svg.add(
            f'<text data-component="{axis}" x="{cx + 130}" y="{baseline}" '
            f'class="heading" text-anchor="end">{value:.3f} Å</text>'
        )


def compare_registry(q1: float = 0.0, q2: float = 0.25) -> SVG:
    """Start at a second-vector quarter step, leaving both coordinates adjustable."""
    svg = _canvas(
        "One fractional translation in two LiF/Li₂O cells",
        "Filled Li and F sites stay fixed. Oxygen rings move by the same fractions of "
        "each cell's two vectors. The smaller diagrams show the displacement before "
        "periodic wrapping. A one-cell shift restores the initial arrangement.",
        588,
    )
    _key(svg, 44, 381, 0.60)
    svg.line(287, 381, 337, 381, "line-heavy")
    svg.text(350, 387, "2 Å", "note")
    svg.text(569, 387, "α = 0.50", "note", anchor="end")
    svg.line(23, 406, 577, 406, "rule")
    svg.line(300, 47, 300, 353, "rule")
    svg.text(24, 440, "Shift of Li₂O", "heading")
    svg.add(
        f'<text data-fractions="{q1:g} {q2:g}" x="572" y="440" class="heading" '
        f'text-anchor="end">q = ({q1:.2f}, {q2:.2f})</text>'
    )
    for cx, name, pair in (
        (150, "Square", _square_match()),
        (450, "Oblique", _match()),
    ):
        model = pair.build(alpha=0.5, gap=1.5, translation=(0.0, 0.0))
        basis = model.cell[:2, :2].round(12)
        shift = basis @ [q1, q2]
        _layer(svg, name, **{"data-basis": " ".join(map(str, basis.T.ravel()))})
        svg.text(
            cx, 31, f"{name}   ·   {model.n_atoms} atoms", "heading", anchor="middle"
        )
        _registry_field(svg, model, cx, name.lower(), shift)
        _shift_diagram(svg, basis, cx, shift)
        svg.add("</g>")
    return svg
