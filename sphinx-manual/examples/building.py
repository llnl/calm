"""Run in a fresh directory with CALM and the example dependencies installed."""

from pathlib import Path
import calm

root = Path("my-cu-ni-calculation")
output = root / "outputs"
output.mkdir(parents=True)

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

search = calm.search_interfaces(
    *surfaces, max_principal_strain=0.05, max_supercell_index=2,
    max_atoms=100, max_candidates=1, surface_symmetry_mode="identity_only",
)
shortlist = search.pareto.top(1)
if not shortlist:
    raise RuntimeError(search.summary())
# Start both periodic contacts at 2.4 Å.
interface = shortlist[0].build(alpha=0.4, gap=2.4, translation=(0.2, 0.35))

potential = calm.Potential("ase", "EMT")
scan = calm.scan_strain_partition(
    interface,
    potential=potential,
    settings=calm.StrainPartitionSettings(
        target_metric="potential_energy_density_eV_per_A2",
        alphas=(0.0, 0.25, 0.5, 0.75, 1.0),
    ),
)
if scan.status != "completed" or scan.best_interface is None:
    raise RuntimeError(f"Strain scan did not complete: {scan.status}")

registry = calm.search_registry(
    scan.best_interface,
    potential=potential,
    settings=calm.RegistrySettings(steps=64, translation_step=0.08, seed=2026),
)
if registry.status != "completed" or registry.best_interface is None:
    raise RuntimeError(f"Registry search did not complete: {registry.status}")

import calm  # noqa: E402 - follows the manual’s notebook sequence

potential = calm.Potential("ase", "EMT")
relaxation = calm.relax_interface(
    registry.best_interface,
    potential=potential,
    settings=calm.RelaxSettings(fmax=0.03, steps=500, relax_cell=False),
)
if not relaxation.converged:
    raise RuntimeError(relaxation.termination_reason)

raw = calm.evaluate_energy(relaxation.interface, potential=potential)
print(raw.total_energy_eV, raw.calculator_evidence)

convention = calm.EnergyConvention(
    formula="work_of_adhesion_relaxed_surfaces",
    n_interfaces=2,
)
references = calm.evaluate_reference_energies(
    relaxation,
    convention=convention,
    potential=potential,
    reference_vacuum=8.0,
    surface_relaxation=calm.RelaxSettings(fmax=0.03, steps=500, relax_cell=False),
)
thermodynamic = calm.derive_interfacial_energy(raw, references, convention=convention)
print(thermodynamic.value_eV_per_A2, thermodynamic.value_J_per_m2)
