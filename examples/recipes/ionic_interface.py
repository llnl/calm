"""Build a periodic LiF/Li₂O bicrystal without a calculator."""

from pathlib import Path
import sys

import calm
from _support import parse_args, prepare_directory, show_output, show_stage, write_interface_report


def run(work_dir: Path, *, reset: bool = False, show_stages: bool = False) -> dict[str, object]:
    root = prepare_directory(work_dir, reset=reset)

    show_stage("Prepare bulk surfaces", enabled=show_stages, first=True)
    lif = calm.tutorial_structure("lif")
    li2o = calm.tutorial_structure("li2o")

    for bulk in (lif, li2o):
        print(bulk.get_chemical_formula(), bulk.cell.lengths().round(4), "Å")

    # A's top meets B's bottom. B's top meets A's bottom across the periodic boundary.
    surface_a = calm.generate_surfaces(lif, miller=(1, 0, 0), layers=4).one(
        termination_top="LiF", termination_shift=0,
    )
    surface_b = calm.generate_surfaces(li2o, miller=(1, 0, 0), layers=4).one(
        termination_bottom="O", termination_shift=1,
    )

    for slab in (surface_a, surface_b):
        print(slab.miller, "bottom", slab.termination_bottom, "top", slab.termination_top)

    show_stage("Match and build", enabled=show_stages)
    search = calm.search_interfaces(
        surface_a, surface_b, max_supercell_index=12, max_principal_strain=0.15,
        max_atoms=1000, max_candidates=500, mismatch_weight=0.5,
    )
    print(search.n_admitted, "admitted,", search.n_retained, "retained")
    match = search.require_best()
    print(match.k_a, match.k_b, "surface cells, mismatch", round(match.max_principal_strain, 5))

    # Build the first ranked match with 1.5 Å at both contacts.
    interface = match.build(alpha=0.5, gap=1.5)
    cell = interface.to_ase().cell
    if sys.stdout.isatty():
        print(interface.n_atoms, "atoms")
        print("Cell (Å)", cell.lengths().round(4))
    else:
        print(interface.n_atoms, "atoms, cell lengths", cell.lengths().round(4), "Å")
    print("Angles", cell.angles().round(2), "degrees")
    print("Gaps", interface.gap, interface.periodic_gap, "Å")
    name = "first-interface_0000"
    structure = root / "outputs" / f"{name}.vasp"
    calm.export(interface, structure, metadata="json")

    show_stage("Save and reload the project", enabled=show_stages)
    project_dir = root / "first-interface.calm"
    search_name = "lif-li2o-100"
    with calm.open_project(project_dir) as project:
        project.save(search, name=search_name)
        project.save(interface, name=name)
        saved = project.load(name)

    show_stage("Result", enabled=show_stages)
    summary = f"Reloaded {name} at stage '{saved.stage}'."
    show_output(structure, summary=f"Reloaded {name} ({saved.stage})" if sys.stdout.isatty() else summary)
    return write_interface_report(project_dir, search_name, len(search), saved)


if __name__ == "__main__":
    args = parse_args("first-interface", __doc__)
    calm.set_verbosity("summary")
    run(args.work_dir, reset=args.reset, show_stages=True)
