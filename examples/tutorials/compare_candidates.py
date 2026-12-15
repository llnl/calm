"""Compare LiF/Li2O candidates without requiring a calculator.

The program creates its own project and therefore does not depend on the first
interface tutorial having been run.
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

    lif, li2o = (Material.from_ase(tutorial_structure(name)) for name in ("lif", "li2o"))
    lif_surface = generate_surfaces(lif, miller=(1, 0, 0), layers=4, vacuum=15.0).one(
        termination_top="LiF", termination_shift=0)
    li2o_surface = generate_surfaces(li2o, miller=(1, 0, 0), layers=4, vacuum=15.0).one(
        termination_bottom="O", termination_shift=1)
    # --8<-- [start:compare-candidates-search]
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
    with open_project(project_dir) as project:
        project.save(search, name=SEARCH_NAME)
    # --8<-- [end:compare-candidates-search]

    # --8<-- [start:compare-candidates-select]
    candidates = search.candidates
    pareto = candidates.pareto(scope="search")
    shortlist = pareto.where(
        max_principal_strain=(None, 0.08),
    ).top(5, by="score")
    if len(shortlist) == 0:
        shortlist = pareto.top(5, by="score")
    # --8<-- [end:compare-candidates-select]

    # --8<-- [start:compare-candidates-export]
    output_dir.mkdir(parents=True, exist_ok=True)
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
    return summary


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=default_work_dir("compare-candidates"),
    )
    parser.add_argument("--reset", action="store_true")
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
