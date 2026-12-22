"""Recompute three fronts from saved occurrences without repeating matching."""

import calm
from _study import EXTEND, PAIRS, SELECT, START, checked_searches, require, work_directory


def main() -> None:
    make_plots = True
    if make_plots:
        from matplotlib import pyplot as plt

    root = work_directory("04  Compare the saved Cu/Ni Pareto fronts", "comparison")
    require(root, START, SELECT, EXTEND)
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        searches = checked_searches(project, PAIRS)
        row, = project.load("pick").page()
        chosen = project.load(row)
        if chosen.occurrence_id != project.load("built").candidate.occurrence_id:
            raise SystemExit("The saved selection and initial geometry disagree.")

    print(f"Fixed pick   Cu(100)/Ni(110)   {chosen.n_atoms} atoms")
    print("Pairs   Retained   On front   Pick on front")
    for size in (1, 2, 4):
        pairs = list(PAIRS)[:size]
        pool = calm.CandidateCollection(m for pair in pairs for m in searches[pair])
        front = pool.pareto(scope="collection")
        ids = {match.occurrence_id for match in front}
        on_front = "Yes" if chosen.occurrence_id in ids else "No"
        print(f"{size:5}   {len(pool):8}   {len(front):8}   {on_front}")
        # The original is_pareto field is local to its source search.
        table = [dict(r, pooled_pareto=r["occurrence_id"] in ids,
                      chosen=r["occurrence_id"] == chosen.occurrence_id) for r in pool.to_rows()]
        output = root / "comparison" / f"scope-{size}"
        calm.export(table, output.with_suffix(".csv"))
        if make_plots:
            view = pool.plot("pareto", scope="collection")
            with plt.rc_context({"savefig.dpi": 300}):
                view.export(output.with_suffix(".png"))
            plt.close(view.figure)
    print("\nThe fixed pick has not changed.")
    print("The fronts compare atom count and lattice distance.")
    print("Open comparison/scope-4.png and scope-4.csv\n" if make_plots else "Open comparison/scope-4.csv\n")


if __name__ == "__main__":
    main()
