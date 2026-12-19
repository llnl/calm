"""Worked figures for the CALM theory chapters. Lengths in Å, energies in eV."""

from __future__ import annotations

from html import escape
from itertools import product
import json
from math import exp, hypot, log
from pathlib import Path

from ase import Atoms
import numpy as np

import calm
from calm.interface.matching._correspondence import enumerate_basis_correspondences_2d
from calm.interface.types import AffineInvariantStrain2D
from calm.math2d.normal_forms import enumerate_hnf_2d_by_index
from calm.symmetry.reduction import oriented_gauss_reduce_2d
from generate_scientific_figures import SVG
from interface_views import _atom, _key, _layer, lesson_search

INK = "#15384e"
TEAL = "#006f70"
RUST = "#b5421f"
PALE = "#e1f3ef"
DATA = Path(__file__).with_name("cu_ni.json")


def _canvas(title: str, description: str, height: int) -> SVG:
    svg = SVG(title, description, width=600, height=height)
    svg.add(f'<rect width="600" height="{height}" fill="white"/>')
    svg.add("""<style>
      text {font-family:system-ui,sans-serif;font-variant-numeric:tabular-nums}
      .heading {font-weight:680;font-size:21px;fill:#15384e}
      .note {font-size:18px;fill:#365368}
      .tick {font-size:16px;fill:#365368}
      .green {fill:#006f70}
      .rust {fill:#b5421f}
      .on-grid {paint-order:stroke;stroke:white;stroke-width:5px;stroke-linejoin:round}
      .rule {stroke:#b8cbd4;stroke-width:1.4;fill:none}
      .guide {stroke:#496477;stroke-width:1.8;stroke-dasharray:5 5;fill:none}
    </style>""")
    return svg


def _frame(svg: SVG, label: str, summary: str, *, visible: bool = False) -> None:
    """An SVG layer is also a keyboard-selectable frame on the served page."""
    _layer(
        svg,
        escape(label),
        **{
            "data-frame": escape(label),
            "data-summary": escape(summary),
            "display": "inline" if visible else "none",
        },
    )


def _dot(
    svg: SVG, x: float, y: float, radius: float, fill: str, stroke: str = "white"
) -> None:
    svg.circle(
        x, y, radius, "", extra=f'fill="{fill}" stroke="{stroke}" stroke-width="1.8"'
    )


def _diamond(svg: SVG, x: float, y: float, color: str) -> None:
    svg.path(
        f"M{x:g} {y - 8:g}l8 8 -8 8 -8 -8Z",
        "",
        extra=f'fill="{color}" stroke="white" stroke-width="1.5"',
    )


def _cross(svg: SVG, x: float, y: float) -> None:
    svg.path(
        f"M{x - 5:g} {y - 5:g}l10 10m0 -10l-10 10",
        "",
        extra=f'stroke="{RUST}" stroke-width="3.5"',
    )


def surface_cuts() -> SVG:
    """Project both selected slabs along the second in-plane translation."""
    svg = _canvas(
        "Li₂O(100) terminations at four stacking steps",
        "Each slab contains eight planes. Shift zero exposes lithium below and oxygen above. "
        "Shift one exchanges those faces. Dashed lines mark the outer half spacings.",
        530,
    )
    surfaces = calm.generate_surfaces(
        calm.tutorial_structure("li2o"), miller=(1, 0, 0), layers=4
    )
    svg.text(
        300, 30, "Li₂O (100)   ·   Eight planes per cut", "heading", anchor="middle"
    )
    # Align both cuts on the same nine planes of the parent crystal.
    scale = 224 / surfaces[0].to_ase().cell.lengths()[2]
    for shift, cx in enumerate((156, 444)):
        surface = surfaces.one(termination_shift=shift)
        atoms = surface.to_ase()
        spacing = np.diff(np.unique(atoms.positions[:, 2].round(6)))
        if len(spacing) != 7 or not np.allclose(spacing * scale, 28, atol=1e-4):
            raise ValueError("Expected eight equally spaced planes.")
        low = 362 - shift * 28
        high = low - 224
        _layer(svg, f"Shift {shift}")
        svg.text(cx, 65, f"Shift {shift}", "heading", anchor="middle")
        svg.text(cx, 94, f"Top   {surface.termination_top}", "heading", anchor="middle")
        svg.add(
            f'<rect x="{cx - 121}" y="{high}" width="242" height="224" fill="#eff6fa"/>'
        )
        for y in (low, high):
            svg.line(cx - 121, y, cx + 121, y, "guide")
        period = atoms.cell.lengths()[0] * scale
        sites = []
        for atom, fractional in zip(atoms, atoms.get_scaled_positions()):
            u = round(float(fractional[0]), 7) % 1
            for repeat in range(-2, 3):
                x = cx + (u + repeat) * period
                if abs(x - cx) < 115:
                    sites.append((x, atom))
                    _atom(
                        svg,
                        x,
                        low - atom.z * scale,
                        atom.symbol,
                        0.51 if atom.symbol == "O" else 0.8,
                    )
        svg.text(
            cx,
            390,
            f"Bottom   {surface.termination_bottom}",
            "heading",
            anchor="middle",
        )
        svg.add("</g>")
        # The eight-plane block closes in the parent. Continue by one image.
        outer = atoms.positions[:, 2].max() if shift else atoms.positions[:, 2].min()
        svg.add('<g opacity=".23" data-excluded="true">')
        for x, atom in sites:
            if np.isclose(atom.z, outer):
                image_y = low - atom.z * scale + (224 if shift else -224)
                _atom(svg, x, image_y, atom.symbol, 0.8)
        svg.add("</g>")
    _atom(svg, 51, 430, "Li", 0.8)
    svg.text(68, 437, "Li", "heading")
    _atom(svg, 133, 430, "O", 0.51)
    svg.text(153, 437, "O", "heading")
    svg.line(211, 430, 260, 430, "guide")
    svg.text(271, 437, "Cut", "heading")
    svg.line(396, 430, 396 + scale * 2, 430, "line-heavy")
    svg.text(462, 437, "2 Å", "heading")
    svg.line(300, 246, 300, 190, "line-a", marker_end="arrow-a")
    svg.text(300, 175, "+z", "tick on-grid", anchor="middle")
    for y in (208, 264):
        svg.line(566, y, 580, y, "line-a")
    svg.line(576, 208, 576, 264, "line-a")
    svg.text(
        300,
        471,
        "[100] ↑   ·   Bracket = one O-to-O stacking step",
        "note",
        anchor="middle",
    )
    svg.text(
        300,
        507,
        "Shift 1   ·   O meets A top   ·   Li meets next A bottom",
        "note",
        anchor="middle",
    )
    return svg


