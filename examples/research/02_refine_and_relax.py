#!/usr/bin/env python3
"""Refine and relax the selected LiF/Li2O low-index interface candidates.

Step 02 reopens the nine searches saved by ``01_search_lif_li2o.py``.
Use ``--selection-only`` to preview the selection without a calculator.
Use ``--save-plan`` after review, then run without either flag to calculate.
A full run selects every admitted candidate by default and performs the
following operations for each selected candidate:

1. build the coherent interface at an initial strain partition and registry;
2. scan the strain-partition parameter ``alpha``;
3. run a translation-only Monte Carlo registry search;
4. read the measured total energy of the selected registry point;
5. relax atomic positions at fixed cell; and
6. calculate ``(E_relaxed - E_unrelaxed) / N``.

In ``relaxation-results.csv``, ``status`` describes relaxation and
``terminal_energy_status`` describes the subsequent energy evaluation.
Only complete pairs enter the energy summary. Check ``incomplete-candidates.csv``
for the affected stage and reason. A retry can reuse a saved relaxation.

The script checkpoints aggregate CSV outputs and the three relaxation-summary
figures periodically. The first two detail figures below are optional:

* strain-partition energy versus ``alpha``;
* Monte Carlo registry energy traces;
* relaxation energy per atom versus total logarithmic strain norm;
* relaxation energy per atom versus isotropic logarithmic strain norm; and
* relaxation energy per atom versus deviatoric logarithmic strain norm.

``CANDIDATE_SCOPE="all_admitted"`` includes Pareto and dominated candidates,
with an absolute principal log-strain bound and optional atom-count bound.
No total-norm cutoff, minimum strain, or strain-character sampling is applied.
Other modes can use the global or pair-local Pareto populations, a
controlled high-strain extension drawn from dominated admitted candidates, or
the union of the pair-local front and that extension. The high-strain sampler
is deterministic and balances surface pairs and isotropic/deviatoric strain
character while retaining an explicit atom-count guard.

Construction uses the exact selected occurrence, including dominated candidates.
The periodic bicrystal has two 1.5 Å contact gaps and no external vacuum.
These geometries and energies must not be mixed with legacy vacuum-backed results.

The default calculator is GRACE-1L-OMAT on CPU. Confirm model suitability and
convergence independently before interpreting the calculated energies.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
from collections import defaultdict
from itertools import product
from math import ceil, isfinite
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Iterable, Mapping, Sequence

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator, PercentFormatter

from calm import (
    BuildSettings,
    CalculationError,
    Potential,
    RegistrySettings,
    RelaxSettings,
    StrainPartitionSettings,
    open_project,
)

from calm import ProviderUnavailableError

if __package__:
    from ._low_index_manuscript import (
        PLAN_NAME, WORKFLOW_PREFIX, RESTORE_STUDY, MissingInput, reviewed_checkpoint,
        candidate_data, candidate_rows, energy_summary, global_pareto, load_search, open_study, registry_tables,
        relaxation_table, save_figure, stage_name, strain_table, study_command,
    )
else:
    from _low_index_manuscript import (
        PLAN_NAME, WORKFLOW_PREFIX, RESTORE_STUDY, MissingInput, reviewed_checkpoint,
        candidate_data, candidate_rows, energy_summary, global_pareto, load_search, open_study, registry_tables,
        relaxation_table, save_figure, stage_name, strain_table, study_command,
    )


# -----------------------------------------------------------------------------
# Shared project and candidate identity
# -----------------------------------------------------------------------------

SCRIPT_DIR = Path(__file__).resolve().parent
WORK_DIR = SCRIPT_DIR.parent / "work" / "lif-li2o-low-index-pareto"
PROJECT_DIR = WORK_DIR / "lif-li2o-low-index-grace.calm"
OUTPUT_DIR = WORK_DIR / "outputs-grace-eps020" / "refine-relax"
CHECKPOINT_DIR = OUTPUT_DIR / "checkpoints"

MILLERS = (
    (1, 0, 0),
    (1, 1, 0),
    (1, 1, 1),
)
SEARCH_PREFIX = "lif-li2o-low-index-eps020-v1"

# Supported values: "all_admitted", "global_pareto", "pair_pareto", "high_strain", and
# "pair_pareto_plus_high_strain". The combined scope preserves the original
# pair-Pareto ordering so compatible completed work retains its registry seed.
CANDIDATE_SCOPE = "all_admitted"

# These controls apply to all_admitted; the search must first enumerate this
# strain range. None removes only this script's atom filter, not search bounds.
MAX_PRINCIPAL_LOG_STRAIN = 0.20
MAX_INTERFACE_ATOMS: int | None = 500
PRINCIPAL_STRAIN_ATOL = 1.0e-10

# The high-strain extension samples admitted candidates that are not on their
# pair-local Pareto front. Strain norms are dimensionless (0.03 means 3%).
# Each isotropic-fraction target selects one candidate per surface pair. The
# fraction is ||E_iso||_F^2 / ||E||_F^2, consistent with the orthogonal strain
# decomposition. Start with a conservative atom ceiling for faster turnaround;
# increase it later to admit additional surface pairs and strain characters.
HIGH_STRAIN_MIN_NORM = 0.01
HIGH_STRAIN_MAX_NORM: float | None = None
HIGH_STRAIN_MAX_ATOMS: int | None = 500
HIGH_STRAIN_ISOTROPIC_FRACTION_TARGETS = (0.0, 1.0)

# Optional safety limit applied after deterministic cohort ordering.
# ``None`` processes every candidate in the selected supported scope.
MAX_SELECTED_CANDIDATES: int | None = None

# Set True to write ``selection-plan.csv`` and stop before building or running
# calculators. This is useful because the high-strain extension can contain
# substantially larger and more expensive interfaces.
SELECTION_ONLY = False

# Refresh partial aggregate outputs after this many attempted candidates.
# Set to ``None`` to disable checkpointing. Summary figures are inexpensive and
# are regenerated by default; the potentially large detail grids are optional.
CHECKPOINT_EVERY_N_CANDIDATES: int | None = 25
CHECKPOINT_INCLUDE_DETAIL_FIGURES = False

# An all-candidate campaign can have thousands of panels. Keep the three
# scatter plots by default; use --detail-figures for the two large grids.
INCLUDE_DETAIL_FIGURES = False


# -----------------------------------------------------------------------------
# Calculator and workflow controls
# -----------------------------------------------------------------------------

POTENTIAL_MODEL = "GRACE-1L-OMAT"
POTENTIAL_DEVICE = "cpu"
POTENTIAL_QUIET = True

BUILD_SETTINGS = BuildSettings(
    strain_partition="both",
    alpha=0.5,
    gap=1.5,
    periodic_gap=1.5,
    translation=(0.0, 0.0),
)

STRAIN_PARTITION_SETTINGS = StrainPartitionSettings(
    target_metric="potential_energy_density_eV_per_A2",
    alphas=tuple(index / 20.0 for index in range(21)),
)

REGISTRY_STEPS = 50
REGISTRY_TRANSLATION_STEP = 0.08
REGISTRY_BASE_SEED = 20260901

RELAX_SETTINGS = RelaxSettings(
    fmax=0.03,
    steps=500,
    relax_cell=False,
)

# Refinement failures stop the workflow because later structures would be
# undefined. Relaxation failures are persisted and reported while allowing
# other candidates to continue.
# -----------------------------------------------------------------------------
# Figure configuration
# -----------------------------------------------------------------------------

# Set True for self-contained figures. Set False when a shared legend will be
# added during multipanel assembly.
SHOW_LEGEND = False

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

# Color encodes the LiF orientation; marker shape encodes the Li2O
# orientation, matching the companion geometric-search figures.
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
    """Return the stable search name used by the enumeration script."""

    return (
        f"{SEARCH_PREFIX}-lif-{compact_hkl(miller_a)}"
        f"-li2o-{compact_hkl(miller_b)}"
    )


SEARCH_ORIENTATIONS = {
    search_name(miller_a, miller_b): (miller_a, miller_b)
    for miller_a, miller_b in product(MILLERS, repeat=2)
}


def candidate_uid(row: Mapping[str, Any]) -> str:
    """Return the full authoritative identity used to join workflow stages."""

    return str(row["occurrence_id"])


def candidate_key(row: Mapping[str, Any]) -> str:
    """Return a readable key that is unique across the nine searches."""

    name = str(row["search_name"])
    miller_a, miller_b = SEARCH_ORIENTATIONS[name]
    display_id = str(row.get("candidate_id") or candidate_uid(row)[-8:])
    return (
        f"lif{compact_hkl(miller_a)}-li2o{compact_hkl(miller_b)}-"
        f"{display_id}"
    )


def candidate_sort_key(row: Mapping[str, Any]) -> tuple[Any, ...]:
    """Sort candidates deterministically by size, strain, and identity."""

    return (
        int(row["n_atoms_estimate"]),
        float(row["strain_norm"]),
        str(row.get("search_name") or ""),
        candidate_uid(row),
    )


def max_abs_principal_log_strain(row: Mapping[str, Any]) -> float:
    """Recover the spectral norm from 2D iso/dev Frobenius norms.

    For eigenvalues e1,e2: iso=abs(e1+e2)/sqrt(2),
    dev=abs(e1-e2)/sqrt(2), so max(abs(e1),abs(e2))=(iso+dev)/sqrt(2).
    """

    iso = float(row["isotropic_strain_norm"])
    dev = float(row["deviatoric_strain_norm"])
    if not all(isfinite(value) and value >= 0.0 for value in (iso, dev)):
        raise ValueError("Strain-component norms must be finite and nonnegative.")
    return (iso + dev) / (2.0**0.5)


def registry_seed(row: Mapping[str, Any], index: int) -> int:
    """Keep all-admitted seeds stable when selection size/order changes."""

    if CANDIDATE_SCOPE != "all_admitted":
        return REGISTRY_BASE_SEED + index
    identity = f"{REGISTRY_BASE_SEED}:{row['search_name']}:{candidate_uid(row)}"
    digest = hashlib.sha256(identity.encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") & 0x7FFF_FFFF


def candidate_metadata(row: Mapping[str, Any]) -> dict[str, Any]:
    """Return plotting and provenance metadata for one selected candidate."""

    name = str(row["search_name"])
    miller_a, miller_b = SEARCH_ORIENTATIONS[name]
    return {
        "candidate_key": row.get("candidate_key") or candidate_key(row),
        "candidate_id": str(row.get("candidate_id") or ""),
        "candidate_uid": candidate_uid(row),
        "scientific_id": row["scientific_id"],
        "search_uid": row["search_uid"],
        "search_name": name,
        "lif_surface": f"({compact_hkl(miller_a)})",
        "li2o_surface": f"({compact_hkl(miller_b)})",
        "lif_miller": compact_hkl(miller_a),
        "li2o_miller": compact_hkl(miller_b),
        "analysis_cohort": row.get("analysis_cohort"),
        "n_atoms_estimate": int(row["n_atoms_estimate"]),
        "strain_norm": float(row["strain_norm"]),
        "isotropic_strain_norm": float(row["isotropic_strain_norm"]),
        "deviatoric_strain_norm": float(row["deviatoric_strain_norm"]),
        "max_abs_principal_log_strain": max_abs_principal_log_strain(row),
    }


def add_metadata(
    rows: Iterable[Mapping[str, Any]],
    metadata: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Attach candidate metadata to detached public result rows."""

    return [{**dict(metadata), **dict(row)} for row in rows]


