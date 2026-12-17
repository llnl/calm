"""Lesson 2. Compare LiF/Li2O matches by size and mismatch, optionally plotting with --plot."""

from pathlib import Path

from calm import generate_surfaces, open_project, search_interfaces, tutorial_structure
from _support import parse_args, prepare_directory, write_run_summary


def run(work_dir: Path, *, reset: bool = False, plot: bool = False) -> dict[str, object]:
    root = prepare_directory(work_dir, reset=reset)
    output = root / "outputs"
    project_dir = root / "compare-candidates.calm"
    name = "lif-li2o-candidate-comparison"

    # Recreate the same two faces so this lesson can run independently.
    a = generate_surfaces(tutorial_structure("lif"), miller=(1, 0, 0), layers=4, vacuum=15.0).one(
        termination_top="LiF", termination_shift=0)
    b = generate_surfaces(tutorial_structure("li2o"), miller=(1, 0, 0), layers=4, vacuum=15.0).one(
        termination_bottom="O", termination_shift=1)

    # --8<-- [start:compare-candidates-search]
    search = search_interfaces(
        a, b, max_principal_strain=0.15, max_supercell_index=20,
        max_atoms=1500, max_candidates=1000, mismatch_weight=0.5,
    )
    if not search.candidates:
        raise RuntimeError(search.summary())

    # How many matches in the saved search meet the strain limit?
    strain_limit = 0.08
    with open_project(project_dir) as project:
        project.save(search, name=name)
        matches = project.candidates(search=name).where("strain", "<=", strain_limit)
        print(f"{matches.count()} saved matches meet the strain limit.")
    # --8<-- [end:compare-candidates-search]

    # --8<-- [start:compare-candidates-select]
    # First find the size–mismatch front across the search, then apply the limit.
    candidates = search.candidates
    pareto = candidates.pareto(scope="search")
    eligible = pareto.where(max_principal_strain=(None, strain_limit))
    if not eligible:
        print("No Pareto match met the limit. Ranking the full front instead.")
        eligible = pareto
    shortlist = eligible.top(5, by="score")
    # --8<-- [end:compare-candidates-select]

    # --8<-- [start:compare-candidates-export]
    # Trace a match across the three tables using its occurrence_id.
    candidates.write_table(output / "candidates-all.csv")
    pareto.write_table(output / "candidates-pareto.csv")
    shortlist.write_table(output / "candidates-shortlist.csv")
    if plot:
        from matplotlib import pyplot as plt

        view = search.plot("pareto")
        view.export(output / "candidate-pareto.png")
        plt.close(view.figure)
    # --8<-- [end:compare-candidates-export]

    print(f"{len(candidates)} matches, {len(pareto)} on the front, {len(shortlist)} shortlisted.")
    print(f"Inspect {output / 'candidates-shortlist.csv'}")
    return write_run_summary(
        project_dir, name, ["lif", "li2o"], candidate_count=len(candidates), pareto_count=len(pareto),
        shortlist_count=len(shortlist), selected_candidate=shortlist[0].occurrence_id,
    )


if __name__ == "__main__":
    args = parse_args("compare-candidates", __doc__, with_plot=True)
    run(args.work_dir, reset=args.reset, plot=args.plot)
