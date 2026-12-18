"""Lesson 1. Build a periodic LiF/Li₂O bicrystal without a calculator."""

from pathlib import Path

import calm
from _support import parse_args, prepare_directory, write_interface_report


def run(work_dir: Path, *, reset: bool = False) -> dict[str, object]:
    root = prepare_directory(work_dir, reset=reset)

    lif = calm.tutorial_structure("lif")
    li2o = calm.tutorial_structure("li2o")

    # A's top meets B's bottom. B's top meets A's bottom across the periodic boundary.
    surface_a = calm.generate_surfaces(lif, miller=(1, 0, 0), layers=4).one(
        termination_top="LiF", termination_shift=0,
    )
    surface_b = calm.generate_surfaces(li2o, miller=(1, 0, 0), layers=4).one(
        termination_bottom="O", termination_shift=1,
    )

    search = calm.search_interfaces(
        surface_a, surface_b, max_supercell_index=12, max_principal_strain=0.15,
        max_atoms=1000, max_candidates=500, mismatch_weight=0.5,
    )
    if search.best is None:
        raise RuntimeError(search.summary())

    # Build the first ranked match with 1.5 Å at both contacts.
    interface = search.best.build(alpha=0.5, gap=1.5)
    name = "first-interface_0000"
    structure = root / "outputs" / f"{name}.vasp"
    calm.export(interface, structure, metadata="json")

    project_dir = root / "first-interface.calm"
    search_name = "lif-li2o-100"
    with calm.open_project(project_dir) as project:
        project.save(search, name=search_name)
        project.save(interface, name=name)
        saved = project.load(name)

    print(f"{len(search)} matches. Built {saved.n_atoms} atoms with area {saved.area_A2:.2f} Å².")
    print(f"Contact gaps are {saved.gap:g} Å and {saved.periodic_gap:g} Å. Inspect {structure}")
    return write_interface_report(project_dir, search_name, len(search), saved)


if __name__ == "__main__":
    args = parse_args("first-interface", __doc__)
    run(args.work_dir, reset=args.reset)