def write_csv(
    path: Path,
    rows: Sequence[Mapping[str, Any]],
    *,
    preferred: Sequence[str] = (),
) -> None:
    """Write heterogeneous public rows with deterministic column ordering."""

    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return

    keys = {str(key) for row in rows for key in row}
    fieldnames = [name for name in preferred if name in keys]
    fieldnames.extend(sorted(keys.difference(fieldnames)))
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(
            stream,
            fieldnames=fieldnames,
            extrasaction="raise",
        )
        writer.writeheader()
        writer.writerows(dict(row) for row in rows)


def pair_pareto_rows(project: Any, searches) -> list[dict[str, Any]]:
    """Return the deterministically ordered union of pair-local fronts."""

    rows: list[dict[str, Any]] = []
    for name, search in searches.items():
        rows.extend(candidate_rows(project, name, search, search.pareto, detailed=False))
    rows.sort(key=candidate_sort_key)
    return rows


def isotropic_strain_fraction(row: Mapping[str, Any]) -> float:
    """Return the squared isotropic contribution to the total strain norm."""

    total = float(row["strain_norm"])
    isotropic = float(row["isotropic_strain_norm"])
    if total <= 0.0:
        return 0.0
    fraction = (isotropic / total) ** 2
    return min(1.0, max(0.0, fraction))


