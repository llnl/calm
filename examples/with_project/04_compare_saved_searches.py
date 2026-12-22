"""Recompute three fronts from saved occurrences without repeating matching."""

import calm
from _study import BOUNDS, EXTEND, LAYERS, PAIRS, SELECT, START, require, work_directory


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
        if chosen.occurrence_id != project.load("built").candidate.occurrence_id:
            raise SystemExit("The saved selection and initial geometry disagree.")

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
            with plt.rc_context({"savefig.dpi": 300}):
                view.export(output.with_suffix(".png"))
            plt.close(view.figure)
    print("\nThe fixed pick has not changed.")
    print("The fronts compare atom count and lattice distance.")
    print("Open comparison/scope-4.png and scope-4.csv\n" if make_plots else "Open comparison/scope-4.csv\n")


if __name__ == "__main__":
    main()
