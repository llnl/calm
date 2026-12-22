# Recipes by task

Choose a recipe to answer one diagnostic question. These scripts are separate from the numbered Cu/Ni sequences.

## Start

Use the [installed package](../README.md#install-once). From this directory
(`examples/recipes/`) run the Mg/ZnO example.

```bash
python diagnose_search_bounds.py
```

Compare the first two rows. Tight strain admits no matches. A retention
cap of zero admits two but keeps neither. Both enumerations completed.
An incomplete enumeration stops with a diagnostic.

Keep `_support.py` beside the scripts. Each recipe sets its parameters
in the script. Files go under `outputs/` in this folder, for example
`outputs/diagnose-search-bounds/`. The four diagnostic recipes use the
script name with hyphens in place of underscores. The deformation and
reduced-index examples print their results without creating files.

To repeat a calculation, set `OUTPUT` in `_support.py` to
`Path(__file__).resolve().parent / "outputs-2"` or copy the scripts into
a fresh folder. The recipes refuse to replace earlier results.

## Choose a script

| Task | Command | Public API and expected result |
| --- | --- | --- |
| Compare finite and exactly closing slabs | `python choose_slab_thickness.py` | `Material.from_ase`, `preview_thickness`, `generate_surfaces`, `Surface.generation`, `export`. At 7 Å the shared Li₂O(111) size is four steps; the selected Li/Li cut closes at six. |
| Diagnose bounds and inspect a small table | `python diagnose_search_bounds.py` | `SearchSettings`, `search_interfaces`, `top().to_rows()`, `write_table`. [Compare Mg/ZnO basal cells](../../sphinx-manual/source/selection.rst#compare-search-limits-on-mg-and-zno) under different bounds. Inspect both contacts, then compare `selected-atop.vasp` and `alternative-hollow.vasp` under `outputs/diagnose-search-bounds/`. The JSON companions identify their exact rows in `retained-matches.csv`. |
| Reopen and verify a saved geometry | `python audit_geometry_project.py` | `create_selection`, `load`, `BuildSettings`, `lineage`, `export(track_in=...)`, `export_manifest`, `verify_manifest`. Reopen an Ag/Au geometry and check its exact candidate occurrence and tracked files without repeating the search. |
| Inspect an unfinished relaxation | `python inspect_relaxation_evidence.py` | `Potential`, `RelaxSettings`, `relax_interface`, retained trajectory verification. One fixed-cell EMT step returns terminal geometry but no converged interface. |

## Method order and interpretation

Choose the slab thickness before matching. Compare both retained geometries at
the same registry, inspect both contacts, then export the intended occurrence.
For a saved study, check lineage and verify the files after reopening.

The first two recipes do not create a project. The third uses a project
but no calculator. The fourth uses a project and ASE EMT; it does not
require an external calculator or model file.
For the fourth recipe, keep the trajectory alongside the saved study;
verification checks the external file.

A closing slab size is a geometric property, not a thickness convergence
test. A completed search is complete only within its declared bounds.
A matching manifest verifies recorded evidence and local files, not the
scientific suitability of a geometry. The EMT run is intentionally
unconverged and must not be used as a relaxed reference.

## Additional worked examples

The three project recipes write CSV reports and `run-summary.json`
in their respective folders under `outputs/`. See [expected outputs](expected/).

| Command | Decision and output |
| --- | --- |
| `python ionic_interface.py` | Select the oxygen termination of Li₂O against LiF. Inspect the 88-atom build in `outputs/first-interface/`. [Ionic interface](../../sphinx-manual/source/first-interface.rst) |
| `python compare_ionic_matches.py` | Filter 429 saved matches to 52 within 0.08 strain. Three are on the original front. Compare `outputs/compare-candidates/candidates-shortlist.csv` and `candidate-pareto.png` (300 dpi). [Candidate selection](../../sphinx-manual/source/compare.rst) |
| `python scan_partition.py` | Scan strain partition before registry sampling for Cu(100)/Ni(100). This separate EMT example uses equal 2.4 Å initial gaps and gives about 2.02 J/m². See `outputs/refine-relax-evaluate/work-of-adhesion.csv` and the [reference calculation](../../sphinx-manual/source/adhesion.rst). |
| `python optimize_copper.py` | Check EMT convergence before using `outputs/copper/optimized-cu.extxyz`. |
| `python reduced_index_search.py` | Compare the LiF/Li₂O (110) integer maps at index three. |
| `python deformation_accounting.py` | Check the NumPy deformation composition and ASE row-cell transpose. |

For the nine-pair Cu/Ni comparison, run
[lesson 04](../in_memory/README.md) from `examples/in_memory/`. Its first
pair uses the same search as the following recipe. The recipe adds a
strain limit and reopens the exact choice in a separate process.

To compare Cu(100)/Ni(111) with Cu(111)/Ni(100), use the same `sweep`
from lesson 04. Swap the Miller indices while keeping Cu on side A.

```python
swapped = [(hkl[0], hkl[2]), (hkl[2], hkl[0])]
front = sweep.pareto(swapped)
view = sweep.plot(swapped)
```

These two pairs contribute 21 matches and three front occurrences.

### Verify a POSCAR after species grouping

Run the first command once. If the ionic interface already exists, run
only the second command.

```bash
python ionic_interface.py
python validate_poscar.py
```

The second script opens `outputs/first-interface/first-interface.calm`
read-only and reads the exported POSCAR with ASE. It checks the SHA-256
checksum and the geometry and occurrence IDs in the JSON companion.
The POSCAR groups the 88 atoms by species. Its first five rows correspond
to source sites 1, 3, 5, 7 and 9 (zero-based). Apply `output_to_source`
to the original symbols and coordinates before comparing them with the
file. The cell vectors remain in their original order. VASP is not run.

### Recover a choice made under two budgets

```bash
python build_without_project.py
python reopen_cu_ni.py
```

For Cu(100)/Ni(111), the 30-atom limit excludes the 33-atom choice and
the 0.09 strain limit excludes the 21-atom choice. Check the 27-atom
geometry and both IDs in `outputs/cu-ni/`. The first script builds in memory,
then saves the search for the second script. To build without saving
a project, set `save_search = False` in `build_without_project.py` and
run only that script.
