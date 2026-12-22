#!/usr/bin/env python3
"""Enumerate low-index LiF/Li2O interfaces and plot their Pareto fronts.

This standalone program creates one snapshot project. It
optimizes the package-owned LiF and Li2O tutorial structures
with GRACE, generates their (100), (110), and (111) surfaces, runs all nine
orientation-pair searches, exports the complete candidate population, and plots
the global Pareto candidates and their discrete envelope in logarithmic-strain-
norm versus estimated-interface-atom-count space.

The bulk optimizations are required provenance for calculator-backed strain
partitioning, registry refinement, energy evaluation, and relaxation. Merely
configuring a calculator after a geometry-only search cannot supply that
provenance retroactively.

Generated work stays under ``examples/work/``. The program reuses exact bulk
optimizations and reruns matching to regenerate the enumeration audits. Existing snapshot names are immutable.

Required installation extras::

    python -m pip install "../..[grace]"

Generated artifacts are written below ``WORK_DIR / "outputs-grace-eps020"``.
"""

from __future__ import annotations

import csv
import json
from itertools import product
from pathlib import Path
import sys

from calm import (
    Material,
    Potential,
    SearchSettings,
    generate_surfaces,
    open_project,
    optimize_bulk,
    search_interfaces,
    tutorial_structure,
)
from calm.calculators.exceptions import OptionalDependencyError
from calm.calculators.runtime import operation_calculator_identity
from calm.viz.pareto import plot_pareto_2d
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator, PercentFormatter

if __package__:
    from ._low_index_manuscript import candidate_rows, global_pareto, require_full_population
else:
    from _low_index_manuscript import candidate_rows, global_pareto, require_full_population

# -----------------------------------------------------------------------------
# Configuration
# -----------------------------------------------------------------------------

SCRIPT_DIR = Path(__file__).resolve().parent
WORK_DIR = SCRIPT_DIR.parent / "work" / "lif-li2o-low-index-pareto"
PROJECT_DIR = WORK_DIR / "lif-li2o-low-index-grace.calm"
OUTPUT_DIR = WORK_DIR / "outputs-grace-eps020"

MILLERS = (
    (1, 0, 0),
    (1, 1, 0),
    (1, 1, 1),
)

MATERIAL_A = "LiF_opt"
MATERIAL_B = "Li2O_opt"
SOURCE_MATERIAL_A = "LiF_source"
SOURCE_MATERIAL_B = "Li2O_source"

POTENTIAL_MODEL = "GRACE-1L-OMAT"
POTENTIAL_DEVICE = "cpu"
POTENTIAL_QUIET = True

BULK_OPTIMIZATION_FMAX = 0.01
BULK_OPTIMIZATION_STEPS = 500
BULK_RELAX_CELL = True

# Side A contributes its top face; side B contributes its bottom face.
# These are explicit modeling choices, not surface-stability predictions.
# In particular, the polar (111) pair exposes Li on LiF and O on Li2O.
SURFACE_SELECTORS = {
    (MATERIAL_A, (1, 0, 0)): {"termination_top": "LiF"},
    (MATERIAL_A, (1, 1, 0)): {"termination_top": "LiF"},
    (MATERIAL_A, (1, 1, 1)): {"termination_top": "Li"},
    (MATERIAL_B, (1, 0, 0)): {"termination_bottom": "O"},
    (MATERIAL_B, (1, 1, 0)): {"termination_bottom": "Li₂O"},
    (MATERIAL_B, (1, 1, 1)): {"termination_bottom": "O"},
}

SURFACE_LAYERS = 3
SURFACE_VACUUM_A = 10.0

# Admit max(abs(eig(E))) <= 0.20 for the 2D logarithmic strain tensor E.
# This is not a Frobenius-norm cutoff: ||E||_F can reach sqrt(2) * 0.20.
# A large retained-result ceiling is used because the figure must
# contain every unique candidate admitted within these bounds. The
# enumeration-audit check below fails loudly if this ceiling is ever reached.
SEARCH_SETTINGS = SearchSettings(
    max_principal_strain=0.20,
    max_supercell_index=50,
    max_atoms=1000,
    max_candidates=100_000,
    mismatch_weight=0.5,
)

