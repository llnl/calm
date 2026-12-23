"""Candidate tables and population selection shared by the manuscript scripts."""

import csv
import re
from math import isclose, sqrt
from pathlib import Path
from tempfile import NamedTemporaryFile

from calm import InterfaceSearchResult, UnsupportedOperationError, open_project

WORKFLOW_PREFIX = "lif-li2o-refine-relax-eps020-all-periodic-v2"
PLAN_NAME = f"{WORKFLOW_PREFIX}-plan"
REGISTRY_ENERGY_OBJECTIVE = "unrelaxed_total_energy_density_eV_per_A2"
REGISTRY_ENERGY_UNITS = "eV_per_A2"


# Set to True when vector files are also needed for manuscript assembly.
SAVE_PDF = False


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


def save_figure(fig, output_dir: Path, stem: str) -> None:
    """Keep the panel dimensions and replace each completed figure atomically."""
    from matplotlib import pyplot as plt

    try:
        output_dir.mkdir(parents=True, exist_ok=True)
        for suffix in ((".png", ".pdf") if SAVE_PDF else (".png",)):
            target = output_dir / f"{stem}{suffix}"
            # A concurrent reader should never see a half-written progress plot.
            with NamedTemporaryFile(dir=output_dir, suffix=suffix, delete=False) as stream:
                temporary = Path(stream.name)
            try:
                fig.savefig(temporary, dpi=300)
                temporary.replace(target)
            finally:
                temporary.unlink(missing_ok=True)
    finally:
        plt.close(fig)


class MissingStudy(RuntimeError):
    """A required output of the low-index search is absent."""


class MissingInput(FileNotFoundError):
    """A missing script input with its own recovery instructions."""


RESTORE_STUDY = (
    "Restore the matching study or, in a fresh copy with GRACE, run "
    "python 01_search_lif_li2o.py"
)


def open_study(path):
    """Only a missing database at open time calls for the producer."""
    try:
        return open_project(path, read_only=True)
    except FileNotFoundError as exc:
        if (Path(path).expanduser() / "calm.sqlite").exists():
            raise
        raise MissingInput(f"{exc}\n{RESTORE_STUDY}") from exc


def study_command(main):
    """Give command-line readers a recovery path without creating a project."""
    try:
        return main()
    except MissingStudy as exc:
        raise SystemExit(f"{exc}\n{RESTORE_STUDY}") from None
    except MissingInput as exc:
        raise SystemExit(str(exc)) from None


def reviewed_checkpoint(project, source, *, name, operation, settings, reason):
    """Accept a known gap only after the scientist records a review reason."""
    request = dict(name=name, operation=operation, settings=settings)
    check = project.check_reuse(source, **request)
    if check["decision"] == "verified":
        return
    if check["decision"] == "unverifiable" and reason:
        project.calculate(source, **request, reuse=True, accept_unverified=reason)
        return
    hint = (" Review the provider independently and supply a reason with --accept-unverified."
            if check["decision"] == "unverifiable" else " Use a separate study or restore the original inputs.")
    raise RuntimeError(f"{name}: {check['decision']}. {check['reason']}.{hint}")


def stage_name(key, stage):
    return f"{WORKFLOW_PREFIX}-{key}-{stage}"


def load_search(project, name, *, names=None):
    if name not in (project.names() if names is None else names):
        raise MissingStudy(f"Named search snapshot {name!r} is missing.")
    search = project.load(name)
    require_full_population(search, name)
    return search


def require_full_population(search, name):
    if not isinstance(search, InterfaceSearchResult):
        raise RuntimeError(f"Snapshot {name!r} is not an interface search.")
    try:
        search.require_complete()
    except UnsupportedOperationError as error:
        raise RuntimeError(f"Search {name!r} retained {search.n_retained} of {search.n_admitted}. {error}") from error


def candidate_rows(project, name, *, details=None):
    """Project one search in original rank order, keeping display labels separate."""
    query = project.candidates(search=name, occurrences=True).order_by("rank")
    rows = query.to_rows()
    for row in rows:
        occurrence = row["occurrence_id"]
        row.update(search_name=name, candidate_uid=occurrence, candidate_label=occurrence[-16:],
                   candidate_snapshot_uid=row["content_id"])
    if details is not None:
        for row, candidate in zip(rows, details, strict=True):
            if row["occurrence_id"] != candidate.occurrence_id:
                raise ValueError(f"Candidate order differs from {name}.")
            row.update(candidate.to_dict())
    return rows


