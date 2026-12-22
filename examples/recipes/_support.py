"""Output locations, progress headings and saved evidence for the recipes."""

import csv
import json
from os.path import relpath
from pathlib import Path
import sys


OUTPUT = Path(__file__).resolve().parent / "outputs"


def recipe_output(name: str, title: str) -> Path:
    """Show where to find this recipe's results, even when launched from another folder."""
    if sys.argv[1:]:
        raise SystemExit("Edit the settings in the script and OUTPUT in _support.py. Run without arguments.")
    path = OUTPUT / name
    print(title)
    print(f"    Results   {relpath(path)}\n", flush=True)
    return path


def show_stage(title: str, *, enabled: bool, first: bool = False) -> None:
    """Separate terminal lesson stages on the same stream as CALM feedback."""
    if enabled:
        print(title if first else f"\n{title}", file=sys.stderr, flush=True)


def show_output(path: Path, *, summary: str = "") -> None:
    """Keep machine-captured paths intact and terminal summaries short."""
    if sys.stdout.isatty():
        if summary:
            print(summary)
        print(relpath(path.parent))
        print(f"  {path.name}")
    else:
        print(f"{summary} Inspect {path}" if summary else f"Inspect {path}")


def prepare_directory(path: Path) -> Path:
    """Reserve a new output directory without clearing earlier results."""
    if path.exists() or path.is_symlink() or path.parent.is_file():
        raise SystemExit(f"Preserving {path}. Set OUTPUT in _support.py to a fresh directory.")
    path.mkdir(parents=True)
    return path


def write_csv(path: Path, header, *rows) -> int:
    with path.open("x", newline="", encoding="utf-8") as stream:
        csv.writer(stream).writerows((header, *rows))
    return len(rows)


def write_interface_report(project: Path, search: str, count: int, saved) -> dict[str, object]:
    write_csv(
        project.parent / "interfaces.csv",
        ("scientific_id", "stage", "area_A2", "n_atoms"),
        (saved.scientific_id, saved.stage, saved.area_A2, saved.n_atoms),
    )
    return write_run_summary(
        project, search, ["lif", "li2o"], candidate_count=count,
        interface=saved.scientific_id, interface_stage=saved.stage,
    )


def write_comparison_report(project: Path, search: str, count: int, shortlist) -> dict[str, object]:
    # Copy the complete Pareto table fields in query order, including tied matches.
    output = project.parent
    with (output / "candidates-pareto.csv").open(newline="", encoding="utf-8") as stream:
        table = csv.DictReader(stream)
        rows = {row["occurrence_id"]: row for row in table}
    ids = [entry.details["occurrence_id"] for entry in shortlist]
    write_csv(output / "candidates-shortlist.csv", table.fieldnames, *(rows[key].values() for key in ids))
    return write_run_summary(
        project, search, ["lif", "li2o"], candidate_count=count, pareto_count=len(rows),
        shortlist_count=len(ids), selected_candidate=ids[0],
    )


def write_energy_report(
    project: Path, search: str, potential, strain, registry, relaxation, adhesion,
) -> dict[str, object]:
    output = project.parent
    raw = adhesion.energy
    relaxations = write_csv(
        output / "relaxation-results.csv", ("converged", "n_steps", "max_force_eV_per_A"),
        (relaxation.converged, relaxation.n_steps, relaxation.max_force_eV_per_A),
    )
    write_csv(
        output / "reference-energies.csv", ("side", "total_energy_eV"),
        *((ref.side, ref.total_energy_eV) for ref in adhesion.references.references),
    )
    energies = write_csv(
        output / "raw-energies.csv", ("interface_id", "total_energy_eV"),
        (raw.interface.scientific_id, raw.total_energy_eV),
    )
    derived = write_csv(
        output / "work-of-adhesion.csv", ("quantity", "value_eV_per_A2", "value_J_per_m2"),
        (adhesion.quantity, adhesion.value_eV_per_A2, adhesion.value_J_per_m2),
    )
    return write_run_summary(
        project, search, ["cu", "ni"], calculator=f"{potential.family}:{potential.model}",
        reference_convention=adhesion.convention.formula,
        refinement_ok=strain.status == registry.status == "completed",
        relaxation_results=relaxations, raw_energy_results=energies, thermodynamic_results=derived,
    )


def write_run_summary(project: Path, search: str, structures: list[str], **details) -> dict[str, object]:
    output = project.parent
    destination = output / "run-summary.json"
    summary = {
        "schema_version": "calm.tutorial_run.v1",
        "tutorial": project.stem,
        "calculator_required": "calculator" in details,
        "structures": structures,
        "project": project.name,
        "search": search,
        "artifacts": sorted({path.name for path in output.iterdir() if path.is_file()} | {destination.name}),
        **details,
    }
    destination.write_text(json.dumps(summary, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    return summary


def display_path(path: Path) -> Path:
    """Show output filenames in the terminal and full paths in saved reports."""
    return Path(path.name) if sys.stdout.isatty() else path
