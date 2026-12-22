"""Relax the best sampled registry at fixed cell and check convergence."""

import numpy as np

import calm
from _study import SELECT, START, registry_optimum, refinement_directory, require, stage


def main() -> None:
    root, output = refinement_directory("07  Relax the selected registry at fixed cell", "relaxed")
    fixed = calm.RelaxSettings(fmax=0.05, steps=200, relax_cell=False)
    require(root, START, SELECT, "06_refine_registry.py")
    with calm.open_project(root / "cu-ni.calm", create=False) as project:
        refined = registry_optimum(project)
        if {stage("relaxation"), stage("relaxed")}.intersection(project.names()):
            raise SystemExit("Preserving existing relaxation records. Check the study before continuing.")
        relaxation = project.calculate(refined, operation="relax_interface", settings=fixed,
                                         name=stage("relaxation"), reuse=True)
        if not relaxation.converged:
            name = next(event["saved_name"] for event in reversed(project.history(relaxation))
                        if event.get("requested_name") == stage("relaxation"))
            raise SystemExit(
                f"Saved {name} ({relaxation.termination_reason}, steps taken {relaxation.n_steps}).\n"
                f"Maximum force {relaxation.max_force_eV_per_A:.6f} eV/Å, target {fixed.fmax:g} eV/Å.\n"
                "Increase steps in 07_relax_interface.py and retry from the saved registry with\n"
                "python 07_relax_interface.py"
            )
        relaxed = relaxation.require_source(refined, settings=fixed).require_converged()
        if not np.allclose(relaxed.to_ase().cell, refined.to_ase().cell, rtol=0, atol=1e-10):
            raise RuntimeError("The coherent cell changed during fixed-cell relaxation.")
        project.save(relaxed, name=stage("relaxed"))
        calm.export(relaxed, output / "relaxed/POSCAR", metadata="json", track_in=project)
    print(f"Converged after {relaxation.n_steps} steps")
    print(f"Maximum force   {relaxation.max_force_eV_per_A:.6f} eV/Å")
    print(f"Target          {fixed.fmax:.6f} eV/Å")
    print("Results   relaxed/POSCAR and POSCAR.json\n")


if __name__ == "__main__":
    main()