def carbonate_cuts() -> SVG:
    """Unwrap lateral images in the plane of the three declared C–O bonds."""
    cell = np.array([[5.0, 0.0, 0.0], [-1.17, 6.2, 0.0], [0.0, 0.0, 8.0]])
    c = np.array([0.031, 0.044, 0.025]) @ cell
    up = np.array([0.0, 0.0, 1.28])
    side = np.array([0.6, 0.8, 0.0]) * np.sqrt(3) * 0.64
    bulk = Atoms(
        "CO3Li2",
        cell=cell,
        pbc=True,
        positions=[
            c,
            c + up,
            c + side - up / 2,
            c - side - up / 2,
            [2.3, 2.1, 3.16],
            [2.8, 4.5, 5.9],
        ],
    )
    surfaces = calm.generate_surfaces(bulk, miller=(0, 0, 1), layers=1, vacuum=5)
    groups = {"carbonate": [(0, j, (0, 0, 0)) for j in (1, 2, 3)]}
    svg = _canvas(
        "Counting broken bonds in the carbonate example",
        "The same carbon and three oxygen sites survive each cut. At shifts zero, two and four, respectively, "
        "one, zero and two carbon–oxygen bonds lose partners across each face.",
        393,
    )
    for cx, shift in zip((107, 300, 493), (0, 2, 4)):
        slab = surfaces.one(termination_shift=shift)
        report = slab.diagnose_molecular_cut(source=bulk, groups=groups)
        broken = {
            item["target"] for loss in report["breaks"] for item in loss["declarations"]
        }
        _layer(svg, f"Shift {shift}")
        svg.text(cx, 30, f"Shift {shift}", "heading", anchor="middle")
        # ASE indices follow the ordered input for this one-repeat motif.
        atoms = slab.to_ase()
        if atoms.get_chemical_symbols()[:4] != ["C", "O", "O", "O"]:
            raise ValueError("Check the carbonate site mapping.")
        scale = 30
        xy = [
            (
                cx + scale * ((bulk[i].position - c) @ [0.6, 0.8, 0.0]),
                178
                - scale
                * (
                    atoms[i].z
                    - atoms.positions[:4, 2].min()
                    - np.ptp(atoms.positions[:4, 2]) / 2
                ),
            )
            for i in range(4)
        ]
        for j in range(1, 4):
            if j not in broken:
                svg.line(*xy[0], *xy[j], "line-heavy")
                continue
            # Draw only the fragments pointing to missing partners outside the slab.
            dx = xy[j][0] - cx
            dy = -scale * (bulk[j].z - c[2])
            for (x, y), sign in ((xy[0], 1), (xy[j], -1)):
                end = (x + sign * dx * 0.64, y + sign * dy * 0.64)
                svg.line(x, y, *end, "line-red")
                _cross(svg, *end)
        _dot(svg, *xy[0], 11, INK)
        for point in xy[1:]:
            _atom(svg, *point, "O", 0.51)
        count = report["counts"]["top"]
        svg.text(
            cx,
            331,
            f"{count} cut" + ("" if count == 1 else "s") + " per face",
            "note rust" if count else "note green",
            anchor="middle",
        )
        svg.add("</g>")
    _dot(svg, 71, 366, 11, INK)
    svg.text(91, 372, "C", "note")
    _atom(svg, 149, 366, "O", 0.51)
    svg.text(169, 372, "O", "note")
    _cross(svg, 253, 366)
    svg.text(272, 372, "Partner beyond cut", "note")
    return svg


