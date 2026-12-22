"""Optimize ASE Cu with EMT, generate a surface, and export the bulk.

From this directory, run

    python optimize_copper.py

EMT is used to demonstrate the standalone workflow; it is not a claim of
validated calculator suitability for quantitative Cu calculations.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from ase.calculators.emt import EMT
from ase.io import write

from calm import Material, generate_surfaces, optimize_bulk, tutorial_structure


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-dir", type=Path, default=Path(__file__).resolve().parents[1] / "work/copper")
    output = parser.parse_args().work_dir / "optimized-cu.extxyz"
    if output.exists():
        parser.error("Choose a fresh --work-dir, for example --work-dir ../work/copper-2")
    bulk = Material.from_ase(tutorial_structure("cu"))
    result = optimize_bulk(bulk, calculator=EMT())

    if not sys.stdout.isatty():
        print(result)
    optimized = result.require_converged()

    if sys.stdout.isatty():
        print("Cu optimization converged")
    else:
        print("Optimized bulk:", optimized)
    print("Final energy (eV):", result.final_energy_eV)
    if sys.stdout.isatty():
        print("Cell (Å)", optimized.to_ase().cell.lengths().round(5))
    else:
        print("Optimized lattice parameters (angstrom):", optimized.to_ase().cell.lengths())

    surfaces = generate_surfaces(
        optimized,
        miller=(1, 0, 0),
        layers=3,
        vacuum=10.0,
    )
    if sys.stdout.isatty():
        print("Cu(100) terminations", len(surfaces))
    else:
        print("Generated surfaces:", surfaces)

    output.parent.mkdir(parents=True, exist_ok=True)
    write(output, optimized.to_ase(), format="extxyz")
    print("Wrote optimized-cu.extxyz")


if __name__ == "__main__":
    main()
