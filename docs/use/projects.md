# Optional snapshot projects

<p class="calm-lede">
A local project stores named snapshots of inputs, searches and results. Standalone calculations and ASE export do not require a project.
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

The scope applies to individual calculations, explicit saves and their dependencies.
A conflicting or unidentified result is rejected without publishing a partial
snapshot. You can still use a standalone calculator outside the project.

## Find a saved result

### Recover the match used in a build

In the [first lesson](../learn/first-interface.md#save-the-match-and-the-structure),
saving the search keeps the other retained choices. Saving the build also
keeps its strain sharing, registry and gaps. From the checkout root,
reopen the script’s project and locate the selected occurrence in that
search. The check works even if several matches have the same size.

```python
from pathlib import Path
import calm

root = Path("examples/recipes/outputs/first-interface")
with calm.open_project(root / "first-interface.calm", read_only=True) as reader:
    saved = reader.load("first-interface_0000")
    matches = reader.load("lif-li2o-100")
chosen, = [c for c in matches if c.occurrence_id == saved.candidate.occurrence_id]
print(chosen.k_a, chosen.k_b, saved.n_atoms)
```

Expect `5 4 88`. To change one parameter, [rebuild this candidate](build-refine.md#construct-one-candidate)
with `candidate = chosen`. Compare identifiers within the saved study.
Independently regenerated floating-point inputs can yield different identifiers.

### Browse by material and surface

Start with `project.summary()` to see the scientific inventories and recorded
outcomes. Counts include unnamed dependencies. Multiple names for one search
increase the name count only. A candidate shared by two searches contributes
one candidate identity and two occurrences. Results without a scientific
identity count once per distinct saved snapshot. Attempts are counted by status.

Reopen the geometry example above. The material and surface were retained
automatically with the search. Follow them to the exact match without knowing
a saved name.

```python
with calm.open_project("geometry.calm", read_only=True) as reader:
    print(reader.summary())
    materials = reader.materials().page()
    print(materials)
    copper, = [row for row in materials if row.details["formula"] == "Cu"]
    face, = reader.surfaces(material=copper, miller=(1, 0, 0)).page()
    match, = reader.searches(surface=face).page()
    print(match.names, match.details["n_retained"])
    choices = reader.candidates(search=match)
    page = choices.page(offset=0, limit=10)
    print(page)
    selected = reader.load(page[0])

rebuilt = selected.build()
```

The single-item assignments above check that the example has just one matching
surface and search. For a larger study, inspect the page before choosing.
Surface rows show both termination labels and the shift. Search rows show
A's top face and B's bottom face in order. A selected search preserves its
original order, ordinal and rank.

| Inventory | What to inspect |
| --- | --- |
| `materials()` | Reduced formulas and bulk optimization states |
| `surfaces()` | Exact material, Miller indices, top and bottom terminations |
| `searches()` | Ordered surface pairs, admitted and retained counts |
| `candidates()` | Unique identities, or individual occurrences with `occurrences=True` |
| `structures()` | Interfaces with stage `"built"` or `"relaxed"` |
| `results()` | Saved calculations, status and convergence where available |

### Compare geometry and composition

Use the same [characterization](materials.md#characterize-a-material-or-slab)
fields on objects and inventory rows. Scalar descriptors support filtering
and sorting. Read compositions and ordered contact pairs from each row.

```python
current = interface.characterize()
print(current["contacts"], current["gap_A"], current["periodic_gap_A"])
with calm.open_project("geometry.calm", read_only=True) as reader:
    view = reader.structures().where("area_A2", ">", 0, unit="Å²")
    row, = view.order_by("cell_height_A").page().to_rows()
    assert row["contacts"] == current["contacts"]
    print(row["units"], row["provenance"])
    print(reader.surfaces().where("bulk_formula_units", "is_missing").count())
```

| Inventory | Examples of scalar filters and units |
| --- | --- |
| All three | `reduced_formula`, `n_atoms`, `n_formula_units` for the actual cell |
| Materials | `lattice_a_A` (Å), `alpha_deg` (°), `cell_volume_A3`, `volume_per_atom_A3`, `volume_per_formula_unit_A3` (Å³), `total_mass_amu` (u), `mass_density_g_cm3` (g/cm³), `spacegroup_number`, `spacegroup_symbol`, `crystal_system` |
| Surfaces | `area_A2` (Å²), `cell_height_A`, `slab_thickness_A`, `vacuum_A` (Å), `symmetric_termination`, `max_complete_bulk_formula_units`, `bulk_composition_compatible`, `reservoir_status` |
| Structures | `area_A2` (Å²), `cell_height_A`, `gap_A`, `periodic_gap_A` (Å), `alpha`, `registry_u`, `registry_v`, `strain_a_rms`, `strain_b_rms` (dimensionless) |

The ordered contacts are A top with B bottom, then B top with A bottom
across the periodic boundary. Area and height describe the current cell.
Both gaps, fractional registry and per-side RMS principal Hencky strains
describe construction even after relaxation. The default build uses equal
gaps. Set `periodic_gap` explicitly for unequal spacing. At `alpha=0`, A is
unstretched. At `alpha=1`, B is unstretched. Strain filters also accept `%`.

To find a named energy result in the EMT project, use its inventory.

```python
with calm.open_project("cu-emt.calm", read_only=True) as reader:
    results = reader.results(visibility="named")
    print(results.count())
    result, = results.page()
    energy = reader.load(result)
    print(result.names, energy.total_energy_eV)
```

### Choose how much optimization detail to keep

`calm.optimize_bulk()` and `calm.relax_interface()` accept a `retention`
level. Inspect `result.retained` for the actual evidence, including when
the optimizer reaches its step limit. `calm.evaluate_energy()` keeps final
values only. A manually supplied energy can lack a retained measurement.

| Level | Evidence |
| --- | --- |
| `"final"` (default) | Terminal energy in eV, available raw Cartesian calculator forces in eV/Å and available stress in eV/Å³ |
| `"history"` | Final evidence and per-step energy and maximum raw atomic force, starting at step zero |
| `"trajectory"` | History and an external ASE trajectory including initial and terminal frames |

Stress uses ASE Voigt order xx, yy, zz, yz, xz, xy. Raw forces precede
constraint adjustments and can differ from the optimizer residual. Missing
properties are `None`. Retention never asks the provider for another property.
Choose the detail before running. Saving a result later preserves the
evidence it already has.

```python
trial = calm.relax_interface(
    interface, potential=potential, steps=3,
    retention="trajectory", trajectory="scratch/cu.traj",
)
with calm.open_project("trial.calm", potential=potential) as project:
    project.save(trial, name="relaxation")

with calm.open_project("trial.calm", read_only=True) as reader:
    runs = reader.results().where("has_forces", "==", True)
    print(runs.page().to_rows())
    detail = reader.load("relaxation").retained
    print(detail.level, detail.history[-1])

reference = detail.trajectory
if reference.verify() == "match":
    with reference.open() as frames:
        print(len(frames), frames[-1].cell)
```

Filter result inventories by `retention`, `history_steps` (including step zero),
`has_forces` and `has_stress`. For managed relaxation, set the default for the current
handle with `calm.open_project(path, retention="history")`. Override it with
`project.calculate(interface, operation="relax_interface", retention="final")`.
An explicit calculation choice takes precedence. Opening a project leaves
standalone calculations unaffected.

Choose a new trajectory path outside the project. Existing files are
protected. The project stores an absolute external reference, owner, frame
count and SHA-256 checksum. You can move the project and inspect final
results without the file. If you moved the file too, pass the same
`remap={old_directory: new_directory}` to `verify()` and `open()`. The old
directory must match exactly. `verify()` reports `"missing"`, `"changed"`,
`"unverified"` or `"match"`. Use `check=False` for an existence check only.
`open()` verifies the checksum, ownership and frame order before use. Keep
or remove external files independently of project cleanup.

### Browse larger studies

- Use `visibility="all"` (the default), `"named"` or `"unnamed"` to control
  which saved snapshots appear. Naming an input leaves its dependencies intact.
- Request `inventory.page(offset=0, limit=20)` while the project is open.
  Offsets start at zero. Limits range from 1 to 200. If `page.has_more` is
  true, the next offset is `page.offset + len(page)`. Inspect `page.to_rows()`
  or use `page.to_dataframe()` with pandas installed. Pages remain usable after
  closing. Request a fresh inventory if a concurrent write makes the view stale.
- An entry with `variants > 1` groups distinct saved evidence. Use
  `inventory.expand(entry).page()` to see the exact alternatives before
  calling `reader.load(choice)`. A saved dependency can have no name.
  Pass its row directly to `reader.candidates(search=match)`. Loading a candidate
  from this page reads the selected occurrence without rebuilding the search.

## Query a study

Start with a scientific question. To find buildable candidates with at most
5% absolute principal Hencky strain, preserve their search order for ties and
inspect the ten least strained, reopen the geometry project above.

```python
with calm.open_project("geometry.calm", read_only=True) as reader:
    choices = reader.candidates(search="cu-search")
    low_strain = (
        choices.where("strain", "<=", 0.05)
        .where("buildable", "==", True)
        .order_by("strain")
        .limit(10)
    )
    print(low_strain.page().to_rows())
```

Each method returns a new inventory. The original `choices` still contains
the entire saved search. Use `where("strain", "<=", 5, unit="%")` for the
same cutoff. Strain defaults to a dimensionless fraction. A negative principal
strain contributes its absolute magnitude.

### Save and reopen a query

Give the inventory a name in its own project. For example, use a
project-wide query to check for low-strain candidates as searches arrive.

```python
with calm.open_project("geometry.calm") as project:
    query = (
        project.candidates()
        .where("strain", "<=", 5, unit="%")
        .where("buildable", "==", True)
        .order_by("strain")
        .limit(10)
    )
    project.save(query, name="low-strain")

with calm.open_project("geometry.calm", read_only=True) as reader:
    print(reader.names(), reader.summary()["queries"])
    reopened = reader.load("low-strain")
    print(reopened.count())
    print(reopened.page())
```

CALM saves the versioned definition, including the scope, filter values,
units, grouping, order and limit. Saving does not evaluate the query or
copy the matches. `load()` returns a fresh inventory. Its first `count()` or
`page()` uses the data committed at that time. A later write can make the
view stale. Use `reopened.refresh()` or load the name again for a new view.
Existing pages keep their original values.

A query scoped to `search="cu-search"` stays within that search. A
project-wide query can find new matches when you reopen it. Use
`reader.lineage("low-strain")` to inspect explicit inputs, such as a named search. A matching row alone does not create a link.

Queries share the same names as other saved objects. Save changed criteria
under a new name. Multiple names for the same definition contribute one
query to `summary()["queries"]`. A read-only project can reopen saved queries.

### Save a fixed or dynamic selection

Use a selection to keep the exact rows you chose. A **fixed** selection
always keeps those rows. A **dynamic** selection also lets you run the same
query again and save the result separately. Loading either kind returns the
original rows in their saved order.

Start with the copper search above. Use `occurrences=True` to keep each
match tied to its search, even when several searches find the same candidate.

```python
with calm.open_project("geometry.calm") as project:
    query = (
        project.candidates(occurrences=True)
        .where("strain", "<=", 5, unit="%")
        .order_by("strain")
    )
    fixed = project.create_selection("shortlist", query)
    dynamic = project.create_selection("watchlist", query, dynamic=True)
    print(fixed.count(), dynamic.count())
```

Add a copper–nickel search. Reopen the watchlist and explicitly refresh it
under a new name. The original shortlist and watchlist each keep one match.
The updated watchlist has two.

```python
nickel = calm.generate_surfaces(
    calm.tutorial_structure("ni"), miller=(1, 0, 0), layers=2
).one()
more = calm.search_interfaces(surface, nickel, max_supercell_index=1)

with calm.open_project("geometry.calm") as project:
    project.save(more, name="cu-ni-search")
    dynamic = project.load("watchlist")
    updated = dynamic.refresh(name="watchlist-2")
    print([snapshot["count"] for snapshot in updated.history()])
    print(updated.diff(dynamic))
    rows = updated.page()
    handpicked = project.create_selection("build-order", [rows[1], rows[0]])
    candidate = project.load(handpicked.page()[0])

cu_ni_interface = candidate.build()
```

Here `history()` gives counts of 1 and 2, oldest first. The difference
reports position 1 as added. Positions start at zero. Removed positions
refer to the earlier selection and moves are `(old, new)` pairs. If a
refresh leaves membership and order unchanged, the new name refers to the
same snapshot and history gains no extra step.

An inventory captures all matches up to the query limit. For a handpicked
fixed selection, pass a nonempty page or an ordered list of exact rows from
one inventory family. CALM preserves repeats. Expand ambiguous rows before
choosing. If the inventory became stale after a write, inspect
`query.refresh()` before saving from the new view. A dynamic selection
requires the inventory itself so CALM can repeat the query.

### Choose the scope of a rank

CALM preserves the saved **zero-based** rank. The top five have `rank < 5`.
Rank, score, Pareto membership and Pareto rank depend on the search.
A candidate with ranks 3, 17 and 8 qualifies in the first search only.
A project-wide filter needs an explicit rule even when browsing occurrences.

```python
with calm.open_project("geometry.calm", read_only=True) as reader:
    local = reader.candidates(search="cu-search").where("rank", "<", 5)
    best = (
        reader.candidates()
        .aggregate("rank", "min")
        .where("rank", "<", 5)
        .order_by("rank")
    )
    print(local.page())
    for entry in best.page():
        print(entry.details["min_rank"], entry.details["contributors"])
        print(best.expand(entry).page())
```

Use `"min"` to qualify on the best rank or `"max"` to require even the
worst rank to qualify. Choose one aggregate on a project inventory.
The result has one row per identity. Expand that row in the originating view
to inspect **all contributing occurrences**. Choose the exact occurrence for
loading or building. An aggregate never recomputes a rank or a Pareto front.

Other predicates constrain each occurrence **before** aggregation. For example,
`best.where("score", ">", 0.52)` first keeps occurrences with scores above
0.52. If only the occurrence ranked 17 survives, its identity fails the
top-five test. A high score from another search cannot qualify the occurrence
ranked 3. Use separate `where()` calls for aggregate and occurrence predicates.

### Combine filters

Chained `where()` calls require every condition. Use `"=="`, `"!="`, `"<"`,
`"<="`, `">"`, `">="` or inclusive `"between"`. Use `"is_missing"` and
`"is_present"` without a value. Missing numeric values are never treated as
zero. Group alternatives with nested `"or"`, `"and"` and `"not"` tuples.

```python
with calm.open_project("geometry.calm", read_only=True) as reader:
    choices = reader.candidates(search="cu-search")
    subset = choices.where((
        "or",
        ("is_pareto", "==", True),
        ("and", ("rank", "<", 5), ("strain", "between", (0, 3), "%")),
    ))
    print(subset.group_by("buildable").order_by("rank").page())
    print(reader.surfaces().where("upstream_of", "==", "cu-interface").page())
```

Use `kind`, `scientific_id` or `content_id` throughout. A `name` condition
tests aliases. Inventory-specific fields include the following.

| Inventory | Fields |
| --- | --- |
| Materials | `formula`, `state` |
| Surfaces | `formula`, `miller` as three integers, `layers`, `termination_top`, `termination_bottom`, `termination_shift` |
| Searches, candidates and structures | `formula_a`, `formula_b`, `miller_a`, `miller_b`, `termination_a` (top), `termination_b` (bottom) |
| Searches | `n_admitted`, `n_retained` |
| Candidates | `strain`, `buildable`, `occurrence_id`, `rank`, `score`, `is_pareto`, `pareto_rank` |
| Structures | `stage` |
| Results | `status`, `converged`, `quantity`, `unit`, `total_energy_eV`, `value_J_per_m2` |

Use `upstream_of` to follow inputs of a named object or
`downstream_of` to follow its uses. The named starting point is excluded.
To require a single recorded operation to match several conditions,
put them inside one `producer` (output) or `consumer` (input) condition.
For example, `reader.results().where(("producer", ("and", ("operation", "==", "evaluate_energy"), ("status", "==", "completed"))))`
finds outputs of completed energy calculations. Explicitly saving a
standalone result does not create a recorded calculation attempt.

### Compare results

```python
with calm.open_project("cu-emt.calm", read_only=True) as reader:
    totals = reader.results().where("total_energy_eV", "is_present")
    for row in totals.order_by("total_energy_eV").page():
        print(row.label, row.details["comparison_group"])
```

Raw cell totals use `total_energy_eV` in eV. Derived interfacial quantities
use `value_J_per_m2` in J/m². Supply the matching unit if specifying one.
The two fields stay separate. Energy sorting keeps compatible rows together.
The group label follows the row across pages. Inspect `comparison_group` for
the quantity, model, composition, reference states, normalization and
relaxation protocol. Exact reference identities and areas can separate
otherwise similar results. To deliberately order one energy field across
its labeled groups, pass `across_groups=True` to `order_by()`.

Use `group_by(*fields)` for contiguous rows with their key and group size.
Additional `order_by()` calls break ties, with `descending=True` for high
values first. Missing values sort last. `limit(n)` caps the whole ordered
population across pages, including when a group spans a page boundary.
It can omit later groups. Group sizes refer to the population before the cap.
Call `view.refresh()` to evaluate the same criteria in a new committed view.
Previously returned pages retain their original values.

## Export files

Use `calm.export()` for a single POSCAR, a batch of structures, a CSV table
or a Matplotlib figure. Choose a path outside the project directory. The
return value is a tuple of absolute paths, with the requested outputs first
and any companions last. Existing files are protected.

```python
poscar, companion = calm.export(interface, "outputs/POSCAR", metadata="json")
print(poscar, companion)
with calm.open_project("geometry.calm") as project:
    view = project.structures().order_by("area_A2").page()
    table, = calm.export(view, "outputs/structures.csv")
    batch = [project.load(entry) for entry in view]
    files = calm.export(batch, "outputs/cells", metadata="yaml", track_in=project)
    print(table, files, project.history("cu-interface")[-1]["files"])
```

A batch keeps the supplied order, including repeats. Filenames start at
`000000.POSCAR`. Build candidates explicitly before exporting. Within a
POSCAR, CALM groups atoms by species. Use the companion's zero-based
`output_to_source` array to map each file position to its original atom.
Check the cell, periodicity and supported constraints when transferring to
another code. POSCAR cannot preserve arbitrary ASE arrays or nested metadata.

### Check a POSCAR against its saved build

Using `root`, `saved` and `chosen` from [the reopened lesson](#recover-the-match-used-in-a-build),
verify that the file matches its companion and that the companion refers
to the chosen build. Run these checks before transferring the coordinates.

```python
from hashlib import sha256
import json

path = root / "first-interface_0000.vasp"
member, = json.loads(path.with_suffix(".vasp.json").read_text())["members"]
assert member["path"] == path.name
assert sha256(path.read_bytes()).hexdigest() == member["sha256"]
assert member["scientific_id"] == saved.scientific_id
assert member["occurrence_id"] == chosen.occurrence_id
assert sorted(member["output_to_source"]) == list(range(saved.n_atoms))
```

These checks detect missing, changed or mismatched files when the
companion is trusted. See [export formats and options](../reference/api/exceptions-utilities.md#export).

### Export multiple results

Omit `metadata` to write only the requested files. With `"json"` or `"yaml"`,
a batch has one `metadata.json` or `metadata.yaml` by default. Pass
`per_member=True` for one companion per structure. CALM writes JSON companions
with two-space indentation and keeps symbols such as Å and Li₂O readable.
Companions use relative filenames and include SHA-256 checksums.

CSV exports use the supplied rows in order. Missing columns on a CALM page
become empty cells. For a figure, use `calm.export(figure, "outputs/plot.pdf")`
with the desired file extension.

Tracking is optional. `track_in=project` logs paths, checksums and links
to already saved inputs, including positions loaded from a selection.
CALM publishes the requested data files first, then their companions, and
records tracking only after all files are present. Each filename is created
without replacing an existing file. A multi-file export can be interrupted
between files.

After an interruption, treat the output as incomplete until you have checked
every requested path. For example, a POSCAR exported with `metadata="json"`
needs `POSCAR.json` beside it. Check each member's filename and SHA-256 against
the companion and confirm the expected member count. Compare the ordered
`scientific_id` and `occurrence_id` values, where available, with your
requested structures. For per-member metadata check every companion.
Without metadata, compare with the original input list. If tracking was
requested, match the export entry in `project.history()` by directory,
filenames and checksums. A complete set of files can exist before history
is committed. If you cannot identify the output confidently, retry.

Keep the original files and any hidden staging directory in place. Once
the original process has stopped, retry from the same saved inputs in a
fresh, empty directory such as `outputs/retry-1/POSCAR`. Check the returned
paths before using them. Existing paths cause a `FileExistsError`.

## Check reproducibility

Export one saved result by name or inventory entry. Omit `result` for
the entire project. Use a `.gz` suffix for compressed JSON Lines.

```python
with calm.open_project("cu-emt.calm", read_only=True) as reader:
    single = reader.export_manifest("outputs/energy.jsonl.gz", result="cu-total")
    full = reader.export_manifest("outputs/full.jsonl.gz")
for path in (single, full):
    report = calm.verify_manifest(path, potential=potential)
    print(report["status"], report["counts"])
    print([item for item in report["checks"] if item["status"] != "match"])
```

The selected manifest includes the exact inputs, retained calculation
evidence and relevant attempts. It identifies positions in originating
searches and selections. Export the
full study to retain other members, prior versions and separate exports.

Verify trusted files only. CALM checks internal fingerprints and file
checksums, compares software and effective calculator settings and reads
referenced files without running calculations. Pass
`remap={"/old/models": "/new/models"}` to relocate a specific directory.
Omit the potential for a geometry project. Missing evidence, including
unidentified model weights, yields `unverifiable`. A known difference
takes precedence and yields `mismatch`. Corrupt documents raise an exception.
A `match` describes recorded evidence and cannot guarantee identical numerical
results or establish authorship.

Review metadata, paths and diagnostics before sharing. CALM refuses common
credential patterns, but arbitrary user text can still contain sensitive data.

## Reuse a verified calculation

Use `project.calculate()` to run one calculation with the project's fixed
potential and record the outcome. It evaluates a raw total energy in eV by
default. Ask for reuse on a later call and inspect the decision in history.

```python
with calm.open_project("cu-emt.calm") as project:
    target = project.load("cu-interface")
    first = project.calculate(target)
    second = project.calculate(target, reuse=True)
    print(first.total_energy_eV, second.total_energy_eV)
    print(project.history(second)[-1]["reuse"]["reason"])
```

Use `operation="relax_interface"` with `settings=calm.RelaxSettings(...)`
for relaxation. The default `reuse=False` runs a fresh calculation.
A verified match requires the exact input, settings, implementation,
calculator and requested retention. A missing or changed trajectory prevents
reuse at that retention level. Failed and unconverged calculations remain
in history. A saved standalone result lacks a managed execution record.

CALM currently verifies the built-in ASE provider for reuse. Other providers
run again. The calculation and its source attempt remain distinguishable in
history. Reusing an existing trajectory keeps its original file and owner.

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

`project.history()` shows recorded attempts.
Use an exact name or object to find producers with `direction="upstream"`
and consumers with `direction="downstream"`. Omit the object to see the
project's recorded activity. Repeated calculations can share an output and
still have distinct attempts. A failed calculation can have no output.
Saving a standalone result creates no execution record, so the example above
prints an empty history even though the energy appears in downstream lineage.

## Inspect a project without writing

Projects containing experimental campaign or learning dataset records
require the build that created them. CALM refuses to open these projects
in either mode. Existing imported calculation attempts remain available in
the history of otherwise supported projects.

Use `calm.open_project(path, read_only=True)` on an existing project.
A missing database raises `FileNotFoundError`. Read-only handles reject
saves, selection creation and refresh, managed calculations and cleanup.
Keep the project open to request pages or selection history. Loaded scientific
objects remain usable after closing. Inspection requires no calculator initialization.

Keep each project in its own directory on a local filesystem. Several readers
can inspect committed results while one process writes. If the database stays
locked for five seconds, wait for the competing writer to finish and retry.
After an interrupted write, leave the journal in place and reopen normally
with write access so SQLite can recover the last committed state.

## Review and reclaim project space

Inspect the project with `project.preview_cleanup()`. Its `space` rows show
payload bytes and counts by category. The total `database_bytes` includes
indexes, links, page overhead and `free_bytes` already available for reuse.
The preview reads and checks the stored evidence, so allow time for a large study.

Try the two steps on a disposable copy of the copper example. This example
creates a temporary project and saves a single trial search in it.

```python
from tempfile import TemporaryDirectory

trial = TemporaryDirectory()
with calm.open_project(trial.name) as project:
    project.save(search, name="trial-search")

with calm.open_project(trial.name, read_only=True) as reader:
    preview = reader.preview_cleanup(names=["trial-search"])
    print(preview.space, preview.affected)
    print(preview.protected, preview.blocked)
    print(preview.estimated_reclaimable_bytes)
```

Review the exact names and `affected` counts. CALM preserves shared inputs
and reports the consumers that need them in `protected`. If any requested
target is in `blocked`, the whole batch is refused. Check its other names,
recorded attempts, saved queries and selection history. A surviving build also protects its originating search.

**Applying a preview permanently retires those names and removes their
exclusive dependencies.** Retired names cannot be reused. CALM leaves
user files alone. Only confirm a preview whose effects you have reviewed.

```python
with calm.open_project(trial.name) as project:
    result = project.apply_cleanup(preview)
    print(result.names, result.before_bytes, result.after_bytes)
    print(result.reclaimed_bytes, result.compaction_error)
trial.cleanup()
```

A stale preview is rejected. Inspect a fresh one after any intervening write.
After a successful commit, SQLite compacts the database. The estimate counts
free pages and exclusive payloads. Actual savings depend on page layout and
can be zero. If compaction fails, retirement has already committed.
Check `compaction_error` for details. A missing final measurement gives
`None` for `after_bytes` and `reclaimed_bytes`. To retry compaction alone,
review and apply a new preview with no names.

## Incompatible projects

New projects use `calm.snapshot_project.v3`. Legacy databases are unsupported,
including earlier development projects. CALM rejects incompatible files
without migration or modification. Preserve the original project and rerun
the workflow from retained scientific inputs in a new directory.

## Exact API

- [Opening projects, lineage and history](../reference/api/project.md)
- [Returned objects and lineage summaries](../reference/api/returned-objects.md)
- [Public exceptions](../reference/api/exceptions-utilities.md)

## Run CALM from a shell

An installation with the science and project extras provides `calm`.
Use `calm --help` or `calm inspect --help` for arguments. Commands print
JSON on standard output. Exit status 0 indicates success. Status 1 means
a manifest check did not match. Inspect the report even
when the command returns 1. A usage, data or execution error returns 2
with details on standard error. Use trusted manifests.

### Local example

Start with the saved `geometry.calm` project above. Keep outputs outside
the project directory. New files are protected against overwriting.

```bash
set -eu
calm summary geometry.calm
calm inspect geometry.calm candidates --search cu-search --limit 5
calm validate geometry.calm
calm export geometry.calm outputs/POSCAR --name cu-interface --metadata json
calm export geometry.calm outputs/evidence.jsonl.gz --manifest
calm validate --manifest outputs/evidence.jsonl.gz
```
