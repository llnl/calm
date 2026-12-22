"""Static comparisons of the actual structures in the User guide."""

from __future__ import annotations

from itertools import product

from ase import Atoms
from ase.build import bulk
from ase.geometry import find_mic
import numpy as np

import calm
from atom_views import _atoms, _canvas, _sphere, bracket, center, closed_cell, wireframe
from generate_scientific_figures import SVG
from interface_views import _layer, lesson_search
from tutorial_structures import adhesion_record


def cu_cells() -> SVG:
    material = calm.Material.from_ase(calm.tutorial_structure("cu"))
    conventional = material.conventional_atoms()
    primitive = material.primitive_atoms()
    sites = closed_cell(conventional)
    offset = conventional.cell.array.sum(axis=0) / 2
    sites.translate(-offset)
    svg = _canvas(
        "Two unit cells of face-centred cubic copper",
        "The cube and the primitive rhombohedron share the same Cu lattice. Counting fractional contributions gives four atoms and one atom respectively.",
        405,
        ("Cu",),
    )
    scale, angle = 45, "15z,-74x"
    for cx, label, unit, description in (
        (150, "Conventional", conventional, "8 corners × ⅛ + 6 faces × ½"),
        (450, "Primitive", primitive, "8 corners × ⅛"),
    ):
        _layer(svg, label)
        center(svg, cx, 34, label)
        if unit is primitive:
            wireframe(
                svg,
                conventional.cell.array,
                offset,
                cx,
                193,
                scale,
                angle,
                "line-muted dash",
            )
        wireframe(svg, unit.cell.array, offset, cx, 193, scale, angle, "line-heavy")
        _atoms(svg, sites, cx, 193, scale, angle, origin=True, radii={"Cu": 0.27})
        center(svg, cx, 353, description, "note")
        center(
            svg,
            cx,
            386,
            f"{len(unit)} Cu  ·  {unit.get_volume():.2f} Å³",
            "head copper",
        )
        svg.add("</g>")
    return svg


def _columns(atoms: Atoms, base: float, repeats: int) -> Atoms:
    """Project along the first surface vector. Keep a fixed horizontal window."""
    width = atoms.cell[1, 1]
    if abs(atoms.cell[0, 1]) > 1e-8:
        raise ValueError("The first surface vector must be horizontal.")
    # Looking along +x, y runs across the page and z up the page.
    projected = atoms.repeat((1, repeats, 1))
    positions = projected.positions[:, [1, 2, 0]]
    positions[:, 0] = (positions[:, 0] - base + width / 6) % (
        width * repeats
    ) - width * repeats / 2
    projected.positions = positions
    return projected


def oxide_spans() -> SVG:
    svg = _canvas(
        "Four stacking steps of Li₂O(111)",
        "All three cuts exceed the seven ångström target. The Li-terminated slab on both faces spans 9.404 Å. The other two span 10.076 Å.",
        514,
        ("Li", "O"),
    )
    slabs = calm.generate_surfaces(
        calm.tutorial_structure("li2o"), miller=(1, 1, 1), thickness=7.0
    )
    scale, baseline = 26, 385
    center(svg, 300, 31, "Li₂O (111)  ·  Four steps per cut")
    svg.line(17, baseline, 583, baseline, "line-muted")
    svg.line(13, baseline - 7 * scale, 583, baseline - 7 * scale, "line-violet dash")
    for shift, cx in enumerate((100, 300, 500)):
        slab = slabs.one(termination_shift=shift)
        atoms = slab.to_ase()
        first = atoms.positions[:, 2].argmin()
        atoms.translate([0, 0, -atoms.positions[first, 2]])
        cols = _columns(atoms, atoms.positions[first, 1], 2)
        top = baseline - scale * slab.thickness
        _layer(svg, f"Shift {shift}")
        center(svg, cx, 66, f"Shift {shift}")
        center(svg, cx, top - 21, f"Top {slab.termination_top}", "note")
        svg.line(cx - 83, top, cx + 84, top, "line-muted")
        bracket(svg, cx + 84, top, baseline)
        _atoms(
            svg,
            cols,
            cx - 4,
            baseline,
            scale,
            "",
            origin=True,
            radii={"Li": 0.315, "O": 0.453},
        )
        center(svg, cx, 418, f"Bottom {slab.termination_bottom}", "note")
        center(svg, cx, 450, f"{slab.thickness:.3f} Å")
        svg.add("</g>")
    for x, symbol, r in ((64, "Li", 0.315), (154, "O", 0.453)):
        _sphere(svg, symbol, x, 487, r * scale)
        svg.text(x + 20, 494, symbol, "head")
    svg.line(258, 487, 309, 487, "line-violet dash")
    svg.text(323, 494, "7 Å minimum span", "note")
    return svg