def compact_hkl(miller: tuple[int, int, int]) -> str:
    """Return a compact Miller label such as ``100`` or ``111``."""

    return "".join(str(value) for value in miller)


def candidate_metadata(row, orientations):
    """Return plotting and provenance metadata for one selected candidate."""

    name = str(row["search_name"])
    miller_a, miller_b = orientations
    return {
        "candidate_key": row["candidate_key"],
        "candidate_label": row["candidate_label"],
        "candidate_uid": row["occurrence_id"],
        "candidate_snapshot_uid": row["candidate_snapshot_uid"],
        "scientific_id": row["scientific_id"],
        "search_uid": row["search_uid"],
        "search_name": name,
        "lif_surface": f"({compact_hkl(miller_a)})",
        "li2o_surface": f"({compact_hkl(miller_b)})",
        "lif_miller": compact_hkl(miller_a),
        "li2o_miller": compact_hkl(miller_b),
        "analysis_cohort": row.get("analysis_cohort"),
        **{k: row[k] for k in ("pooled_pareto", "pooled_rank", "pooled_population_size", "max_k_b") if k in row},
        "n_atoms_estimate": int(row["n_atoms_estimate"]),
        "strain_norm": float(row["strain_norm"]),
        "isotropic_strain_norm": float(row["isotropic_strain_norm"]),
        "deviatoric_strain_norm": float(row["deviatoric_strain_norm"]),
        "max_abs_principal_log_strain": row["max_principal_strain"],
    }


def position_data(position, orientations):
    """Format one committed position, checking the ordered cuts before labeling it."""
    candidate = position["candidate"]
    name = position["search_name"]
    surfaces = candidate.surface_a, candidate.surface_b
    cuts = tuple(tuple(s.generation.get("requested_miller", s.miller)) for s in surfaces)
    if cuts != orientations:
        raise ValueError(f"Saved cut does not match the declared orientation in {name}.")
    e1, e2 = map(float, candidate.principal_strains)
    # Display annotations belong to the approved position, never to the local search.
    # Older or hand-written labels may contain no cohort information.
    _, _, annotation = position["label"].partition("--cohort-")
    cohort, _, pool = annotation.partition("--")
    row = dict(candidate.to_dict(), analysis_cohort=cohort or None, search_name=name,
               search_uid=position["search_uid"], candidate_uid=candidate.occurrence_id,
               candidate_label=candidate.occurrence_id[-16:], candidate_snapshot_uid=position["candidate_id"],
               isotropic_strain_norm=abs(e1 + e2) / sqrt(2.0),
               deviatoric_strain_norm=abs(e1 - e2) / sqrt(2.0))
    if cohort == "global_pareto":
        match = re.fullmatch(r"kb-(all|[0-9]+)-rank-([0-9]+)-of-([0-9]+)", pool)
        if match:
            limit, rank, size = match.groups()
            row.update(pooled_pareto=True, pooled_rank=int(rank), pooled_population_size=int(size),
                       max_k_b=None if limit == "all" else int(limit))
    return row


def comparison_front(project, names, *, max_k_b=None):
    """Apply any secondary bound to the entire declared population before pooling."""
    comparison = project.compare_searches(list(names))
    if max_k_b is None:
        return comparison.pareto()
    eligible = comparison.candidates.where(k_b=(None, max_k_b))
    return eligible.pareto(scope="collection")


def global_pareto(rows, front):
    """Order an already computed size/distance front for the manuscript."""
    metadata = {row["occurrence_id"]: row for row in rows}
    if len(metadata) != len(rows):
        raise ValueError("Expected one row for every retained occurrence.")
    evidence = {r["occurrence_id"]: r for r in front.to_rows()}
    ordered = sorted(front, key=lambda c: (c.n_atoms, c.pareto_d_cell_key, c.occurrence_id))
    result = []
    for rank, candidate in enumerate(ordered):
        row = evidence[candidate.occurrence_id]
        result.append({**metadata[candidate.occurrence_id], "pooled_pareto": True, "pooled_rank": rank,
                       "pooled_policy": row["selection_policy"],
                       "pooled_policy_version": row["selection_policy_version"],
                       "pooled_population_scope": "current_collection_population",
                       "pooled_population_size": row["selection_population_size"],
                       "pareto_d_cell_key": candidate.pareto_d_cell_key})
    return result


