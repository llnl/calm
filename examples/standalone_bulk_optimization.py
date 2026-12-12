"""Optimize ASE Cu with EMT, generate a surface, and export the bulk.

Run from the repository root after installing CALM's scientific dependencies:

    PYTHONPATH=. SPGLIB_OLD_ERROR_HANDLING=False python examples/standalone_bulk_optimization.py

EMT is used to demonstrate the standalone workflow; it is not a claim of
validated calculator suitability for quantitative Cu calculations.
"""

from __future__ import annotations

from ase.calculators.emt import EMT
from ase.io import write

from calm import Material, optimize_bulk
from calm.slab.surface import generate_surfaces
from calm.structure.tutorials import tutorial_structure


def main() -> None:
    bulk = Material.from_ase(tutorial_structure("cu"))
    result = optimize_bulk(bulk, calculator=EMT())
    print(result)

    if not result.converged or result.material is None:
        raise RuntimeError("Cu optimization did not converge; no surfaces were generated.")

    print("Optimized bulk:", result.material)
    print("Final energy (eV):", result.final_energy_eV)
    print("Optimized lattice parameters (angstrom):", result.material.to_ase().cell.lengths())

    surfaces = generate_surfaces(
        result.material,
        miller=(1, 0, 0),
        layers=3,
        vacuum=10.0,
    )
    print("Generated surfaces:", surfaces)

    write("optimized-cu.extxyz", result.material.to_ase(), format="extxyz")
    print("Wrote optimized-cu.extxyz")


if __name__ == "__main__":
    main()