def sublattices() -> SVG:
    """Keep the LiF lattice fixed while enumerating and reducing its index-five cells."""
    match = lesson_search().top(1)[0]
    matrices = list(enumerate_hnf_2d_by_index(match.k_a))
    selected = np.array(match.source_provenance["representative_source_H_A"])
    _, right, _ = oriented_gauss_reduce_2d(selected.astype(float))
    short = selected @ right
    if not np.array_equal(short, match.supercell_a):
        raise ValueError("Expected the selected LiF basis before its rigid rotation.")
    svg = _canvas(
        "Six ways to repeat five LiF surface cells",
        "The dark dots form the selected sublattice. On pattern four the dashed "
        "cell and the tilted square generate exactly the same points.",
        396,
    )

    def point(x: int, y: int) -> tuple[int, int]:
        return 102 + 44 * x, 280 - 44 * y

    def corners(matrix: np.ndarray) -> list[tuple[int, int]]:
        u, v = matrix.T
        return [point(*w) for w in ((0, 0), u, u + v, v)]

    for x in range(-1, 11):
        svg.line(*point(x, -1), *point(x, 5), "rule")
    for y in range(-1, 6):
        svg.line(*point(-1, y), *point(10, y), "rule")
    for i, matrix in enumerate([*matrices, selected, short]):
        (p, r), (_, q) = matrix
        if i < len(matrices):
            title = f"LiF   ·   Pattern {i + 1} of {len(matrices)}"
            label = f"HNF {i + 1}"
            summary = (
                "All sites on every fifth row are selected. The vertical vector spans five grid intervals."
                if q == 5
                else f"Choose every fifth site in a row. The next row shifts this pattern by {r} "
                + ("interval." if r == 1 else "intervals.")
            )
            condition = f"p = {p}    q = {q}    r = {r}"
        elif i == len(matrices):
            title, label = "LiF   ·   Return to pattern 4", "Select HNF 4"
            summary = (
                "The fourth pattern supplies the winning LiF sublattice. "
                "Keep the vector (2, 1). Twice this vector minus (5, 0) gives (−1, 2)."
            )
            condition = "x − 2y ≡ 0  (mod 5)"
        else:
            title, label = "LiF   ·   Short basis", "Gauss reduction"
            summary = (
                "The dashed cell and the square generate the same filled sites. "
                "Both short edges span √5 grid intervals, or 6.4565 Å."
            )
            condition = "x − 2y ≡ 0  (mod 5)"
        reduced = i == len(matrices) + 1
        _frame(svg, label, summary, visible=reduced)
        svg.text(36, 32, title, "heading")
        svg.text(564, 32, condition, "note", anchor="end")
        svg.polygon(corners(matrix), "fill-a")
        if reduced:
            svg.polygon(corners(selected), "guide")
        for x, y in product(range(-1, 11), range(-1, 6)):
            coeffs = np.linalg.solve(matrix, [x, y])
            if np.allclose(coeffs, np.rint(coeffs)):
                _dot(svg, *point(x, y), 7, INK)
            else:
                _dot(svg, *point(x, y), 3.4, "white", "#98adb8")
        for edge in matrix.T:
            svg.line(*point(0, 0), *point(*edge), "line-a", marker_end="arrow-a")
        vectors = "   ".join(f"({a}, {b})" for a, b in matrix.T).replace("-", "−")
        svg.text(36, 372, "Columns   " + vectors, "heading green")
        svg.text(564, 372, "Area   5 × 8.3372 Å²", "note", anchor="end")
        svg.add("</g>")
    return svg


def correspondence() -> SVG:
    """Show actual search counts alongside the integer column length bounds."""
    svg = _canvas(
        "Enumerating integer correspondences for a 2 by 3 Å rectangle",
        "For each column, filled points satisfy the two length bounds. At a strain limit of 0.30 "
        "six of sixteen pairs have determinant one. Only two pass the final strain test.",
        404,
    )
    g = np.diag([4.0, 9.0])
    columns = ((166, 2, "first"), (458, 3, "second"))
    for cx, _, _ in columns:
        for j in range(-2, 3):
            svg.line(cx + 48 * j, 66, cx + 48 * j, 242, "rule")
        for j in range(-1, 2):
            svg.line(cx - 122, 154 + 48 * j, cx + 122, 154 + 48 * j, "rule")
        svg.text(cx, 257, "0", "tick", anchor="middle")
        svg.text(cx + 96, 257, "2", "tick", anchor="middle")
        svg.text(cx - 96, 257, "−2", "tick", anchor="middle")
        svg.text(cx - 131, 111, "1", "tick", anchor="end")
        svg.text(cx - 131, 207, "−1", "tick", anchor="end")
    svg.text(
        300,
        391,
        "a →    b ↑     ·     Filled points pass the length test",
        "note",
        anchor="middle",
    )
    for limit in (0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.33, 0.35, 0.40, 0.41, 0.45):
        stats = {}
        admitted = enumerate_basis_correspondences_2d(
            g,
            g,
            eps_principal_max=limit,
            orientation="proper",
            metric_tolerance=1e-12,
            stats=stats,
        )
        pairs = stats["column_pairs_tested"]
        proper = stats["unimodular_states_tested"]
        _frame(
            svg,
            f"Limit {limit:.2f}",
            f"{pairs} column pairs, {proper} with determinant +1, {len(admitted)} pass strain.",
            visible=limit == 0.30,
        )
        for cx, length, which in columns:
            low, high = length * exp(-limit), length * exp(limit)
            for radius, fill in ((high, PALE), (low, "white")):
                svg.add(
                    f'<ellipse cx="{cx}" cy="154" rx="{24 * radius:g}" ry="{16 * radius:g}" '
                    f'fill="{fill}" fill-opacity=".82" stroke="{TEAL}" stroke-width="1.7"/>'
                )
            count = 0
            for a, b in product(range(-2, 3), range(-1, 2)):
                if low <= hypot(2 * a, 3 * b) <= high:
                    _dot(svg, cx + 48 * a, 154 - 48 * b, 7, INK)
                    count += 1
                else:
                    _dot(svg, cx + 48 * a, 154 - 48 * b, 3, "white", "#93a8b5")
            if count != stats[f"{which}_column_candidates"]:
                raise ValueError("The integer plot no longer covers the column search.")
            svg.text(
                cx,
                34,
                f"{which.title()} column   ·   {count}",
                "heading",
                anchor="middle",
            )
        svg.line(30, 277, 570, 277, "rule")
        for cx, value, label in (
            (87, f"{limit:.2f}", "Strain limit"),
            (235, pairs, "Pairs"),
            (370, proper, "det = +1"),
            (517, len(admitted), "Pass strain"),
        ):
            svg.text(
                cx,
                312,
                str(value),
                "heading green" if cx == 517 else "heading",
                anchor="middle",
            )
            svg.text(cx, 343, label, "note", anchor="middle")
        svg.add("</g>")
    return svg


