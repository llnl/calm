"""Lesson 1. Build a periodic LiF/Li₂O bicrystal without a calculator."""

from pathlib import Path

import calm
from _support import parse_args, prepare_directory, show_stage, write_interface_report


def run(work_dir: Path, *, reset: bool = False, show_stages: bool = False) -> dict[str, object]:
    root = prepare_directory(work_dir, reset=reset)

    show_stage("Prepare bulk surfaces", enabled=show_stages)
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
    if search.best is None:
        raise RuntimeError(search.summary())

    match = search.best
    print(match.k_a, match.k_b, "surface cells, mismatch", round(match.max_principal_strain, 5))

    # Build the first ranked match with 1.5 Å at both contacts.
    interface = search.best.build(alpha=0.5, gap=1.5)
    cell = interface.to_ase().cell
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
    print(f"Reloaded {name} at stage '{saved.stage}'. Inspect {structure}")
    return write_interface_report(project_dir, search_name, len(search), saved)


if __name__ == "__main__":
    args = parse_args("first-interface", __doc__)
    calm.set_verbosity("summary")
    run(args.work_dir, reset=args.reset, show_stages=True)