def scatter_panel(rows, styles, *, x, y, figsize, alpha, size):
    """Draw manuscript groups without recomputing membership on the displayed axes."""
    from matplotlib import pyplot as plt

    fig, ax = plt.subplots(figsize=figsize)
    for name, style in styles.items():
        group = [r for r in rows if r["search_name"] == name]
        if group:
            ax.scatter([r[x] for r in group], [r[y] for r in group], alpha=alpha, s=size, **style)
    return fig, ax


def strain_table(uid, name, scan):
    rows = [dict(row, strain_snapshot_name=name, strain_snapshot_uid=uid) for row in scan.to_rows()]
    if scan.objective == "potential_energy_density_eV_per_A2":
        for row in rows:
            row[scan.objective] = row["objective_value"]
    return rows


def strain_plot_label(rows):
    objectives = {(row["objective"], row["objective_units"]) for row in rows}
    if objectives == {("total_energy_eV", "eV")}:
        return "Total energy above minimum (meV)"
    if objectives == {("potential_energy_density_eV_per_A2", "eV/angstrom^2")}:
        return "Raw energy density above minimum (meV/Å²)"
    raise ValueError("Plot completed strain scans with one common objective and its recorded units.")


def registry_tables(uid, name, registry):
    if registry.objective != REGISTRY_ENERGY_OBJECTIVE or registry.objective_units != "eV/angstrom^2":
        raise RuntimeError(f"Unsupported registry objective: {registry.objective}, {registry.objective_units}")
    evidence = {
        "objective": REGISTRY_ENERGY_OBJECTIVE,
        "objective_units": REGISTRY_ENERGY_UNITS,
        "registry_snapshot_name": name,
        "registry_snapshot_uid": uid,
    }
    trace = [
        {**entry.to_dict(), **evidence, "step": step, "current_score": current, "best_score": best}
        for entry, (step, current, best) in zip(registry.trace, registry.score_trace, strict=True)
    ]
    result = {**evidence, "score": registry.best_point.objective_value,
              "registry_shift_frac_a": registry.best_translation,
              "registry_effective_seed": registry.effective_seed,
              "registry_interface_uid": registry.best_interface.scientific_id}
    return result, trace


def relaxation_table(uid, name, result, energy_name=None, energy=None, energy_uid=None):
    return {
        "uid_full": uid,
        "relaxation_snapshot_name": name,
        "target_uid_full": result.input_interface.scientific_id,
        "terminal_interface_uid": result.terminal_interface.scientific_id,
        "status": result.status, "converged": result.converged,
        "n_steps": result.n_steps, "max_force_eV_per_A": result.max_force_eV_per_A,
        "termination_reason": result.termination_reason,
        "final_energy_eV": None if energy is None else energy.total_energy_eV,
        "terminal_energy_snapshot_name": energy_name,
        "terminal_energy_snapshot_uid": energy_uid,
    }


def energy_summary(target, relaxed):
    density = target["unrelaxed_energy_density_eV_per_A2"]
    initial = target["unrelaxed_energy_eV"]
    if not isclose(initial, density * target["interface_area_A2"], rel_tol=1e-10, abs_tol=1e-10):
        raise ValueError("Registry total energy differs from density times interface area.")
    final = relaxed["final_energy_eV"]
    return {
        **target,
        "relaxation_result_uid": relaxed["uid_full"],
        "relaxation_snapshot_name": relaxed["relaxation_snapshot_name"],
        "terminal_energy_snapshot_uid": relaxed["terminal_energy_snapshot_uid"],
        "terminal_energy_snapshot_name": relaxed["terminal_energy_snapshot_name"],
        "unrelaxed_energy_source": "registry_selected_total_energy",
        "unrelaxed_energy_eV": initial,
        "relaxed_energy_eV": final,
        "relaxation_energy_eV": final - initial,
        "relaxation_energy_eV_per_atom": (final - initial) / target["n_atoms"],
        "relaxation_converged": True,
        "relaxation_steps": relaxed["n_steps"],
        "max_force_eV_per_A": relaxed["max_force_eV_per_A"],
    }