SEARCH_PREFIX = "lif-li2o-low-index-eps020-v1"

# Set this to True for a self-contained panel or False when a shared legend is
# supplied during multipanel assembly. Enabling the legend adds a dedicated
# band above the axes instead of shrinking the data region.
SHOW_LEGEND = False

# Physical panel geometry. AXES_WIDTH_TO_HEIGHT controls only the plotting box;
# the exported canvas height is calculated from the axes height, fixed margins,
# and the optional legend band. A ratio of 1.25 gives a balanced 5:4 panel.
FIGURE_WIDTH_IN = 5.6
AXES_WIDTH_TO_HEIGHT = 1.25
LEFT_MARGIN_IN = 0.86
RIGHT_MARGIN_IN = 0.14
BOTTOM_MARGIN_IN = 0.70
TOP_MARGIN_IN = 0.10
LEGEND_BAND_HEIGHT_IN = 0.42

# Typography sizes in points at the exported 5.6-inch panel width. If the
# panel will be rescaled during multipanel assembly, increase these values by
# the inverse of that scale factor so the final printed sizes remain legible.
LEGEND_FONT_SIZE = 12.0
AXIS_LABEL_FONT_SIZE = 16.0
TICK_LABEL_FONT_SIZE = 14.0

# Color encodes the LiF orientation; marker encodes the Li2O orientation.
LIF_COLORS = {
    (1, 0, 0): "#0072B2",
    (1, 1, 0): "#D55E00",
    (1, 1, 1): "#009E73",
}
LI2O_MARKERS = {
    (1, 0, 0): "o",
    (1, 1, 0): "s",
    (1, 1, 1): "^",
}


def compact_hkl(miller: tuple[int, int, int]) -> str:
    """Return a compact Miller label such as ``100`` or ``111``."""

    return "".join(str(value) for value in miller)


def search_name(
    miller_a: tuple[int, int, int],
    miller_b: tuple[int, int, int],
) -> str:
    """Return the stable public name for one orientation-pair search."""

    return (
        f"{SEARCH_PREFIX}-lif-{compact_hkl(miller_a)}"
        f"-li2o-{compact_hkl(miller_b)}"
    )


def figure_size() -> tuple[float, float]:
    """Return a canvas size that preserves the requested axes geometry."""

    if FIGURE_WIDTH_IN <= LEFT_MARGIN_IN + RIGHT_MARGIN_IN:
        raise ValueError("Figure width must exceed the horizontal margins.")
    if AXES_WIDTH_TO_HEIGHT <= 0.0:
        raise ValueError("AXES_WIDTH_TO_HEIGHT must be positive.")

    axes_width = FIGURE_WIDTH_IN - LEFT_MARGIN_IN - RIGHT_MARGIN_IN
    axes_height = axes_width / AXES_WIDTH_TO_HEIGHT
    legend_height = LEGEND_BAND_HEIGHT_IN if SHOW_LEGEND else 0.0
    figure_height = (
        BOTTOM_MARGIN_IN + axes_height + legend_height + TOP_MARGIN_IN
    )
    return FIGURE_WIDTH_IN, figure_height


def configure_panel_layout(fig, ax) -> None:
    """Apply inch-based margins without changing the axes aspect ratio."""

    figure_width, figure_height = fig.get_size_inches()
    axes_width = figure_width - LEFT_MARGIN_IN - RIGHT_MARGIN_IN
    axes_height = axes_width / AXES_WIDTH_TO_HEIGHT
    fig.subplots_adjust(
        left=LEFT_MARGIN_IN / figure_width,
        right=1.0 - RIGHT_MARGIN_IN / figure_width,
        bottom=BOTTOM_MARGIN_IN / figure_height,
        top=(BOTTOM_MARGIN_IN + axes_height) / figure_height,
    )
    ax.set_box_aspect(1.0 / AXES_WIDTH_TO_HEIGHT)


def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    """Write homogeneous summary rows without adding a pandas dependency."""

    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(dict.fromkeys(key for row in rows for key in row)))
        writer.writeheader()
        writer.writerows(rows)


