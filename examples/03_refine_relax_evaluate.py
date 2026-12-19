"""Lesson 3. Refine a Cu/Ni bicrystal and calculate work of adhesion with ASE EMT."""

from pathlib import Path

import calm
from _support import parse_args, prepare_directory, show_stage, write_energy_report


def run(work_dir: Path, *, reset: bool = False, show_stages: bool = False) -> dict[str, object]:
    root = prepare_directory(work_dir, reset=reset)
    output = root / "outputs"

    show_stage("Prepare Cu and Ni surfaces", enabled=show_stages)
    # Use one demonstration potential for both bulks, the interface and the references.
    potential = calm.Potential(family="ase", model="EMT")
    surfaces = []
    for name in ("cu", "ni"):
        bulk = calm.tutorial_structure(name)
        result = calm.optimize_bulk(bulk, potential=potential, relax_cell=False, steps=100)
        if not result.converged:
            raise RuntimeError(f"Bulk optimization failed for {name}.")
        surface = calm.generate_surfaces(result.material, miller=(1, 0, 0), layers=2).one()
        surfaces.append(surface)

    show_stage("Match and build", enabled=show_stages)
    search = calm.search_interfaces(
        *surfaces, max_principal_strain=0.05, max_supercell_index=2,
        max_atoms=100, max_candidates=1, surface_symmetry_mode="identity_only",
    )
    shortlist = search.pareto.top(1)
    if not shortlist:
        raise RuntimeError(search.summary())
    # Start both periodic contacts at 2.4 Å.
    interface = shortlist[0].build(alpha=0.4, gap=2.4, translation=(0.2, 0.35))

    show_stage("Refine strain and registry", enabled=show_stages)
    # Choose how to share strain, then vary the in-plane shift at that partition.
    strain = calm.scan_strain_partition(
        interface, potential=potential, alphas=(0.0, 0.5, 1.0),
        target_metric="potential_energy_density_eV_per_A2",
    )
    if strain.status != "completed" or strain.best_interface is None:
        raise RuntimeError(f"Strain scan did not complete: {strain.status}")
    registry = calm.search_registry(
        strain.best_interface, potential=potential, steps=16, translation_step=0.08, seed=20260801,
    )
    if registry.status != "completed" or registry.best_interface is None:
        raise RuntimeError(f"Registry search did not complete: {registry.status}")
    registry.write_table(output / "refinement-registry.csv")

    show_stage("Relax at fixed cell", enabled=show_stages)
    # Relax the atoms while keeping the matched cell fixed.
    fixed_cell = calm.RelaxSettings(fmax=0.5, steps=100, relax_cell=False)
    relaxation = calm.relax_interface(registry.best_interface, potential=potential, settings=fixed_cell)
    if not relaxation.converged:
        raise RuntimeError(relaxation.termination_reason)
    print(f"Maximum force = {relaxation.max_force_eV_per_A:.4f} eV/Å", flush=True)

    show_stage("Evaluate energy and references", enabled=show_stages)
    raw = calm.evaluate_energy(relaxation.interface, potential=potential)
    # Separate and relax the slabs with 8 Å per side. Average over both contacts.
    convention = calm.EnergyConvention(formula="work_of_adhesion_relaxed_surfaces", n_interfaces=2)
    references = calm.evaluate_reference_energies(
        relaxation, convention=convention, potential=potential,
        reference_vacuum=8.0, surface_relaxation=fixed_cell,
    )
    adhesion = calm.derive_interfacial_energy(raw, references, convention=convention)

    project_dir = root / "refine-relax-evaluate.calm"
    search_name = "cu-ni-100-emt"
    with calm.open_project(project_dir, potential=potential) as project, calm.verbosity("quiet"):
        project.save(search, name=search_name)
        project.save(strain, name="strain")
        project.save(registry, name="registry")
        project.save(relaxation, name="relaxation")
        project.save(adhesion, name="adhesion")

    show_stage("Results", enabled=show_stages)
    print(f"Contact area A = {relaxation.interface.area_A2:.4f} Å²")
    print(f"EMT demonstration work of adhesion = {adhesion.value_J_per_m2:.4f} J/m²")
    print(f"Inspect {output / 'work-of-adhesion.csv'}")
    return write_energy_report(project_dir, search_name, potential, strain, registry, relaxation, adhesion)


if __name__ == "__main__":
    args = parse_args("refine-relax-evaluate", __doc__)
    calm.set_verbosity("summary")
    run(args.work_dir, reset=args.reset, show_stages=True)
