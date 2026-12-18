"""Render the tutorial structures with ASE and compare unstrained surface nets."""

from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path

from ase import Atoms
from ase.utils import rotate
import numpy as np

from atom_views import STYLES, _atoms, _canvas, _sphere
from generate_scientific_figures import SVG
from interface_views import _layer, _model, lesson_search

CELL_TITLE = "One periodic repeat of LiF(100) and Li₂O(100)"
CELL_DESC = (
    "The 40-atom LiF slab lies below the 48-atom Li₂O slab. Oxygen faces LiF "
    "inside the cell. The top lithium layer faces the next LiF repeat."
)
METAL_TITLE = "Relaxed Cu/Ni bicrystal and its two relaxed surface references"
METAL_DESC = (
    "Cu and Ni touch in the joined cell. The reference energies come from "
    "separate calculations of isolated Cu and Ni slabs with the same in-plane repeat."
)
NET_TITLE = "Unstrained square repeats for the three sizes on the Pareto front"
NET_DESC = (
    "Five LiF squares and four oxide squares give more nearly equal edges than "
    "one of each. Thirteen and ten give the smallest mismatch at 224 atoms."
)


def first_cell() -> SVG:
    """Show all 88 atoms once and outline the actual repeat in the same projection."""
    model = _model()
    atoms = model.to_ase()
    svg = _canvas(CELL_TITLE, CELL_DESC, 542, ("Li", "F", "O"))
    scale, cx, cy = 24, 197, 256
    angle = "11z,-80x"
    # Choose an origin between the periodic faces. Wrap only in the interface plane.
    f = atoms.get_scaled_positions(wrap=False)
    f[:, :2] = (f[:, :2] + 0.025) % 1
    f[:, 2] += model.periodic_gap / (2 * atoms.cell[2, 2])
    atoms.set_scaled_positions(f)
    rotation = rotate(angle)
    # ASE centers the projected bounding box including the display radii.
    sites = (atoms.positions @ rotation)[:, :2]
    radii = np.array([STYLES[s][0] for s in atoms.get_chemical_symbols()])[:, None]
    middle = ((sites - radii).min(axis=0) + (sites + radii).max(axis=0)) / 2
    vertices = np.array([[0, 0, 0], [1, 0, 0], [1, 1, 0], [0, 1, 0]])
    base = (vertices @ atoms.cell @ rotation)[:, :2]
    base = [cx, cy] + (base - middle) * [scale, -scale]
    top = base + (atoms.cell[2] @ rotation)[:2] * [scale, -scale]
    for point, other in zip(base, top):
        svg.line(*point, *other, "line-muted")
    svg.polygon(base, "line-muted")
    _layer(svg, "88 atoms")
    _atoms(svg, atoms, cx, cy, scale, angle)
    svg.add("</g>")
    svg.polygon(top, "line-muted")
    svg.text(350, 84, "Li₂O (100)", "head")
    svg.text(350, 113, "4 surface cells · 48 atoms", "note")
    svg.text(350, 144, "Li faces the next LiF slab", "note")
    svg.text(350, 173, "O faces LiF below", "note")
    svg.text(350, 353, "LiF (100)", "head")
    svg.text(350, 382, "5 surface cells · 40 atoms", "note")
    svg.text(350, 413, "Li and F on both faces", "note")
    z = model.periodic_gap / 2 + model.surface_a.thickness + model.gap / 2
    gap_center = (atoms.cell[0] + atoms.cell[1]) / 2 + [0, 0, z]
    gap_y = cy - scale * ((gap_center @ rotation)[1] - middle[1])
    svg.line(293, gap_y, 337, gap_y, "line-heavy")
    svg.text(350, gap_y + 7, "Interior contact", "head")
    for x, symbol in zip((79, 166, 253), ("Li", "F", "O")):
        _sphere(svg, symbol, x, 508, STYLES[symbol][0] * scale)
        svg.text(x + 26, 515, symbol, "head")
    svg.line(406, 508, 406 + 2 * scale, 508, "line-heavy")
    svg.text(469, 515, "2 Å", "head")
    return svg


@lru_cache(maxsize=1)
def adhesion_record() -> dict:
    """Return the recorded lesson 3 geometry and energies without running EMT."""
    return json.loads(
        Path(__file__).with_name("cu_ni.json").read_text(encoding="utf-8")
    )


def adhesion_energies() -> dict[str, float]:
    refs = adhesion_record()["references"]["work_of_adhesion_relaxed_surfaces"]
    totals = refs["components_eV"]
    return {
        "joined": totals["interface_total_energy_eV"],
        "a": totals["surface_a_total_energy_eV"],
        "b": totals["surface_b_total_energy_eV"],
    }


