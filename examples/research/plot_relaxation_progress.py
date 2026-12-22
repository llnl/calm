#!/usr/bin/env python3
"""Plot completed LiF/Li2O refinement/relaxation results during a live run.

Optional during or after a full run of ``02_refine_and_relax.py``.
The selection preview alone supplies no relaxation results. This script
joins exact saved occurrences to named refinement, relaxation and raw
energy snapshots. It never launches a calculator
or a workflow and writes its outputs to a separate ``partial-plots`` directory.

Run once::

    python plot_relaxation_progress.py

Refresh every two minutes until interrupted with Ctrl-C::

    python plot_relaxation_progress.py --watch 120

Use ``--summary-only`` to skip the larger strain-partition and Monte Carlo
small-multiple figures. Use ``--show-legend`` for self-contained panels.
"""

from __future__ import annotations

import argparse
import csv
import re
import time
from collections import defaultdict
from datetime import datetime, timezone
from math import ceil, isfinite
from pathlib import Path
from typing import Any, Mapping, Sequence

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator, PercentFormatter

from calm import EnergyResult, RegistrySearchResult, RelaxationResult, StrainPartitionScan

if __package__:
    from ._low_index_manuscript import (
        PLAN_NAME, WORKFLOW_PREFIX, candidate_rows, MissingInput, MissingStudy, energy_summary, load_search, open_study, registry_tables, relaxation_table,
        save_figure, stage_name, strain_table, study_command,
    )
else:
    from _low_index_manuscript import (
        PLAN_NAME, WORKFLOW_PREFIX, candidate_rows, MissingInput, MissingStudy, energy_summary, load_search, open_study, registry_tables, relaxation_table,
        save_figure, stage_name, strain_table, study_command,
    )


# -----------------------------------------------------------------------------
# Default paths
# -----------------------------------------------------------------------------

SCRIPT_DIR = Path(__file__).resolve().parent
WORK_DIR = SCRIPT_DIR.parent / "work" / "lif-li2o-low-index-pareto"
PROJECT_DIR = WORK_DIR / "lif-li2o-low-index-grace.calm"
RESULTS_DIR = WORK_DIR / "outputs-grace-eps020" / "refine-relax"
CANDIDATE_TABLE = WORK_DIR / "outputs-grace-eps020" / "candidates-all.csv"
OUTPUT_DIR = RESULTS_DIR / "partial-plots"

# -----------------------------------------------------------------------------
# Figure configuration
# -----------------------------------------------------------------------------

FIGURE_WIDTH_IN = 5.6
AXES_WIDTH_TO_HEIGHT = 1.25
LEFT_MARGIN_IN = 0.86
RIGHT_MARGIN_IN = 0.14
BOTTOM_MARGIN_IN = 0.70
TOP_MARGIN_IN = 0.10
LEGEND_BAND_HEIGHT_IN = 0.42

DETAIL_FIGURE_WIDTH_IN = 7.2
DETAIL_NCOLS = 2
DETAIL_PANEL_HEIGHT_IN = 2.45

LEGEND_FONT_SIZE = 9.0
AXIS_LABEL_FONT_SIZE = 12.0
TICK_LABEL_FONT_SIZE = 10.0
DETAIL_TITLE_FONT_SIZE = 9.0

CANDIDATE_ALPHA = 1.0
CANDIDATE_SIZE = 46
CANDIDATE_EDGE_WIDTH = 0.7

MILLERS = (
    (1, 0, 0),
    (1, 1, 0),
    (1, 1, 1),
)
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
SEARCH_PATTERN = re.compile(
    r"-lif-(100|110|111)-li2o-(100|110|111)$"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--project-dir",
        type=Path,
        default=PROJECT_DIR,
        help="CALM project directory (default: %(default)s)",
    )
    parser.add_argument(
        "--results-dir",
        type=Path,
        default=RESULTS_DIR,
        help="Active refine-relax output directory (default: %(default)s)",
    )
    parser.add_argument(
        "--candidate-table",
        type=Path,
        default=None,
        help="Optionally check the occurrence IDs in a candidate CSV against the saved searches.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=OUTPUT_DIR,
        help="Separate partial-plot output directory (default: %(default)s)",
    )
    parser.add_argument(
        "--watch",
        type=float,
        metavar="SECONDS",
        help="Refresh repeatedly at this interval until Ctrl-C",
    )
    parser.add_argument(
        "--summary-only",
        action="store_true",
        help="Create only the three relaxation-versus-strain figures",
    )
    parser.add_argument(
        "--show-legend",
        action="store_true",
        help="Include the factorized orientation legend in summary figures",
    )
    args = parser.parse_args()
    if args.watch is not None and args.watch <= 0.0:
        parser.error("--watch must be greater than zero")
    return args