def strain_directions() -> SVG:
    """Remove a rigid rotation before drawing a correspondence in the A frame."""
    svg = _canvas(
        "Three correspondences with area 6 Å²",
        "The same rectangle can be paired directly, sheared, or paired with the edges exchanged. "
        "The last case needs logarithmic strains of plus and minus 0.4055.",
        320,
    )
    basis = np.diag([2.0, 3.0])
    gram = basis.T @ basis
    for label, matrix in (
        ("Aligned", [[1, 0], [0, 1]]),
        ("Sheared", [[1, 1], [0, 1]]),
        ("Edges exchanged", [[0, -1], [1, 0]]),
    ):
        paired = basis @ matrix
        # Positive orientation and first vector horizontal for a shape comparison.
        aligned = np.linalg.cholesky(paired.T @ paired).T
        eps = AffineInvariantStrain2D.from_grams(
            gram, paired.T @ paired
        ).principal_strains
        e1, e2 = [float(e) if abs(e) > 1e-12 else 0.0 for e in eps]
        _frame(
            svg,
            label,
            f"Principal strains {e1:+.4f} and {e2:+.4f}. Area 6 square ångströms.",
            visible=label == "Edges exchanged",
        )
        svg.text(149, 35, label, "heading", anchor="middle")
        svg.text(428, 35, "Principal log strains", "heading", anchor="middle")
        u, v = aligned.T * [56, -56]
        start = np.array([149.0, 154.0]) - (u + v) / 2
        svg.polygon([start, start + u, start + u + v, start + v], "fill-a")
        svg.rect(93, 70, 112, 168, "guide", rx=0)
        for edge in (u, v):
            svg.line(*start, *(start + edge), "line-a", marker_end="arrow-a")
        _dot(svg, *start, 5, INK)
        svg.text(149, 285, "Area    6 Å²", "note", anchor="middle")
        for value in (-0.3, 0, 0.3):
            x = 428 + 300 * value
            svg.line(x, 63, x, 222, "rule" if not value else "guide")
            svg.text(x, 247, f"{value:g}".replace("-", "−"), "tick", anchor="middle")
        for y, e, color in ((111, e1, RUST), (185, e2, TEAL)):
            x = 428 + 300 * e
            svg.rect(
                min(x, 428), y - 6, abs(x - 428), 12, "", rx=0, extra=f'fill="{color}"'
            )
            _dot(svg, x, y, 8, color)
            svg.text(
                (x + 428) / 2,
                y - 19,
                f"{e:+.4f}".replace("-", "−") if e else "0",
                "heading on-grid",
                anchor="middle",
            )
        passed = max(abs(e1), abs(e2)) <= 0.30
        svg.text(
            428,
            285,
            "Within 0.30 limit" if passed else "Exceeds 0.30 limit",
            "heading green" if passed else "heading rust",
            anchor="middle",
        )
        svg.add("</g>")
    return svg


def pareto_sweep() -> SVG:
    """Compare both five-to-four matches in the same complete index-12 search."""
    results = lesson_search()
    if results.n_admitted != results.n_retained:
        raise ValueError("Need the complete population for the Pareto sweep.")
    svg = _canvas(
        "Which LiF and Li₂O matches improve on a smaller model?",
        "At 88 atoms the square improves on the 20-atom match. The rectangle "
        "costs the same as the square but has greater mismatch. No larger model improves the distance.",
        394,
    )
    svg.text(64, 32, "Cell distance", "heading")
    _diamond(svg, 396, 26, TEAL)
    svg.text(412, 32, "Pareto match", "note")

    def pos(n: int, d: float) -> tuple[float, float]:
        return (64 + 2.05 * n, 284 - 550 * d)

    for i in range(5):
        _, y = pos(0, i / 10)
        svg.line(64, y, 556, y, "rule")
        svg.text(51, y + 6, f"{i / 10:.1f}", "tick", anchor="end")
    for n in range(0, 241, 40):
        x, _ = pos(n, 0)
        svg.line(x, 64, x, 284, "grid")
        svg.text(x, 310, str(n), "tick", anchor="middle")
    _layer(svg, "All matches")
    for c in results.candidates:
        svg.circle(
            *pos(c.n_atoms_estimate, c.d_cell),
            4,
            "",
            extra='fill="#46677e" opacity=".68" data-match="true"',
        )
    svg.add("</g>")
    for n in sorted({r.n_atoms_estimate for r in results.candidates}):
        rows = [r for r in results.candidates if r.n_atoms_estimate <= n]
        front = [r for r in rows if r.is_pareto]
        _frame(
            svg,
            f"Up to {n} atoms",
            f"{len(rows)} of {results.n_admitted} matches shown, {len(front)} on the front.",
            visible=len(rows) == results.n_admitted,
        )
        x = pos(n, 0)[0] + 5
        svg.rect(x, 52, 573 - x, 240, "", rx=0, extra='fill="white"')
        best = min(front, key=lambda r: r.d_cell)
        px, py = pos(best.n_atoms_estimate, best.d_cell)
        svg.line(px + 9, py, 556, py, "guide")
        for c in front:
            _diamond(svg, *pos(c.n_atoms_estimate, c.d_cell), TEAL)
        for c in rows:
            if (c.k_a, c.k_b) != (5, 4):
                continue
            x, y = pos(c.n_atoms_estimate, c.d_cell)
            label = "Square" if c.is_pareto else "Rectangle"
            if not c.is_pareto:
                svg.circle(
                    x, y, 8, "", extra=f'fill="none" stroke="{RUST}" stroke-width="2"'
                )
            svg.line(x - 56, y, x - 12, y, "ink")
            svg.text(x - 62, y + 6, label, "note on-grid", anchor="end")
        svg.text(64, 359, "Atom count", "heading")
        svg.text(
            312,
            359,
            f"{len(rows)} matches" if len(rows) > 1 else "1 match",
            "note",
            anchor="middle",
        )
        svg.text(564, 359, f"{len(front)} on front", "heading green", anchor="end")
        svg.add("</g>")
    return svg


