"""Small fixed-cell public CALM acceptance workflow for a single potential."""

import calm


def adhesion(potential):
    """Optimize Cu and Ni, relax the interface and both cleaved sides with one spec."""
    surfaces = []
    for element in ("cu", "ni"):
        bulk = calm.optimize_bulk(
            calm.Material.from_ase(calm.tutorial_structure(element)),
            potential=potential,
            relax_cell=False,
            steps=50,
        )
        if not bulk.converged:
            raise RuntimeError(f"Unconverged {element} bulk")
        surfaces.append(
            calm.generate_surfaces(
                bulk.material, miller=(1, 0, 0), layers=2, vacuum=8.0
            ).one()
        )
    candidate = calm.search_interfaces(
        *surfaces,
        settings=calm.SearchSettings(
            max_principal_strain=0.05,
            max_atoms=100,
            max_supercell_index=2,
            max_candidates=1,
            surface_symmetry_mode="identity_only",
        ),
    ).best
    settings = calm.RelaxSettings(fmax=0.03, steps=500)
    relaxed = calm.relax_interface(
        candidate.build(gap=1.5), potential=potential, settings=settings
    )
    if not relaxed.converged:
        raise RuntimeError("Unconverged fixed-cell interface")
    convention = calm.EnergyConvention(
        "work_of_adhesion_relaxed_surfaces", n_interfaces=2
    )
    references = calm.evaluate_reference_energies(
        relaxed,
        potential=potential,
        convention=convention,
        surface_relaxation=settings,
    )
    raw = calm.evaluate_energy(relaxed.interface, potential=potential)
    return calm.derive_interfacial_energy(raw, references, convention=convention)
