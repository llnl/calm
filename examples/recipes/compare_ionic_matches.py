"""Query saved LiF/Li₂O matches, build one and plot the full Pareto front."""

from pathlib import Path

import calm
from _support import prepare_directory, recipe_output, show_output, show_stage, write_comparison_report


def run(
    work_dir: Path, *, plot: bool = True, show_stages: bool = False,
) -> dict[str, object]:
    output = prepare_directory(work_dir)

    show_stage("Search surface matches", enabled=show_stages, first=True)
    # Use the same faces as ionic_interface.py, but allow larger cells.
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
        ).require_complete()

    show_stage("Save and filter matches", enabled=show_stages)
    project_dir = output / "compare-candidates.calm"
    name = "lif-li2o-candidate-comparison"
    with calm.open_project(project_dir) as project:
        project.save(search, name=name)

    # Keep the original search's Pareto membership and rank.
    strain_limit = 0.08
    with calm.open_project(project_dir, read_only=True) as project:
        matches = project.candidates(search=name).where("strain", "<=", strain_limit)
        print(f"{matches.count()} saved matches meet the strain limit.", flush=True)
        front = matches.where("is_pareto", "==", True)
        shortlist = front.order_by("rank").limit(5).to_rows()
        if not shortlist:
            raise RuntimeError(f"No Pareto match meets the strain limit of {strain_limit}.")
        selected = search.by_occurrence_id(shortlist[0]["occurrence_id"])

    interface = selected.build(alpha=0.5, gap=1.5)
    calm.export(interface, output / "selected.vasp", metadata="json")
    search.candidates.write_table(output / "candidates-all.csv")
    pareto = search.pareto
    pareto.write_table(output / "candidates-pareto.csv")
    if plot:
        from matplotlib import pyplot as plt

        view = search.plot("pareto")
        with plt.rc_context({"savefig.dpi": 300}):
            view.export(output / "candidate-pareto.png")
        plt.close(view.figure)

    show_stage("Results", enabled=show_stages)
    print(f"Shortlisted {len(shortlist)} of {len(pareto)} Pareto matches.")
    print(f"Built {interface.n_atoms} atoms at maximum strain {selected.max_principal_strain:.5f}.")
    summary = write_comparison_report(project_dir, name, len(search), len(pareto), shortlist,
                                      selected_occurrence=selected.occurrence_id)
    show_output(output / "candidates-shortlist.csv")
    if "candidate-pareto.png" in summary["artifacts"]:
        print("  candidate-pareto.png   full search front")
    return summary


if __name__ == "__main__":
    directory = recipe_output("compare-candidates", "LiF/Li₂O   Select a match within 8% strain")
    run(directory, plot=True, show_stages=True)
