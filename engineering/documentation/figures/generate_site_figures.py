#!/usr/bin/env python3
"""Generate the LiF/Li₂O diagram for the registry example."""

from __future__ import annotations

import argparse
from pathlib import Path
from collections.abc import Sequence
import sys
import xml.etree.ElementTree as ET

TOOL_ROOT = Path(__file__).resolve().parent
ROOT = TOOL_ROOT.parents[2]
PUBLIC_ROOT = ROOT / "docs" / "assets" / "figures" / "site"
FILENAME = "lif-li2o-registry.svg"
OWNER = "docs/understand/strain-registry.md"
SVG_NAMESPACE = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NAMESPACE)

if str(TOOL_ROOT) not in sys.path:
    sys.path.insert(0, str(TOOL_ROOT))

from interface_views import registry_view  # noqa: E402


def rendered_figures() -> dict[str, str]:
    """Return deterministic SVG content keyed by public filename."""

    return {FILENAME: registry_view().render()}


def _svg_tag(name: str) -> str:
    return f"{{{SVG_NAMESPACE}}}{name}"


def validate_svg(path: Path) -> list[str]:
    """Validate the accessible, vector-only public SVG."""

    if not path.is_file():
        return [f"missing site figure: {path}"]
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
    title = root.find(_svg_tag("title"))
    description = root.find(_svg_tag("desc"))
    if title is None or not (title.text or "").strip():
        errors.append(f"{path}: missing accessible title")
    if description is None or not (description.text or "").strip():
        errors.append(f"{path}: missing accessible description")
    if root.find(f".//{_svg_tag('image')}") is not None:
        errors.append(f"{path}: raster image content is not permitted")
    return errors


def write_figures(output_dir: Path = PUBLIC_ROOT) -> tuple[Path, ...]:
    """Write the public site figure."""

    output_dir.mkdir(parents=True, exist_ok=True)
    rendered = rendered_figures()
    path = output_dir / FILENAME
    path.write_text(rendered[FILENAME], encoding="utf-8")
    return (path,)


def check_figures(output_dir: Path = PUBLIC_ROOT) -> list[str]:
    """Return drift and accessibility errors for the public site figure."""

    path = output_dir / FILENAME
    errors = validate_svg(path)
    expected = rendered_figures()[FILENAME]
    if path.is_file() and path.read_text(encoding="utf-8") != expected:
        errors.append(f"{path}: generated content differs from the committed asset")
    existing = {candidate.name for candidate in output_dir.glob("*.svg")} if output_dir.exists() else set()
    if existing != {FILENAME}:
        for unexpected in sorted(existing - {FILENAME}):
            errors.append(f"{output_dir / unexpected}: undeclared site figure")
    return errors


def _display(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PUBLIC_ROOT,
        help="SVG output directory (defaults to the public site figure tree)",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="validate the existing asset without rewriting it",
    )
    args = parser.parse_args(argv)
    output_dir = args.output_dir.resolve()

    if args.check:
        errors = check_figures(output_dir)
        if errors:
            print("Site figure validation failed:", file=sys.stderr)
            for error in errors:
                print(f"- {error}", file=sys.stderr)
            return 1
        print(f"validated 1 site figure in {_display(output_dir)}")
        return 0

    write_figures(output_dir)
    print(f"wrote 1 site figure to {_display(output_dir)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