def read_csv_snapshot(path: Path, *, attempts: int = 3) -> list[dict[str, str]]:
    """Read one CSV while tolerating a writer briefly replacing its contents."""

    if not path.is_file() or path.stat().st_size == 0:
        return []
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            with path.open(newline="", encoding="utf-8") as stream:
                return [dict(row) for row in csv.DictReader(stream)]
        except (OSError, UnicodeError, csv.Error) as exc:
            last_error = exc
            if attempt + 1 < attempts:
                time.sleep(0.1)
    raise RuntimeError(f"Could not read a stable snapshot of {path}") from last_error


def ordered_fieldnames(
    rows: Sequence[Mapping[str, Any]],
    preferred: Sequence[str] = (),
) -> list[str]:
    keys = {str(key) for row in rows for key in row}
    fields = [name for name in preferred if name in keys]
    fields.extend(sorted(keys.difference(fields)))
    return fields


def atomic_write_csv(
    path: Path,
    rows: Sequence[Mapping[str, Any]],
    *,
    preferred: Sequence[str] = (),
) -> None:
    """Replace a CSV only after its new contents are completely written."""

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    fields = ordered_fieldnames(rows, preferred)
    with temporary.open("w", newline="", encoding="utf-8") as stream:
        if fields:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
    temporary.replace(path)


def atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def as_float(value: Any, *, name: str) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} is missing or non-numeric") from exc
    if not isfinite(result):
        raise ValueError(f"{name} is non-finite")
    return result


def as_int(value: Any, *, name: str) -> int:
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} is missing or non-integral") from exc
    return result


