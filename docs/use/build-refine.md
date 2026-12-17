# Build, partition strain, and refine registry

<p class="calm-lede">Build an exact interface candidate into a periodic bicrystal, then optionally compare strain partitions and in-plane registries with a suitable calculator.</p>

## Construct one candidate

```python
import calm

candidate = search.pareto.top(1)[0]
interface = candidate.build(settings=calm.BuildSettings(
    strain_partition="both",
    alpha=0.5,
    gap=1.5,
    periodic_gap=1.5,
    translation=(0.0, 0.0),
))
```

The public search result also provides `.top(1)[0]` for its retained top-ranked
candidate; use `.pareto.top(1)[0]` when deliberately limiting selection to the
search Pareto population.

`gap` separates side A's selected top face from side B's selected bottom face.
`periodic_gap` specifies the second contact, between side B's top and side A's
bottom across the stacking-cell boundary; it defaults to `gap`. A built
interface is fully periodic and contains no external vacuum. The vacuum on the
input surfaces is only for their isolated-slab representation.

For `strain_partition="both"`, `alpha=0` leaves side A unstrained and
`alpha=1` leaves side B unstrained. The midpoint is a geometric partition, not
automatically the energy minimum. Translation is fractional in the common
in-plane cell and periodic modulo integer shifts.

The candidate object builds the **exact selected occurrence**. It does not
silently replace a dominated candidate with a Pareto member.

## Compare strain partitions

```python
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
```

An energy-density objective is raw calculator total energy divided by the
interface area. To select by strained-bulk interface excess instead, provide
an explicit `EnergyConvention`; that reference calculation is a different
quantity and requires compatible calculator and structure evidence.

## Refine in-plane registry

```python
registry = calm.search_registry(
    scan.best_interface,
    potential=potential,
    settings=calm.RegistrySettings(steps=64, translation_step=0.08, seed=2026),
)
if registry.status != "completed" or registry.best_interface is None:
    raise RuntimeError(f"Registry search did not complete: {registry.status}")
```

The search varies only periodic in-plane translation. It keeps the common cell,
strain partition, terminations, and both contact gaps fixed. Its objective is
raw total potential energy per area, not an interfacial excess energy.

With the same physical build, calculator and search settings, the sampling
seed is independent of the vacuum on the standalone slabs. Changing the
vacuum used later for surface energies requires only new references and a
new derived energy.

## Save optional snapshots

Use a project when the results should be named and reopened:

```python
with calm.open_project("cu-ni-emt.calm", potential=potential) as project:
    project.save(search, name="cu-ni-search")
    project.save(interface, name="cu-ni-built")
    project.save(scan, name="cu-ni-strain-scan")
    project.save(registry, name="cu-ni-registry")
```

Names are immutable bindings: use a new name when the scientific declaration
changes. Existing legacy project databases are unsupported; CALM rejects them
without modifying them. Create a new snapshot project and rerun from retained
scientific inputs instead of attempting an in-place conversion.

Export the geometry and per-atom arrays with ASE. The example omits
nested construction metadata that extended XYZ cannot represent. Keep
the project snapshot for the exact build recipe.

```python
from pathlib import Path

Path("exports").mkdir(exist_ok=True)
interface.to_ase().write("exports/interface.extxyz", write_info=False)
```

## Interpretation

Construction is geometric and does not require a calculator. Strain scans and
registry searches that use energy require an identified compatible calculator.
A converged scan or finite registry search reports the selected member of the
evaluated population; neither certifies a global minimum or physical stability.
