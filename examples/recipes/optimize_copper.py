"""Optimize ASE Cu with EMT, generate a surface, and export the bulk.

From this directory, run

    python optimize_copper.py

EMT is used to demonstrate the standalone workflow; it is not a claim of
validated calculator suitability for quantitative Cu calculations.
"""

from __future__ import annotations

from ase.calculators.emt import EMT
from ase.io import write

from calm import Material, generate_surfaces, optimize_bulk, tutorial_structure


if __package__:
    from ._support import prepare_directory, recipe_output
else:
    from _support import prepare_directory, recipe_output


def main() -> None:
    directory = recipe_output("copper", "Cu   Optimize the bulk with EMT")
    output = directory / "optimized-cu.extxyz"
    prepare_directory(directory)
    bulk = Material.from_ase(tutorial_structure("cu"))
    result = optimize_bulk(bulk, calculator=EMT())

    optimized = result.require_converged()
    print(f"Converged after {result.n_steps} steps")
    print(f"Final energy   {result.final_energy_eV:.6f} eV")
    print("Cell (Å)      ", optimized.to_ase().cell.lengths().round(5))

    surfaces = generate_surfaces(
        optimized,
        miller=(1, 0, 0),
        layers=3,
        vacuum=10.0,
    )
    print(f"Cu(100) terminations   {len(surfaces)}")

    write(output, optimized.to_ase(), format="extxyz")
    print("Wrote optimized-cu.extxyz")


if __name__ == "__main__":
    main()
