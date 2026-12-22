"""Prepare the bulks once and save the first two ordered searches."""

import calm
from _study import BOUNDS, CU100, NI110, NI111, LAYERS, PAIRS, START, partial_start, save_sweep, work_directory


def main() -> None:
    root = work_directory("01  Save two Cu(100) searches with ASE EMT")
    path = root / "cu-ni.calm"
    potential = calm.Potential(family="ase", model="EMT")
    if path.exists():
        pair, seed = partial_start(path, potential)
        cu, ni = seed.surface_a.material, seed.surface_b.material
        missing = [hkl for hkl in (NI110, NI111) if hkl != pair[1]]
        print(f"Reusing {PAIRS[pair]} and its prepared bulks")
    else:
        cu, ni = prepare_bulks(potential)
        missing = [NI110, NI111]

    # Four stacking repeats, unique shift-zero faces. See _study.py for BOUNDS.
    sweep = calm.search_orientations(cu, ni, millers_a=[CU100], millers_b=missing,
                                     layers=LAYERS, settings=BOUNDS)
    save_sweep(path, sweep, START, potential=potential)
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