def contact_pairings() -> SVG:
    """Show the two five-to-four correspondences at a common physical scale."""
    pairs = [c for c in lesson_search().candidates if (c.k_a, c.k_b) == (5, 4)]
    if [c.is_pareto for c in pairs] != [True, False]:
        raise ValueError("Expected the square followed by the rectangular match.")
    svg = _canvas(
        "Two 88-atom LiF and Li₂O interfaces at equal contact area",
        "The LiF top and oxide bottom planes viewed along the stacking axis. "
        "The square and clockwise-turned rectangle are drawn at the same scale. "
        "Opposite edges repeat the same atoms.",
        398,
    )
    svg.text(
        300,
        383,
        "Rectangle · 90° clockwise for display · edge 1 ↓ · edge 2 →",
        "tick",
        anchor="middle",
    )
    svg.text(109, 78, "Square", "heading", anchor="middle")
    svg.text(392, 78, "Rectangle", "heading", anchor="middle")
    svg.line(32, 305, 568, 305, "rule")
    _key(svg, 204, 332, 0.68)
    for alpha, note in (
        (0.0, "LiF keeps its spacing. The oxide fits the LiF grid."),
        (
            0.5,
            "Equal sharing stretches LiF in both directions in the square, but only along the short edge in the rectangle.",
        ),
        (1.0, "Li₂O keeps its spacing. The LiF cell fits the oxide grid."),
    ):
        square, rectangle = [
            pair.build(alpha=alpha, gap=1.5, translation=(0.0, 0.0)) for pair in pairs
        ]
        if not np.isclose(square.area_A2, rectangle.area_A2):
            raise ValueError("The two interpolated areas must agree.")
        _frame(
            svg,
            f"α = {alpha:.1f}",
            note
            + " The rectangle is rotated 90° clockwise. Edge sites repeat. Oxygen rings lie 1.5 Å above LiF.",
            visible=alpha == 0.5,
        )
        svg.text(32, 34, f"α = {alpha:.1f}", "heading green")
        svg.text(
            568, 34, f"Each area   {square.area_A2:.4f} Å²", "heading", anchor="end"
        )
        for model, center, turn in ((square, 109, False), (rectangle, 392, True)):
            atoms = model.to_ase()
            a, b = atoms.cell.lengths()[:2]
            if not np.allclose(atoms.cell.array[:2, :2], np.diag([a, b])):
                raise ValueError("This drawing requires perpendicular aligned edges.")
            width, height = (b, a) if turn else (a, b)
            svg.text(
                center, 285, f"{width:.4f} × {height:.4f} Å", "note", anchor="middle"
            )
            width, height = 24 * width, 24 * height
            x, y = center - width / 2, 177 - height / 2
            svg.add(f'<g data-shape="{"rectangle" if turn else "square"}">')
            svg.rect(x, y, width, height, "panel", rx=0)
            z = atoms.positions[:, 2]
            fractions = atoms.get_scaled_positions()[:, :2].round(8) % 1
            for side, edge in (
                (model.side_a_indices, max),
                (model.side_b_indices, min),
            ):
                plane = edge(z[list(side)])
                for index in side:
                    if not np.isclose(z[index], plane):
                        continue
                    u, v = fractions[index]
                    if turn:
                        u, v = v, (-u) % 1
                    # Include the far boundary to show how each repeat joins its neighbor.
                    for i, j in product(
                        range(2 if u == 0 else 1), range(2 if v == 0 else 1)
                    ):
                        _atom(
                            svg,
                            x + width * (u + i),
                            y + height * (1 - v - j),
                            atoms[index].symbol,
                            0.64,
                        )
            svg.add("</g>")
        svg.add("</g>")
    return svg


