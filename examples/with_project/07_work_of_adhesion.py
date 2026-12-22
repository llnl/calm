"""Compute mean work of adhesion against two relaxed surface references."""

from math import isclose

import calm
from _study import SELECT, START, check_registry, require, work_directory


def main() -> None:
    root = work_directory("07  Calculate the mean work of adhesion with EMT", "adhesion.csv")
    vacuum = 8.0  # Å per side, applied only to the isolated references.
    fixed = calm.RelaxSettings(fmax=0.05, steps=200, relax_cell=False)
    require(root, START, SELECT, "05_refine_registry.py", "06_relax_interface.py")
    with calm.open_project(root / "cu-ni.calm", create=False) as project:
        relaxation = project.load("relaxation")
        relaxed = relaxation.require_converged()
        check_registry(project, project.load("refined"), relaxation)
        raw = project.calculate(relaxed)
        convention = calm.EnergyConvention(formula="work_of_adhesion_relaxed_surfaces", n_interfaces=2)
        with project.record():
            refs = calm.evaluate_reference_energies(
                relaxation, potential=project.potential, convention=convention, reference_vacuum=vacuum,
                surface_relaxation=fixed,
            )
        for ref in refs.references:
            evidence = ref.convergence_evidence
            if not evidence["converged"] or not evidence["cell_fixed"]:
                raise SystemExit(f"Check the fixed-cell reference relaxation for side {ref.side}.")
        with project.record():
            adhesion = calm.derive_interfacial_energy(raw, refs, convention=convention)

        # The two contacts share the same in-plane area. Their energies can differ.
        area = relaxed.area_A2
        energies = {ref.side: ref.total_energy_eV for ref in refs.references}
        mean = (energies["a"] + energies["b"] - raw.total_energy_eV) / (2 * area)
        if not isclose(mean * 16.02176634, adhesion.value_J_per_m2, rel_tol=1e-7):
            raise RuntimeError("Check the reference sign, area, units and contact count.")
        project.save(raw, name="raw")
        project.save(refs, name="refs")
        project.save(adhesion, name="adhesion")
        calm.export([dict(cu_eV=energies["a"], ni_eV=energies["b"], joined_eV=raw.total_energy_eV,
                          area_A2=area, contacts=2, mean_J_per_m2=adhesion.value_J_per_m2)], root / "adhesion.csv")
    print("Relaxed references and joined interface")
    print(f"Cu slab     {energies['a']:.6f} eV")
    print(f"Ni slab     {energies['b']:.6f} eV")
    print(f"Joined      {raw.total_energy_eV:.6f} eV")
    print(f"Contacts    2 × {area:.6f} Å²")
    print(f"\nEMT mean    {adhesion.value_J_per_m2:.6f} J/m²")
    print("Results   adhesion.csv\n")


if __name__ == "__main__":
    main()
