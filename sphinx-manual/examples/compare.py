"""Run in a fresh directory with CALM and the example dependencies installed."""

from pathlib import Path
import calm

root = Path("my-candidate-comparison")
output = root / "outputs"
output.mkdir(parents=True)
plot = True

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
    ).require_complete()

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