def _cu_series():
    """Register Ni on the top Cu plane as in the three-step build."""
    ni = calm.generate_surfaces(
        calm.tutorial_structure("ni"), miller=(1, 1, 1), layers=3
    ).one()
    for steps in (3, 4, 6):
        cu = calm.generate_surfaces(
            calm.tutorial_structure("cu"), miller=(1, 1, 1), layers=steps
        ).one()
        matches = calm.search_interfaces(
            cu,
            ni,
            max_supercell_index=1,
            max_principal_strain=0.05,
            surface_symmetry_mode="identity_only",
        )
        (match,) = [
            candidate for candidate in matches.candidates
            if candidate.supercell_a.tolist() == [[1, 1], [0, 1]]
            and candidate.supercell_b.tolist() == [[-1, 0], [-1, -1]]
        ]
        model = match.build(alpha=0.5, gap=2.4, translation=(0, 0))
        atoms = model.to_ase()
        q = atoms.get_scaled_positions()[np.argsort(atoms.positions[:, 2]), :2]
        contact = q[steps] - q[steps - 1]
        if steps == 3:
            reference = contact
        if steps == 4:
            model = match.build(
                alpha=0.5, gap=2.4, translation=tuple((reference - contact) % 1)
            )
        yield steps, model.to_ase()


def cu_stacking() -> SVG:
    svg = _canvas(
        "Cu(111) stacking against three Ni(111) planes",
        "With the inner contact aligned, three and six Cu planes give the same registry across the top boundary. Four planes put Cu directly above Ni.",
        588,
        ("Cu", "Ni"),
    )
    scale, join = 20, 308
    center(svg, 300, 30, "Cu (111)  ·  Fixed interior registry")
    for steps, atoms in _cu_series():
        cx = {3: 100, 4: 300, 6: 500}[steps]
        _layer(svg, f"{steps} Cu planes")
        center(svg, cx, 68, f"{steps} Cu planes")
        atoms = atoms[np.argsort(atoms.positions[:, 2])]
        # Choose periodic images on this drawing copy before sorting by depth.
        # Center the ABC window on the two-thirds site, with Ni centered
        # laterally on its first plane. This keeps the cut between sites
        # even when a boundary coordinate is returned as 0 or 1.
        xy = atoms.get_scaled_positions(wrap=False)[:, :2]
        center_xy = np.full_like(xy, 2 / 3)
        center_xy[steps:, 1] = xy[steps, 1] % 1
        atoms.positions += np.rint(center_xy - xy) @ atoms.cell.array[:2]
        atoms.translate([0, 0, -atoms.positions[steps - 1, 2]])
        # Show the first Cu plane of the next image above the Ni slab.
        image = atoms[:1]
        image.translate(atoms.cell[2])
        atoms += image
        span = atoms.cell[1, 1]
        base = atoms.positions[steps, 1]
        cols = _columns(atoms, base, 3)
        svg.rect(
            cx - 91,
            join - atoms.positions[-1, 2] * scale - 20,
            182,
            40,
            "",
            rx=5,
            extra='fill="#f5eee6"',
        )
        for y in (join - 1.2 * scale, join - (atoms.positions[-1, 2] - 1.2) * scale):
            svg.line(cx - 91, y, cx + 91, y, "line-muted dash")
        phases = ["ABC"[round(3 * (atom.y - base) / span) % 3] for atom in atoms]
        for atom, phase_label in zip(atoms, phases, strict=True):
            center(
                svg,
                cx + 76,
                join - atom.z * scale + 7,
                phase_label,
                "head nickel" if atom.symbol == "Ni" else "head copper",
            )
        _atoms(
            svg,
            cols,
            cx - 14,
            join,
            scale,
            "",
            origin=True,
            radii={"Cu": 0.76, "Ni": 0.76},
        )
        center(svg, cx, 97, f"{phases[-1]} above {phases[-2]}", "note")
        svg.add("</g>")
    svg.line(18, 538, 582, 538, "line-muted")
    for x, symbol in ((32, "Cu"), (116, "Ni")):
        _sphere(svg, symbol, x, 563, 0.76 * scale)
        svg.text(x + 23, 570, symbol, "head")
    svg.line(204, 563, 240, 563, "line-muted dash")
    svg.text(251, 570, "Contact", "note")
    svg.rect(353, 547, 219, 31, "", rx=5, extra='fill="#f5eee6"')
    center(svg, 462, 570, "Next Cu repeat", "note")
    return svg