def is_true(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes"}


def orientation_from_search(
    search_name: str,
) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
    match = SEARCH_PATTERN.search(search_name)
    if match is None:
        raise ValueError(f"Cannot parse orientations from {search_name!r}")
    return (
        tuple(int(value) for value in match.group(1)),
        tuple(int(value) for value in match.group(2)),
    )


def compact_hkl(miller: tuple[int, int, int]) -> str:
    return "".join(str(value) for value in miller)


def candidate_metadata(
    candidate: Mapping[str, Any],
    *,
    candidate_key: str,
) -> dict[str, Any]:
    search_name = str(candidate["search_name"])
    miller_a, miller_b = orientation_from_search(search_name)
    return {
        "candidate_key": candidate_key,
        "candidate_id": str(candidate["candidate_id"]),
        "candidate_uid": str(candidate["occurrence_id"]),
        "scientific_id": str(candidate["scientific_id"]),
        "search_uid": str(candidate["search_uid"]),
        "search_name": search_name,
        "lif_surface": f"({compact_hkl(miller_a)})",
        "li2o_surface": f"({compact_hkl(miller_b)})",
        "lif_miller": compact_hkl(miller_a),
        "li2o_miller": compact_hkl(miller_b),
        "n_atoms_estimate": as_int(
            candidate["n_atoms_estimate"],
            name="n_atoms_estimate",
        ),
        "strain_norm": as_float(
            candidate["strain_norm"],
            name="strain_norm",
        ),
        "isotropic_strain_norm": as_float(
            candidate["isotropic_strain_norm"],
            name="isotropic_strain_norm",
        ),
        "deviatoric_strain_norm": as_float(
            candidate["deviatoric_strain_norm"],
            name="deviatoric_strain_norm",
        ),
    }


def candidate_index(path: Path) -> dict[str, dict[str, str]]:
    rows = read_csv_snapshot(path)
    if not rows:
        if not path.exists():
            if path == CANDIDATE_TABLE:
                raise MissingStudy(f"Candidate table is missing: {path}")
            raise MissingInput(f"Candidate table is missing: {path}. Check --candidate-table.")
        raise RuntimeError(f"Candidate table is empty or unreadable: {path}. Check --candidate-table.")
    result = {}
    for row in rows:
        occurrence_id = row.get("occurrence_id")
        if not occurrence_id or occurrence_id in result:
            raise RuntimeError(f"Candidate table lacks unique occurrence IDs: {path}")
        result[occurrence_id] = row
    return result


def collect_snapshots(project, *, progress=None):
    """Resolve geometry and energies from the saved study, independent of CSV files."""
    names = set(project.names())
    if progress is None:
        progress = project.progress(PLAN_NAME if PLAN_NAME in names else None)
    keys = {}
    planned = progress["planned"] is not None
    by_search = {}
    for item in progress["rows"]:
        by_search.setdefault(item["search_name"], []).append(item)
    if not planned:
        by_search = {name: [] for name in sorted(names)
                     if name.startswith("lif-li2o-low-index-eps020-v1-") and SEARCH_PATTERN.search(name)}
    for name, positions in by_search.items():
        search = load_search(project, name, names=names)
        a, b = orientation_from_search(name)
        for surface, miller in zip((search.surface_a, search.surface_b), (a, b), strict=True):
            if tuple(surface.generation.get("requested_miller", surface.miller)) != miller:
                raise ValueError(f"Saved cut does not match the declared orientation in {name}.")
        members = {c.occurrence_id: c for c in search}
        rows = {r["occurrence_id"]: r for r in candidate_rows(project, name, search, detailed=False)}
        if not planned:
            positions = [dict(occurrence_id=oid, label=stage_name(
                f"lif{compact_hkl(a)}-li2o{compact_hkl(b)}-{row['candidate_id']}", "")[:-1])
                         for oid, row in rows.items()]
        for position in positions:
            key = position["label"].removeprefix(WORKFLOW_PREFIX + "-")
            occurrence = position["occurrence_id"]
            if stage_name(key, "registry") in names:
                if key in keys:
                    raise RuntimeError(f"Duplicate candidate output key: {key}")
                keys[key] = (members[occurrence], rows[occurrence])

    strain_points, registry_trace, selected_candidates, summary, warnings = [], [], [], [], []
    for key, (candidate, row) in keys.items():
        built_name, strain_name, registry_name, relax_name, energy_name = (
            stage_name(key, stage) for stage in ("built", "strain", "registry", "relaxation", "terminal-energy")
        )
        try:
            built = project.load(built_name)
            if project.lineage(built.candidate).root_content_id != project.lineage(candidate).root_content_id:
                raise ValueError("Build does not match the exact saved occurrence.")
            registry = project.load(registry_name)
            if strain_name not in names:
                raise ValueError("No named strain checkpoint for the registry result.")
            strain = project.load(strain_name)
            if (not isinstance(registry, RegistrySearchResult) or not isinstance(strain, StrainPartitionScan)
                    or strain.best_interface is None or registry.best_interface is None
                    or registry.status != "completed" or strain.status != "completed"
                    or strain.calculator != registry.calculator
                    or project.lineage(strain.source_interface).root_content_id
                    != project.lineage(built_name).root_content_id
                    or project.lineage(registry.source_interface).root_content_id
                    != project.lineage(strain.best_interface).root_content_id):
                raise ValueError("Strain and registry checkpoints do not join to this occurrence.")
            uid = registry.calculator["calculator_uid"]
            strain.require_source(built, calculator_uid=uid)
            registry.require_source(strain.require_best_interface(), calculator_uid=uid)
            metadata = candidate_metadata(row, candidate_key=key)
            strain_points.extend({**metadata, **point} for point in strain_table(project, strain_name, strain))
            registry_row, trace = registry_tables(project, registry_name, registry)
            registry_trace.extend({**metadata, **point} for point in trace)
            selected_candidates.append(metadata)
            if relax_name not in names:
                continue
            relaxation = project.load(relax_name)
            selected = registry.best_interface
            if (not isinstance(relaxation, RelaxationResult)
                    or project.lineage(relaxation.input_interface).root_content_id
                    != project.lineage(selected).root_content_id
                    or relaxation.calculator_evidence != registry.calculator):
                raise ValueError("Relaxation checkpoint does not join to this registry result.")
            relaxation.require_source(selected, calculator_uid=uid)
            if not relaxation.converged:
                raise ValueError("Relaxation has not converged.")
            if energy_name not in names:
                continue
            energy = project.load(energy_name)
            if (not isinstance(energy, EnergyResult)
                    or project.lineage(energy.interface).root_content_id
                    != project.lineage(relaxation.interface).root_content_id
                    or energy.calculator_evidence != relaxation.calculator_evidence):
                raise ValueError("Terminal energy does not join to this relaxation result.")
            energy.require_source(relaxation.require_converged(), calculator_uid=uid)
            target = {**metadata, "unrelaxed_energy_eV": registry.best_point.total_energy_eV, "n_atoms": selected.n_atoms, "selected_alpha": strain.best_point.alpha,
                      "registry_shift_frac_a": registry.best_translation,
                      "registry_interface_uid": selected.scientific_id,
                      "strain_snapshot_name": strain_name,
                      "strain_snapshot_uid": project.lineage(strain_name).root_content_id,
                      "registry_snapshot_name": registry_name, "registry_snapshot_uid": registry_row["registry_snapshot_uid"],
                      "interface_area_A2": selected.area_A2,
                      "unrelaxed_energy_density_eV_per_A2": registry.best_point.objective_value}
            summary.append(energy_summary(target, relaxation_table(project, relax_name, relaxation, energy_name, energy)))
        except (RuntimeError, KeyError, ValueError) as exc:
            warnings.append(f"{key}: {exc}")
    selected_candidates.sort(key=lambda row: (row["n_atoms_estimate"], row["strain_norm"], row["candidate_uid"]))
    summary.sort(key=lambda row: (row["n_atoms"], row["strain_norm"], row["candidate_uid"]))
    return strain_points, registry_trace, selected_candidates, summary, warnings


def figure_size(*, show_legend: bool) -> tuple[float, float]:
    axes_width = FIGURE_WIDTH_IN - LEFT_MARGIN_IN - RIGHT_MARGIN_IN
    axes_height = axes_width / AXES_WIDTH_TO_HEIGHT
    legend_height = LEGEND_BAND_HEIGHT_IN if show_legend else 0.0
    return (
        FIGURE_WIDTH_IN,
        BOTTOM_MARGIN_IN + axes_height + legend_height + TOP_MARGIN_IN,
    )


def configure_panel_layout(fig: Any, ax: Any) -> None:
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


def style_axes(ax: Any, *, grid_axis: str = "both") -> None:
    ax.set_axisbelow(True)
    ax.grid(axis=grid_axis, color="0.90", linewidth=0.6)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_linewidth(0.8)
    ax.spines["bottom"].set_linewidth(0.8)
    ax.tick_params(direction="out", width=0.8, labelsize=TICK_LABEL_FONT_SIZE)


def orientation_legend_handles() -> list[Line2D]:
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
    return lif_handles + li2o_handles


def add_orientation_legend(fig: Any, *, show_legend: bool) -> None:
    if not show_legend:
        return
    figure_height = fig.get_figheight()
    fig.legend(
        handles=orientation_legend_handles(),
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


def panel_label(index: int) -> str:
    label = ""
    value = index + 1
    while value:
        value, remainder = divmod(value - 1, 26)
        label = chr(97 + remainder) + label
    return label


def detail_title(metadata: Mapping[str, Any], index: int) -> str:
    return (
        f"{panel_label(index)}) {metadata['candidate_id']}  "
        f"LiF{metadata['lif_surface']}/Li$_2$O{metadata['li2o_surface']}  "
        f"$N={metadata['n_atoms_estimate']}$"
    )


def detail_figure(n_panels: int) -> tuple[Any, list[Any]]:
    ncols = min(DETAIL_NCOLS, max(1, n_panels))
    nrows = ceil(n_panels / ncols)
    height = 0.85 + nrows * DETAIL_PANEL_HEIGHT_IN
    fig, axes_array = plt.subplots(
        nrows,
        ncols,
        figsize=(DETAIL_FIGURE_WIDTH_IN, height),
        squeeze=False,
    )
    axes = list(axes_array.flat)
    fig.subplots_adjust(
        left=0.105,
        right=0.985,
        bottom=0.075,
        top=1.0 - 0.20 / height,
        wspace=0.30,
        hspace=0.48,
    )
    for ax in axes:
        ax.set_box_aspect(0.80)
    return fig, axes


def plot_strain_partition_grid(
    rows: Sequence[Mapping[str, Any]],
    metadata_by_key: Mapping[str, Mapping[str, Any]],
    order: Sequence[str],
    output_dir: Path,
) -> None:
    grouped: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row["candidate_key"])].append(row)
    keys = [key for key in order if grouped.get(key)]
    if not keys:
        return

    fig, axes = detail_figure(len(keys))
    for index, key in enumerate(keys):
        ax = axes[index]
        metadata = metadata_by_key[key]
        miller_a, miller_b = orientation_from_search(
            str(metadata["search_name"])
        )
        points = sorted(grouped[key], key=lambda row: float(row["alpha"]))
        energies = [
            float(row["potential_energy_density_eV_per_A2"])
            for row in points
        ]
        reference = min(energies)
        relative = [1000.0 * (value - reference) for value in energies]
        alphas = [float(row["alpha"]) for row in points]
        ax.plot(
            alphas,
            relative,
            color=LIF_COLORS[miller_a],
            linewidth=1.3,
            marker=LI2O_MARKERS[miller_b],
            markersize=3.8,
            markeredgewidth=0.0,
        )
        for position, row in enumerate(points):
            if is_true(row.get("is_selected")):
                ax.scatter(
                    [alphas[position]],
                    [relative[position]],
                    s=48,
                    marker=LI2O_MARKERS[miller_b],
                    facecolor=LIF_COLORS[miller_a],
                    edgecolor="black",
                    linewidth=CANDIDATE_EDGE_WIDTH,
                    zorder=5,
                )
        ax.set_title(
            detail_title(metadata, index),
            fontsize=DETAIL_TITLE_FONT_SIZE,
            loc="left",
        )
        ax.set_xlim(-0.02, 1.02)
        ax.xaxis.set_major_locator(MaxNLocator(nbins=5))
        ax.yaxis.set_major_locator(MaxNLocator(nbins=5))
        style_axes(ax)

    for ax in axes[len(keys) :]:
        ax.set_visible(False)
    fig.supxlabel(
        r"Strain-partition parameter, $\alpha$",
        fontsize=AXIS_LABEL_FONT_SIZE,
        y=0.015,
    )
    fig.supylabel(
        r"Energy above minimum (meV $\mathrm{\AA}^{-2}$)",
        fontsize=AXIS_LABEL_FONT_SIZE,
        x=0.018,
    )
    save_figure(fig, output_dir, "strain-partition-energy-vs-alpha")


