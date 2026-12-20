"""ASE projections and annotations shared by the static figures."""

from __future__ import annotations

from itertools import product

from ase import Atoms
from ase.io.utils import PlottingVariables
from ase.utils import rotate
import numpy as np

from generate_scientific_figures import SVG

# Display radii in Å distinguish the species. They are not ionic radii.
STYLES = {
    "Li": (0.46, "#36bcb2", "#086561"),
    "F": (0.75, "#486f98", "#102f53"),
    "O": (0.66, "#f68248", "#ad3619"),
    "Mg": (0.62, "#7289be", "#283e77"),
    "Cu": (1.08, "#dd864e", "#863911"),
    "Ni": (1.08, "#749fa8", "#234857"),
}


def _canvas(
    title: str, description: str, height: int, elements: tuple[str, ...] = ()
) -> SVG:
    svg = SVG(title, description, width=600, height=height)
    svg.rect(0, 0, 600, height, "", rx=0, extra='fill="white"')
    svg.add("""<style>
      text {font: 19px system-ui, sans-serif;fill:#345267;font-variant-numeric:tabular-nums}
      .head {font-weight:680;font-size:22px;fill:#15384e}
      .index {paint-order:stroke;stroke:white;stroke-width:5px}
      .copper {fill:#924117}
      .nickel {fill:#245160}
    </style>""")
    for symbol in elements:
        _, color, edge = STYLES[symbol]
        svg.add_def(
            f'<radialGradient id="atom-{symbol}" cx="34%" cy="27%" r="73%">'
            f'<stop stop-color="#fff"/><stop offset=".46" stop-color="{color}"/>'
            f'<stop offset="1" stop-color="{edge}"/></radialGradient>'
        )
    return svg


def _sphere(svg: SVG, symbol: str, x: float, y: float, radius: float) -> None:
    edge = STYLES[symbol][2]
    svg.circle(
        x,
        y,
        radius,
        "",
        extra=(
            f'data-element="{symbol}" fill="url(#atom-{symbol})" stroke="{edge}" stroke-width="0.8"'
        ),
    )


def _painter_order(depths: np.ndarray, budget: float) -> list[int]:
    """Draw distant sites first and keep input order within a depth plane."""
    order = np.argsort(depths, kind="stable").tolist()
    start = 0
    while start < len(order):
        stop = start + 1
        anchor = depths[order[start]]
        while stop < len(order) and depths[order[stop]] - anchor <= budget:
            stop += 1
        if stop - start > 1:
            order[start:stop] = sorted(order[start:stop])
        start = stop
    return order


def _atoms(
    svg: SVG,
    atoms: Atoms,
    x: float,
    y: float,
    scale: float,
    angle: str,
    *,
    origin: bool = False,
    radii: dict[str, float] | None = None,
) -> None:
    """Use ASE's projection and radii with stable draw order on each depth plane."""
    # A symmetric image window puts the projected origin at the given page
    # coordinates. This keeps a common frame for overlays and aligned panels.
    limit = np.linalg.norm(atoms.positions, axis=1).max() + 2
    window = [-limit, -limit, limit, limit] if origin else None
    symbols = atoms.get_chemical_symbols()
    sizes = radii or {}
    view = PlottingVariables(
        atoms, bbox=window, show_unit_cell=0, rotation=angle, scale=1,
        radii=[sizes.get(symbol, STYLES[symbol][0]) for symbol in symbols],
    )
    if view.frac_occ and any(
        view.occs[str(tag)] != {symbol: 1.0}
        for tag, symbol in zip(view.tags, symbols, strict=True)
    ):
        raise ValueError("Tutorial spheres require fully occupied, ordered sites.")
    centers = view.positions[:, :2]
    r = view.d / 2
    extent = np.array([view.w, view.h])
    if not np.all((centers + r[:, None] > 0) & (centers - r[:, None] < extent)):
        raise ValueError("ASE must draw one sphere for each tutorial site.")
    # The three-component projection and image-plane offset use binary64.
    # Bound the tie window at coordinate scale, in image-plane units.
    budget = 8 * np.finfo(float).eps * limit * view.scale
    for i in _painter_order(view.positions[:, 2], budget):
        dx, dy = centers[i] - extent / 2
        _sphere(svg, symbols[i], x + dx * scale, y - dy * scale, r[i] * scale)


def center(svg: SVG, x: float, y: float, text: str, style: str = "head") -> None:
    svg.text(x, y, text, style, anchor="middle")


def bracket(svg: SVG, x: float, top: float, bottom: float, style: str = "line") -> None:
    svg.line(x, top, x, bottom, style)
    for y in (top, bottom):
        svg.line(x - 6, y, x + 6, y, style)


def wireframe(
    svg: SVG,
    cell: np.ndarray,
    offset: np.ndarray,
    x: float,
    y: float,
    scale: float,
    angle: str,
    style: str,
) -> None:
    """Draw all twelve edges with ASE's row vectors and camera rotation."""
    projection = rotate(angle)[:, :2] * [scale, -scale]
    for corner in product((0, 1), repeat=3):
        start = [x, y] + (corner @ cell - offset) @ projection
        for i, step in enumerate(cell):
            if not corner[i]:
                svg.line(*start, *(start + step @ projection), style)


def closed_cell(atoms: Atoms) -> Atoms:
    """Include the periodic images on the far faces of a conventional cubic cell."""
    images = atoms.repeat((2, 2, 2))
    closed = images[np.all(images.positions <= atoms.cell.lengths() + 1e-8, axis=1)]
    closed.cell = atoms.cell
    return closed
