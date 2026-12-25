"""Relax the best sampled registry at fixed cell and check convergence."""

import numpy as np

import calm
from _study import JOINED_FMAX, SELECT, START, check_alias, registry_optimum, refinement_directory, require, stage


def main() -> None:
    root, output = refinement_directory("07  Relax the selected registry at fixed cell", None)
    fixed = calm.RelaxSettings(fmax=JOINED_FMAX, steps=200, relax_cell=False)
    require(root, START, SELECT, "06_refine_registry.py")
    with calm.open_project(root / "cu-ni.calm", create=False) as project:
        refined = registry_optimum(project)
        saved = project.names()
        target = output / "relaxed/POSCAR"
        reused = stage("relaxation") in saved
        if reused:
            check = project.check_reuse(refined, operation="relax_interface", settings=fixed,
                                        name=stage("relaxation"))
            if check["decision"] != "verified":
                raise SystemExit(f"Cannot reuse relaxation: {check['reason']}. Check the study.")
            relaxation = project.load(stage("relaxation"))
            if not isinstance(relaxation, calm.RelaxationResult):
                raise SystemExit("Expected a named relaxation result.")
        else:
            if stage("relaxed") in saved or target.parent.exists():
                raise SystemExit("Preserving existing relaxation artifacts. Check the study.")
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
        uid = project.potential.identity()["calculator_uid"]
        relaxation.require_source(refined, settings=fixed, calculator_uid=uid)
        check_alias(project, stage("refined"), relaxation.input_interface)
        relaxed = relaxation.require_converged()
        if not np.allclose(relaxed.to_ase().cell, refined.to_ase().cell, rtol=0, atol=1e-10):
            raise RuntimeError("The coherent cell changed during fixed-cell relaxation.")
        if stage("relaxed") in saved:
            check_alias(project, stage("relaxed"), relaxed)
        if target.exists() and target.with_suffix(".json").exists():
            calm.verify_export(target, source=relaxed)
        elif target.exists() or any(target.with_suffix(ext).exists() for ext in (".json", ".yaml")):
            # Keep any incomplete files untouched and publish a separate verified pair.
            target = target.parent / "retry-1/POSCAR"
            if target.exists():
                calm.verify_export(target, source=relaxed)
        if stage("relaxed") not in saved:
            project.save(relaxed, name=stage("relaxed"))
        if not target.exists():
            calm.export(relaxed, target, metadata="json", track_in=project)
            calm.verify_export(target, source=relaxed)
    if reused:
        print("Reused the verified saved relaxation.")
    print(f"Converged after {relaxation.n_steps} steps")
    print(f"Maximum force   {relaxation.max_force_eV_per_A:.6f} eV/Å")
    print(f"Target          {fixed.fmax:.6f} eV/Å")
    print(f"Results   {target.relative_to(root)} and POSCAR.json\n")


if __name__ == "__main__":
    try:
        main()
    except (calm.ProjectPersistenceError, ValueError, OSError) as error:
        raise SystemExit(f"{error} Check the saved relaxation.") from None
