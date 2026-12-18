"""Common generation and accessibility checks for page-owned SVG figures."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Callable, Sequence
import sys
import xml.etree.ElementTree as ET

from generate_scientific_figures import SVG

ROOT = Path(__file__).resolve().parents[3]
SVG_NAMESPACE = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NAMESPACE)


@dataclass(frozen=True)
class FigureAsset:
    """A public figure and its authored page owner."""

    filename: str
    owner: str
    build: Callable[[], SVG]


def _svg_tag(name: str) -> str:
    return f"{{{SVG_NAMESPACE}}}{name}"


def rendered_figures(figures: Sequence[FigureAsset]) -> dict[str, str]:
    return {figure.filename: figure.build().render() for figure in figures}


def validate_svg(path: Path) -> list[str]:
    """Validate one accessible, vector-only public SVG."""

    errors: list[str] = []
    if not path.is_file():
        return [f"missing figure: {path}"]
    try:
        root = ET.parse(path).getroot()
    except (OSError, ET.ParseError) as exc:
        return [f"could not parse {path}: {exc}"]

    if root.tag != _svg_tag("svg"):
        errors.append(f"{path}: root element is not SVG")
    if root.attrib.get("role") != "img":
        errors.append(f"{path}: missing role=img")
    if root.attrib.get("aria-labelledby") != "title desc":
        errors.append(f"{path}: missing aria-labelledby='title desc'")
    title = root.find(_svg_tag("title"))
    description = root.find(_svg_tag("desc"))
    if title is None or not (title.text or "").strip():
        errors.append(f"{path}: missing accessible title")
    if description is None or not (description.text or "").strip():
        errors.append(f"{path}: missing accessible description")
    if root.find(f".//{_svg_tag('image')}") is not None:
        errors.append(f"{path}: raster image content is not permitted")
    return errors


def write_figures(output_dir: Path, figures: Sequence[FigureAsset]) -> tuple[Path, ...]:
    """Write every figure and return the paths."""

    output_dir.mkdir(parents=True, exist_ok=True)
    rendered = rendered_figures(figures)
    paths: list[Path] = []
    for figure in figures:
        path = output_dir / figure.filename
        path.write_text(rendered[figure.filename], encoding="utf-8")
        paths.append(path)
    return tuple(paths)


def check_figures(output_dir: Path, figures: Sequence[FigureAsset]) -> list[str]:
    """Return drift and accessibility errors for the committed assets."""

    expected = rendered_figures(figures)
    errors: list[str] = []
    for figure in figures:
        path = output_dir / figure.filename
        errors.extend(validate_svg(path))
        if (
            path.is_file()
            and path.read_text(encoding="utf-8") != expected[figure.filename]
        ):
            errors.append(f"{path}: generated content differs from the committed asset")
    existing = (
        {path.name for path in output_dir.glob("*.svg")}
        if output_dir.exists()
        else set()
    )
    declared = {figure.filename for figure in figures}
    for unexpected in sorted(existing - declared):
        errors.append(f"{output_dir / unexpected}: undeclared figure")
    return errors


def _display(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def generate(
    figures: Sequence[FigureAsset], public_root: Path, argv: Sequence[str] | None
) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=public_root,
        help="SVG output directory (defaults to the public figure tree)",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="validate the existing assets without rewriting them",
    )
    args = parser.parse_args(argv)
    output_dir = args.output_dir.resolve()

    if args.check:
        errors = check_figures(output_dir, figures)
        if errors:
            print("figure validation failed:", file=sys.stderr)
            for error in errors:
                print(f"- {error}", file=sys.stderr)
            return 1
        print(f"validated {len(figures)} figures in {_display(output_dir)}")
        return 0

    paths = write_figures(output_dir, figures)
    print(f"wrote {len(paths)} figures to {_display(output_dir)}")
    return 0