def plot_registry_trace_grid(
    rows: Sequence[Mapping[str, Any]],
    metadata_by_key: Mapping[str, Mapping[str, Any]],
    order: Sequence[str],
    output_dir: Path,
) -> None:
    grouped: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row["candidate_key"])].append(row)
    keys = [key for key in order if grouped.get(key)]
    if not keys:
        return

    fig, axes = detail_figure(len(keys))
    for index, key in enumerate(keys):
        ax = axes[index]
        metadata = metadata_by_key[key]
        miller_a, _ = orientation_from_search(str(metadata["search_name"]))
        trace = sorted(grouped[key], key=lambda row: int(row["step"]))
        reference = min(float(row["best_score"]) for row in trace)
        steps = [int(row["step"]) for row in trace]
        current = [
            1000.0 * (float(row["current_score"]) - reference)
            for row in trace
        ]
        best = [
            1000.0 * (float(row["best_score"]) - reference)
            for row in trace
        ]
        ax.plot(steps, current, color="0.65", linewidth=0.8, alpha=0.75)
        ax.plot(steps, best, color=LIF_COLORS[miller_a], linewidth=1.5)
        ax.set_title(
            detail_title(metadata, index),
            fontsize=DETAIL_TITLE_FONT_SIZE,
            loc="left",
        )
        ax.set_xlim(min(steps), max(steps))
        ax.xaxis.set_major_locator(MaxNLocator(nbins=5, integer=True))
        ax.yaxis.set_major_locator(MaxNLocator(nbins=5))
        style_axes(ax)

    for ax in axes[len(keys) :]:
        ax.set_visible(False)
    fig.supxlabel("Monte Carlo step", fontsize=AXIS_LABEL_FONT_SIZE, y=0.015)
    fig.supylabel(
        r"Energy above best (meV $\mathrm{\AA}^{-2}$)",
        fontsize=AXIS_LABEL_FONT_SIZE,
        x=0.018,
    )
    save_figure(fig, output_dir, "registry-monte-carlo-energy-trace")


