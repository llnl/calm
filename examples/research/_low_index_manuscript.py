"""Candidate tables and population selection shared by the manuscript scripts."""

import csv
from math import isclose, sqrt
from pathlib import Path
from tempfile import NamedTemporaryFile

from calm import CandidateCollection, InterfaceSearchResult, open_project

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
    if not isinstance(search, InterfaceSearchResult) or not search.complete:
        raise RuntimeError(f"Snapshot {name!r} is not a complete interface search.")
    if len(search.candidates) != search.n_admitted:
        raise RuntimeError(
            f"Search {name!r} retained {len(search.candidates)} of {search.n_admitted} "
            "admitted candidates. Increase max_candidates before analysis."
        )


def candidate_rows(project, name, search, candidates=None, *, detailed=True):
    return candidate_data(name, project.lineage(name).root_content_id,
                          search.candidates if candidates is None else candidates, detailed=detailed)


def candidate_data(name, search_id, candidates, *, detailed=True):
    rows = []
    for candidate in candidates:
        e1, e2 = map(float, candidate.principal_strains)
        row = candidate.to_dict() if detailed else {
            **candidate.metrics,
            "rank": candidate.rank,
            "score": candidate.score,
            "is_pareto": candidate.is_pareto,
            "pareto_rank": candidate.pareto_rank,
        }
        rows.append({
            **row,
            "search_name": name,
            "search_uid": search_id,
            "scientific_id": candidate.scientific_id,
            "occurrence_id": candidate.occurrence_id,
            "candidate_uid": candidate.occurrence_id,
            "candidate_id": candidate.occurrence_id[-16:],
            "n_atoms_estimate": candidate.n_atoms_estimate,
            "max_principal_strain": candidate.max_principal_strain,
            "strain_norm": candidate.strain_norm,
            "isotropic_strain_norm": abs(e1 + e2) / sqrt(2.0),
            "deviatoric_strain_norm": abs(e1 - e2) / sqrt(2.0),
            "d_cell": candidate.d_cell,
        })
    return rows


def global_pareto(rows, searches):
    """Select on atom count and lattice distance before projecting onto other axes."""
    metadata = {row["occurrence_id"]: row for row in rows}
    members = [candidate for search in searches.values() for candidate in search]
    if len(members) != len(metadata) or {c.occurrence_id for c in members} != metadata.keys():
        raise ValueError("Expected one row for every retained occurrence.")
    front = CandidateCollection(members).pareto(scope="collection")
    evidence = {r["occurrence_id"]: r for r in front.to_rows()}
    ordered = sorted(front, key=lambda c: (c.n_atoms, c.pareto_d_cell_key, c.occurrence_id))
    result = []
    for rank, candidate in enumerate(ordered):
        row = evidence[candidate.occurrence_id]
        result.append({**metadata[candidate.occurrence_id], "is_pareto": True, "pareto_rank": rank,
                       "pareto_policy": row["selection_policy"],
                       "pareto_policy_version": row["selection_policy_version"],
                       "pareto_population_scope": "current_collection_population",
                       "pareto_population_size": row["selection_population_size"],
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
    return [dict(row, strain_snapshot_name=name, strain_snapshot_uid=uid,
                 potential_energy_density_eV_per_A2=row["objective_value"])
            for row in scan.to_rows()]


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
