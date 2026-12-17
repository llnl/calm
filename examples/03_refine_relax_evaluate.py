"""Lesson 3. Use ASE EMT to demonstrate Cu/Ni workflow mechanics and reference bookkeeping."""

from pathlib import Path

from calm import (
    EnergyConvention, Material, Potential, RelaxSettings, derive_interfacial_energy,
    evaluate_energy, evaluate_reference_energies, generate_surfaces, open_project,
    optimize_bulk, relax_interface, scan_strain_partition, search_interfaces,
    search_registry, tutorial_structure,
)
from _support import parse_args, prepare_directory, write_energy_tables, write_run_summary


def run(work_dir: Path, *, reset: bool = False) -> dict[str, object]:
    root = prepare_directory(work_dir, reset=reset)
    output = root / "outputs"
    project_dir = root / "refine-relax-evaluate.calm"

    # --8<-- [start:refine-configure-materials]
    # Use the same demonstration potential for the bulks, interface and references.
    potential = Potential(family="ase", model="EMT")
    surfaces = []
    for name in ("cu", "ni"):
        bulk = Material.from_ase(tutorial_structure(name))
        result = optimize_bulk(bulk, potential=potential, relax_cell=False, steps=100)
        if not result.converged:
            raise RuntimeError(f"Bulk optimization failed for {name}.")
        surface = generate_surfaces(result.material, miller=(1, 0, 0), layers=2, vacuum=8.0).one()
        surfaces.append(surface)
    # --8<-- [end:refine-configure-materials]

    search = search_interfaces(
        *surfaces, max_principal_strain=0.05, max_supercell_index=2,
        max_atoms=100, max_candidates=1, surface_symmetry_mode="identity_only",
    )
    shortlist = search.pareto.top(1)
    if not shortlist:
        raise RuntimeError(search.summary())
    interface = shortlist[0].build(alpha=0.4, gap=2.4, periodic_gap=9.0, translation=(0.2, 0.35))

    # --8<-- [start:refine-strain-registry]
    # Choose how to share strain, then search in-plane shifts at that partition.
    strain = scan_strain_partition(
        interface, potential=potential, alphas=(0.0, 0.5, 1.0),
        target_metric="potential_energy_density_eV_per_A2",
    )
    if strain.status != "completed" or strain.best_interface is None:
        raise RuntimeError(f"Strain scan did not complete: {strain.status}")
    registry = search_registry(
        strain.best_interface, potential=potential, steps=16, translation_step=0.08, seed=20260801,
    )
    if registry.status != "completed" or registry.best_interface is None:
        raise RuntimeError(f"Registry search did not complete: {registry.status}")
    registry.write_table(output / "refinement-registry.csv")
    # --8<-- [end:refine-strain-registry]

    # --8<-- [start:refine-relaxation]
    fixed_cell = RelaxSettings(fmax=0.5, steps=100, relax_cell=False)
    relaxation = relax_interface(registry.best_interface, potential=potential, settings=fixed_cell)
    if not relaxation.converged:
        raise RuntimeError(relaxation.termination_reason)
    # --8<-- [end:refine-relaxation]

    # --8<-- [start:refine-energies]
    # Average over the two periodic contacts, which start with different gaps.
    convention = EnergyConvention(formula="work_of_adhesion_relaxed_surfaces", n_interfaces=2)
    references = evaluate_reference_energies(
        relaxation, convention=convention, potential=potential, surface_relaxation=fixed_cell,
    )
    raw = evaluate_energy(relaxation.interface, potential=potential)
    energy = derive_interfacial_energy(raw, references, convention=convention)
    # --8<-- [end:refine-energies]

    with open_project(project_dir, potential=potential) as project:
        project.save(search, name="cu-ni-100-emt")
        project.save(strain, name="strain")
        project.save(registry, name="registry")
        project.save(relaxation, name="relaxation")
        project.save(energy, name="adhesion")

    write_energy_tables(output, relaxation, references, raw, energy)
    print(f"Contact area A = {relaxation.interface.area_A2:.4f} Å²")
    print(f"EMT demonstration work of adhesion = {energy.value_J_per_m2:.4f} J/m²")
    print(f"Inspect {output / 'work-of-adhesion.csv'}")
    return write_run_summary(
        project_dir, "cu-ni-100-emt", ["cu", "ni"], calculator="ase:EMT",
        reference_convention=convention.formula, refinement_ok=True,
        relaxation_results=1, raw_energy_results=1, thermodynamic_results=1,
    )


if __name__ == "__main__":
    args = parse_args("refine-relax-evaluate", __doc__)
    run(args.work_dir, reset=args.reset)
