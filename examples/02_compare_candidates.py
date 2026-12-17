"""Lesson 2. Compare LiF/Li2O matches by size and mismatch without a calculator.

Run python examples/02_compare_candidates.py from the checkout root.
This lesson creates its own project and does not depend on the first run.
Compare the three CSV files to see which candidates survive each decision.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from calm import Material, SearchSettings, generate_surfaces, open_project, search_interfaces, tutorial_structure

from _support import (
    default_work_dir,
    expectation,
    prepare_directory,
    write_run_summary,
)

SEARCH_NAME = "lif-li2o-candidate-comparison"


def run(
    work_dir: Path,
    *,
    reset: bool = False,
    plot: bool = False,
) -> dict[str, object]:
    root = prepare_directory(work_dir, reset=reset)
    project_dir = root / "compare-candidates.calm"
    output_dir = root / "outputs"

    # Recreate the same two bulk materials and choose the same contact faces as in 01.
    lif, li2o = (Material.from_ase(tutorial_structure(name)) for name in ("lif", "li2o"))
    lif_surface = generate_surfaces(lif, miller=(1, 0, 0), layers=4, vacuum=15.0).one(
        termination_top="LiF", termination_shift=0)
    li2o_surface = generate_surfaces(li2o, miller=(1, 0, 0), layers=4, vacuum=15.0).one(
        termination_bottom="O", termination_shift=1)
    # --8<-- [start:compare-candidates-search]
    # Increase the supercell index limit from 12 to 20 to explore more matches.
    search = search_interfaces(
        lif_surface,
        li2o_surface,
        settings=SearchSettings(
            max_principal_strain=0.15,
            max_supercell_index=20,
            max_atoms=1500,
            max_candidates=1000,
            mismatch_weight=0.5,
        ),
    )
    if not search.candidates:
        raise RuntimeError(search.summary())
    # Keep the whole search so you can revisit candidates outside the shortlist.
    with open_project(project_dir) as project:
        project.save(search, name=SEARCH_NAME)
    # --8<-- [end:compare-candidates-search]

    # --8<-- [start:compare-candidates-select]
    # A search-wide Pareto candidate trades estimated atom count against d_cell.
    # No other admitted match improves one without worsening the other.
    candidates = search.candidates
    pareto = candidates.pareto(scope="search")
    # Filter by maximum absolute principal Hencky strain, then take up to five by score.
    shortlist = pareto.where(
        max_principal_strain=(None, 0.08),
    ).top(5, by="score")
    if len(shortlist) == 0:
        print("No Pareto match met the 0.08 Hencky strain limit. Ranking the unfiltered front instead.")
        shortlist = pareto.top(5, by="score")
    # --8<-- [end:compare-candidates-select]

    # --8<-- [start:compare-candidates-export]
    output_dir.mkdir(parents=True, exist_ok=True)
    # Compare occurrence_id across tables to trace one match through the selection.
    candidates.write_table(output_dir / "candidates-all.csv")
    pareto.write_table(output_dir / "candidates-pareto.csv")
    shortlist.write_table(output_dir / "candidates-shortlist.csv")
    if plot:
        from matplotlib import pyplot as plt

        fig, ax = plt.subplots()
        for collection, label in ((candidates, "Retained"), (pareto, "Search Pareto")):
            ax.scatter([item.n_atoms_estimate for item in collection], [item.d_cell for item in collection], label=label)
        ax.set(xlabel="Estimated atom count", ylabel="Cell mismatch (d_cell)")
        ax.legend()
        fig.savefig(output_dir / "candidate-pareto.png")
        plt.close(fig)
    # --8<-- [end:compare-candidates-export]

    selected = shortlist[0]
    summary: dict[str, object] = {
        "schema_version": "calm.tutorial_run.v1",
        "tutorial": "compare-candidates",
        "calculator_required": False,
        "structures": ["lif", "li2o"],
        "project": project_dir.name,
        "search": SEARCH_NAME,
        "candidate_count": len(candidates),
        "pareto_count": len(pareto),
        "shortlist_count": len(shortlist),
        "selected_candidate": selected.occurrence_id,
        "artifacts": sorted(
            {path.name for path in output_dir.iterdir()} | {"run-summary.json"}
        ),
    }
    write_run_summary(output_dir, summary)

    expected = expectation("compare-candidates")
    print(f"[tutorial] outcome: {expected['outcome']}")
    print(f"[tutorial] candidates: {len(candidates)}")
    print(f"[tutorial] Pareto candidates: {len(pareto)}")
    print(f"[tutorial] shortlist: {len(shortlist)}")
    print(f"Inspect {output_dir / 'candidates-shortlist.csv'}")
    print("Next, try the Cu/Ni calculation in examples/03_refine_relax_evaluate.py")
    return summary


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=default_work_dir("compare-candidates"),
    )
    parser.add_argument(
        "--reset", action="store_true",
        help="delete the chosen work directory and its contents before running",
    )
    parser.add_argument(
        "--plot",
        action="store_true",
        help="write a Pareto plot; requires the plotting extra",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    run(args.work_dir, reset=args.reset, plot=args.plot)


if __name__ == "__main__":
    main()
