# Optional snapshot projects

<p class="calm-lede">
Keep a search, a built interface and its results together in one local project. Standalone calculations and ASE export work without a database.
</p>

## Choose the project scope

Decide at creation whether the study will include calculator results.
Opening a project is passive. It does not start recording or change how
standalone calculations run.

For a structure-only study, omit the potential. This example builds a copper
interface from an exact search member and saves both objects.

```python
import calm

surface = calm.generate_surfaces(
    calm.tutorial_structure("cu"), miller=(1, 0, 0), layers=2
).one()
search = calm.search_interfaces(surface, surface, max_supercell_index=1)
interface = search[0].build()

with calm.open_project("geometry.calm") as project:
    project.save(search, name="cu-search")
    project.save(interface, name="cu-interface")
    print(project.names())
```

A geometry-only project stays geometry-only. You can generate, save and
export structures without a calculator. You cannot attach a potential later
or save an object that depends on a calculation, including a surface made
from an optimized bulk.

To keep energy results, supply the study's potential when creating the
project. The same project can hold the original geometry.

```python
potential = calm.Potential("ase", "EMT")
energy = calm.evaluate_energy(interface, potential=potential)
with calm.open_project("cu-emt.calm", potential=potential) as project:
    project.save(interface, name="cu-interface")
    project.save(energy, name="cu-total")
    print(project.load("cu-total").total_energy_eV)
```

Reopen by path to recover the original scope. `project.potential` returns
the saved declaration or `None`. Supplying a potential on reopen checks it
against that declaration. A different potential requires a separate project.
CALM checks the model, effective settings and checksums of explicitly
supplied local weight or parameter files. Preserve those files separately.
A provider model name identifies the declared model only. For a local
file-backed model use `potential=` so CALM can check the files used for the
calculation. A borrowed calculator without sufficient evidence cannot prove
which weights it loaded.

The scope applies to campaign cases, explicit saves and dataset dependencies.
A conflicting or unidentified result is rejected without publishing a partial
snapshot. You can still use a standalone calculator outside the project.

## Naming and lineage

Use exact names that describe each structure or result. Saving identical
content under the same name is safe. Choose a new name for changed content,
such as `Cu-100-8L` after `Cu-100-6L`. Existing consumers keep their inputs.
`load()` returns the stored object without rerunning the calculation.

```python
with calm.open_project("cu-emt.calm", read_only=True) as reader:
    print(reader.potential)
    restored = reader.load("cu-interface")
    inputs = reader.lineage(restored, direction="upstream")
    uses = reader.lineage("cu-interface", direction="downstream")
    print(inputs.to_rows())
    print(uses.to_rows())
    print(reader.history("cu-interface"))

atoms = restored.to_ase()
```

`project.lineage()` follows scientific dependencies upstream and consumers
downstream. The default `direction="both"` includes both views. Nodes carry
names and content IDs. Edge roles and zero-based ordinals distinguish ordered
inputs. Check the actual termination, cell, convergence and energy convention
before interpreting a result.

`project.history()` shows recorded attempts and committed campaign stages.
Use an exact name or object to find producers with `direction="upstream"`
and consumers with `direction="downstream"`. Omit the object to see the
project's recorded activity. Repeated calculations can share an output and
still have distinct attempts. A failed calculation can have no output.
Saving a standalone result creates no execution record, so the example above
prints an empty history even though the energy appears in downstream lineage.

## Inspect a project without writing

Use `calm.open_project(path, read_only=True)` on an existing project.
A missing database raises `FileNotFoundError`. Read-only handles reject
saves, dataset creation and campaign execution. Loaded objects remain usable
after closing. Inspection requires no calculator initialization.

Keep each project in its own directory on a local filesystem. Several readers
can inspect committed results while one process writes. If the database stays
locked for five seconds, wait for the competing writer to finish and retry.
After an interrupted write, leave the journal in place and reopen normally
with write access so SQLite can recover the last committed state.

## Incompatible projects

New projects use `calm.snapshot_project.v3`. Legacy databases are unsupported,
including earlier development projects. CALM rejects incompatible files
without migration or modification. Preserve the original project and rerun
the workflow from retained scientific inputs in a new directory.

## Exact API

- [Opening projects, lineage and history](../reference/api/project.md)
- [Returned objects and lineage summaries](../reference/api/returned-objects.md)
- [Public exceptions](../reference/api/exceptions-utilities.md)
