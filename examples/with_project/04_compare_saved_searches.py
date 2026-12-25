"""Recompute three fronts from saved occurrences without repeating matching."""

import calm
from _study import BOUNDS, EXTEND, LAYERS, PAIRS, SELECT, START, require, selected_build, work_directory


def main() -> None:
    make_plots = True
    if make_plots:
        from matplotlib import pyplot as plt

    root = work_directory("04  Compare the saved Cu/Ni Pareto fronts", "comparison")
    require(root, START, SELECT, EXTEND)
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        chosen = project.load("pick").one()
        study = project.orientations("", layers=LAYERS, settings=BOUNDS)
        scopes = {n: study.compare(list(PAIRS)[:n]) for n in (1, 2, 4)}
        selected_build(project)

    print(f"Fixed pick   Cu(100)/Ni(110)   {chosen.n_atoms} atoms")
    print("Pairs   Retained   On front   Pick on front")
    for size, comparison in scopes.items():
        front = comparison.pareto()
        on_front = "Yes" if comparison.is_pareto(chosen) else "No"
        print(f"{size:5}   {len(comparison.candidates):8}   {len(front):8}   {on_front}")
        # Keep the original search-local is_pareto alongside pooled_pareto.
        table = [dict(row, chosen=row["occurrence_id"] == chosen.occurrence_id)
                 for row in comparison.to_rows()]
        output = root / "comparison" / f"scope-{size}"
        calm.export(table, output.with_suffix(".csv"))
        if make_plots:
            view = comparison.plot()
            selected = next(row for row in table if row["chosen"])
            point = (chosen.n_atoms, chosen.d_cell)
            if size == 1:
                # Both maps share a Pareto key. Avoid magnifying roundoff.
                view.axes.set_ylim(0, 1.15 * chosen.d_cell)
                view.axes.set_xticks([chosen.n_atoms])
            view.axes.plot(*point, marker="o", markersize=14, fillstyle="none",
                           markeredgecolor="black", markeredgewidth=1.5, zorder=8)
            view.axes.annotate(f"Fixed pick · {selected['search']} rank {chosen.rank}", point,
                               xytext=(65 if size == 2 else 12, -24), textcoords="offset points", fontsize=9,
                               arrowprops={"arrowstyle": "-", "color": "black"})
            with plt.rc_context({"savefig.dpi": 300}):
                view.export(output.with_suffix(".png"), full=False)
            plt.close(view.figure)
    print("\nThe fixed pick has not changed.")
    print("The fronts compare atom count and lattice distance.")
    print("Open comparison/scope-4.png and scope-4.csv\n" if make_plots else "Open comparison/scope-4.csv\n")


if __name__ == "__main__":
    main()
