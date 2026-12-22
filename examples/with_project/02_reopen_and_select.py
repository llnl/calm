"""Freeze the signed diagonal occurrence and export its initial geometry."""

import numpy as np

import calm
from _study import PAIRS, START, checked_searches, require, work_directory


def main() -> None:
    root = work_directory("selected")
    require(root, START)
    with calm.open_project(root / "cu-ni.calm") as project:
        checked_searches(project, list(PAIRS)[:2])
        # Keep occurrences distinct even if several have the same objective values.
        rows = project.candidates(search="100-110", occurrences=True)
        shortlist = rows.where("buildable", "==", True).where("strain", "<=", 4, unit="%")
        matches = []
        for offset in range(0, shortlist.count(), 20):
            for row in shortlist.page(offset=offset, limit=20):
                candidate = project.load(row)
                if (candidate.n_atoms <= 32
                        and np.array_equal(candidate.supercell_a, [[1, 0], [0, 4]])
                        and np.array_equal(candidate.supercell_b, [[-1, 0], [0, -3]])):
                    matches.append(row)
        if len(matches) != 1:
            raise SystemExit(f"Expected one signed diagonal match. Inspect the {len(matches)} qualifying rows.")
        project.create_selection("pick", matches)
        chosen = project.load(matches[0])
        built = chosen.build(alpha=0.5, gap=2.1, periodic_gap=2.3, translation=(0.2, 0.35))
        project.save(built, name="built")
        calm.export(built, root / "selected/POSCAR", metadata="json", track_in=project)
    print(f"Fixed pick   rank {chosen.rank}   {built.n_atoms} atoms")
    print("Initial geometry   selected/POSCAR")


if __name__ == "__main__":
    main()
