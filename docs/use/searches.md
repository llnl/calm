# Search interfaces and compare candidates

<p class="calm-lede">Search for paired surface supercells within limits on supercell index, atom count and mismatch. Compare the returned candidates by size and strain.</p>

## Search an ordered surface pair

```python
import calm

search = calm.search_interfaces(
    surface_a,
    surface_b,
    settings=calm.SearchSettings(
        max_principal_strain=0.10,
        max_supercell_index=16,
        max_atoms=1200,
        max_candidates=750,
        mismatch_weight=0.5,
    ),
)
print(search.summary())
print(f"{search.n_retained} retained of {search.n_admitted} admitted")
if search.best is None:
    print("No candidate is available to build.")
```

`surface_a` and `surface_b` are ordered: A supplies its top contact face, B its
bottom face. The operation is calculator-free. `max_principal_strain` is the
inclusive bound on the largest absolute principal Hencky mismatch between
the **unstrained** paired cells. It is not the strain later assigned to one
slab. For example, a limit of 0.10 admits principal length ratios between
approximately 0.905 and 1.105 (the exponentials of −0.10 and +0.10).
Pass a `SearchSettings` object **or** individual search keywords, not both.

The supercell index, estimated atom count and strain limit determine
which matches are admitted. `max_candidates` limits only how many are
retained for inspection, after the admitted population has been ranked.
Increasing `max_supercell_index` allows larger multiples of **each**
primitive surface area and more pairs to test. A fixed `max_atoms` can
still exclude them, especially for thick slabs. Record `max_atoms` alongside
`mismatch_weight` when comparing ranks. The cap also sets the
[scale of the size penalty](../understand/coherent-matching.md#ranking-and-retention),
so changing it can reorder the same matches. Changing `alpha` at
construction cannot recover a pair outside the mismatch bound.

### Diagnose an empty or incomplete search

| Observation | What it establishes | Next calculation |
| --- | --- | --- |
| `search.complete` and `search.n_admitted == 0` | No match met all the bounds for these ordered slabs. The count alone cannot identify the limiting bound. | Check the cuts and estimated size. If affordable, raise the index bound alone and compare. |
| `search.n_admitted > 0` and `search.n_retained == 0` | The search found matches but kept none. | Repeat with positive `max_candidates` and the same scientific limits. |
| [`calm.IncompleteSearchError`](../reference/api/exceptions-utilities.md#incompletesearcherror) | CALM stopped before covering the requested pairs. There is no result to rank. | Inspect the exception’s `settings` and `diagnostic`. Compare `required_entry_bound` with `entry_limit` when reported. Check units, then try a smaller index or tighter mismatch limit and record the reduced scope. |

For the [first lesson](../learn/first-interface.md), limiting each surface
to one primitive cell at `max_principal_strain=0.08` admits zero matches.
With the lesson’s original bounds and `max_candidates=0` the counts are
60 admitted and zero retained. Both calls complete. Reducing the retention
cap cannot make an incomplete enumeration finish.

See [search settings](../reference/api/inputs-settings.md#searchsettings)
for defaults. [Build a selected match](build-refine.md#construct-one-candidate) to choose the strain on each side. For problems with the cuts, [check the selected faces](surfaces.md#generate-and-select).

### Compare search limits on Mg and ZnO

For Mg on polar ZnO, two different orientations of the atomic motifs can
give the same geometric score. Keep both until you have a physical reason
to choose. This calculator-free recipe uses unrelaxed hcp Mg and wurtzite
ZnO with illustrative lattice constants. Run it from the checkout root
with the science dependencies and an unused output directory.

```bash
python examples/recipes/diagnose_search_bounds.py
```

The signed basal cut is `(0, 0, 1)` in three-index notation. Two stacking
steps give four Mg atoms on A and eight atoms on B, with O on the bottom
of B and Zn on top. Each primitive surface cell is a rhombus with a 60°
angle. The edges are 3.209 Å for Mg and 3.250 Å for ZnO. The shapes
agree, so the principal log mismatches in both directions are
\(\ln(3.250/3.209)\simeq0.01270\).

| Maximum index | Mismatch limit | Atom limit | Retention cap | Admitted | Retained |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 0.010 | 1000 | 5 | 0 | 0 |
| 1 | 0.035 | 1000 | 0 | 2 | 0 |
| 1 | 0.035 | 1000 | 1 | 2 | 1 |
| 1 | 0.035 | 1000 | 5 | 2 | 2 |
| 8 | 0.035 | 1000 | 5 | 4 | 4 |
| 8 | 0.035 | 80 | 5 | 2 | 2 |

At index one, the tighter mismatch limit excludes the primitive pair.
With the looser limit both 12-atom matches lie on the search Pareto
front. The script prints both ZnO supercell bases as integer columns. The decorated surfaces distinguish the two correspondences even though the mismatch and atom count agree. A cap of one retains only one of these choices.

Build both primitive pairs at the same fractional translation to see
what the score leaves unresolved. In one orientation, O projects onto a surface Mg site. In the other, O projects into a hollow between three Mg atoms. The figure puts the atop site first, independent of search rank.

<figure class="calm-figure" markdown>

[![Plan views at zero translation. Oxygen rings surround Mg sites in the left panel and sit between them in the right panel.](../assets/figures/use/mg-zno-pairings.svg)](../assets/figures/use/mg-zno-pairings.svg)
  <figcaption>The outline encloses one common cell. Only the outermost Mg and O planes are shown. Both builds use the same Mg frame, a midpoint strain partition and two 2 Å gaps. Changing the translation can change which sites coincide.</figcaption>
</figure>

Raising the index bound to eight admits two more pairs, each of index
seven on both sides. They cost 84 atoms without reducing the mismatch.
An 80-atom budget excludes them before ranking. For this comparison,
keeping both small matches is more informative than raising the index.

The recipe builds both index-one occurrences with two 2 Å gaps, midpoint
strain partition and zero fractional translation. Its lateral offsets use
the nearest in-plane periodic image. Check Mg top to O bottom inside the
cell, then Zn top to Mg bottom across the boundary. At these settings
the offsets are near zero for both contacts in the atop pairing and about
1.865 Å for both in the hollow pairing.

If your geometric target is O over Mg inside the cell, inspect
`examples/recipes/outputs/diagnose-search-bounds/selected-atop.vasp`. Keep `examples/recipes/outputs/diagnose-search-bounds/alternative-hollow.vasp` for
comparison. Match each JSON companion's `occurrence_id` to its row in
`examples/recipes/outputs/diagnose-search-bounds/retained-matches.csv` and use `output_to_source` to map atom order.
The table records both choices. To recover a build directly from its
saved occurrence, use [a project](projects.md). These coordinates describe
a geometric preference at one registry and cannot establish relative stability.

## Follow a calculation

CALM starts quietly. Use `calm.set_verbosity("summary")` once at the top of
a script for one outcome per operation. Switch to `"progress"` for a long
calculation. In a notebook, use a block to restore the previous setting
when the cell finishes, even if an exception interrupts the call.

```python
with calm.verbosity("progress"):
    search = calm.search_interfaces(
        surface_a, surface_b, max_supercell_index=12,
        max_principal_strain=0.15, max_atoms=1000, max_candidates=500,
        mismatch_weight=0.5,
    )
print(search.summary())
```

With the two four-layer surfaces from [the first lesson](../learn/first-interface.md),
the progress lines look like this. Elapsed time varies.

```text
Search       LiF (100) top LiF shift 0 / Li2O (100) bottom O shift 1 · index ≤ 12
Search       Complete · 60 of 60 matches retained · 2 retained on front · 0.43 s
```

For longer runs, CALM reports major stages and counts completed index
pairs at most once every 30 seconds. The pairs vary in cost. The count
measures work completed, not time remaining. A calculator call can stay
silent until it returns. Read the outcome before changing a bound:

- A completed search with no matches found none within the stated index, strain,
  and atom bounds.
- A completed search with capped retention found matches but returned only those
  permitted by `max_candidates`. A cap of zero can return none even if matches
  were admitted.
- An incomplete search stopped before covering its requested domain. This is
  not evidence of no matches. Inspect `IncompleteSearchError.settings` and
  `IncompleteSearchError.diagnostic` before deciding whether to narrow the bounds.

In an unconverged optimization, compare the terminal optimizer residual with the
target and check whether the step budget was exhausted. Inspect the terminal
geometry before changing settings.

Progress also covers surface generation, construction, refinement,
relaxation, energy evaluation, saves and exports. Inspect a partial scan's
`points` or a registry search's `samples` for individual failures. A saved
relaxation and a successful energy evaluation are separate outcomes.
For many short calls, use `with calm.verbosity("quiet"):` inside your loop
and print your own totals. Warnings and exceptions remain active.

### Scripts, batch jobs and diagnostics

Progress goes to the current standard error stream. On a terminal, long
messages wrap under their label; redirected feedback retains one line per
message. Redirect it separately from any results you print to standard output.

```bash
python -u search.py > matches.txt 2> progress.log
```

Use a separate output directory per job and enable progress on just the
reporting process. Temporary settings belong to the current thread and
async task. New processes start quiet. The `calm` command keeps its JSON
output in every mode.

Technical details use Python's `calm.diagnostics` logger at `DEBUG` in
all modes. CALM installs no handlers. If your application already routes
debug records, use that configuration. To capture a diagnostic file in
a standalone script, add a handler for the duration of the calculation.

```python
import logging

log = logging.getLogger("calm.diagnostics")
previous = log.level, log.propagate
file = logging.FileHandler("diagnostics.log", encoding="utf-8")
try:
    log.setLevel(logging.DEBUG)
    log.propagate = False
    log.addHandler(file)
    search = calm.search_interfaces(surface_a, surface_b, max_supercell_index=12)
finally:
    log.removeHandler(file)
    file.close()
    log.setLevel(previous[0])
    log.propagate = previous[1]
```

Diagnostic records can explain exclusions, reuse decisions and exception
locations. The caller handles the original traceback. Keep scientific
results and their provenance in [the project](projects.md) or explicit exports.

## Inspect exact candidate occurrences

```python
candidates = search.candidates
front = search.pareto
print(len(candidates), len(front))
rows = candidates.to_rows()
```

CALM determines the Pareto front across all admitted matches, but
`search.pareto` contains only retained members of that front. A front
recomputed on a filtered collection answers a different question: what
is nondominated within that subset? The front is a size–mismatch tradeoff.
`score` is a geometric ranking, not an energy.

Candidate CSV files preserve `occurrence_id`, which identifies the candidate
in this particular search. Use that field when recording an exact shortlist or
joining selection output back to the saved search. `scientific_id` identifies
the intrinsic candidate recipe and does not replace occurrence identity.

```python
shortlist = front.where(max_principal_strain=(None, 0.08)).top(5, by="score")
shortlist.write_table("candidates-shortlist.csv")
```

Use ASE directly for further inspection:

```python
if not shortlist:
    raise RuntimeError("No retained Pareto match meets the shortlist limit.")
candidate = shortlist[0]
interface = candidate.build()
atoms = interface.to_ase()
```

## Optional persistence

Searches and their retained candidate populations can be named snapshots:

```python
with calm.open_project("study.calm") as project:
    project.save(search, name="lif-li2o-100")
    restored = project.load("lif-li2o-100")
    assert restored.verify_identity()
```

Saved names are immutable bindings. Use a fresh name when identity-bearing
search settings or surfaces change. Legacy project databases are unsupported
and rejected without modification.

## Plot scientific observations

Install the optional `calm[plot]` dependencies for plotting. Use an object's
`plot()` method or pass the same object to `calm.plot()`. Both return a
view of the existing data. A plot leaves the order of the population intact.

```python
view = search.plot("pareto")
figure, axes = view
print(view.population, view.units, view.missing)
path, = calm.export(figure, "plots/pareto.pdf")
print(path)
```

The default search plot marks retained members of the search Pareto front.
The full admitted population determined those flags. The axes show estimated
atom count and the dimensionless lattice distance `d_cell`. The
[LiF/Li₂O comparison](../learn/compare-candidates.md#why-a-larger-repeat-can-help)
shows how increasing the repeat size can reduce this distance.
To compare size and maximum absolute principal Hencky strain on
existing axes, use the following.

```python
import matplotlib.pyplot as plt

figure, axes = plt.subplots(1, 2, figsize=(11, 4), layout="constrained")
trade = calm.plot(search, "tradeoff", ax=axes[0])
distribution = search.plot("strain", ax=axes[1])
print(trade.rows[0], trade.points[0])
calm.export(figure, "plots/strain.png")
```

Use `style` for a Matplotlib style name or a dictionary of drawing defaults.
The style is scoped to that plot. Inspect `view.rows` for the original
observations, `view.groups` for comparison labels and `view.missing` for
zero-based positions with unavailable observations.

| Input | Choices and interpretation |
| --- | --- |
| Search or candidates | `pareto`, `tradeoff`, `strain`, `mismatch`, `orientations`, `terminations`, `systems`. Orientation cells count occurrences by ordered Miller pair. |
| Material, surface or interface | `structure` projects atoms onto the Cartesian xz plane. Atoms can overlap in projection. A surface collection compares `terminations`. |
| Strain scan | `partition` shows the recorded objective at each sampled α. |
| Registry search | `registry` shows evaluated fractional coordinates without interpolation. `registry_history` shows current and best raw energy per area. |
| Bulk optimization or interface relaxation | `convergence` shows available maximum atomic force in eV/Å. Choose `y="energy_eV"` for total energy. Request `retention="history"` or `"trajectory"` when calculating. The atomic force alone cannot certify cell convergence. |
| Ordered energy results | Use `calm.plot(results, "energy", x="area_A2")`. Other axes are `strain` for matching strain, `thickness_A` for the sum of the two slabs' normal atomic spans and `system` for the ordered materials. Use a separate plot for each quantity. Raw totals are in eV and derived values in J/m². |
| Project lineage | `project.lineage(name).plot()` traces dependencies. Dashed arrows indicate source context such as membership in a search. |

For a file-only session, select a headless backend with `MPLBACKEND=Agg`
before starting Python. CALM leaves display and figure closing to the caller.

## Select exact candidates across plots

Keep the returned views while exploring. Link views of the same ordered
occurrences. Use a candidate inventory to save a fixed selection in a project.
The example makes a reproducible choice even in a headless script.

```python
with calm.open_project("visual-study") as project:
    project.save(search, name="matching")
    source = project.candidates(search="matching").order_by("strain")
    figure, (left, right, table) = plt.subplots(1, 3, figsize=(14, 5), layout="constrained")
    size = source.plot("tradeoff", ax=left)
    distance = source.plot("pareto", ax=right)
    size.link(distance).enable_selection("rectangle", table_ax=table)
    distance.enable_selection("point")
    size.select_point(*size.points[0])
    print(size.selected_indices, distance.table)
    saved = size.save_selection(project, "inspect")
    interface = project.load(saved.page()[0]).build()
    path, = size.export("plots/full-tradeoff.pdf")
```

For mouse input, use an interactive Matplotlib backend and call
`plt.show()` before saving. Hover to see rank, size, strain and the number of
coincident occurrences. Scroll to zoom. Choose `"point"`, `"rectangle"` or
`"lasso"` when enabling a view. The first mode picks the nearest point
within eight display pixels, or the clicked orientation cell, and includes
every occurrence at that location.
`disconnect()` releases the controls. The on-screen table previews ten rows.
`view.table` contains the entire selection. A standalone search returns
candidates in `view.selected` that can be built directly.

In a script, call `select_point(x, y)` with exact data coordinates,
`select_rectangle(x0, y0, x1, y1)` with opposite corners, or
`select_lasso([(x0, y0), (x1, y1), (x2, y2)])` with three or more vertices.
These include boundaries and replace the current selection. Use
`clear_selection()` to clear all linked views. Histograms summarize
distributions. Use candidate point views to select occurrences.

Large candidate scatter plots show a deterministic sample of about 4,000
visible points, updated on zoom. The displayed count is available as
`view.displayed`. Selection always uses the original population. Use
`full=True` when plotting to show every point. By default `view.export(path)`
redraws the whole population on a fresh figure with default styling.
Pass `full=False` to save the current figure including its zoom and annotations.
