# Materials and bulk optimization

<p class="calm-lede">Create validated bulk structures from ASE or files, then optionally optimize them with a suitable calculator before generating surfaces.</p>

## Create a material

```python
import calm

material = calm.Material.from_ase(calm.tutorial_structure("cu"))
print(material.formula, material.scientific_id)
atoms = material.to_ase()  # detached ASE Atoms
```

For a file, `Material.from_file("POSCAR")` uses ASE-supported structure
formats. Preserve the source state; an experimentally measured cell, a
standardized cell, and an optimized cell are distinct scientific inputs.
Bulk inputs intended for surface generation should be periodic in all three
directions with a valid nonsingular cell.

## Optimize explicitly when needed

```python
potential = calm.Potential(family="ase", model="EMT")
result = calm.optimize_bulk(
    material,
    potential=potential,
    settings=calm.BulkOptimizationSettings(
        fmax=0.03,
        steps=500,
        relax_cell=True,
    ),
)
if not result.converged:
    raise RuntimeError(result.termination_reason)
optimized = result.material
```

The result records the input, optimizer settings, calculator evidence, terminal
energy, steps, force diagnostics, and convergence. `relax_cell=True` allows the
cell to change; set it to `False` when the model calls for a fixed cell.
Convergence under that optimizer and threshold is not proof of a global minimum
or scientific suitability. EMT is a workflow demonstration, not a general
recommendation for physical materials studies.

Calculator specifications are lazy; no provider is initialized until an
operation needs it. An identified calculator specification does not capture
all external model files, hardware, or environment state. Preserve those
inputs separately when reproducibility requires them.

## Optional snapshot persistence

Save material states only when they should be reopened by name:

```python
with calm.open_project("material-study.calm", potential=potential) as project:
    project.save(material, name="cu-reference")
    project.save(result, name="cu-optimized-result")
    project.save(optimized, name="cu-optimized")
```

Then pass `optimized` directly to `calm.generate_surfaces()`. Older project
databases are unsupported; CALM rejects them without migration or modification.
Create a new snapshot project from retained inputs rather than editing a legacy
database.
