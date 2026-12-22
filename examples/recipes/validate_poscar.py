"""Check the ionic interface POSCAR against its saved CALM occurrence."""

from hashlib import sha256
import json

from ase.io import read
import numpy as np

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
    member, = json.loads(companion.read_text(encoding="utf-8"))["members"]
    if member["path"] != poscar.name or member["sha256"] != sha256(poscar.read_bytes()).hexdigest():
        raise SystemExit("POSCAR filename or checksum differs from the JSON companion.")
    if member["scientific_id"] != model.scientific_id or member["occurrence_id"] != model.candidate.occurrence_id:
        raise SystemExit("The companion identifies a different geometry or search occurrence.")

    # POSCAR groups sites by species. Row i came from source site order[i].
    source = model.to_ase()
    exported = read(poscar, format="vasp")
    order = member["output_to_source"]
    if len(exported) != model.n_atoms or sorted(order) != list(range(len(source))):
        raise SystemExit("Check the atom count and output_to_source permutation.")
    symbols = exported.get_chemical_symbols()
    if symbols != member["species"] or symbols != source[order].get_chemical_symbols():
        raise SystemExit("Species disagree in POSCAR order.")
    if not np.allclose(exported.cell, source.cell, rtol=0, atol=1e-10):
        raise SystemExit("The POSCAR cell differs from the saved cell.")
    if not np.allclose(exported.positions, source.positions[order], rtol=0, atol=1e-10):
        raise SystemExit("Coordinates disagree in POSCAR order.")

    print("Verified checksum, scientific ID and occurrence ID")
    print(f"Verified cell, species and positions for {len(exported)} atoms")
    print(f"First five POSCAR rows came from source sites {order[:5]} (zero-based)")


if __name__ == "__main__":
    main()
