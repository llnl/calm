# Build, partition strain, and refine registry

<p class="calm-lede">Build an exact interface candidate into a periodic bicrystal, then optionally compare strain partitions and in-plane registries with a suitable calculator.</p>

## Construct one candidate

Keep the [candidate you selected](searches.md#inspect-exact-candidate-occurrences),
even if it lies off the Pareto front. To return to a previous build,
use `candidate = interface.candidate`. In the first lesson you can also
use `candidate = search.best` after checking that the search retained matches.

```python
import calm

interface = candidate.build(settings=calm.BuildSettings(
    strain_partition="both",
    alpha=0.5,
    gap=1.5,
    periodic_gap=1.5,
    translation=(0.0, 0.0),
))
```

To open only the internal contact by 0.5 Å, hold the other gap fixed.
Keep the partition and translation from the build above. Check that
both structures use the same match in the original search.

```python
wider = candidate.build(alpha=0.5, gap=2.0, periodic_gap=1.5, translation=(0.0, 0.0))
assert wider.candidate.occurrence_id == interface.candidate.occurrence_id
print(wider.gap, wider.periodic_gap, wider.n_atoms)
```

`gap` separates side A's selected top face from side B's selected bottom face.
`periodic_gap` specifies the second contact, between side B's top and side A's
bottom across the stacking-cell boundary; it defaults to `gap`. A built
interface is fully periodic and contains no external vacuum. The vacuum on the
input surfaces is only for their isolated-slab representation.

<figure class="calm-figure" markdown>

[![The two LiF and Li₂O repeats have interior gaps of 1.5 and 2 Å and equal periodic gaps of 1.5 Å. An isolated LiF slab has 10 Å between images.](../assets/figures/use/contact-spacings.svg)](../assets/figures/use/contact-spacings.svg)
  <figcaption>Read upward from the lowest LiF plane. The long brackets measure the repeat height c. Opening just the interior contact increases c by 0.5 Å. The unstrained LiF slab has 5 Å of vacuum per side. Its view follows a primitive surface vector. The bicrystal views follow a rotated supercell vector, so different sites overlap in projection.</figcaption>
</figure>

For [strain sharing](../understand/strain-registry.md#sharing-the-mismatch) with `strain_partition="both"`, `alpha=0` leaves side A unstrained and
`alpha=1` leaves side B unstrained. The midpoint is a geometric partition, not
automatically the energy minimum. [Translation](../understand/strain-registry.md#registry-coordinates) is fractional in the common
in-plane cell and periodic modulo integer shifts.

For example, `translation=(0.25, 0.0)` moves B along one quarter of
the first common vector. This changes the registry at both contacts
without changing either gap or the in-plane strain. Supply the
[build settings](../reference/api/inputs-settings.md#buildsettings) together
as above or use individual keywords as in the second build.

## Compare strain partitions

For a geometric comparison, rebuild the same candidate at each endpoint
and inspect the two in-plane lengths and included angle. To compare
energies, switch to the **Cu/Ni** search and interface from the
[third lesson](../learn/refine-relax-evaluate.md). ASE EMT in the
following examples is unsuitable for the LiF/Li₂O calculation.

Both the strain scan and the registry search rebuild the selected
correspondence. Start from an **unrelaxed interface built from a candidate**.
Before generating the slabs, [optimize both source bulks](materials.md#optimize-explicitly-when-needed)
with the same calculator you will use for both scans. CALM checks the
recorded calculator identity on each bulk. If you started with unoptimized
crystals, repeat surface generation, matching and construction using the
optimized materials.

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
an explicit [energy convention](../understand/energetics.md#choose-a-reference-state); that reference calculation is a different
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