def strain_partition() -> SVG:
    """Read both signed stretches from the actual square-cell builds."""
    svg = _canvas(
        "Partitioning the five-to-four mismatch",
        "The common edge grows from 6.456 to 6.581 Å. At the midpoint LiF stretches and "
        "Li₂O compresses with equal absolute logarithmic strain.",
        574,
    )
    candidate = lesson_search().top(1)[0]
    # Same scale for both unstrained grids. The outline follows the actual columns.
    for cx, label, surface, matrix, style in (
        (156, "LiF", candidate.surface_a, candidate.supercell_a, "line-a"),
        (444, "Li₂O", candidate.surface_b, candidate.supercell_b, "line-red dash"),
    ):
        step = surface.area**0.5 * 20
        u, v = matrix.T * [step, -step]
        origin = np.array([cx, 143]) - (u + v) / 2
        index = abs(round(np.linalg.det(matrix)))
        svg.text(cx, 31, f"{label}   ·   {index} cells", "heading", anchor="middle")
        for offset in range(-3, 4):
            x, y = origin + offset * step
            if abs(x - cx) < 105:
                svg.line(x, 48, x, 238, "rule")
            if abs(y - 143) < 95:
                svg.line(cx - 105, y, cx + 105, y, "rule")
        svg.polygon([origin, origin + u, origin + u + v, origin + v], style)
        svg.text(cx, 265, f"{np.linalg.norm(u) / 20:.4f} Å", "heading", anchor="middle")
    svg.line(25, 284, 575, 284, "rule")
    results = []
    for k in range(21):
        model = candidate.build(alpha=k / 20, gap=1.5)
        strains = []
        for key in ("F_A", "F_B"):
            stretch = np.linalg.svd(model.strain_state[key][:2, :2], compute_uv=False)
            if not np.isclose(*stretch):
                raise ValueError("Expected isotropic in-plane strain.")
            strains.append(
                log(stretch.mean()) if abs(stretch.mean() - 1) > 1e-12 else 0.0
            )
        results.append((model.alpha, np.linalg.norm(model.cell[:, 0]), *strains))
    svg.text(
        300, 315, "Principal log strain (dimensionless)", "heading", anchor="middle"
    )
    for y in (348, 430, 512):
        svg.line(118, y, 482, y, "rule")
    for j, style in ((2, "line-a"), (3, "line-red dash")):
        svg.path(
            "M"
            + "L".join(f"{118 + r[0] * 364:g} {430 - 4100 * r[j]:g}" for r in results),
            style,
        )
    for alpha, edge, a, b in results[::10]:
        x = 118 + 364 * alpha
        _layer(svg, f"α = {alpha:.2f}", **{"data-edge": f"{edge:.4f}"})
        svg.line(x, 343, x, 518, "guide")
        _dot(svg, x, 430 - 4100 * a, 8, TEAL)
        _diamond(svg, x, 430 - 4100 * b, RUST)
        svg.text(x, 551, f"α = {alpha:g}", "heading", anchor="middle")
        svg.add("</g>")
    svg.text(102, 356, "+0.02", "heading", anchor="end")
    svg.text(102, 437, "0", "heading", anchor="end")
    svg.text(102, 519, "−0.02", "heading", anchor="end")
    svg.text(504, 356, "LiF", "heading green")
    svg.text(504, 437, "Li₂O", "heading rust")
    return svg


def _registry_point(q: list[float]) -> tuple[float, float]:
    return 44 + 220 * q[0], 283 - 220 * q[1]


def _wrapped_segment(svg: SVG, start: list[float], end: list[float]) -> None:
    """Draw the short step across a seam as two clipped pieces, never a long chord."""
    a = np.array(start)
    delta = np.array(end) - a
    shift = -np.rint(delta)
    for image in product(*[(0, -d) if d else (0,) for d in shift]):
        p = a + image
        svg.line(*_registry_point(p), *_registry_point(p + delta + shift), "line-a")


def registry_walk() -> SVG:
    """Replay recorded proposals without re-sampling or interpolating energies."""
    svg = _canvas(
        "Sixteen Cu/Ni registry proposals",
        "The accepted path wraps across both axes. Proposals six and eleven are rejected. "
        "Step fourteen gives the lowest energy density. The walk ends at a different state.",
        535,
    )
    data = json.loads(DATA.read_text())
    walk = data["walk_eV_per_A2"]
    svg.add_def(
        '<clipPath id="unit"><rect x="44" y="63" width="220" height="220"/></clipPath>'
    )
    svg.text(154, 35, "Fractional shift", "heading", anchor="middle")
    svg.text(452, 35, "Energy / area (eV/Å²)", "heading", anchor="middle")
    for j in range(5):
        svg.line(44, 63 + 55 * j, 264, 63 + 55 * j, "rule")
        svg.line(44 + 55 * j, 63, 44 + 55 * j, 283, "rule")
        svg.text(350 + 56 * j, 308, str(4 * j), "tick", anchor="middle")
    for j in (0, 0.5, 1):
        svg.text(44 + 220 * j, 308, f"{j:g}", "tick", anchor="middle")
        svg.text(28, 289 - 220 * j, f"{j:g}", "tick", anchor="end")

    def score_point(i: int, value: float) -> tuple[float, float]:
        return 350 + 14 * i, 283 - 7000 * (value - 0.15)

    for tick in (0.15, 0.16, 0.17, 0.18):
        y = score_point(0, tick)[1]
        svg.line(350, y, 574, y, "rule")
        svg.text(340, y + 5, str(tick), "tick", anchor="end")
    svg.text(154, 332, "q₁", "note", anchor="middle")
    svg.text(21, 129, "q₂", "note", anchor="middle")
    svg.text(462, 332, "Proposal", "tick", anchor="middle")
    _dot(svg, 57, 361, 7, INK)
    svg.text(74, 367, "Current", "note")
    _diamond(svg, 236, 361, TEAL)
    svg.text(252, 367, "Best so far", "note")
    _cross(svg, 435, 361)
    svg.text(451, 367, "Rejected", "note")
    accepted = [0]
    for i, row in enumerate(walk):
        previous = accepted[-1]
        if i and row["accepted"]:
            accepted.append(i)
        best = min(accepted, key=lambda j: walk[j]["density"])
        current = accepted[-1]
        status = ("Accepted" if row.get("accepted") else "Rejected") if i else "Start"
        draw = row.get("draw")
        probability = (
            1.0
            if draw is None
            else exp(
                (walk[previous]["density"] - row["density"])
                / data["temperature_eV_per_A2"]
            )
        )
        q = row["q"]
        _frame(
            svg,
            f"Step {i}",
            f"{status}. Shift ({q[0]:.5f}, {q[1]:.5f}). "
            f"Energy density {row['density']:.7f} eV per square ångström. "
            f"Current step {current}. Lowest energy at step {best}.",
            visible=i == 16,
        )
        svg.add('<g clip-path="url(#unit)">')
        for j, k in zip(accepted, accepted[1:]):
            _wrapped_segment(svg, walk[j]["q"], walk[k]["q"])
        svg.add("</g>")
        curr = 0
        for j, r in enumerate(walk[: i + 1]):
            prev = curr
            if r.get("accepted", True):
                curr = j
                _dot(svg, *_registry_point(r["q"]), 3.5, TEAL)
            else:
                _cross(svg, *_registry_point(r["q"]))
                _cross(svg, *score_point(j, r["density"]))
            if j:
                svg.line(
                    *score_point(j - 1, walk[prev]["density"]),
                    *score_point(j, walk[curr]["density"]),
                    "line-a",
                )
            _dot(svg, *score_point(j, walk[curr]["density"]), 4, TEAL)
        for point in (
            _registry_point(walk[best]["q"]),
            score_point(best, walk[best]["density"]),
        ):
            _diamond(svg, *point, TEAL)
        for point in (
            _registry_point(walk[current]["q"]),
            score_point(i, walk[current]["density"]),
        ):
            if current == best:
                svg.circle(
                    *point, 10, "", extra=f'fill="none" stroke="{INK}" stroke-width="2"'
                )
            else:
                _dot(svg, *point, 7, INK)
        info = (
            f"p = {probability:.3f}  ·  draw = {draw:.3f}"
            if draw is not None
            else ("Downhill move" if i else "Initial evaluation")
        )
        svg.text(34, 405, f"{i}   ·   {status}", "heading")
        svg.text(566, 405, info, "note", anchor="end")
        if i == len(walk) - 1:
            best_index = min(range(len(walk)), key=lambda n: walk[n]["density"])
            start = np.array([117, 451])
            shift = np.subtract(walk[i]["q"], walk[best_index]["q"])
            end = start + (shift - np.rint(shift)) * [25000, -25000]
            svg.line(117, 428, 117, 519, "guide")
            for point, label, n in [
                (start, "Lowest", best_index),
                (end, "Last accepted", i),
            ]:
                svg.line(*point, 204, point[1], "rule")
                svg.text(
                    216,
                    point[1] + 5,
                    f"{label} {n}   ·   {walk[n]['density']:.7f} eV/Å²",
                    "note",
                )
            _diamond(svg, *start, TEAL)
            _dot(svg, *end, 6, "white", INK)
            svg.text(
                300,
                481,
                "Magnified seam · open copy at q₁ − 1",
                "tick",
                anchor="middle",
            )
        else:
            svg.text(
                300,
                473,
                "Opposite edges of the square coincide",
                "note",
                anchor="middle",
            )
        svg.add("</g>")
    return svg


