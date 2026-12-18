# Relax interfaces and evaluate energetics

<p class="calm-lede">Relax a constructed interface under explicit convergence controls, inspect raw total energy, and derive an interfacial quantity only with compatible references and an explicit normalization.</p>

## Relax at fixed cell

```python
import calm

potential = calm.Potential("ase", "EMT")
relaxation = calm.relax_interface(
    registry.best_interface,
    potential=potential,
    settings=calm.RelaxSettings(fmax=0.03, steps=500, relax_cell=False),
)
if not relaxation.converged:
    raise RuntimeError(relaxation.termination_reason)
```

When `relaxation.status == "nonconverged"`, `converged` is false and
`interface` is `None`. Inspect `terminal_interface` for short contacts and
read `termination_reason`, `n_steps` and `max_force_eV_per_A`. If the step
budget ran out (`maximum_steps_reached`) with sensible geometry, try more
steps at the same force threshold. A final force alone gives no trend. Otherwise check both gaps, constraints
and calculator support before repeating. A calculator exception requires
[separate diagnosis](../reference/troubleshooting-calculations.md).

Continue only after convergence. Meeting the stopping criterion does
not establish a global minimum. See the [relaxation result fields](../reference/api/returned-objects.md#relaxationresult).

In the [Cu/Ni tutorial](../learn/refine-relax-evaluate.md#relax-the-registry-refined-interface),
both contacts narrow as the atoms move within a fixed cell. The figure
uses that tutorial’s 0.5 eV/Å stopping threshold. The tighter 0.03 eV/Å
threshold above can require further steps.

<figure class="calm-figure" markdown>

[![The cell height stays at 8.365 Å. The two Cu planes move apart by 0.114 Å each along the normal and the Ni planes by 0.094 Å each.](../assets/figures/use/fixed-cell-relaxation.svg)](../assets/figures/use/fixed-cell-relaxation.svg)
  <figcaption>ASE EMT relaxation of the registry selected in the tutorial. Positions are drawn to scale. Arrows magnify only the normal displacement by a factor of eight. Each outline spans two in-plane repeats and one repeat along the normal. Each row shows two images of one site. Positive Δz points upward.</figcaption>
</figure>

## Raw potential energy

```python
raw = calm.evaluate_energy(relaxation.interface, potential=potential)
print(raw.total_energy_eV, raw.calculator_evidence)
```

This is a total potential energy for one exact structure and calculator
specification. It is extensive and is not by itself an interface energy,
separation work, or adhesion work. A calculator name alone may not capture
external model-file identity, runtime version, or environment; retain the
calculator's declared evidence and separately preserve external files needed
for reproduction.

## Choose and calculate references

CALM distinguishes three common quantities:

- `interface_excess_strained_bulk`: interface energy relative to coherently
  strained bulk references;
- `work_of_separation_unrelaxed_surfaces`: energy to separate the interface
  into unrelaxed, compatible isolated surface slabs; and
- `work_of_adhesion_relaxed_surfaces`: energy relative to independently
  relaxed fixed-cell isolated surface slabs.

For separation and adhesion, `reference_vacuum` sets the positive finite padding
in Å on each side of each isolated reference slab. It defaults to 10 Å per
side, independently of `generate_surfaces(vacuum=...)` and both bicrystal gaps.
Omit this argument for strained-bulk references.

For a two-contact periodic bicrystal, `n_interfaces=2` reports an average over
the two junctions. The junctions may have different terminations.

The [Cu/Ni example](../learn/refine-relax-evaluate.md) shows the relaxed
bicrystal and the two isolated slabs. To calculate the work of adhesion
from a converged fixed-cell interface, use the following convention.

```python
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
```

To test convergence with vacuum, reuse the same interface and raw energy.
Recalculate the references and derived quantity at each padding. Inspect
`references.reference_a.vacuum_padding_A` and `references.reference_b.vacuum_padding_A`
to check the values applied at cleavage.

The raw result and references must use compatible calculator identities and
target structure. Missing, failed, unconverged, or incompatible references
must stop derivation; do not combine energies from different calculators or
incompatible structures.

## Optional snapshot persistence

```python
with calm.open_project("cu-ni-emt.calm", potential=potential) as project:
    for name, result in (("relaxation", relaxation), ("raw-energy", raw),
                         ("references", references), ("adhesion", thermodynamic)):
        project.save(result, name=name)
```

Use a new name for changed structures, settings or reference conventions.
Use a separate project for a different potential. Legacy project databases are unsupported
and are not migrated or modified; rerun from retained inputs into a new project.

The periodic interface is normalized by its in-plane area and declared number
of equivalent interfaces. ASE structures use row cell vectors; CALM's
mathematical cell conventions use columns. See [units and conventions](../reference/units-conventions.md).
