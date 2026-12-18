#!/usr/bin/env python3
"""Generate the public SVG figures owned by CALM's tutorials."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Callable, Sequence
import sys
import xml.etree.ElementTree as ET

import tutorial_structures as structures
from generate_scientific_figures import SVG
from interface_views import (
    CONTACT_DESC,
    CONTACT_TITLE,
    PLOT_DESC,
    PLOT_TITLE,
    comparison_plot,
    contact_view,
)

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_OUTPUT = ROOT / "docs" / "assets" / "figures" / "tutorials"
SVG_NAMESPACE = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NAMESPACE)


@dataclass(frozen=True)
class TutorialFigure:
    name: str
    filename: str
    title: str
    description: str
    build: Callable[[], SVG]


ADHESION_TITLE = "Work of adhesion for Cu/Ni with ASE EMT"
ADHESION_DESC = (
    "The relaxed joined cell has energy 0.6922 eV. The separate Cu and Ni slabs "
    "have energies 0.8840 and 1.3709 eV. Separation costs 1.5627 eV per cell."
)


def _refine_relax_evaluate() -> SVG:
    """Read the same three calculator totals as the structure views."""
    energies = structures.adhesion_energies()
    joined, cu, ni = energies["joined"], energies["a"], energies["b"]
    svg = SVG(ADHESION_TITLE, ADHESION_DESC, width=800, height=324)
    svg.add('<rect width="800" height="324" fill="white"/>')
    svg.add('<style>.panel-title,.label {font-size:24px}</style>')
    origin, scale = 154, 258
    svg.text(origin, 36, "Total potential energy (eV)", "panel-title")
    for step in range(5):
        x = origin + scale * step / 2
        svg.line(x, 56, x, 276, "grid-strong")
        svg.text(x, 307, f"{step / 2:.1f}", "label", anchor="middle")
    for label, y in (("Joined", 78), ("Separated", 209)):
        svg.text(origin - 12, y + 33, label, "panel-title", anchor="end")
    for x, y, energy, label, color in (
        (origin, 78, joined, "Cu/Ni", "#153a54"),
        (origin, 209, cu, "Cu", "#93421a"),
        (origin + cu * scale, 209, ni, "Ni", "#275361"),
    ):
        svg.rect(x, y, energy * scale, 50, "", rx=0, extra=f'fill="{color}"')
        svg.text(x + energy * scale / 2, y + 33, f"{label}   {energy:.4f}",
                 "panel-title white", anchor="middle")
    x1, x2 = origin + joined * scale, origin + (cu + ni) * scale
    svg.path(f"M{x1:g} 128V188M{x2:g} 209V156M{x1:g} 177H{x2:g}", "line-heavy")
    svg.text((x1 + x2) / 2, 161, f"Difference   {cu + ni - joined:.4f} eV",
             "panel-title", anchor="middle")
    return svg


FIGURES: tuple[TutorialFigure, ...] = (
    TutorialFigure(
        name="first-interface-cell",
        filename="first-interface-cell.svg",
        title=structures.CELL_TITLE,
        description=structures.CELL_DESC,
        build=structures.first_cell,
    ),
    TutorialFigure(
        name="first-interface-contacts",
        filename="first-interface-contacts.svg",
        title=CONTACT_TITLE,
        description=CONTACT_DESC,
        build=contact_view,
    ),
    TutorialFigure(
        name="candidate-repeats",
        filename="candidate-repeats.svg",
        title=structures.NET_TITLE,
        description=structures.NET_DESC,
        build=structures.square_nets,
    ),
    TutorialFigure(
        name="candidate-selection",
        filename="candidate-selection.svg",
        title=PLOT_TITLE,
        description=PLOT_DESC,
        build=comparison_plot,
    ),
    TutorialFigure(
        name="adhesion-structures",
        filename="adhesion-structures.svg",
        title=structures.METAL_TITLE,
        description=structures.METAL_DESC,
        build=structures.adhesion_cells,
    ),
    TutorialFigure(
        name="refine-relax-evaluate",
        filename="refine-relax-evaluate.svg",
        title=ADHESION_TITLE,
        description=ADHESION_DESC,
        build=_refine_relax_evaluate,
    ),
)


def rendered_figures() -> dict[str, str]:
    return {figure.filename: figure.build().render() for figure in FIGURES}


def _svg_tag(name: str) -> str:
    return f"{{{SVG_NAMESPACE}}}{name}"


def validate_svg(path: Path, figure: TutorialFigure) -> list[str]:
    if not path.is_file():
        return [f"missing tutorial figure: {path}"]
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as exc:
        return [f"could not parse {path}: {exc}"]
    errors: list[str] = []
    if root.tag != _svg_tag("svg"):
        errors.append(f"{path}: root element is not SVG")
    if root.attrib.get("role") != "img":
        errors.append(f"{path}: missing role=img")
    if root.attrib.get("aria-labelledby") != "title desc":
        errors.append(f"{path}: missing aria-labelledby='title desc'")
    if root.find(f".//{_svg_tag('image')}") is not None:
        errors.append(f"{path}: raster image content is not permitted")
    title = root.find(_svg_tag("title"))
    description = root.find(_svg_tag("desc"))
    if title is None or (title.text or "").strip() != figure.title:
        errors.append(f"{path}: accessible title does not match")
    if description is None or (description.text or "").strip() != figure.description:
        errors.append(f"{path}: accessible description does not match")
    return errors


def _display_path(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="SVG output directory",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="verify that committed figures match generated output",
    )
    args = parser.parse_args(argv)

    output_dir = args.output_dir.resolve()
    expected = rendered_figures()
    if args.check:
        errors: list[str] = []
        for figure in FIGURES:
            path = output_dir / figure.filename
            errors.extend(validate_svg(path, figure))
            if path.is_file() and path.read_text(encoding="utf-8") != expected[figure.filename]:
                errors.append(f"{path}: committed content differs from generated output")
        if output_dir.is_dir():
            extras = sorted(
                path.name
                for path in output_dir.glob("*.svg")
                if path.name not in expected
            )
            if extras:
                errors.append("unowned tutorial figure assets: " + ", ".join(extras))
        if errors:
            print("\n".join(errors), file=sys.stderr)
            return 1
        print(f"validated {len(FIGURES)} tutorial figures in {_display_path(output_dir)}")
        return 0

    output_dir.mkdir(parents=True, exist_ok=True)
    for filename, content in expected.items():
        (output_dir / filename).write_text(content, encoding="utf-8")
    print(f"wrote {len(expected)} tutorial figures to {_display_path(output_dir)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