def y_limits_with_zero(values: Sequence[float]) -> tuple[float, float]:
    lower = min(values)
    upper = max(max(values), 0.0)
    span = upper - lower
    if span <= 0.0:
        span = max(abs(lower), 0.01)
    padding = 0.08 * span
    return lower - padding, upper + padding


def plot_relaxation_summary(
    rows: Sequence[Mapping[str, Any]],
    *,
    x_key: str,
    x_label: str,
    stem: str,
    output_dir: Path,
    show_legend: bool,
) -> None:
    if not rows:
        return
    fig, ax = plt.subplots(figsize=figure_size(show_legend=show_legend))
    grouped: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row["search_name"])].append(row)
    for name, group in grouped.items():
        miller_a, miller_b = orientation_from_search(name)
        ax.scatter(
            [float(row[x_key]) for row in group],
            [float(row["relaxation_energy_eV_per_atom"]) for row in group],
            s=CANDIDATE_SIZE,
            marker=LI2O_MARKERS[miller_b],
            facecolor=LIF_COLORS[miller_a],
            edgecolor="black",
            linewidth=CANDIDATE_EDGE_WIDTH,
            alpha=CANDIDATE_ALPHA,
            zorder=4,
        )

    x_values = [float(row[x_key]) for row in rows]
    y_values = [float(row["relaxation_energy_eV_per_atom"]) for row in rows]
    x_upper = max(x_values)
    if x_upper <= 0.0:
        x_upper = 0.01
    ax.set_xlim(-0.025 * x_upper, 1.06 * x_upper)
    ax.set_ylim(*y_limits_with_zero(y_values))
    ax.axhline(0.0, color="0.35", linewidth=0.8, zorder=1)
    ax.set_xlabel(x_label)
    ax.set_ylabel(r"Relaxation energy (eV atom$^{-1}$)")
    ax.xaxis.set_major_locator(MaxNLocator(nbins=5))
    ax.xaxis.set_major_formatter(PercentFormatter(xmax=1.0, decimals=1))
    ax.yaxis.set_major_locator(MaxNLocator(nbins=5))
    ax.xaxis.label.set_size(AXIS_LABEL_FONT_SIZE)
    ax.yaxis.label.set_size(AXIS_LABEL_FONT_SIZE)
    style_axes(ax)
    configure_panel_layout(fig, ax)
    add_orientation_legend(fig, show_legend=show_legend)
    save_figure(fig, output_dir, stem)