def ensure_optimized_material(
    project,
    potential,
    *,
    tutorial_name: str,
    source_name: str,
    optimized_name: str,
):
    """Return an existing optimized bulk or create it with provenance."""

    source = Material.from_ase(tutorial_structure(tutorial_name))
    project.save(source, name=source_name)
    controls = dict(fmax=BULK_OPTIMIZATION_FMAX, steps=BULK_OPTIMIZATION_STEPS,
                    relax_cell=BULK_RELAX_CELL)
    result_name = f"{optimized_name}:optimization"
    if result_name in project.names():
        result = project.load(result_name)
        if (result.input_material.scientific_id != source.scientific_id
                or result.calculator != operation_calculator_identity(potential=potential)
                or any(getattr(result.settings, k) != v for k, v in controls.items())):
            raise RuntimeError(f"Bulk snapshot {result_name!r} differs from the requested calculation.")
    else:
        result = optimize_bulk(source, potential=potential, **controls)
    if not result.converged:
        raise RuntimeError(f"Bulk optimization {optimized_name!r} did not converge.")
    project.save(result, name=result_name)
    project.save(result.material, name=optimized_name)
    return result.material


def main() -> None:
    potential = Potential.grace(
        POTENTIAL_MODEL,
        device=POTENTIAL_DEVICE,
        quiet=POTENTIAL_QUIET,
    )
    potential.validate()
    with open_project(PROJECT_DIR, potential=potential) as project:
        run(project, potential)