def high_strain_rows(
    project: Any,
    *,
    excluded_uids: set[str],
    searches,
) -> list[dict[str, Any]]:
    """Select a deterministic, strain-character-balanced extension cohort."""

    if HIGH_STRAIN_MIN_NORM < 0.0:
        raise ValueError("HIGH_STRAIN_MIN_NORM must be non-negative.")
    if (
        HIGH_STRAIN_MAX_NORM is not None
        and HIGH_STRAIN_MAX_NORM < HIGH_STRAIN_MIN_NORM
    ):
        raise ValueError(
            "HIGH_STRAIN_MAX_NORM must be at least HIGH_STRAIN_MIN_NORM."
        )
    if HIGH_STRAIN_MAX_ATOMS is not None and HIGH_STRAIN_MAX_ATOMS <= 0:
        raise ValueError("HIGH_STRAIN_MAX_ATOMS must be positive or None.")
    targets = tuple(float(value) for value in HIGH_STRAIN_ISOTROPIC_FRACTION_TARGETS)
    if not targets or any(value < 0.0 or value > 1.0 for value in targets):
        raise ValueError(
            "HIGH_STRAIN_ISOTROPIC_FRACTION_TARGETS must contain values in [0, 1]."
        )

    selected: list[dict[str, Any]] = []
    for name, search in searches.items():
        admitted = candidate_rows(project, name, search, detailed=False)
        eligible = []
        for row in admitted:
            uid = candidate_uid(row)
            strain = float(row["strain_norm"])
            n_atoms = int(row["n_atoms_estimate"])
            if uid in excluded_uids or strain < HIGH_STRAIN_MIN_NORM:
                continue
            if HIGH_STRAIN_MAX_NORM is not None and strain > HIGH_STRAIN_MAX_NORM:
                continue
            if HIGH_STRAIN_MAX_ATOMS is not None and n_atoms > HIGH_STRAIN_MAX_ATOMS:
                continue
            eligible.append(row)

        chosen_uids: set[str] = set()
        for target in targets:
            available = [
                row for row in eligible if candidate_uid(row) not in chosen_uids
            ]
            if not available:
                break
            chosen = min(
                available,
                key=lambda row: (
                    abs(isotropic_strain_fraction(row) - target),
                    -float(row["strain_norm"]),
                    int(row["n_atoms_estimate"]),
                    candidate_uid(row),
                ),
            )
            chosen = {**chosen, "analysis_cohort": "high_strain_extension"}
            selected.append(chosen)
            chosen_uids.add(candidate_uid(chosen))

        print(
            f"High-strain extension for {name}: selected "
            f"{len(chosen_uids)} of {len(eligible)} eligible candidates."
        )

    selected.sort(key=candidate_sort_key)
    return selected


def all_admitted_rows(project: Any, searches) -> list[dict[str, Any]]:
    """Select every retained unique candidate within explicit scalar bounds."""

    if not isfinite(MAX_PRINCIPAL_LOG_STRAIN) or MAX_PRINCIPAL_LOG_STRAIN < 0.0:
        raise ValueError("MAX_PRINCIPAL_LOG_STRAIN must be finite and nonnegative.")
    if MAX_INTERFACE_ATOMS is not None and MAX_INTERFACE_ATOMS <= 0:
        raise ValueError("MAX_INTERFACE_ATOMS must be positive or None.")

    rows: list[dict[str, Any]] = []
    for name, search in searches.items():
        admitted = candidate_rows(project, name, search, detailed=False)
        selected = []
        for row in admitted:
            if max_abs_principal_log_strain(row) > (
                MAX_PRINCIPAL_LOG_STRAIN + PRINCIPAL_STRAIN_ATOL
            ):
                continue
            if (
                MAX_INTERFACE_ATOMS is not None
                and int(row["n_atoms_estimate"]) > MAX_INTERFACE_ATOMS
            ):
                continue
            selected.append({**dict(row), "analysis_cohort": "all_admitted"})
        rows.extend(selected)
        print(f"All admitted for {name}: selected {len(selected)} of {len(admitted)}.")
    rows.sort(key=candidate_sort_key)
    return rows


