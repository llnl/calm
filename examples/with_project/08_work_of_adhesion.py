"""Compute mean work of adhesion against two relaxed surface references."""

from math import isclose

import calm
from _study import JOINED_FMAX, SELECT, START, check_alias, joined_energy, refinement_directory, require, stage


def main() -> None:
    root, output = refinement_directory("08  Calculate the mean work of adhesion with EMT", "adhesion.csv")
    vacuum = 8.0  # Å per side, applied only to the isolated references.
    fixed = calm.RelaxSettings(fmax=0.05, steps=200, relax_cell=False)
    require(root, START, SELECT, "06_refine_registry.py", "07_relax_interface.py")
    with calm.open_project(root / "cu-ni.calm", create=False) as project:
        relaxation, raw = joined_energy(project, fmax=JOINED_FMAX)
        relaxed = relaxation.require_converged()
        convention = calm.EnergyConvention(formula="work_of_adhesion_relaxed_surfaces", n_interfaces=2)
        saved = project.names()
        if stage("refs") in saved:
            refs = project.load(stage("refs"))
            if not isinstance(refs, calm.ReferenceEnergySet):
                raise SystemExit("Expected calculated surface references.")
        else:
            with project.record():
                refs = calm.evaluate_reference_energies(
                    relaxation, potential=project.potential, convention=convention, reference_vacuum=vacuum,
                    surface_relaxation=fixed,
                )
            project.save(refs, name=stage("refs"))
        refs.require_source(relaxation, convention=convention, calculator_uid=raw.calculator_evidence["calculator_uid"],
                            reference_vacuum=vacuum, surface_relaxation=fixed)
        check_alias(project, stage("relaxed"), refs.interface)
        for ref in refs.references:
            evidence = ref.convergence_evidence
            if not evidence["converged"] or not evidence["cell_fixed"]:
                raise SystemExit(f"Check the fixed-cell reference relaxation for side {ref.side}.")
        if stage("adhesion") in saved:
            adhesion = calm.derive_interfacial_energy(raw, refs, convention=convention)
            check_alias(project, stage("adhesion"), adhesion)
        else:
            with project.record():
                adhesion = calm.derive_interfacial_energy(raw, refs, convention=convention)

        # The two contacts share the same in-plane area. Their energies can differ.
        area = relaxed.area_A2
        energies = {ref.side: ref.total_energy_eV for ref in refs.references}
        mean = (energies["a"] + energies["b"] - raw.total_energy_eV) / (2 * area)
        if not isclose(mean * 16.02176634, adhesion.value_J_per_m2, rel_tol=1e-7):
            raise RuntimeError("Check the reference sign, area, units and contact count.")
        if stage("adhesion") not in saved:
            project.save(adhesion, name=stage("adhesion"))
        calm.export([dict(occurrence_id=relaxed.candidate.occurrence_id, interface_id=relaxed.scientific_id,
                          calculator_uid=raw.calculator_evidence["calculator_uid"], formula=convention.formula,
                          reference_vacuum_A=vacuum, surface_fmax_eV_per_A=fixed.fmax, surface_steps=fixed.steps,
                          joined_converged=relaxation.converged, surfaces_converged=all(
                              ref.convergence_evidence["converged"] for ref in refs.references
                          ), mean_eV_per_A2=mean,
                          cu_eV=energies["a"], ni_eV=energies["b"], joined_eV=raw.total_energy_eV,
                          area_A2=area, contacts=2, mean_J_per_m2=adhesion.value_J_per_m2)], output / "adhesion.csv")
    print("Relaxed references and joined interface")
    print(f"Cu slab     {energies['a']:.6f} eV")
    print(f"Ni slab     {energies['b']:.6f} eV")
    print(f"Joined      {raw.total_energy_eV:.6f} eV")
    print(f"Contacts    2 × {area:.6f} Å²")
    print(f"\nEMT mean    {adhesion.value_J_per_m2:.6f} J/m²")
    print("Results   adhesion.csv\n")


if __name__ == "__main__":
    try:
        main()
    except (calm.ProjectPersistenceError, calm.IncompatibleReferenceError, ValueError) as error:
        raise SystemExit(f"{error} Check the saved references.") from None
