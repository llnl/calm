"""Check the ionic interface POSCAR against its saved CALM occurrence."""

import calm
from _support import recipe_output


def main() -> None:
    root = recipe_output("first-interface", "LiF/Li₂O   Verify the exported POSCAR")
    name = "first-interface_0000"
    poscar = root / f"{name}.vasp"
    companion = root / f"{name}.vasp.json"
    study = root / "first-interface.calm"
    if not (poscar.is_file() and companion.is_file() and study.is_dir()):
        raise SystemExit(
            "Missing geometry, companion or project. For a fresh run, choose an unused OUTPUT "
            "in _support.py and run\npython ionic_interface.py\npython validate_poscar.py"
        )

    with calm.open_project(study, read_only=True) as project:
        model = project.load(name)
    try:
        calm.verify_export(poscar, source=model)
    except ValueError as error:
        raise SystemExit(str(error)) from None

    # POSCAR groups sites by species. Row i came from source site order[i].
    member, = calm.read_export_metadata(companion)["members"]
    order = member["output_to_source"]
    print("Verified checksum, scientific ID and occurrence ID")
    print(f"Verified cell, species and positions for {model.n_atoms} atoms")
    print(f"First five POSCAR rows came from source sites {order[:5]} (zero-based)")


if __name__ == "__main__":
    main()