def make_figures(
    strain_points: Sequence[Mapping[str, Any]],
    registry_trace: Sequence[Mapping[str, Any]],
    selected_candidates: Sequence[Mapping[str, Any]],
    summary: Sequence[Mapping[str, Any]],
    *,
    output_dir: Path,
    summary_only: bool,
    show_legend: bool,
) -> None:
    metadata_by_key = {
        str(row["candidate_key"]): row for row in selected_candidates
    }
    order = [str(row["candidate_key"]) for row in selected_candidates]
    if not summary_only:
        plot_strain_partition_grid(
            strain_points,
            metadata_by_key,
            order,
            output_dir,
        )
        plot_registry_trace_grid(
            registry_trace,
            metadata_by_key,
            order,
            output_dir,
        )

    plot_relaxation_summary(
        summary,
        x_key="strain_norm",
        x_label=r"Logarithmic strain norm, $\|\mathbf{E}\|_\mathrm{F}$ (%)",
        stem="relaxation-energy-vs-log-strain",
        output_dir=output_dir,
        show_legend=show_legend,
    )
    plot_relaxation_summary(
        summary,
        x_key="isotropic_strain_norm",
        x_label=(
            r"Isotropic logarithmic strain norm, "
            r"$\|\mathbf{E}_\mathrm{iso}\|_\mathrm{F}$ (%)"
        ),
        stem="relaxation-energy-vs-isotropic-log-strain",
        output_dir=output_dir,
        show_legend=show_legend,
    )
    plot_relaxation_summary(
        summary,
        x_key="deviatoric_strain_norm",
        x_label=(
            r"Deviatoric logarithmic strain norm, "
            r"$\|\mathbf{E}_\mathrm{dev}\|_\mathrm{F}$ (%)"
        ),
        stem="relaxation-energy-vs-deviatoric-log-strain",
        output_dir=output_dir,
        show_legend=show_legend,
    )


