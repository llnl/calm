"""Lesson 2. Query saved LiF/Li₂O matches, build one and optionally plot the tradeoff."""

from pathlib import Path

import calm
from _support import parse_args, prepare_directory, show_stage, write_comparison_report


def run(
    work_dir: Path, *, reset: bool = False, plot: bool = False, show_stages: bool = False,
) -> dict[str, object]:
    root = prepare_directory(work_dir, reset=reset)
    output = root / "outputs"

    show_stage("Search surface matches", enabled=show_stages)
    # Use the same faces as Lesson 1, but allow larger cells.
    surface_a = calm.generate_surfaces(calm.tutorial_structure("lif"), miller=(1, 0, 0), layers=4).one(
        termination_top="LiF", termination_shift=0,
    )
    surface_b = calm.generate_surfaces(calm.tutorial_structure("li2o"), miller=(1, 0, 0), layers=4).one(
        termination_bottom="O", termination_shift=1,
    )
    with calm.verbosity("progress"):
        search = calm.search_interfaces(
            surface_a, surface_b, max_supercell_index=20, max_principal_strain=0.15,
            max_atoms=1500, max_candidates=1000, mismatch_weight=0.5,
        )
    if search.best is None:
        raise RuntimeError(search.summary())

    show_stage("Save and filter matches", enabled=show_stages)
    project_dir = root / "compare-candidates.calm"
    name = "lif-li2o-candidate-comparison"
    with calm.open_project(project_dir) as project:
        project.save(search, name=name)

    # Keep the original search's Pareto membership and rank.
    strain_limit = 0.08
    with calm.open_project(project_dir, read_only=True) as project:
        matches = project.candidates(search=name).where("strain", "<=", strain_limit)
        print(f"{matches.count()} saved matches meet the strain limit.", flush=True)
        front = matches.where("is_pareto", "==", True)
        shortlist = front.order_by("rank").limit(5).page()
        if not shortlist:
            raise RuntimeError(f"No Pareto match meets the strain limit of {strain_limit}.")
        selected = project.load(shortlist[0])

    interface = selected.build(alpha=0.5, gap=1.5)
    calm.export(interface, output / "selected.vasp", metadata="json")
    search.candidates.write_table(output / "candidates-all.csv")
    pareto = search.pareto
    pareto.write_table(output / "candidates-pareto.csv")
    if plot:
        from matplotlib import pyplot as plt

        view = search.plot("pareto")
        view.export(output / "candidate-pareto.png")
        plt.close(view.figure)

    show_stage("Results", enabled=show_stages)
    print(f"Shortlisted {len(shortlist)} of {len(pareto)} Pareto matches.")
    print(f"Built {interface.n_atoms} atoms at maximum strain {selected.max_principal_strain:.5f}.")
    print(f"Inspect {output / 'candidates-shortlist.csv'}")
    return write_comparison_report(project_dir, name, len(search), shortlist)


if __name__ == "__main__":
    args = parse_args("compare-candidates", __doc__, with_plot=True)
    run(args.work_dir, reset=args.reset, plot=args.plot, show_stages=True)