def mg_zno() -> SVG:
    mg = calm.generate_surfaces(
        bulk("Mg", "hcp", a=3.209, c=5.211), miller=(0, 0, 1), layers=2
    ).one()
    zno = calm.generate_surfaces(
        bulk("ZnO", "wurtzite", a=3.250, c=5.207, u=0.382), miller=(0, 0, 1), layers=2
    ).one(termination_bottom="O", termination_shift=0)
    search = calm.search_interfaces(
        mg, zno, max_supercell_index=1, max_principal_strain=0.035, max_candidates=5
    )
    svg = _canvas(
        "Two Mg/ZnO matches at the same fractional translation",
        "Plan views of the outermost Mg and O planes. At zero shift one pairing places oxygen above Mg and the other places oxygen above a triangular hollow.",
        418,
        ("Mg",),
    )
    center(svg, 300, 32, "Mg / ZnO  ·  12 atoms in each cell")
    views = []
    for pair in search:
        atoms = pair.build(alpha=0.5, gap=2, translation=(0, 0)).to_ase()
        mg_top = max((i for i in atoms if i.symbol == "Mg"), key=lambda i: i.z)
        o_bottom = min((i for i in atoms if i.symbol == "O"), key=lambda i: i.z)
        xy = o_bottom.position[:2] - mg_top.position[:2]
        _, separation = find_mic([*xy, 0], atoms.cell, pbc=(True, True, False))
        views.append((float(separation), atoms.cell.array[:2, :2], xy))
    # Show the atop site first, regardless of the rank of a tied pair.
    for cx, (separation, basis, xy) in zip((150, 450), sorted(views, key=lambda v: v[0]), strict=True):
        a, b = basis * [22, -22]
        delta = xy * [22, -22]
        origin = np.array([cx, 201]) - a
        label = "Atop pairing" if separation < 1e-6 else "Hollow pairing"
        _layer(svg, label)
        center(svg, cx, 70, label)
        # Put the same top Mg site at the common origin in both views.
        for u, v in product(range(-3, 5), repeat=2):
            point = origin + u * a + v * b
            for step in (a, b, b - a):
                end = point + step
                if all(
                    abs(p[0] - cx) < 116 and abs(p[1] - 201) < 100 for p in (point, end)
                ):
                    svg.line(*point, *end, "line-muted")
        svg.polygon((origin, origin + a, origin + a + b, origin + b), "line-heavy")
        for u, v in product(range(-3, 5), repeat=2):
            point = origin + u * a + v * b
            for oxygen, p in ((False, point), (True, point + delta)):
                if abs(p[0] - cx) > 116 or abs(p[1] - 201) > 100:
                    continue
                if oxygen:
                    svg.circle(
                        *p,
                        15,
                        "",
                        extra='data-element="O" fill="none" stroke="#bf481c" stroke-width="4"',
                    )
                else:
                    _sphere(svg, "Mg", *p, 10)
        center(
            svg,
            cx,
            342,
            "O above Mg" if separation < 1e-6 else "O above a hollow",
        )
        svg.add("</g>")
    _sphere(svg, "Mg", 41, 387, 12)
    svg.text(63, 394, "Mg", "head")
    svg.circle(141, 387, 16, "", extra='fill="none" stroke="#bf481c" stroke-width="4"')
    svg.text(168, 394, "O", "head")
    svg.text(246, 394, "α = 0.5   ·   Translation (0, 0)", "note")
    return svg


