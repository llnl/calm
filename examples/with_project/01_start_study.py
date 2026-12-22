"""Prepare the bulks once and save the first two ordered searches."""

import calm
from _study import BOUNDS, CU100, NI110, NI111, LAYERS, PAIRS, START, partial_start, report, work_directory


def main() -> None:
    root = work_directory("01  Save two Cu(100) searches with ASE EMT")
    path = root / "cu-ni.calm"
    potential = calm.Potential(family="ase", model="EMT")
    existing = partial_start(path, potential) if path.exists() else None
    if existing:
        pair, seed = existing
        cu, ni = seed.surface_a.material, seed.surface_b.material
        print(f"Reusing {PAIRS[pair]} and its prepared bulks")
    else:
        cu, ni = prepare_bulks(potential)

    # Four stacking repeats, unique shift-zero faces. See _study.py for BOUNDS.
    with calm.open_project(path, potential=potential, create=not path.exists()) as project:
        study = project.orientations("", cu, ni, layers=LAYERS, settings=BOUNDS)
        sweep = study.extend(millers_a=[CU100], millers_b=[NI110, NI111],
                             shifts_a={CU100: 0}, shifts_b={NI110: 0, NI111: 0})
        report(sweep, START)
    print("\nSaved 100-110 and 100-111 in cu-ni.calm")
    print("Next   python 02_reopen_and_select.py\n")


def prepare_bulks(potential):
    # Later registry calculations require calculator-backed bulk provenance.
    # Keep the supplied lattice parameters and relax only the atomic positions.
    materials = []
    for name in ("cu", "ni"):
        result = calm.optimize_bulk(calm.tutorial_structure(name), potential=potential,
                                    relax_cell=False, steps=100)
        materials.append(result.require_converged())
    return materials


if __name__ == "__main__":
    main()
