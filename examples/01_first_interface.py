"""Lesson 1. Build and save an unrelaxed LiF/Li2O interface without a calculator."""

from pathlib import Path

from ase.io import write

# --8<-- [start:first-interface-imports]
from calm import Material, generate_surfaces, open_project, search_interfaces, tutorial_structure
# --8<-- [end:first-interface-imports]
from _support import parse_args, prepare_directory, write_csv, write_run_summary


def run(work_dir: Path, *, reset: bool = False) -> dict[str, object]:
    root = prepare_directory(work_dir, reset=reset)
    output = root / "outputs"
    project_dir = root / "first-interface.calm"

    # --8<-- [start:first-interface-materials-surfaces]
    # Choose the top face of A and the bottom face of B for the first contact.
    lif = Material.from_ase(tutorial_structure("lif"))
    li2o = Material.from_ase(tutorial_structure("li2o"))
    a = generate_surfaces(lif, miller=(1, 0, 0), layers=4, vacuum=15.0).one(
        termination_top="LiF", termination_shift=0)
    b = generate_surfaces(li2o, miller=(1, 0, 0), layers=4, vacuum=15.0).one(
        termination_bottom="O", termination_shift=1)
    # --8<-- [end:first-interface-materials-surfaces]

    # --8<-- [start:first-interface-search]
    search = search_interfaces(
        a, b, max_principal_strain=0.15, max_supercell_index=12,
        max_atoms=1000, max_candidates=500, mismatch_weight=0.5,
    )
    if not search.candidates:
        raise RuntimeError(search.summary())
    # --8<-- [end:first-interface-search]

    # --8<-- [start:first-interface-build-export]
    # Build the top match. The second periodic contact inherits the 1.5 Å gap.
    selected = search.top(1)[0]
    interface = selected.build(alpha=0.5, gap=1.5, translation=(0.0, 0.0))
    name = "first-interface_0000"
    structure = output / f"{name}.vasp"
    write(structure, interface.to_ase(), format="vasp")

    # Save by name so you can recover the same geometry without another search.
    with open_project(project_dir) as project:
        project.save(search, name="lif-li2o-100")
        project.save(interface, name=name)
        saved = project.load(name)
    # --8<-- [end:first-interface-build-export]

    write_csv(output / "interfaces.csv", ("scientific_id", "stage", "area_A2", "n_atoms"),
              (saved.scientific_id, saved.stage, saved.area_A2, saved.n_atoms))
    print(f"Built {saved.n_atoms} atoms from {len(search.candidates)} matches. Inspect {structure}")
    return write_run_summary(
        project_dir, "lif-li2o-100", ["lif", "li2o"], candidate_count=len(search.candidates),
        interface=saved.scientific_id, interface_stage=saved.stage,
    )


if __name__ == "__main__":
    args = parse_args("first-interface", __doc__)
    run(args.work_dir, reset=args.reset)