def select_candidate_rows(project: Any, searches) -> list[dict[str, Any]]:
    """Select all admitted candidates or an explicitly requested subset."""

    pair_rows: list[dict[str, Any]] | None = None
    if CANDIDATE_SCOPE == "all_admitted":
        rows = all_admitted_rows(project, searches)
    elif CANDIDATE_SCOPE == "global_pareto":
        population = [row for name, search in searches.items()
                      for row in candidate_rows(project, name, search, detailed=False)]
        rows = [
            {
                **dict(row),
                "analysis_cohort": "global_pareto",
            }
            for row in global_pareto(population, searches)
        ]
        rows.sort(key=candidate_sort_key)
    elif CANDIDATE_SCOPE == "pair_pareto":
        rows = [
            {**row, "analysis_cohort": "pair_pareto"}
            for row in pair_pareto_rows(project, searches)
        ]
    elif CANDIDATE_SCOPE in {
        "high_strain",
        "pair_pareto_plus_high_strain",
    }:
        pair_rows = pair_pareto_rows(project, searches)
        excluded = {candidate_uid(row) for row in pair_rows}
        extension = high_strain_rows(project, excluded_uids=excluded, searches=searches)
        if CANDIDATE_SCOPE == "high_strain":
            rows = extension
        else:
            baseline = [
                {**row, "analysis_cohort": "pair_pareto"}
                for row in pair_rows
            ]
            # Keep the baseline first so its historical index-based registry
            # seeds remain unchanged when the extension is enabled.
            rows = baseline + extension
    else:
        raise ValueError(
            "CANDIDATE_SCOPE must be 'all_admitted', 'global_pareto', 'pair_pareto', "
            "'high_strain', or 'pair_pareto_plus_high_strain'."
        )

    if not rows:
        raise RuntimeError(
            f"No candidates were found for CANDIDATE_SCOPE={CANDIDATE_SCOPE!r}."
        )

    required = (
        "search_name",
        "n_atoms_estimate",
        "strain_norm",
        "isotropic_strain_norm",
        "deviatoric_strain_norm",
    )
    incomplete = [
        row.get("candidate_id") or candidate_uid(row)
        for row in rows
        if any(row.get(field) is None for field in required)
    ]
    if incomplete:
        raise RuntimeError(
            "Selected candidates lack required public metrics: "
            + ", ".join(map(str, incomplete[:8]))
        )

    if MAX_SELECTED_CANDIDATES is not None:
        if MAX_SELECTED_CANDIDATES <= 0:
            raise ValueError("MAX_SELECTED_CANDIDATES must be positive or None.")
        rows = rows[:MAX_SELECTED_CANDIDATES]
    return rows


def registry_controls(row, index):
    return RegistrySettings(steps=REGISTRY_STEPS, translation_step=REGISTRY_TRANSLATION_STEP,
                            seed=registry_seed(row, index))


def review_stages(project, positions, controls, reason):
    """Check every saved predecessor before starting any new evaluation."""
    for position in positions:
        stages = position["stages"]
        source = stages["built"].get("result")
        for stage, operation, settings in (
            ("strain", "scan_strain_partition", StrainPartitionSettings(**controls["scan"])),
            ("registry", "search_registry", RegistrySettings(**position["registry"])),
            ("relaxation", "relax_interface", RelaxSettings(**position.get("relaxation", controls["relaxation"]))),
            ("terminal-energy", "evaluate_energy", None),
        ):
            ref = stages[stage]
            if not ref["content_id"]:
                break
            reviewed_checkpoint(project, source, name=ref["name"], operation=operation,
                                settings=settings, reason=reason)
            if stage in ("strain", "registry"):
                source = ref["result"].require_best_interface()
            elif stage == "relaxation":
                source = ref["result"].require_converged()


def completed_stage(project, ref, source, operation, settings=None):
    if "result" in ref:
        return ref["result"]
    return project.calculate(source, operation=operation, settings=settings, name=ref["name"], reuse=True)


def write_refinement_tables(directory, strain_rows, registry_row, trace_rows, strain, registry):
    write_csv(directory / "strain_partition_results.csv", strain_rows)
    write_csv(directory / "registry_search_results.csv", [registry_row])
    write_csv(directory / "registry_search_trace.csv", trace_rows)
    for stem, interface in (("strain_partitioned", strain.best_interface), ("registry_refined", registry.best_interface)):
        row = interface.to_dict()
        write_csv(directory / f"{stem}_interfaces.csv", [{**row, "uid_full": interface.scientific_id}])
        write_csv(directory / f"{stem}_interface_strain.csv", [{
            "uid_full": interface.scientific_id, "alpha": interface.alpha, **row["strain_state"],
        }])


def _relax_and_evaluate(project, selected, stages, settings):
    """Keep a stopped attempt visible until a successor is approved."""
    relax, terminal = stages["relaxation"], stages["terminal-energy"]
    relax_name, energy_name = relax["name"], terminal["name"]
    prior = relax["last_attempt"]

    def failed(reason):
        return {
            "target_uid_full": selected.scientific_id, "status": "failed", "converged": None,
            "terminal_energy_status": "not_attempted", "failure_stage": "relaxation", "failure": reason,
        }

    if not relax["content_id"] and prior:
        if not prior["saved_name"]:
            return failed(prior["termination_reason"])
        relax_name = prior["saved_name"]
        relaxation = project.load(relax_name)
    else:
        try:
            relaxation = completed_stage(project, relax, selected, "relax_interface", settings)
        except CalculationError as exc:
            return failed(str(exc))
        if not relaxation.converged:
            relax_name = next(entry["saved_name"] for entry in reversed(project.history(relaxation))
                              if entry.get("requested_name") == relax_name)
    uid = project.lineage(relax_name).root_content_id
    table = relaxation_table(uid, relax_name, relaxation)
    if not relaxation.converged:
        return {
            **table, "terminal_energy_status": "not_attempted", "failure_stage": "relaxation",
            "failure": relaxation.termination_reason,
        }
    try:
        energy = completed_stage(project, terminal, relaxation.require_converged(), "evaluate_energy")
    except CalculationError as exc:
        return {
            **table, "terminal_energy_status": "failed", "failure_stage": "terminal_energy", "failure": str(exc),
        }
    return {
        **relaxation_table(uid, relax_name, relaxation, energy_name, energy,
                           project.lineage(energy_name).root_content_id),
        "terminal_energy_status": energy.status,
    }


