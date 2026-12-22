"""Rigid, two-contact LiF/Li₂O registry scans used by the theory figures."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np

import calm
from generate_scientific_figures import SVG
from interface_views import _key, _layer
from oblique import _match, _registry_field, _square_match
from theory_views import _canvas


MODEL = "GRACE-1L-OMAT"
GRID = 100
DATA = Path(__file__).with_name("lif_li2o_registry.json")


def geometry_key(model: calm.Interface) -> str:
    """Bind a scan to the actual zero-shift structure, independent of last-bit noise."""
    atoms = model.to_ase()
    if not all(atoms.pbc) or model.translation != (0.0, 0.0):
        raise ValueError("Expected a periodic zero-shift reference.")
    digest = hashlib.sha256()
    for values in (atoms.cell.array, atoms.positions):
        digest.update(np.rint(values * 1e8).astype("<i8").tobytes())
    for values in (atoms.numbers, model.side_a_indices, model.side_b_indices):
        digest.update(np.asarray(values, dtype="<i8").tobytes())
    return digest.hexdigest()


def representatives(pair: calm.InterfaceCandidate) -> np.ndarray:
    """Map [q2, q1] to the first equivalent grid point, stored as 100*j+i."""
    j, i = np.indices((GRID, GRID))
    shifts = []
    for matrix in (pair.supercell_a, pair.supercell_b):
        # A primitive translation of either slab leaves the energy unchanged.
        u, v = matrix @ np.stack([i.ravel(), j.ravel()])
        shifts.append(np.argwhere(((u % GRID == 0) & (v % GRID == 0)).reshape(i.shape)))
    periods = {tuple((a + b) % GRID) for a in shifts[0] for b in shifts[1]}
    # Both zero-shift structures also admit a half-turn around the normal.
    return np.minimum.reduce(
        [
            ((sign * j + dy) % GRID) * GRID + (sign * i + dx) % GRID
            for sign in (1, -1)
            for dy, dx in sorted(periods)
        ]
    )


def total_energies(model: calm.Interface, record: dict, shape: str) -> np.ndarray:
    """Expand the recorded raw eV values, with no interpolation or extrapolation."""
    pair = model.candidate
    scan = record[shape]
    # Preserve the capture digest. An alternate digest is recorded only after
    # checking that boundary wrapping changed the periodic image of each site.
    expected_geometry = scan.get("canonical_geometry_sha256", scan["geometry_sha256"])
    if (
        record["model"] != MODEL
        or record["grid"] != GRID
        or record["alpha"] != model.alpha
        or record["gap_A"] != model.gap
        or record["periodic_gap_A"] != model.periodic_gap
        or scan["supercell_a"] != pair.supercell_a.tolist()
        or scan["supercell_b"] != pair.supercell_b.tolist()
        or expected_geometry != geometry_key(model)
        or not np.isclose(scan["area_A2"], model.area_A2, atol=1e-8, rtol=0)
    ):
        raise ValueError(
            f"Registry scan does not match the {shape} geometry or protocol."
        )
    indices = representatives(pair)
    samples = scan["samples_eV"]
    keys = np.unique(indices)
    if [(i, j) for i, j, _ in samples] != [(k % GRID, k // GRID) for k in keys]:
        raise ValueError(f"Incomplete or misordered {shape} registry scan.")
    lookup = np.full(GRID**2, np.nan)
    lookup[keys] = [value for _, _, value in samples]
    totals = lookup[indices]
    if not np.all(np.isfinite(totals)):
        raise ValueError("Nonfinite registry energy.")
    for i, j, check in scan["checks_eV"]:
        if not np.isclose(totals[j % GRID, i % GRID], check, rtol=0, atol=1e-7):
            raise ValueError(f"Registry check failed at {(i, j)}.")
    return totals


def _heatmap(svg: SVG, values: np.ndarray, cx: int, i: int, j: int) -> None:
    """Nearest-sample tiles. Both boundary half tiles refer to the periodic origin."""
    from matplotlib import colormaps
    from matplotlib.colors import to_hex

    left = cx - 96
    base = 566
    width = 200
    maximum = float(values.max())
    if not maximum > 0:
        raise ValueError("No energy variation in the registry scan.")
    colors = [to_hex(colormaps["viridis"](v)) for v in np.linspace(0, 1, 32)]
    levels = np.minimum((values * len(colors) / maximum).astype(int), len(colors) - 1)
    paths = [[] for _ in colors]
    # SVG y increases downwards. Put the centre of sample (i,j) at (2i,2j).
    for row in range(GRID + 1):
        y0 = max(0, 2 * row - 1)
        h = 1 if row in (0, GRID) else 2
        line = levels[row % GRID, np.arange(GRID + 1) % GRID]
        starts = np.r_[0, np.flatnonzero(np.diff(line)) + 1, GRID + 1]
        for start, stop in zip(starts[:-1], starts[1:], strict=True):
            x0 = max(0, 2 * start - 1)
            w = min(width, 2 * stop - 1) - x0
            paths[line[start]].append(f"M{x0} {y0}h{w}v{h}h-{w}Z")
    svg.add(
        f'<g transform="translate({left} {base}) scale(1 -1)" shape-rendering="crispEdges">'
    )
    for color, tiles in zip(colors, paths, strict=True):
        svg.path("".join(tiles), "", extra=f'fill="{color}"')
    svg.add("</g>")
    svg.rect(left, base - width, width, width, "ink", rx=0)
    for tick in (0, 0.5, 1):
        svg.text(left - 11, base - width * tick + 6, f"{tick:g}", "tick", anchor="end")
        svg.text(left + width * tick, base + 23, f"{tick:g}", "tick", anchor="middle")
    svg.text(left - 29, base - width + 6, "q₂", "note", anchor="end")
    svg.text(left + width + 12, base + 23, "q₁", "note")
    # Values in micro-eV per Å² are the exact rounded readouts shown by the sliders.
    table = np.rint(values * 1000).astype(int)
    payload = " ".join(map(str, table.ravel()))
    svg.add(
        f'<g data-map="{left} {base} {width}" data-grid="{GRID}" data-values="{payload}">'
    )
    svg.add(f'<g data-cursor="" transform="translate({left + 2 * i} {base - 2 * j})">')
    svg.circle(0, 0, 7, "", extra='stroke="#102338" stroke-width="6" fill="none"')
    svg.circle(0, 0, 7, "", extra='stroke="white" stroke-width="3" fill="none"')
    svg.add("</g>")
    svg.add(
        f'<text x="{cx}" y="349" class="heading" text-anchor="middle" data-energy="">{table[j % GRID, i % GRID] / 1000:.3f} meV/Å²</text>'
    )
    svg.add("</g>")
    svg.add('<g shape-rendering="crispEdges">')
    for k, color in enumerate(colors):
        svg.rect(
            left + k * width / len(colors),
            610,
            width / len(colors),
            12,
            "",
            rx=0,
            extra=f'fill="{color}"',
        )
    svg.add("</g>")
    svg.text(left, 644, "0", "tick", anchor="middle")
    svg.text(left + width, 644, f"{maximum:.3f}", "tick", anchor="middle")


def landscapes(q1: float = 0.25, q2: float = 0.25) -> SVG:
    """Render both atomic contacts and the corresponding GRACE energy maps."""
    i, j = np.rint(np.array([q1, q2]) * GRID).astype(int)
    if not (0 <= i <= GRID and 0 <= j <= GRID):
        raise ValueError("Expected fractional coordinates in [0,1].")
    record = json.loads(DATA.read_text(encoding="utf-8"))
    svg = _canvas(
        "GRACE-1L-OMAT registry energies at the fixed LiF/Li₂O contacts",
        "Oxygen rings move above LiF while markers follow the same shift on both energy maps. "
        "Each scale runs from its own sampled minimum to maximum. Values average the two contacts.",
        690,
    )
    _key(svg, 36, 298, 0.57)
    svg.line(257, 298, 297, 298, "line-heavy")
    svg.text(310, 304, "2 Å", "note")
    svg.line(300, 43, 300, 273, "rule")
    svg.line(15, 319, 585, 319, "rule")
    svg.add(
        f'<text data-fractions="{i / GRID:g} {j / GRID:g}" x="577" y="304" class="heading" text-anchor="end">q = ({i / GRID:.2f}, {j / GRID:.2f})</text>'
    )
    for cx, name, pair in (
        (150, "Square", _square_match()),
        (450, "Oblique", _match()),
    ):
        model = pair.build(alpha=0.5, gap=1.5, translation=(0.0, 0.0))
        totals = total_energies(model, record, name.lower())
        values = 1000 * (totals - totals.min()) / (2 * model.area_A2)
        basis = model.cell[:2, :2].round(12)
        _layer(svg, name, **{"data-basis": " ".join(map(str, basis.T.ravel()))})
        svg.text(
            cx, 30, f"{name}   ·   {model.n_atoms} atoms", "heading", anchor="middle"
        )
        _registry_field(
            svg,
            model,
            cx,
            name.lower(),
            basis @ [i / GRID, j / GRID],
            scale=20,
            cy=158,
            height=230,
        )
        _heatmap(svg, values, cx, i, j)
        svg.add("</g>")
    svg.text(
        300,
        677,
        "GRACE-1L-OMAT · (E − own grid minimum)/(2A) · meV/Å²",
        "note",
        anchor="middle",
    )
    return svg