def scan_once(project: Any, args: argparse.Namespace) -> None:
    progress = project.progress(PLAN_NAME if PLAN_NAME in project.names() else None)
    if getattr(args, "candidate_table", None) is not None:
        listed = candidate_index(args.candidate_table)
        required = {row["occurrence_id"] for row in progress["rows"]}
        if not required.issubset(listed):
            raise ValueError("Candidate table lacks approved occurrence IDs.")
    strain_points, registry_trace, selected_candidates, summary, warnings = collect_snapshots(project, progress=progress)


    make_figures(
        strain_points,
        registry_trace,
        selected_candidates,
        summary,
        output_dir=args.output_dir,
        summary_only=args.summary_only,
        show_legend=args.show_legend,
    )
    preferred = (
        "candidate_key",
        "candidate_id",
        "candidate_uid",
        "search_name",
        "lif_surface",
        "li2o_surface",
        "n_atoms",
        "strain_norm",
        "isotropic_strain_norm",
        "deviatoric_strain_norm",
        "unrelaxed_energy_eV",
        "relaxed_energy_eV",
        "relaxation_energy_eV",
        "relaxation_energy_eV_per_atom",
    )
    atomic_write_csv(
        args.output_dir / "partial-relaxation-energy-summary.csv",
        summary,
        preferred=preferred,
    )
    timestamp = datetime.now(timezone.utc).isoformat()
    status = {
        "updated_utc": timestamp,
        "candidate_directories": len(
            [
                path
                for path in (args.results_dir / "candidates").glob("*")
                if path.is_dir()
            ]
        ),
        "refinements_read": len(selected_candidates),
        "complete_relaxation_pairs": len(summary),
        "planned": progress["planned"] if progress["planned"] is not None else "unknown",
        "pending_or_incomplete": progress["outstanding"] if progress["planned"] is not None else "unknown",
        "warnings": len(warnings),
    }
    atomic_write_csv(
        args.output_dir / "partial-status.csv",
        [status],
        preferred=tuple(status),
    )
    atomic_write_text(
        args.output_dir / "partial-read-warnings.txt",
        "\n".join(warnings) + ("\n" if warnings else ""),
    )
    print(
        f"[{timestamp}] Read {len(selected_candidates)} refinements and "
        f"{len(summary)} complete relaxation pairs."
    )
    print(f"Partial outputs: {args.output_dir}")
    if warnings:
        print(
            f"Skipped or pending items: {len(warnings)}; see "
            f"{args.output_dir / 'partial-read-warnings.txt'}"
        )


def main() -> None:
    args = parse_args()
    if not args.results_dir.is_dir() and not (args.project_dir / "calm.sqlite").is_file():
        raise MissingInput(
            f"Refine-relax output directory not found: {args.results_dir}\n"
            "Check --results-dir or run python 02_refine_and_relax.py --selection-only "
            "to review the plan. "
            "Run python 02_refine_and_relax.py with GRACE to generate relaxation results."
        )
    with open_study(args.project_dir) as project:
        run(project, args)


def run(project, args):
    args.output_dir.mkdir(parents=True, exist_ok=True)
    if args.watch is None:
        scan_once(project, args)
        return

    print(
        f"Watching partial results every {args.watch:g} s. "
        "Press Ctrl-C to stop."
    )
    try:
        while True:
            try:
                scan_once(project, args)
            except Exception as exc:
                timestamp = datetime.now(timezone.utc).isoformat()
                print(f"[{timestamp}] Snapshot failed: {exc}")
                print("The active writer was not interrupted; retrying.")
            time.sleep(args.watch)
    except KeyboardInterrupt:
        print("\nStopped partial-result watcher.")


if __name__ == "__main__":
    raise SystemExit(study_command(main))