def run_candidate_followups(project, selected_rows, positions, controls):
    """Run only missing stages of the reviewed positions."""
    selected_output = [
        {**dict(candidate), **candidate_metadata(candidate)}
        for candidate in selected_rows
    ]
    strain_points: list[dict[str, Any]] = []
    registry_results: list[dict[str, Any]] = []
    registry_trace: list[dict[str, Any]] = []
    unrelaxed_results: list[dict[str, Any]] = []
    relaxation_results: list[dict[str, Any]] = []
    summary_rows: list[dict[str, Any]] = []
    failure_rows: list[dict[str, Any]] = []

    def snapshot() -> dict[str, list[dict[str, Any]]]:
        """Return the accumulated rows without querying mutable project state."""

        return {
            "selected_candidates": selected_output,
            "strain_points": strain_points,
            "registry_results": registry_results,
            "registry_trace": registry_trace,
            "unrelaxed_results": unrelaxed_results,
            "relaxation_results": relaxation_results,
            "summary": summary_rows,
            "failures": failure_rows,
        }

    checkpoint_results(
        snapshot(),
        completed=0,
        total=len(selected_rows),
        state="starting",
        force=True,
    )

    for index, candidate in enumerate(selected_rows):
        metadata = dict(candidate_metadata(candidate), position=index)
        key = str(metadata["candidate_key"])
        candidate_dir = OUTPUT_DIR / "candidates" / key
        candidate_dir.mkdir(parents=True, exist_ok=True)

        print(
            f"\n[{index + 1}/{len(selected_rows)}] Refining and relaxing {key}"
        )
        position = positions[index]
        stages = position["stages"]
        built = stages["built"].get("result")
        if built is None:
            built = position["candidate"].build(settings=BuildSettings(**controls["build"]))
            project.save(built, name=stages["built"]["name"])
        strain_name, registry_name = stages["strain"]["name"], stages["registry"]["name"]
        strain = completed_stage(project, stages["strain"], built, "scan_strain_partition",
                                 StrainPartitionSettings(**controls["scan"]))
        if strain.status != "completed" or strain.best_interface is None:
            raise RuntimeError(f"Incomplete strain scan for {key}: {strain.status}")
        registry = completed_stage(project, stages["registry"], strain.require_best_interface(), "search_registry",
                                   RegistrySettings(**position["registry"]))
        if registry.status != "completed" or registry.best_interface is None:
            raise RuntimeError(f"Incomplete registry search for {key}: {registry.status}")
        selected = registry.best_interface
        strain_rows = strain_table(project.lineage(strain_name).root_content_id, strain_name, strain)
        registry_row, trace_rows = registry_tables(project.lineage(registry_name).root_content_id, registry_name, registry)
        write_refinement_tables(candidate_dir, strain_rows, registry_row, trace_rows, strain, registry)
        strain_points.extend(add_metadata(strain_rows, metadata))
        registry_results.extend(add_metadata([registry_row], metadata))
        registry_trace.extend(add_metadata(trace_rows, metadata))

        density = registry_row["score"]
        area = selected.area_A2
        initial = registry.best_point.total_energy_eV
        if not (area > 0 and isfinite(initial)):
            raise RuntimeError(f"Invalid registry energy or area for {key}.")
        target = {
            **metadata, "n_atoms": selected.n_atoms, "selected_alpha": strain.best_point.alpha,
            "registry_seed": registry.requested_seed, "registry_effective_seed": registry.effective_seed,
            "registry_shift_frac_a": registry.best_translation,
            "registry_interface_uid": selected.scientific_id,
            "registry_snapshot_name": registry_name, "registry_snapshot_uid": registry_row["registry_snapshot_uid"],
            "strain_snapshot_name": strain_name, "strain_snapshot_uid": strain_rows[0]["strain_snapshot_uid"],
            "unrelaxed_energy_eV": initial,
            "unrelaxed_energy_density_eV_per_A2": density, "interface_area_A2": area,
        }
        unrelaxed_results.append({**target, "objective": registry.objective,
                                  "objective_units": registry_row["objective_units"],
                                  "area_A2": area, "energy_eV": initial,
                                  "energy_source": "registry_selected_objective_times_area"})
        settings = RelaxSettings(**position.get("relaxation", controls["relaxation"]))
        relaxed_row = _relax_and_evaluate(project, selected, stages, settings)
        relaxation_results.append({**metadata, **relaxed_row})
        if relaxed_row["terminal_energy_status"] == "completed":
            summary_rows.append(energy_summary(target, relaxed_row))
        else:
            failure_rows.append({**target, **relaxed_row, "unrelaxed_energy_ok": True,
                                 "relaxation_converged": relaxed_row["converged"]})
            if relaxed_row["failure_stage"] == "terminal_energy":
                reason = "Terminal energy failed after relaxation converged"
            elif relaxed_row["status"] == "nonconverged":
                reason = "Relaxation did not converge. Review project.revise_refinement() before retrying"
            else:
                reason = "Relaxation failed"
            print(f"WARNING: {key}. {reason}. Skipping energy comparison.")

        checkpoint_results(
            snapshot(),
            completed=index + 1,
            total=len(selected_rows),
            state="running",
        )

    return snapshot()


