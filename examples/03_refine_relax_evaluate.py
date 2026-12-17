"""Lesson 3. Refine, relax and evaluate a Cu/Ni interface with ASE EMT.

Run python examples/03_refine_relax_evaluate.py from the checkout root.
This independent project demonstrates workflow mechanics and reference bookkeeping.
Validate a suitable potential separately before interpreting a real system.
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path

from calm import (
    BuildSettings,
    EnergyConvention,
    Material,
    Potential,
    RegistrySettings,
    RelaxSettings,
    SearchSettings,
    StrainPartitionSettings,
    derive_interfacial_energy,
    evaluate_energy,
    evaluate_reference_energies,
    generate_surfaces,
    open_project,
    optimize_bulk,
    relax_interface,
    scan_strain_partition,
    search_interfaces,
    search_registry,
    tutorial_structure,
)

from _support import (
    default_work_dir,
    expectation,
    prepare_directory,
    write_run_summary,
)

SEARCH_NAME = "cu-ni-100-emt"


def run(work_dir: Path, *, reset: bool = False) -> dict[str, object]:
    root = prepare_directory(work_dir, reset=reset)
    project_dir = root / "refine-relax-evaluate.calm"
    output_dir = root / "outputs"
    output_dir.mkdir(parents=True, exist_ok=True)

    # --8<-- [start:refine-configure-materials]
    # Use one potential for both bulks, the interface and its reference surfaces.
    potential = Potential(family="ase", model="EMT")
    # Each optimization returns a result. Check convergence before using its material.
    bulks = [
        optimize_bulk(
            Material.from_ase(tutorial_structure(name)),
            potential=potential, relax_cell=False, steps=100,
        )
        for name in ("cu", "ni")
    ]
    if not all(result.converged for result in bulks):
        raise RuntimeError("Bulk optimization did not converge.")
    # --8<-- [end:refine-configure-materials]

    # Each optimized (100) material has a single termination in this example.
    cu_surface, ni_surface = (
        generate_surfaces(result.material, miller=(1, 0, 0), layers=2, vacuum=8.0).one()
        for result in bulks
    )

    search = search_interfaces(
        cu_surface,
        ni_surface,
        settings=SearchSettings(
            max_principal_strain=0.05,
            max_supercell_index=2,
            max_atoms=100,
            max_candidates=1,
            surface_symmetry_mode="identity_only",
        ),
    )
    # Keep one Pareto match for the more expensive calculator steps.
    shortlist = search.pareto.top(1)
    if not shortlist:
        raise RuntimeError(search.summary())
    # This demonstration uses unequal gaps of 2.4 and 9.0 Å. The input slab
    # vacuum does not carry over to the periodic bicrystal.
    interface = shortlist[0].build(
        settings=BuildSettings(
            strain_partition="both",
            alpha=0.4,
            gap=2.4,
            periodic_gap=9.0,
            translation=(0.2, 0.35),
        ),
    )

    # --8<-- [start:refine-strain-registry]
    # Try three ways to share the mismatch. Compare raw energy per area.
    strain = scan_strain_partition(
        interface, potential=potential,
        settings=StrainPartitionSettings(
            target_metric="potential_energy_density_eV_per_A2",
            alphas=(0.0, 0.5, 1.0),
        ),
    )
    if strain.status != "completed" or strain.best_interface is None:
        raise RuntimeError(f"Strain scan did not complete: {strain.status}")
    # Start the in-plane shift search from the best sampled strain partition.
    registry = search_registry(
        strain.best_interface, potential=potential,
        settings=RegistrySettings(
            steps=16,
            translation_step=0.08,
            seed=20260801,
        ),
    )
    if registry.status != "completed" or registry.best_interface is None:
        raise RuntimeError(f"Registry search did not complete: {registry.status}")
    registry.write_table(output_dir / "refinement-registry.csv")
    # --8<-- [end:refine-strain-registry]

    # --8<-- [start:refine-relaxation]
    # Relax atoms at fixed cell. Stop if the forces do not converge.
    relaxation = relax_interface(
        registry.best_interface, potential=potential,
        settings=RelaxSettings(fmax=0.5, steps=100, relax_cell=False),
    )
    if not relaxation.converged:
        raise RuntimeError(relaxation.termination_reason)
    # --8<-- [end:refine-relaxation]

    # --8<-- [start:refine-energies]
    convention = EnergyConvention(
        formula="work_of_adhesion_relaxed_surfaces",
        n_interfaces=2,
    )
    # Relax the separated reference slabs using the same potential and in-plane cell.
    references = evaluate_reference_energies(
        relaxation, convention=convention, potential=potential,
        surface_relaxation=RelaxSettings(
            fmax=0.5,
            steps=100,
            relax_cell=False,
        ),
    )
    # Evaluate the exact relaxed interface in eV. Subtract this from the sum of
    # the references and divide by twice the contact area for the two-contact average.
    raw = evaluate_energy(relaxation.interface, potential=potential)
    energy = derive_interfacial_energy(raw, references, convention=convention)
    # --8<-- [end:refine-energies]

    # Save each stage by name so you can inspect the path to the final value.
    with open_project(project_dir, potential=potential) as project:
        for name, result in ((SEARCH_NAME, search), ("strain", strain), ("registry", registry),
                             ("relaxation", relaxation), ("adhesion", energy)):
            project.save(result, name=name)
    tables = {
        "relaxation-results.csv": [("converged", "n_steps", "max_force_eV_per_A"),
                                   (relaxation.converged, relaxation.n_steps, relaxation.max_force_eV_per_A)],
        "reference-energies.csv": [("side", "total_energy_eV"),
                                   *((ref.side, ref.total_energy_eV) for ref in references.references)],
        "raw-energies.csv": [("interface_id", "total_energy_eV"), (raw.interface.scientific_id, raw.total_energy_eV)],
        "work-of-adhesion.csv": [("quantity", "value_eV_per_A2", "value_J_per_m2"),
                                 (energy.quantity, energy.value_eV_per_A2, energy.value_J_per_m2)],
    }
    for name, rows in tables.items():
        with (output_dir / name).open("x", newline="", encoding="utf-8") as stream:
            csv.writer(stream).writerows(rows)

    summary: dict[str, object] = {
        "schema_version": "calm.tutorial_run.v1",
        "tutorial": "refine-relax-evaluate",
        "calculator_required": True,
        "calculator": "ase:EMT",
        "structures": ["cu", "ni"],
        "project": project_dir.name,
        "search": SEARCH_NAME,
        "reference_convention": convention.formula,
        "refinement_ok": True,
        "relaxation_results": 1,
        "raw_energy_results": 1,
        "thermodynamic_results": 1,
        "artifacts": sorted(
            {path.name for path in output_dir.iterdir()} | {"run-summary.json"}
        ),
    }
    write_run_summary(output_dir, summary)

    expected = expectation("refine-relax-evaluate")
    print(f"[tutorial] outcome: {expected['outcome']}")
    print("[tutorial] calculator: ase:EMT (workflow demonstration only)")
    print(f"[tutorial] convention: {convention.formula}")
    print(f"[tutorial] thermodynamic results: {summary['thermodynamic_results']}")
    print(f"Inspect {output_dir / 'work-of-adhesion.csv'}")
    print(f"Contact area A = {relaxation.interface.area_A2} Å²")
    print("Check the two-contact average with (E_Cu + E_Ni - E_interface) / (2 * A).")
    return summary


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--work-dir",
        type=Path,
        default=default_work_dir("refine-relax-evaluate"),
    )
    parser.add_argument(
        "--reset", action="store_true",
        help="delete the chosen work directory and its contents before running",
    )
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    run(args.work_dir, reset=args.reset)


if __name__ == "__main__":
    main()
