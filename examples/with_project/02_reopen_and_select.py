"""Freeze the signed diagonal occurrence and export its initial geometry."""

import numpy as np

import calm
from _study import PAIRS, START, checked_searches, require, work_directory


def main() -> None:
    root = work_directory("02  Select the signed diagonal Cu(100)/Ni(110) match", "selected")
    require(root, START)
    atom_budget, strain_percent = 32, 4
    cu_map = [[1, 0], [0, 4]]
    ni_map = [[-1, 0], [0, -3]]
    with calm.open_project(root / "cu-ni.calm") as project:
        checked_searches(project, list(PAIRS)[:2])
        # Keep occurrences distinct even if several have the same objective values.
        rows = project.candidates(search="100-110", occurrences=True)
        shortlist = rows.where("buildable", "==", True).where("strain", "<=", strain_percent, unit="%")
        print(f"At most {atom_budget} atoms and {strain_percent}% strain")
        print("Rank   Cu map               Ni map")
        matches = []
        for offset in range(0, shortlist.count(), 20):
            for row in shortlist.page(offset=offset, limit=20):
                candidate = project.load(row)
                if candidate.n_atoms > atom_budget:
                    continue
                a, b = candidate.supercell_a, candidate.supercell_b
                print(f"{candidate.rank:4}   {str(a.tolist()):18}   {b.tolist()}")
                if np.array_equal(a, cu_map) and np.array_equal(b, ni_map):
                    matches.append(row)
        if len(matches) != 1:
            raise SystemExit(f"Expected one signed diagonal match. Inspect the {len(matches)} qualifying rows.")
        project.create_selection("pick", matches)
        chosen = project.load(matches[0])
        built = chosen.build(alpha=0.5, gap=2.1, periodic_gap=2.3, translation=(0.2, 0.35))
        project.save(built, name="built")
        calm.export(built, root / "selected/POSCAR", metadata="json", track_in=project)
    print(f"\nFixed pick   rank {chosen.rank}   {built.n_atoms} atoms")
    print(f"Cu to Ni   {built.gap:.2f} Å    Ni to next Cu   {built.periodic_gap:.2f} Å")
    print("Initial geometry   selected/POSCAR and POSCAR.json\n")


if __name__ == "__main__":
    main()
