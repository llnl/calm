"""Candidate tables and population selection shared by the manuscript scripts."""

import csv
from math import sqrt
from pathlib import Path
from tempfile import NamedTemporaryFile

from calm import InterfaceSearchResult
from calm.analysis.pareto import strain_size_pareto
from calm.project.snapshot_project import open_existing_snapshot_project

WORKFLOW_PREFIX = "lif-li2o-refine-relax-eps020-all-periodic-v2"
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
        return open_existing_snapshot_project(path)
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
    search_id = project.lineage(name).root_content_id
    rows = []
    for candidate in search.candidates if candidates is None else candidates:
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


def global_pareto(rows):
    result = strain_size_pareto(
        rows, atom_count="n_atoms_estimate", d_cell="d_cell", ids="occurrence_id",
        policy="current_collection_strain_size_pareto",
        population_scope="current_collection_population",
    )
    return [
        {**rows[index], "is_pareto": True, "pareto_rank": rank,
         "pareto_policy": result.policy, "pareto_policy_version": result.version,
         "pareto_population_scope": result.population_scope,
         "pareto_population_size": result.population_size,
         "pareto_d_cell_key": result.d_cell_keys[index]}
        for rank, index in enumerate(result.front_idx)
    ]


def strain_table(project, name, scan):
    return [
        {"alpha": point.alpha, "is_selected": point is scan.best_point,
         "status": point.status, "failure": point.failure,
         "total_energy_eV": point.total_energy_eV, "area_A2": point.area_A2,
         "potential_energy_density_eV_per_A2": point.objective_value,
         "interface_uid": None if point.interface is None else point.interface.scientific_id,
         "strain_snapshot_name": name, "strain_snapshot_uid": project.lineage(name).root_content_id}
        for point in scan.points
    ]


def registry_tables(project, name, registry):
    if registry.objective != REGISTRY_ENERGY_OBJECTIVE or registry.objective_units != "eV/angstrom^2":
        raise RuntimeError(f"Unsupported registry objective: {registry.objective}, {registry.objective_units}")
    evidence = {
        "objective": REGISTRY_ENERGY_OBJECTIVE,
        "objective_units": REGISTRY_ENERGY_UNITS,
        "registry_snapshot_name": name,
        "registry_snapshot_uid": project.lineage(name).root_content_id,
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


def relaxation_table(project, name, result, energy_name=None, energy=None):
    return {
        "uid_full": project.lineage(name).root_content_id,
        "relaxation_snapshot_name": name,
        "target_uid_full": result.input_interface.scientific_id,
        "terminal_interface_uid": result.terminal_interface.scientific_id,
        "status": result.status, "converged": result.converged,
        "n_steps": result.n_steps, "max_force_eV_per_A": result.max_force_eV_per_A,
        "termination_reason": result.termination_reason,
        "final_energy_eV": None if energy is None else energy.total_energy_eV,
        "terminal_energy_snapshot_name": energy_name,
        "terminal_energy_snapshot_uid": None if energy is None else project.lineage(energy_name).root_content_id,
    }


def energy_summary(target, relaxed):
    density = target["unrelaxed_energy_density_eV_per_A2"]
    initial = density * target["interface_area_A2"]
    final = relaxed["final_energy_eV"]
    return {
        **target,
        "relaxation_result_uid": relaxed["uid_full"],
        "relaxation_snapshot_name": relaxed["relaxation_snapshot_name"],
        "terminal_energy_snapshot_uid": relaxed["terminal_energy_snapshot_uid"],
        "terminal_energy_snapshot_name": relaxed["terminal_energy_snapshot_name"],
        "unrelaxed_energy_source": "registry_selected_objective_times_area",
        "unrelaxed_energy_eV": initial,
        "relaxed_energy_eV": final,
        "relaxation_energy_eV": final - initial,
        "relaxation_energy_eV_per_atom": (final - initial) / target["n_atoms"],
        "relaxation_converged": True,
        "relaxation_steps": relaxed["n_steps"],
        "max_force_eV_per_A": relaxed["max_force_eV_per_A"],
    }
