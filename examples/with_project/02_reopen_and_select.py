"""Freeze the signed diagonal occurrence and export its initial geometry."""

import calm
from _study import START, require, work_directory


def main() -> None:
    root = work_directory("02  Select the signed diagonal Cu(100)/Ni(110) match", "selected")
    require(root, START)
    atom_budget, strain_percent = 32, 4
    cu_map = [[1, 0], [0, 4]]
    ni_map = [[-1, 0], [0, -3]]
    with calm.open_project(root / "cu-ni.calm", create=False) as project:
        # Keep occurrences distinct even if several have the same objective values.
        rows = project.candidates(search="100-110", occurrences=True)
        shortlist = (rows.where("buildable", "==", True)
                     .where("n_atoms", "<=", atom_budget)
                     .where("max_principal_strain", "<=", strain_percent, unit="%")
                     .order_by("d_cell"))
        print(f"{shortlist.count()} matches within {atom_budget} atoms and {strain_percent}% strain")
        row = (shortlist.where("supercell_a", "==", cu_map)
               .where("supercell_b", "==", ni_map).one())
        chosen = project.create_selection("pick", [row]).one()
        print(f"Cu map   {cu_map}    Ni map   {ni_map}")
        built = chosen.build(alpha=0.5, gap=2.1, periodic_gap=2.3, translation=(0.2, 0.35))
        project.save(built, name="built")
        calm.export(built, root / "selected/POSCAR", metadata="json", track_in=project)
    print(f"\nFixed pick   rank {chosen.rank}   {built.n_atoms} atoms")
    print(f"Cu to Ni   {built.gap:.2f} Å    Ni to next Cu   {built.periodic_gap:.2f} Å")
    print("Initial geometry   selected/POSCAR and POSCAR.json\n")


if __name__ == "__main__":
    main()
