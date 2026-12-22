"""Prepare the bulks once and save the first two ordered searches."""

import calm
from _study import BOUNDS, CU100, NI110, NI111, PAIRS, check_sweep, work_directory


def main() -> None:
    root = work_directory("cu-ni.calm")
    potential = calm.Potential(family="ase", model="EMT")
    # Later registry calculations require calculator-backed bulk provenance.
    # Keep the supplied lattice parameters and relax only the atomic positions.
    materials = []
    for name in ("cu", "ni"):
        result = calm.optimize_bulk(calm.tutorial_structure(name), potential=potential,
                                    relax_cell=False, steps=100)
        materials.append(result.require_converged())
    cu, ni = materials

    # Four stacking repeats, unique shift-zero faces. See _study.py for BOUNDS.
    sweep = calm.search_orientations(cu, ni, millers_a=[CU100], millers_b=[NI110, NI111],
                                     layers=4, settings=BOUNDS)
    check_sweep(sweep)
    with calm.open_project(root / "cu-ni.calm", potential=potential) as project:
        for pair, search in sweep.searches.items():
            project.save(search, name=PAIRS[pair])
    print("Saved 100-110 and 100-111 in cu-ni.calm")


if __name__ == "__main__":
    main()
