"""Relax the best sampled registry at fixed cell and check convergence."""

import numpy as np

import calm
from _study import SELECT, START, check_registry, require, work_directory


def main() -> None:
    root = work_directory("06  Relax the selected registry at fixed cell", "relaxed")
    fixed = calm.RelaxSettings(fmax=0.05, steps=200, relax_cell=False)
    require(root, START, SELECT, "05_refine_registry.py")
    with calm.open_project(root / "cu-ni.calm") as project:
        refined = project.load("refined")
        check_registry(project, refined)
        relaxation = project.calculate(refined, operation="relax_interface", settings=fixed)
        # Keep terminal evidence even when the force criterion is not met.
        project.save(relaxation, name="relaxation")
        relaxed = relaxation.require_converged()
        if not np.allclose(relaxed.to_ase().cell, refined.to_ase().cell, rtol=0, atol=1e-10):
            raise RuntimeError("The coherent cell changed during fixed-cell relaxation.")
        project.save(relaxed, name="relaxed")
        calm.export(relaxed, root / "relaxed/POSCAR", metadata="json", track_in=project)
    print(f"Converged after {relaxation.n_steps} steps")
    print(f"Maximum force   {relaxation.max_force_eV_per_A:.6f} eV/Å")
    print(f"Target          {fixed.fmax:.6f} eV/Å")
    print("Results   relaxed/POSCAR and POSCAR.json\n")


if __name__ == "__main__":
    main()