def contact_spacings() -> SVG:
    svg = _canvas(
        "Changing one gap in the LiF/Li₂O bicrystal",
        "Opening the interior gap by 0.5 Å increases the cell height by 0.5 Å. The periodic contact stays at 1.5 Å. An isolated LiF slab with 5 Å padding per side has 10 Å between images.",
        590,
        ("Li", "F", "O"),
    )
    pair = lesson_search().best
    scale, base = 23.5, 487
    for cx, gap in ((96, 1.5), (296, 2.0), (496, None)):
        if gap:
            model = pair.build(alpha=0.5, gap=gap, periodic_gap=1.5, translation=(0, 0))
            atoms = model.to_ase()
            span = model.surface_a.thickness
            limits = [
                (span, model.gap),
                (atoms.cell[2, 2] - model.periodic_gap, model.periodic_gap),
            ]
            label = "Initial" if gap == 1.5 else "Wider interior"
        else:
            slab = calm.generate_surfaces(
                calm.tutorial_structure("lif"), miller=(1, 0, 0), layers=4, vacuum=5
            ).one()
            atoms = slab.to_ase().repeat((2, 1, 1))
            span = slab.thickness
            limits = [(span, slab.vacuum)]
            label = "Isolated LiF"
        _layer(svg, label)
        center(svg, cx, 32, label)
        height = atoms.cell[2, 2]
        atoms.translate([0, 0, -atoms.positions[:, 2].min()])
        width = atoms.cell[0, 0]
        # Project along b and merge sites in the same column.
        coords = sorted(
            {
                (round((p.x / width + 0.04) % 1, 7), round(p.z, 6), p.symbol)
                for p in atoms
            }
        )
        for z, distance in limits:
            y = base - z * scale
            for tick in (y, y - distance * scale):
                svg.line(cx - 92, tick, cx + 66, tick, "line-muted")
            bracket(svg, cx + 66, y - distance * scale, y)
            center(
                svg,
                cx - 11,
                y - distance * scale / 2 + 6,
                f"{distance:g} Å",
                "note index",
            )
        for du in (0, 1):
            svg.add('<g opacity=".53">' if du else "<g>")
            for x, z, symbol in coords:
                if du and z > 0.01:
                    continue
                _sphere(
                    svg,
                    symbol,
                    cx - 11 + (x - 0.5) * width * scale,
                    base - (z + height * du) * scale,
                    {"Li": 4.5, "F": 7.5, "O": 6}[symbol],
                )
            svg.add("</g>")
        bracket(svg, cx + 83, base - height * scale, base, "line-heavy")
        center(svg, cx, 522, f"c = {height:.3f} Å", "note")
        svg.add("</g>")
    svg.line(16, 540, 584, 540, "line-muted")
    for x, symbol, radius in ((30, "Li", 5), (94, "F", 9), (157, "O", 8)):
        _sphere(svg, symbol, x, 563, radius)
        svg.text(x + 15, 570, symbol, "head")
    svg.text(223, 570, "Pale sites in the next repeat", "note")
    return svg


def relaxation() -> SVG:
    record = adhesion_record()
    start = Atoms(**record["before_relaxation"], pbc=True)
    final = Atoms(**record["relaxed_structures"]["joined"], pbc=True)
    if not np.allclose(start.cell, final.cell) or not np.array_equal(
        start.numbers, final.numbers
    ):
        raise ValueError("Compare corresponding sites in the same fixed cell.")
    moves, _ = find_mic(final.positions - start.positions, start.cell, pbc=True)
    svg = _canvas(
        "Cu/Ni relaxation at fixed cell",
        "The Cu and Ni planes move toward both contacts. The repeat height remains 8.365 Å. Arrows magnify normal displacements eightfold.",
        467,
        ("Cu", "Ni"),
    )
    scale = 32
    center(svg, 300, 32, f"Fixed height  ·  {start.cell[2, 2]:.3f} Å")
    for cx, label, atoms in ((138, "Before", start), (438, "Relaxed", final)):
        _layer(svg, label)
        center(svg, cx, 68, label)
        # Cut the display cell halfway through the original periodic gap.
        baseline = 393 - 1.2 * scale
        svg.rect(
            cx - 33 - atoms.cell[0, 0] * scale,
            393 - start.cell[2, 2] * scale,
            2 * atoms.cell[0, 0] * scale,
            start.cell[2, 2] * scale,
            "line-muted",
            rx=0,
        )
        f = atoms.get_scaled_positions(wrap=False)
        f[:, :2] = (f[:, :2] + 0.25) % 1
        display = atoms.copy()
        display.set_scaled_positions(f)
        display = display.repeat((2, 1, 1))
        display.translate([-atoms.cell[0, 0], 0, 0])
        _atoms(
            svg,
            display,
            cx - 33,
            baseline,
            scale,
            "-90x",
            origin=True,
            radii={"Cu": 0.61, "Ni": 0.61},
        )
        for atom, dz in zip(atoms, moves[:, 2], strict=True):
            y = baseline - atom.z * scale
            if atoms is start:
                direction = -np.sign(dz)
                x = cx + 86
                end = y - 8 * dz * scale
                svg.line(x, y, x, end - 6 * direction, "line-heavy")
                svg.polygon(
                    [
                        (x, end),
                        (x - 7, end - 10 * direction),
                        (x + 7, end - 10 * direction),
                    ],
                    "",
                    extra='fill="#15384e"',
                )
            else:
                center(svg, cx + 92, y + 7, f"{dz:+.3f}".replace("-", "−"), "head")
        svg.add("</g>")
    center(svg, 148, 432, "Δz arrows × 8", "note")
    center(svg, 448, 432, "Δz (Å)", "head")
    for y, symbol in ((195, "Ni"), (335, "Cu")):
        center(
            svg, 298, y, symbol, "head " + ("nickel" if symbol == "Ni" else "copper")
        )
    return svg