def figure_size(*, show_legend: bool = SHOW_LEGEND) -> tuple[float, float]:
    """Return a canvas size that preserves the requested axes geometry."""

    axes_width = FIGURE_WIDTH_IN - LEFT_MARGIN_IN - RIGHT_MARGIN_IN
    if axes_width <= 0.0 or AXES_WIDTH_TO_HEIGHT <= 0.0:
        raise ValueError("Invalid figure width, margins, or axes aspect ratio.")
    axes_height = axes_width / AXES_WIDTH_TO_HEIGHT
    legend_height = LEGEND_BAND_HEIGHT_IN if show_legend else 0.0
    return (
        FIGURE_WIDTH_IN,
        BOTTOM_MARGIN_IN + axes_height + legend_height + TOP_MARGIN_IN,
    )


def configure_panel_layout(fig: Any, ax: Any) -> None:
    """Apply inch-based margins without changing the axes-box aspect ratio."""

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
    """Apply the shared restrained publication style."""

    ax.set_axisbelow(True)
    ax.grid(axis=grid_axis, color="0.90", linewidth=0.6)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_linewidth(0.8)
    ax.spines["bottom"].set_linewidth(0.8)
    ax.tick_params(
        direction="out",
        width=0.8,
        labelsize=TICK_LABEL_FONT_SIZE,
    )


def orientation_legend_handles() -> list[Line2D]:
    """Return the factorized color and marker legend used across figures."""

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


def add_orientation_legend(fig: Any) -> None:
    """Add the shared legend without changing the plotting-box dimensions."""

    if not SHOW_LEGEND:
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
    """Return spreadsheet-style panel labels: a, ..., z, aa, ab, ...."""

    if index < 0:
        raise ValueError("Panel index must be non-negative.")
    label = ""
    value = index + 1
    while value:
        value, remainder = divmod(value - 1, 26)
        label = chr(97 + remainder) + label
    return label


def detail_title(metadata: Mapping[str, Any], index: int) -> str:
    """Return a compact small-multiple title."""

    return (
        f"{panel_label(index)}) {metadata['candidate_id']}  "
        f"LiF{metadata['lif_surface']}/Li$_2$O{metadata['li2o_surface']}  "
        f"$N={metadata['n_atoms_estimate']}$"
    )


def detail_figure(
    n_panels: int,
    *,
    legend_height: float = 0.0,
) -> tuple[Any, list[Any]]:
    """Create a two-column small-multiple figure with 5:4 axes boxes."""

    ncols = min(DETAIL_NCOLS, max(1, n_panels))
    nrows = ceil(n_panels / ncols)
    height = 0.85 + nrows * DETAIL_PANEL_HEIGHT_IN + legend_height
    fig, axes_array = plt.subplots(
        nrows,
        ncols,
        figsize=(DETAIL_FIGURE_WIDTH_IN, height),
        squeeze=False,
    )
    axes = list(axes_array.flat)
    top = 1.0 - (0.20 + legend_height) / height
    fig.subplots_adjust(
        left=0.105,
        right=0.985,
        bottom=0.075,
        top=top,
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
    *,
    output_dir: Path = OUTPUT_DIR,
) -> None:
    """Plot strain-partition energy above each candidate-specific minimum."""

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
        miller_a, miller_b = SEARCH_ORIENTATIONS[str(metadata["search_name"])]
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
        selected = [
            position
            for position, row in enumerate(points)
            if row.get("is_selected") is True
        ]
        for position in selected:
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
    *,
    output_dir: Path = OUTPUT_DIR,
) -> None:
    """Plot current and best-so-far Monte Carlo registry energy traces."""

    grouped: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row["candidate_key"])].append(row)
    keys = [key for key in order if grouped.get(key)]
    if not keys:
        return

    legend_height = 0.35 if SHOW_LEGEND else 0.0
    fig, axes = detail_figure(len(keys), legend_height=legend_height)
    for index, key in enumerate(keys):
        ax = axes[index]
        metadata = metadata_by_key[key]
        miller_a, _ = SEARCH_ORIENTATIONS[str(metadata["search_name"])]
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
        ax.plot(
            steps,
            current,
            color="0.65",
            linewidth=0.8,
            alpha=0.75,
        )
        ax.plot(
            steps,
            best,
            color=LIF_COLORS[miller_a],
            linewidth=1.5,
        )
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
    fig.supxlabel(
        "Monte Carlo step",
        fontsize=AXIS_LABEL_FONT_SIZE,
        y=0.015,
    )
    fig.supylabel(
        r"Energy above best (meV $\mathrm{\AA}^{-2}$)",
        fontsize=AXIS_LABEL_FONT_SIZE,
        x=0.018,
    )
    if SHOW_LEGEND:
        fig.legend(
            handles=[
                Line2D([], [], color="0.65", linewidth=1.0, label="Current"),
                Line2D(
                    [],
                    [],
                    color="black",
                    linewidth=1.5,
                    label="Best so far",
                ),
            ],
            loc="upper center",
            ncol=2,
            frameon=False,
            fontsize=LEGEND_FONT_SIZE,
        )
    save_figure(fig, output_dir, "registry-monte-carlo-energy-trace")