def run(project, potential) -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # Source structures and GRACE-optimized bulks are persisted separately. The
    # optimized records carry the calculator provenance required by every
    # subsequent calculator-backed interface workflow. Existing optimized
    # records are reused so completed searches retain stable source identities.
    bulk_a = ensure_optimized_material(
        project,
        potential,
        tutorial_name="lif",
        source_name=SOURCE_MATERIAL_A,
        optimized_name=MATERIAL_A,
    )
    bulk_b = ensure_optimized_material(
        project,
        potential,
        tutorial_name="li2o",
        source_name=SOURCE_MATERIAL_B,
        optimized_name=MATERIAL_B,
    )

    selected_surfaces = {}
    catalog = []
    selected_surface_rows: list[dict[str, object]] = []
    for material, bulk in ((MATERIAL_A, bulk_a), (MATERIAL_B, bulk_b)):
        for miller in MILLERS:
            surfaces = generate_surfaces(bulk, miller=miller, layers=SURFACE_LAYERS,
                                         vacuum=SURFACE_VACUUM_A)
            surface = surfaces.one(**SURFACE_SELECTORS[(material, miller)])
            selected_surfaces[(material, miller)] = surface
            for item in surfaces:
                name = f"{material}-{compact_hkl(miller)}-shift-{item.termination_shift}"
                project.save(item, name=name)
                row = {
                    "material": material,
                    "miller": compact_hkl(miller),
                    "surface_name": name,
                    "surface_id": item.scientific_id[-16:],
                    "surface_uid": item.scientific_id,
                    "termination": item.termination_top,
                    "termination_top": item.termination_top,
                    "termination_bottom": item.termination_bottom,
                    "termination_shift": item.termination_shift,
                    "layers": item.layers,
                    "vacuum": item.vacuum,
                    "n_atoms": len(item.to_ase()),
                    "area_A2": item.area,
                }
                catalog.append(row)
                if item.scientific_id == surface.scientific_id:
                    selected_surface_rows.append(row)

    write_csv(OUTPUT_DIR / "surface-catalog.csv", catalog)
    write_csv(OUTPUT_DIR / "selected-surfaces.csv", selected_surface_rows)

    names: list[str] = []
    summary_rows: list[dict[str, object]] = []
    all_candidates = []
    for miller_a, miller_b in product(MILLERS, repeat=2):
        name = search_name(miller_a, miller_b)
        names.append(name)
        surface_a = selected_surfaces[(MATERIAL_A, miller_a)]
        surface_b = selected_surfaces[(MATERIAL_B, miller_b)]

        print(f"\nRunning {name}")
        search = search_interfaces(surface_a, surface_b, settings=SEARCH_SETTINGS)
        print(search.summary())
        require_full_population(search, name)
        project.save(search, name=name)
        audit = search.audit
        audit_dir = OUTPUT_DIR / "enumeration-audits" / name
        audit_dir.mkdir(parents=True, exist_ok=True)
        (audit_dir / "enumeration_audit.json").write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")
        for section in ("surface_A", "surface_B", "pairs"):
            write_csv(audit_dir / f"{section.lower()}.csv", audit[section])
        pair_totals = audit["totals"]["pairs"]
        if pair_totals["primitive_classes_created"] != search.n_admitted:
            raise RuntimeError(f"Search {name!r} disagrees with its enumeration audit.")
        all_candidates.extend(candidate_rows(project, name, search))
        local_pareto = search.pareto
        write_csv(
            OUTPUT_DIR / "pair-local-pareto" / f"{name}.csv",
            candidate_rows(project, name, search, local_pareto),
        )
        pareto_count = len(local_pareto)
        summary_rows.append(
            {
                "search_name": name,
                "lif_miller": compact_hkl(miller_a),
                "li2o_miller": compact_hkl(miller_b),
                "lif_surface_id": surface_a.scientific_id[-16:],
                "li2o_surface_id": surface_b.scientific_id[-16:],
                "search_uid": project.lineage(name).root_content_id,
                "lif_contact_face": surface_a.termination_top,
                "li2o_contact_face": surface_b.termination_bottom,
                "candidate_sources_admitted": pair_totals[
                    "candidates_admitted"
                ],
                "unique_candidates": search.n_admitted,
                "retained_candidates": len(search.candidates),
                "pareto_candidates": pareto_count,
            }
        )

    write_csv(OUTPUT_DIR / "search-summary.csv", summary_rows)

    if len(all_candidates) == 0:
        raise RuntimeError("The nine searches produced no interface candidates.")

    write_csv(OUTPUT_DIR / "candidates-all.csv", all_candidates)
    aggregate_pareto_rows = global_pareto(all_candidates)
    write_csv(OUTPUT_DIR / "candidates-aggregate-pareto.csv", aggregate_pareto_rows)

    group_styles = {}
    for miller_a, miller_b in product(MILLERS, repeat=2):
        name = search_name(miller_a, miller_b)
        group_styles[name] = {
            "color": LIF_COLORS[miller_a],
            "marker": LI2O_MARKERS[miller_b],
        }

    fig, ax = plot_pareto_2d(
        all_candidates,
        pareto=aggregate_pareto_rows,
        ids="occurrence_id",
        x="n_atoms_estimate",
        y="strain_norm",
        show=False,
        group_by="search_name",
        group_order=names,
        group_styles=group_styles,
        front_scope="global",
        front_style="step",
        front_plot_style=None,
        global_front_color="black",
        legend=False,
        figsize=figure_size(),
        candidate_alpha=0.25,
        candidate_size=50,
        pareto_size=0,
        front_linewidth=1.5,
        show_title=False,
    )

    # Emphasize the global Pareto set while retaining the surface-pair
    # encoding. A black outline distinguishes globally nondominated candidates
    # from the faint background population.
    for miller_a, miller_b in product(MILLERS, repeat=2):
        name = search_name(miller_a, miller_b)
        rows = [
            row
            for row in aggregate_pareto_rows
            if row.get("search_name") == name
        ]
        if not rows:
            continue
        ax.scatter(
            [float(row["n_atoms_estimate"]) for row in rows],
            [float(row["strain_norm"]) for row in rows],
            s=50,
            marker=LI2O_MARKERS[miller_b],
            facecolors=LIF_COLORS[miller_a],
            edgecolors="black",
            linewidths=1.0,
            alpha=1.0,
            zorder=5,
        )

    ax.set_xlabel(r"Atoms in interface cell, $N_\mathrm{atoms}$")
    ax.set_ylabel(
        r"Log. strain, $\|\mathbf{E}\|_\mathrm{F}$ (%)"
    )
    ax.yaxis.set_major_locator(MaxNLocator(nbins=6))
    ax.yaxis.set_major_formatter(PercentFormatter(xmax=1.0, decimals=0))
    ax.set_ylim(
        0.0,
        1.02 * (2.0**0.5) * float(SEARCH_SETTINGS.max_principal_strain),
    )
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="0.90", linewidth=0.6)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_linewidth(0.8)
    ax.spines["bottom"].set_linewidth(0.8)
    ax.tick_params(
        direction="out",
        width=0.8,
        labelsize=TICK_LABEL_FONT_SIZE,
    )
    ax.xaxis.label.set_size(AXIS_LABEL_FONT_SIZE)
    ax.yaxis.label.set_size(AXIS_LABEL_FONT_SIZE)
    ax.margins(x=0.03)

    # Factorize the surface-pair encoding so readers need not decode nine
    # redundant pair entries. Color denotes LiF orientation and marker shape
    # denotes Li2O orientation. Pair-local Pareto sets are exported above but
    # intentionally not emphasized here: the main panel is organized around
    # the global size-strain trade-off.
    # Use line swatches—not markers—for LiF. This legend explains color only;
    # showing circles here would incorrectly imply that marker shape also
    # encodes the LiF orientation.
    lif_handles = [
        Line2D(
            [],
            [],
            color=LIF_COLORS[miller],
            linewidth=4.0,
            solid_capstyle="butt",
            label=(
                rf"LiF: $({compact_hkl(miller)})$"
                if index == 0
                else rf"$({compact_hkl(miller)})$"
            ),
        )
        for index, miller in enumerate(MILLERS)
    ]
    li2o_handles = [
        Line2D(
            [],
            [],
            linestyle="none",
            marker=LI2O_MARKERS[miller],
            markersize=5.5,
            markerfacecolor="0.35",
            markeredgecolor="none",
            label=(
                rf"Li$_2$O: $({compact_hkl(miller)})$"
                if index == 0
                else rf"$({compact_hkl(miller)})$"
            ),
        )
        for index, miller in enumerate(MILLERS)
    ]

    configure_panel_layout(fig, ax)

    # The black outlines and staircase are explained in the caption rather
    # than repeated in a separate status legend. When enabled, the factorized
    # orientation key occupies its own band above the unchanged plotting box.
    if SHOW_LEGEND:
        figure_height = fig.get_figheight()
        fig.legend(
            handles=lif_handles + li2o_handles,
            loc="upper center",
            bbox_to_anchor=(0.5, 1.0 - TOP_MARGIN_IN / figure_height),
            ncol=6,
            frameon=False,
            fontsize=LEGEND_FONT_SIZE,
            borderaxespad=0.0,
            handlelength=1.1,
            handletextpad=0.35,
            columnspacing=0.8,
            markerfirst=False,
        )

    pdf_path = OUTPUT_DIR / "pareto-strain-norm-vs-atoms.pdf"
    png_path = OUTPUT_DIR / "pareto-strain-norm-vs-atoms.png"
    # Do not use bbox_inches="tight" here: tight cropping changes the known
    # physical dimensions used to assemble matched multipanel figures.
    fig.savefig(pdf_path)
    fig.savefig(png_path, dpi=300)

    print(f"\nCompleted {len(names)} LiF/Li2O low-index searches.")
    print(f"Candidates: {len(all_candidates)}")
    print(f"Global Pareto candidates: {len(aggregate_pareto_rows)}")
    print(f"Project: {PROJECT_DIR}")
    print(f"Outputs: {OUTPUT_DIR}")


if __name__ == "__main__":
    if sys.argv[1:] in (["-h"], ["--help"]):
        print(__doc__)
        raise SystemExit(0)
    if sys.argv[1:]:
        raise SystemExit("This script takes no arguments. Edit the configuration in the script.")
    try:
        main()
    except OptionalDependencyError as exc:
        raise SystemExit(
            f'{exc}\nRun python -m pip install "../..[grace]" and arrange access to GRACE-1L-OMAT.'
        ) from None
