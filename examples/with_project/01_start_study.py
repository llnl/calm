"""Prepare the bulks once and save the first two ordered searches."""

import calm
from _study import BOUNDS, CU100, NI110, NI111, LAYERS, PAIRS, START, partial_start, report, work_directory


def main() -> None:
    root = work_directory("01  Save two Cu(100) searches with ASE EMT")
    path = root / "cu-ni.calm"
    potential = calm.Potential(family="ase", model="EMT")
    existing = partial_start(path, potential) if path.exists() else None
    with calm.open_project(path, potential=potential, create=not path.exists()) as project:
        if existing:
            pair, seed = existing
            cu, ni = seed.surface_a.material, seed.surface_b.material
            print(f"Using the prepared bulks stored in {PAIRS[pair]}")
        else:
            cu, ni = prepare_bulks(project)

        # Four stacking repeats, unique shift-zero faces. See _study.py for BOUNDS.
        study = project.orientations("", cu, ni, layers=LAYERS, settings=BOUNDS)
        sweep = study.extend(millers_a=[CU100], millers_b=[NI110, NI111],
                             shifts_a={CU100: 0}, shifts_b={NI110: 0, NI111: 0})
        for pair in sweep.reused_pairs:
            print(f"Reusing {PAIRS[pair]}")
        report(sweep, START)
    print("\nSaved 100-110 and 100-111 in cu-ni.calm")
    print("Next   python 02_reopen_and_select.py\n")


def prepare_bulks(project):
    # Later registry calculations require calculator-backed bulk provenance.
    # Keep the supplied lattice parameters and relax only the atomic positions.
    settings = calm.BulkOptimizationSettings(relax_cell=False, steps=100)
    materials = []
    for name in ("cu", "ni"):
        source = calm.Material.from_ase(calm.tutorial_structure(name))
        result = project.calculate(source, operation="optimize_bulk", settings=settings,
                                   name=f"{name}-prep", reuse=True)
        materials.append(result.require_converged())
    return materials


if __name__ == "__main__":
    try:
        main()
    except (calm.CalculationError, calm.ProjectPersistenceError, calm.UnsupportedOperationError, ValueError) as error:
        raise SystemExit(f"{error} Check the original study settings.") from None