def energy_references() -> SVG:
    """Measure all three energy intervals from the same relaxed periodic cell."""
    data = json.loads(DATA.read_text())
    refs = data["references"]
    svg = _canvas(
        "Three subtractions for one relaxed Cu/Ni interface",
        "Strained bulk is lower in energy than the joined cell. Both sets of cleaved slabs are "
        "higher. Allowing the surfaces to relax reduces the difference from 1.7225 to 1.5627 eV.",
        385,
    )
    svg.text(24, 34, "Reference energy (eV)", "heading")
    svg.text(572, 34, "ΔE/(2A) · J/m²", "heading", anchor="end")

    def x(e: float) -> float:
        return 38 + 149 * e

    for i in (0, 1, 2):
        svg.line(x(i), 84, x(i), 343, "rule")
        svg.text(x(i), 368, str(i), "tick", anchor="middle")
    for i, (name, formula) in enumerate(
        (
            ("Strained bulk", "interface_excess_strained_bulk"),
            ("Frozen at cleavage", "work_of_separation_unrelaxed_surfaces"),
            ("Relaxed separately", "work_of_adhesion_relaxed_surfaces"),
        )
    ):
        ref = refs[formula]
        components = ref["components_eV"]
        joined = components["interface_total_energy_eV"]
        energy = (
            components["reference_total_eV"]
            if i == 0
            else components["surface_a_total_energy_eV"]
            + components["surface_b_total_energy_eV"]
        )
        if i == 0:
            svg.line(x(joined), 79, x(joined), 343, "guide")
            svg.text(
                x(joined), 68, f"Joined   {joined:.4f} eV", "note", anchor="middle"
            )
        _layer(svg, name)
        y = 144 + 89 * i
        svg.text(
            38, y - 23, f"{name}  ·  {energy:.4f} eV".replace("-", "−"), "note on-grid"
        )
        left, right = sorted((x(energy), x(joined)))
        svg.line(
            left,
            y,
            right,
            y,
            "line-a" if i else "line-red",
            marker_end="arrow-a" if i else "arrow-red",
        )
        _dot(svg, x(energy), y, 5, INK)
        svg.text(
            (left + right) / 2,
            y + 25,
            f"{abs(energy - joined):.4f} eV",
            "tick on-grid",
            anchor="middle",
        )
        svg.text(
            572, y - 21, ("Excess", "Separation", "Adhesion")[i], "note", anchor="end"
        )
        svg.text(
            572,
            y + 9,
            f"{ref['value_J_per_m2']:.4f}",
            "heading green" if i else "heading rust",
            anchor="end",
        )
        svg.add("</g>")
    return svg


