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

The result contains the exact input interface, terminal geometry, final force,
step count, calculator evidence, and convergence status. Convergence means the
declared optimizer stopping criterion was met; it does not prove a unique or
global minimum. If relaxation is not converged, do not use it as a relaxed
reference state.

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

These are different reference cycles. The isolated reference slabs preserve
compatible in-plane cells and use vacuum to separate slab images. That vacuum
is not the contact gap and is not the vacuum setting of the periodic interface.
For a two-contact periodic bicrystal, set `n_interfaces=2` only when the
scientific model justifies treating both junctions as equivalent. CALM reports
the normalized average for that declared multiplicity; it does not infer
equivalence.

Example for work of adhesion from a converged fixed-cell interface:

```python
convention = calm.EnergyConvention(
    formula="work_of_adhesion_relaxed_surfaces",
    n_interfaces=2,
)
references = calm.evaluate_reference_energies(
    relaxation,
    convention=convention,
    potential=potential,
    surface_relaxation=calm.RelaxSettings(fmax=0.03, steps=500, relax_cell=False),
)
thermodynamic = calm.derive_interfacial_energy(raw, references, convention=convention)
print(thermodynamic.value_eV_per_A2, thermodynamic.value_J_per_m2)
```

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
