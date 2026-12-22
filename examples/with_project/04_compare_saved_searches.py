"""Recompute three fronts from saved occurrences without repeating matching."""

from matplotlib import pyplot as plt

import calm
from _study import EXTEND, PAIRS, SELECT, START, checked_searches, require, work_directory


def main() -> None:
    root = work_directory("comparison")
    require(root, START, SELECT, EXTEND)
    with calm.open_project(root / "cu-ni.calm", read_only=True) as project:
        searches = checked_searches(project, PAIRS)
        row, = project.load("pick").page()
        chosen = project.load(row)
        if chosen.occurrence_id != project.load("built").candidate.occurrence_id:
            raise SystemExit("The saved selection and initial geometry disagree.")

    print("Pairs   Retained   On front   Pick")
    for size in (1, 2, 4):
        pairs = list(PAIRS)[:size]
        pool = calm.CandidateCollection(m for pair in pairs for m in searches[pair])
        front = pool.pareto(scope="collection")
        ids = {match.occurrence_id for match in front}
        print(f"{size:5}   {len(pool):8}   {len(front):8}   {chosen.occurrence_id in ids}")
        # The original is_pareto field is local to its source search.
        table = [dict(r, pooled_pareto=r["occurrence_id"] in ids,
                      chosen=r["occurrence_id"] == chosen.occurrence_id) for r in pool.to_rows()]
        output = root / "comparison" / f"scope-{size}"
        calm.export(table, output.with_suffix(".csv"))
        view = pool.plot("pareto", scope="collection")
        view.export(output.with_suffix(".svg"))
        plt.close(view.figure)
    print("The fixed pick has not changed.")


if __name__ == "__main__":
    main()