def target_frames() -> SVG:
    """Compare two embeddings of the same metric in fixed Cartesian axes."""
    svg = _canvas(
        "One target at fixed correspondence",
        "Both marks rotate with the deviatoric cell. CALM places edge one along +x.",
        705,
    )
    for j, alpha in enumerate((0, 0.5, 1)):
        x = 100 + j * 200
        svg.text(x, 23, f"α = {alpha:g}", "heading", anchor="middle")
        svg.text(
            x,
            45,
            ("A unstretched", "Equal sharing", "B unstretched")[j],
            "tick",
            anchor="middle",
        )
        t = alpha / 4
        symmetric = np.array([[np.cosh(t), np.sinh(t)], [np.sinh(t), np.cosh(t)]])
        target = np.linalg.cholesky(symmetric.T @ symmetric).T
        for row, (y, basis) in enumerate(
            zip(
                (218, 418, 632), (np.exp(t) * np.eye(2), symmetric, target), strict=True
            )
        ):
            origin = np.array([x - 56, y])
            svg.line(x - 68, y, x + 76, y, "rule")
            svg.line(x - 56, y + 8, x - 56, y - 130, "rule")
            svg.text(x + 73, y + 5, "+x", "tick")
            svg.text(x - 64, y - 103, "+y", "tick", anchor="end")
            matrix = np.diag([88, -88]) @ basis
            u, v = matrix.T
            svg.polygon([origin, origin + u, origin + u + v, origin + v], "fill-a")
            if row == 1:
                for first, last in ((origin, origin + u + v), (origin + u, origin + v)):
                    svg.line(*first, *last, "guide")
            for k, edge in enumerate((u, v)):
                svg.line(*origin, *(origin + edge), "line-a", marker_end="arrow-a")
                svg.text(
                    *(origin + 0.57 * edge + ([-4, 18] if k == 0 else [-21, 3])),
                    str(k + 1),
                    "tick",
                )
            _dot(svg, *(origin + matrix @ [0.23, 0.31]), 5, INK)
            _diamond(svg, *(origin + matrix @ [0.71, 0.42]), RUST)
        svg.text(x, 259, f"Area × {np.exp(2 * t):.5f}", "note", anchor="middle")
        angle = np.degrees(np.arctan(np.tanh(t)))
        svg.text(x, 464, f"{angle:.2f}° clockwise", "tick", anchor="middle")
    for y, title in [
        (72, "Isotropic · both frames"),
        (290, "Deviatoric · symmetric illustration only"),
        (494, "Deviatoric · CALM output"),
    ]:
        svg.text(300, y, title, "heading", anchor="middle")
    svg.text(
        300,
        674,
        "Both crystals turn together · deviatoric area unchanged",
        "note",
        anchor="middle",
    )
    svg.text(
        300,
        697,
        "Midpoint ASE rows / ℓ   [1.015585, 0]   [0.248736, 0.984654]",
        "tick",
        anchor="middle",
    )
    return svg


def square_coincidence() -> SVG:
    """Keep A fixed and superpose the ordered B source columns."""
    svg = _canvas(
        "Coincidence in fixed A crystal axes",
        "All aligned sites coincide. One in five coincides in the rotated pairing.",
        425,
    )
    svg.text(
        300, 26, "Fixed A axes · before final alignment", "heading", anchor="middle"
    )
    svg.add("<style>.primitive {stroke-width:1.8}</style>")
    first = np.array([[2, -1], [1, 2]])
    for j, second in enumerate((first, np.array([[1, -2], [2, 1]]))):
        x = 150 + j * 300
        origin = np.array([x - 20, 238])
        scale = np.diag([38, -38])
        rotation = first @ np.linalg.inv(second)
        svg.text(
            x, 58, ("Aligned · C₁ / C₁", "Σ5 · C₁ / C₂")[j], "heading", anchor="middle"
        )
        for side, transform in enumerate((np.eye(2), rotation)):
            for ij in product(range(-7, 8), repeat=2):
                a, b = origin + scale @ transform @ ij
                if abs(a - x) < 131 and 78 < b < 291:
                    if side:
                        svg.rect(
                            a - 5,
                            b - 5,
                            10,
                            10,
                            "",
                            rx=0,
                            extra=f'fill="none" stroke="{RUST}" stroke-width="2"',
                        )
                    else:
                        _dot(svg, a, b, 3, INK)
        for lattice, style in [(first, "guide"), (first if j else np.eye(2), "line-a")]:
            u, v = (scale @ lattice).T
            svg.polygon([origin, origin + u, origin + u + v, origin + v], style)
        for k, edge in enumerate((scale @ first).T):
            svg.text(*(origin + edge + [9, -9]), str(k + 1), "tick on-grid")
        for side, transform in enumerate((np.eye(2), rotation)):
            end = origin + scale @ transform[:, 0]
            color = ("a", "red")[side]
            svg.line(*origin, *end, f"line-{color} primitive", marker_end=f"arrow-{color}")
            offsets = ((9, 17), (14, 14)) if j else ((9, -7), (9, 17))
            svg.text(
                *(end + offsets[side]),
                ("A", "B")[side],
                "tick on-grid",
            )
        if j:
            svg.path(f"M{x} 238 a20 20 0 0 1 -4 12", "line-red")
        svg.text(
            x, 317, ("r = 5 · (1, 1)", "r = 1 · (5, 5)")[j], "heading", anchor="middle"
        )
        svg.text(
            x,
            343,
            ("Dashed source · solid minimum", "−36.87° · source = minimum")[j],
            "note",
            anchor="middle",
        )
    svg.text(
        300,
        380,
        "A dots · B squares · arrows follow each crystal’s +x",
        "note",
        anchor="middle",
    )
    svg.text(
        300, 408, "+x right · +y up · spacing 1 · both source metrics 5I", "note", anchor="middle"
    )
    return svg
