"""Measure mean interfacial excess relative to two coherently strained bulks."""

from math import isclose

import calm
from _study import JOINED_FMAX, SELECT, START, check_alias, joined_energy, refinement_directory, require, stage


def main() -> None:
    root, output = refinement_directory("09  Calculate mean interfacial energy with EMT", "interfacial-energy.csv")
    require(root, START, SELECT, "06_refine_registry.py", "07_relax_interface.py")
    potential = calm.Potential("ase", "EMT")
    convention = calm.EnergyConvention(formula="interface_excess_strained_bulk", n_interfaces=2)

    with calm.open_project(root / "cu-ni.calm", potential=potential, create=False) as project:
        # Lesson 08 is optional. Both energy comparisons use the same joined state.
        relaxation, raw = joined_energy(project, fmax=JOINED_FMAX)
        relaxed = relaxation.require_converged()

        # CALM deforms each periodic parent bulk to the strain of its side in
        # the joined cell, keeping fractional coordinates fixed. No free surfaces.
        saved = project.names()
        if stage("strained-bulks") in saved:
            refs = project.load(stage("strained-bulks"))
            if not isinstance(refs, calm.ReferenceEnergySet) or refs.origin != "calculated_strained_bulk":
                raise SystemExit("Expected calculated strained bulk references. Check the study.")
        else:
            with project.record():
                refs = calm.evaluate_reference_energies(relaxation, potential=potential, convention=convention)
            project.save(refs, name=stage("strained-bulks"))

        refs.require_source(relaxation, convention=convention, calculator_uid=raw.calculator_evidence["calculator_uid"])
        check_alias(project, stage("relaxed"), refs.interface)
        if stage("interface-excess") in saved:
            result = calm.derive_interfacial_energy(raw, refs, convention=convention)
            if project.lineage(result).root_content_id != project.lineage(stage("interface-excess")).root_content_id:
                raise SystemExit("Preserving a different interface-excess result. Check the study.")
        else:
            with project.record():
                result = calm.derive_interfacial_energy(raw, refs, convention=convention)

        # n counts formula units in the joined cell. Each mu is a strained
        # bulk energy per formula unit (one atom here).
        by_side = {ref.side: ref for ref in refs.references}
        cu, ni = by_side["a"], by_side["b"]
        n_cu, n_ni = cu.n_formula_units, ni.n_formula_units
        mu_cu, mu_ni = cu.energy_eV_per_formula_unit, ni.energy_eV_per_formula_unit
        excess = raw.total_energy_eV - (n_cu * mu_cu + n_ni * mu_ni)
        area = relaxed.to_ase().cell.area(2)  # Å² spanned by the first two cell vectors
        mean = excess / (2 * area)
        if not (isclose(mean, result.value_eV_per_A2, abs_tol=1e-12)
                and isclose(mean * 16.02176634, result.value_J_per_m2, abs_tol=1e-12)):
            raise RuntimeError("Check bulk multiplicities, sign, area, contact count and units.")
        if stage("interface-excess") not in saved:
            project.save(result, name=stage("interface-excess"))
        calm.export([dict(
            occurrence_id=relaxed.candidate.occurrence_id, interface_id=relaxed.scientific_id,
            calculator_uid=raw.calculator_evidence["calculator_uid"], formula=convention.formula,
            n_cu=n_cu, n_ni=n_ni, mu_cu_eV=mu_cu, mu_ni_eV=mu_ni,
            joined_eV=raw.total_energy_eV, excess_eV=excess, area_A2=area, contacts=2,
            mean_eV_per_A2=mean, mean_J_per_m2=result.value_J_per_m2,
        )], output / "interfacial-energy.csv")

    print("Coherently strained bulk references")
    print(f"Cu   {n_cu} × {mu_cu:.8f} eV per formula unit")
    print(f"Ni   {n_ni} × {mu_ni:.8f} eV per formula unit")
    print(f"Joined             {raw.total_energy_eV:.6f} eV")
    print(f"Joined minus bulk  {excess:.6f} eV")
    print(f"Two contacts       2 × {area:.6f} Å²")
    print(f"Mean excess        {mean:.8f} eV/Å² = {result.value_J_per_m2:.6f} J/m²")
    print("The two contacts can differ. EMT illustrates the calculation.")
    print("Results   interfacial-energy.csv\n")


if __name__ == "__main__":
    try:
        main()
    except (calm.ProjectPersistenceError, calm.IncompatibleReferenceError, ValueError) as error:
        raise SystemExit(f"{error} Check the saved model and calculator.") from None