def adhesion_cells() -> SVG:
    """Display the actual relaxed configurations with identical in-plane replication."""
    data = adhesion_record()
    energies = adhesion_energies()
    svg = _canvas(METAL_TITLE, METAL_DESC, 472, ("Cu", "Ni"))
    svg.text(150, 36, "Joined Cu/Ni", "head", anchor="middle")
    svg.text(450, 36, "Isolated slabs", "head", anchor="middle")
    svg.line(300, 62, 300, 439, "line-muted")
    for key, x, y, label, style in (
        ("joined", 150, 224, "Cu/Ni", "head"),
        ("b", 450, 129, "Ni", "head nickel"),
        ("a", 450, 326, "Cu", "head copper"),
    ):
        atoms = Atoms(**data["relaxed_structures"][key], pbc=True)
        # Retain the relaxed z coordinates, including the Cu site just below z = 0.
        f = atoms.get_scaled_positions(wrap=False)
        f[:, :2] = (f[:, :2] + 0.25) % 1
        atoms.set_scaled_positions(f)
        _layer(svg, label)
        _atoms(svg, atoms.repeat((4, 3, 1)), x, y, 21, "18z,-72x")
        svg.add("</g>")
        svg.text(
            x,
            216 if key == "b" else 416,
            f"{label}   {energies[key]:.4f} eV",
            style,
            anchor="middle",
        )
    # Label both materials directly so the stacking remains clear in greyscale.
    svg.text(150, 86, "Ni", "head nickel", anchor="middle")
    svg.line(150, 94, 150, 124, "line")
    svg.line(150, 320, 150, 347, "line")
    svg.text(150, 373, "Cu", "head copper", anchor="middle")
    svg.text(450, 247, "+", "head", anchor="middle")
    return svg


def square_nets() -> SVG:
    """Draw the primitive grids clipped to each actual unstrained square repeat."""
    svg = _canvas(NET_TITLE, NET_DESC, 590)
    svg.text(
        300, 31, "Primitive cells in each unstrained square", "head", anchor="middle"
    )
    svg.add('<g transform="translate(0 42)">')
    front = sorted(
        lesson_search(comparison=True).pareto, key=lambda c: c.n_atoms_estimate
    )
    # The two 224-atom correspondences coincide. Draw the first in rank order.
    sizes = {}
    for candidate in front:
        sizes.setdefault(candidate.n_atoms_estimate, candidate)
    for cx, (size, pair) in zip((135, 317, 499), sizes.items(), strict=True):
        svg.text(cx, 33, f"{size} atoms", "head", anchor="middle")
        if size == 224:
            if pair.supercell_b[:, 0].tolist() != [3, -1]:
                raise ValueError("Check the plotted 224-atom correspondence")
            svg.text(
                300,
                531,
                "224 atoms · one of two · Li₂O first column (3, −1)",
                "head",
                anchor="middle",
            )
        for cy, surface, matrix, style in (
            (135, pair.surface_a, pair.supercell_a, "line-a"),
            (322, pair.surface_b, pair.supercell_b, "line-red dash"),
        ):
            index = abs(round(np.linalg.det(matrix)))
            if not np.array_equal(matrix.T @ matrix, index * np.eye(2)):
                raise ValueError("Expected a square on a square primitive net.")
            step = np.sqrt(surface.area)
            length = step * np.sqrt(index)
            width = 13 * length
            left, high = cx - width / 2, cy - width / 2
            clip = f"net-{cy}-{size}"
            svg.add_def(
                f'<clipPath id="{clip}"><rect x="{left:g}" y="{high:g}" '
                f'width="{width:g}" height="{width:g}"/></clipPath>'
            )
            svg.add(f'<g clip-path="url(#{clip})">')
            # Grid lines at integer primitive coordinates, clipped to the supercell.
            u, v = np.linalg.inv(matrix).T * [width, -width]
            corners = np.array([[0, 0], [1, 0], [1, 1], [0, 1]]) @ matrix.T
            lo, hi = corners.min(axis=0), corners.max(axis=0)
            for axis, (d, e) in enumerate(((u, v), (v, u))):
                for i in range(lo[axis] + 1, hi[axis]):
                    origin = np.array([left, high + width]) + i * d
                    start = origin + lo[1 - axis] * e
                    end = origin + hi[1 - axis] * e
                    svg.line(*start, *end, "line-muted")
            svg.add("</g>")
            svg.rect(left, high, width, width, style, rx=0)
            svg.text(cx, cy + 6, str(index), "head index", anchor="middle")
            svg.text(cx, cy + 93, f"{length:.4f} Å", "note", anchor="middle")
        svg.text(cx, 463, f"{pair.d_cell:.5f}", "head", anchor="middle")
    svg.text(12, 142, "LiF", "head")
    svg.text(7, 329, "Li₂O", "head")
    svg.text(8, 462, "d_cell", "head")
    svg.line(26, 432, 575, 432, "line-muted")
    svg.add("</g>")
    return svg
