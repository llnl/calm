#!/usr/bin/env python3
"""Generate the public figures owned by the User guide."""

from __future__ import annotations

from pathlib import Path
from collections.abc import Sequence
import sys

TOOL_ROOT = Path(__file__).resolve().parent
ROOT = TOOL_ROOT.parents[2]
PUBLIC_ROOT = ROOT / "docs" / "assets" / "figures" / "use"
if str(TOOL_ROOT) not in sys.path:
    sys.path.insert(0, str(TOOL_ROOT))

from figure_assets import FigureAsset, generate, rendered_figures as render  # noqa: E402
import guide_views  # noqa: E402


FIGURES = (
    FigureAsset("cu-cell-choices.svg", "docs/use/materials.md", guide_views.cu_cells),
    FigureAsset("oxide-thickness.svg", "docs/use/surfaces.md", guide_views.oxide_spans),
    FigureAsset("cu-stacking.svg", "docs/use/surfaces.md", guide_views.cu_stacking),
    FigureAsset("mg-zno-pairings.svg", "docs/use/searches.md", guide_views.mg_zno),
    FigureAsset(
        "contact-spacings.svg", "docs/use/build-refine.md", guide_views.contact_spacings
    ),
    FigureAsset(
        "fixed-cell-relaxation.svg",
        "docs/use/relax-evaluate.md",
        guide_views.relaxation,
    ),
)


def rendered_figures() -> dict[str, str]:
    return render(FIGURES)


def main(argv: Sequence[str] | None = None) -> int:
    return generate(FIGURES, PUBLIC_ROOT, argv)


if __name__ == "__main__":
    raise SystemExit(main())
