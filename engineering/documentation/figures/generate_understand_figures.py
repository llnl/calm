#!/usr/bin/env python3
"""Generate the public figures owned by the theory chapters."""

from __future__ import annotations

from pathlib import Path
from collections.abc import Sequence
import sys

TOOL_ROOT = Path(__file__).resolve().parent
ROOT = TOOL_ROOT.parents[2]
PUBLIC_ROOT = ROOT / "docs" / "assets" / "figures" / "understand"
if str(TOOL_ROOT) not in sys.path:
    sys.path.insert(0, str(TOOL_ROOT))

from figure_assets import FigureAsset, generate, rendered_figures as render  # noqa: E402
from interface_views import supercell_view  # noqa: E402
import crystal_diagrams  # noqa: E402
import oblique  # noqa: E402
import registry_energy  # noqa: E402
import theory_views  # noqa: E402
from worked_example import build_sequence  # noqa: E402


FIGURES = (
    FigureAsset(
        "target-frames.svg",
        "docs/understand/strain-registry.md",
        theory_views.target_frames,
    ),
    FigureAsset(
        "square-coincidence.svg",
        "docs/understand/coherent-matching.md",
        theory_views.square_coincidence,
    ),
    FigureAsset(
        "lif-100-plane.svg",
        "docs/understand/surface-models.md",
        crystal_diagrams.surface_plane,
    ),
    FigureAsset(
        "oxide-neighbours.svg",
        "docs/understand/molecular-cuts.md",
        crystal_diagrams.oxide_probes,
    ),
    FigureAsset(
        "equal-count-mismatch.svg",
        "docs/understand/coherent-matching.md",
        crystal_diagrams.two_matches,
    ),
    FigureAsset(
        "cu-ni-reference-states.svg",
        "docs/understand/energetics.md",
        crystal_diagrams.reference_states,
    ),
    FigureAsset("lif-li2o-build.svg", "docs/understand/index.md", build_sequence),
    FigureAsset("lif-li2o-supercells.svg", "docs/understand/index.md", supercell_view),
    FigureAsset(
        "surface-construction-workflow.svg",
        "docs/understand/surface-models.md",
        theory_views.surface_cuts,
    ),
    FigureAsset(
        "carbonate-cleavage.svg",
        "docs/understand/molecular-cuts.md",
        theory_views.carbonate_cuts,
    ),
    FigureAsset(
        "cell-map-types.svg",
        "docs/understand/surface-supercells.md",
        theory_views.sublattices,
    ),
    FigureAsset(
        "coupled-common-cell.svg",
        "docs/understand/coherent-matching.md",
        theory_views.correspondence,
    ),
    FigureAsset(
        "coherent-misfit-principal-strain.svg",
        "docs/understand/coherent-matching.md",
        theory_views.strain_directions,
    ),
    FigureAsset(
        "pareto-strain-size.svg",
        "docs/understand/coherent-matching.md",
        theory_views.pareto_sweep,
    ),
    FigureAsset(
        "strain-partition-path.svg",
        "docs/understand/strain-registry.md",
        theory_views.strain_partition,
    ),
    FigureAsset(
        "lif-li2o-pairings.svg",
        "docs/understand/strain-registry.md",
        theory_views.contact_pairings,
    ),
    FigureAsset(
        "registry-translation-torus.svg",
        "docs/understand/strain-registry.md",
        theory_views.registry_walk,
    ),
    FigureAsset(
        "oblique-edges.svg",
        "docs/understand/oblique-matching.md",
        oblique.paired_lines,
    ),
    FigureAsset(
        "oblique-directions.svg",
        "docs/understand/oblique-matching.md",
        oblique.directional_strain,
    ),
    FigureAsset(
        "oblique-partition.svg",
        "docs/understand/oblique-matching.md",
        oblique.partition,
    ),
    FigureAsset(
        "square-oblique-strains.svg",
        "docs/understand/oblique-matching.md",
        oblique.compare_partitions,
    ),
    FigureAsset(
        "square-oblique-registry.svg",
        "docs/understand/oblique-matching.md",
        oblique.compare_registry,
    ),
    FigureAsset(
        "registry-energy-landscapes.svg",
        "docs/understand/energetics.md",
        registry_energy.landscapes,
    ),
    FigureAsset(
        "interface-energy-reference-cycles.svg",
        "docs/understand/energetics.md",
        theory_views.energy_references,
    ),
)


def rendered_figures() -> dict[str, str]:
    return render(FIGURES)


def main(argv: Sequence[str] | None = None) -> int:
    return generate(FIGURES, PUBLIC_ROOT, argv)


if __name__ == "__main__":
    raise SystemExit(main())