def y_limits_with_zero(values: Sequence[float]) -> tuple[float, float]:
    """Return padded limits that retain the physically meaningful zero line."""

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
    output_dir: Path = OUTPUT_DIR,
) -> None:
    """Plot relaxation energy per atom against one candidate strain metric."""

    if not rows:
        return
    fig, ax = plt.subplots(figsize=figure_size())
    grouped: dict[str, list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[str(row["search_name"])].append(row)
    for name, group in grouped.items():
        miller_a, miller_b = SEARCH_ORIENTATIONS[name]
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
    add_orientation_legend(fig)
    save_figure(fig, output_dir, stem)


def write_aggregate_outputs(
    results: Mapping[str, list[dict[str, Any]]],
    *,
    output_dir: Path = OUTPUT_DIR,
) -> None:
    """Write the combined tabular evidence used by every figure."""

    preferred_identity = (
        "candidate_key",
        "candidate_id",
        "candidate_uid",
        "scientific_id",
        "search_name",
        "lif_surface",
        "li2o_surface",
        "analysis_cohort",
        "n_atoms_estimate",
    )
    write_csv(
        output_dir / "selected-candidates.csv",
        results["selected_candidates"],
        preferred=preferred_identity,
    )
    write_csv(
        output_dir / "strain-partition-points.csv",
        results["strain_points"],
        preferred=(*preferred_identity, "alpha", "is_selected"),
    )
    write_csv(
        output_dir / "registry-search-results.csv",
        results["registry_results"],
        preferred=preferred_identity,
    )
    write_csv(
        output_dir / "registry-search-trace.csv",
        results["registry_trace"],
        preferred=(*preferred_identity, "step"),
    )
    write_csv(
        output_dir / "unrelaxed-energy-results.csv",
        results["unrelaxed_results"],
        preferred=(
            *preferred_identity,
            "registry_interface_uid",
            "unrelaxed_energy_density_eV_per_A2",
            "area_A2",
            "energy_eV",
            "energy_source",
        ),
    )
    write_csv(
        output_dir / "relaxation-results.csv",
        results["relaxation_results"],
        preferred=preferred_identity,
    )
    write_csv(
        output_dir / "relaxation-energy-summary.csv",
        results["summary"],
        preferred=(
            *preferred_identity,
            "n_atoms",
            "strain_norm",
            "isotropic_strain_norm",
            "deviatoric_strain_norm",
            "unrelaxed_energy_source",
            "unrelaxed_energy_density_eV_per_A2",
            "interface_area_A2",
            "unrelaxed_energy_eV",
            "relaxed_energy_eV",
            "relaxation_energy_eV",
            "relaxation_energy_eV_per_atom",
        ),
    )
    write_csv(
        output_dir / "incomplete-candidates.csv",
        results["failures"],
        preferred=preferred_identity,
    )


def make_summary_figures(
    results: Mapping[str, list[dict[str, Any]]],
    *,
    output_dir: Path = OUTPUT_DIR,
) -> None:
    """Create the three relaxation-versus-strain summary figures."""

    summary = results["summary"]
    plot_relaxation_summary(
        summary,
        x_key="strain_norm",
        x_label=r"Logarithmic strain norm, $\|\mathbf{E}\|_\mathrm{F}$ (%)",
        stem="relaxation-energy-vs-log-strain",
        output_dir=output_dir,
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
    )


def make_figures(
    results: Mapping[str, list[dict[str, Any]]],
    *,
    output_dir: Path = OUTPUT_DIR,
) -> None:
    """Create summary figures, with optional per-candidate detail grids."""

    if not INCLUDE_DETAIL_FIGURES:
        make_summary_figures(results, output_dir=output_dir)
        return

    metadata_rows = [
        candidate_metadata(row) for row in results["selected_candidates"]
    ]
    metadata_by_key = {
        str(row["candidate_key"]): row for row in metadata_rows
    }
    order = [str(row["candidate_key"]) for row in metadata_rows]

    plot_strain_partition_grid(
        results["strain_points"],
        metadata_by_key,
        order,
        output_dir=output_dir,
    )
    plot_registry_trace_grid(
        results["registry_trace"],
        metadata_by_key,
        order,
        output_dir=output_dir,
    )
    make_summary_figures(results, output_dir=output_dir)


def checkpoint_results(
    results: Mapping[str, list[dict[str, Any]]],
    *,
    completed: int,
    total: int,
    state: str,
    force: bool = False,
) -> None:
    """Refresh partial tables and plots after a configurable work interval."""

    interval = CHECKPOINT_EVERY_N_CANDIDATES
    if interval is None:
        return
    if interval <= 0:
        raise ValueError("CHECKPOINT_EVERY_N_CANDIDATES must be positive or None.")
    if not force and completed < total and completed % interval != 0:
        return

    # A previous run's status ceases to describe the files as soon as we
    # start replacing them. Publish a fresh marker only after every write.
    marker = CHECKPOINT_DIR / "checkpoint-status.csv"
    marker.unlink(missing_ok=True)
    write_aggregate_outputs(results, output_dir=CHECKPOINT_DIR)
    if CHECKPOINT_INCLUDE_DETAIL_FIGURES and INCLUDE_DETAIL_FIGURES:
        make_figures(results, output_dir=CHECKPOINT_DIR)
    else:
        make_summary_figures(results, output_dir=CHECKPOINT_DIR)
    status = {
        "state": state,
        "completed_candidates": completed,
        "total_candidates": total,
        "successful_relaxations": sum(1 for row in results["relaxation_results"] if row["converged"]),
        "complete_relaxation_pairs": len(results["summary"]),
        "incomplete_candidates": len(results["failures"]),
    }
    with TemporaryDirectory(dir=CHECKPOINT_DIR) as scratch:
        pending = Path(scratch) / marker.name
        write_csv(pending, [status], preferred=tuple(status))
        pending.replace(marker)
    print(
        "[checkpoint] "
        f"{completed}/{total} attempted; "
        f"{len(results['summary'])} relaxation pairs -> {CHECKPOINT_DIR}"
    )


def main() -> None:
    global INCLUDE_DETAIL_FIGURES
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", default=PLAN_NAME, help="Name of an approved plan or successor.")
    parser.add_argument("--accept-unverified", metavar="REASON", help="Record an independent provider review.")
    review = parser.add_mutually_exclusive_group()
    review.add_argument("--save-plan", action="store_true",
                        help="Save the reviewed selection and settings without starting calculations.")
    review.add_argument(
        "--selection-only", action="store_true",
        help="Write selection-plan.csv and stop before calculator setup or building.",
    )
    parser.add_argument(
        "--detail-figures", action="store_true",
        help="Also create the potentially large alpha and registry detail grids.",
    )
    args = parser.parse_args()
    INCLUDE_DETAIL_FIGURES = INCLUDE_DETAIL_FIGURES or args.detail_figures
    selection_only = (SELECTION_ONLY or args.selection_only) and not args.save_plan
    opener = open_study if selection_only else open_project_for_refinement
    with opener(PROJECT_DIR) as project:
        if not (selection_only or args.save_plan or args.plan in project.names()):
            raise SystemExit("Review the selection and save the plan before starting. Run\n"
                             "python 02_refine_and_relax.py --selection-only\n"
                             "python 02_refine_and_relax.py --save-plan")
        run(project, selection_only=selection_only, save_plan=args.save_plan,
            plan_name=args.plan, accept_unverified=args.accept_unverified)


def open_project_for_refinement(path):
    try:
        return open_project(path, create=False)
    except FileNotFoundError as exc:
        raise MissingInput(f"{exc}\n{RESTORE_STUDY}") from exc


def run(project, potential=None, *, selection_only=False, save_plan=False, plan_name=PLAN_NAME,
        accept_unverified=None):
    names = set(project.names())
    if plan_name != PLAN_NAME:
        if selection_only or save_plan or plan_name not in names:
            raise ValueError("Use --plan with an already saved successor.")
        plan = project.load(plan_name)
        positions = project.progress(plan, include_results=True)["rows"]
        selected_rows = []
        for row in positions:
            item, = candidate_data(row["search_name"], row["search_uid"], [row["candidate"]])
            key = row["label"].removeprefix(WORKFLOW_PREFIX + "-")
            if not key or Path(key).name != key or key == "..":
                raise ValueError("Use a single directory name for each research label.")
            selected_rows.append(dict(item, candidate_key=key))
    else:
        searches = {name: load_search(project, name, names=names) for name in SEARCH_ORIENTATIONS}
        selected_rows = select_candidate_rows(project, searches)
        plan = project.plan_refinement(
            [(row["search_name"], candidate_uid(row)) for row in selected_rows],
            labels=[stage_name(candidate_key(row), "")[:-1] for row in selected_rows],
            build=BUILD_SETTINGS, scan=STRAIN_PARTITION_SETTINGS, relaxation=RELAX_SETTINGS,
            registry=[registry_controls(row, i) for i, row in enumerate(selected_rows)],
        )
        if PLAN_NAME in names and project.load(PLAN_NAME) != plan:
            raise RuntimeError("The saved refinement plan differs. Restore the reviewed selection and settings.")
        positions = project.progress(plan, include_results=True)["rows"]
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    controls = plan.settings
    selection_plan = [{**row, **candidate_metadata(row), **position, **controls}
                      for row, position in zip(selected_rows, plan.to_rows(), strict=True)]
    preview = OUTPUT_DIR / "selection-plan.csv"
    if save_plan:
        with TemporaryDirectory(dir=OUTPUT_DIR) as scratch:
            requested = Path(scratch) / preview.name
            write_csv(requested, selection_plan)
            if not preview.is_file() or preview.read_bytes() != requested.read_bytes():
                raise SystemExit("Review the current settings with python 02_refine_and_relax.py --selection-only")
        project.save(plan, name=PLAN_NAME)
        print(f"Saved {len(selected_rows)} positions. Run python 02_refine_and_relax.py to start.")
        return None
    print(f"Refinement plan {plan_name!r} contains {len(selected_rows)} positions.")
    if selection_only:
        write_csv(preview, selection_plan)
        print(f"Selection preview saved to {OUTPUT_DIR / 'selection-plan.csv'}")
        print("Review the positions and settings, then save the plan before starting GRACE.")
        print("python 02_refine_and_relax.py --save-plan")
        print("python 02_refine_and_relax.py")
        return None
    if potential is None:
        potential = Potential.grace(POTENTIAL_MODEL, device=POTENTIAL_DEVICE, quiet=POTENTIAL_QUIET)
    potential.validate()
    if potential.identity() != project.potential.identity():
        raise RuntimeError("The calculator differs from the study potential.")
    if plan_name not in names:
        project.save(plan, name=plan_name)
    review_stages(project, positions, controls, accept_unverified)
    results = run_candidate_followups(project, selected_rows, positions, controls)
    write_aggregate_outputs(results, output_dir=OUTPUT_DIR)
    make_figures(results, output_dir=OUTPUT_DIR)
    checkpoint_results(results, completed=len(selected_rows), total=len(selected_rows), state="complete", force=True)
    print(f"Complete relaxation-energy pairs: {len(results['summary'])}; incomplete: {len(results['failures'])}")
    return results


if __name__ == "__main__":
    try:
        study_command(main)
    except ProviderUnavailableError as exc:
        raise SystemExit(
            f'{exc}\nInstall GRACE with python -m pip install "../..[grace]" or run '
            'python 02_refine_and_relax.py --selection-only'
        ) from None
