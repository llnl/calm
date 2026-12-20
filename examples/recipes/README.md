# Recipes by task

These modules are independent of lessons 01–03 and of one another.
Run the commands from the repository root in the [example environment](../README.md#set-up-once).
Use a fresh `--work-dir` on a repeat run. The default paths are under
`examples/work/`, and the scripts refuse to overwrite nonempty directories
unless you explicitly pass `--reset`.

| Task | Command | Public API and expected result |
| --- | --- | --- |
| Compare finite and exactly closing slabs | `python -m examples.recipes.choose_slab_thickness` | `Material.from_ase`, `preview_thickness`, `generate_surfaces`, `Surface.generation`, `export`. At 7 Å the shared Li₂O(111) size is four steps; the selected Li/Li cut closes at six. |
| Diagnose bounds and inspect a small table | `python -m examples.recipes.diagnose_search_bounds` | `SearchSettings`, `search_interfaces`, `top().to_rows()`, `write_table`. [Compare Mg/ZnO basal cells](../../docs/use/searches.md#compare-search-limits-on-mg-and-zno) under different bounds. Inspect both contacts, then compare `selected-atop.vasp` and `alternative-hollow.vasp` under `outputs/`. The JSON companions identify their exact rows in `retained-matches.csv`. |
| Reopen and verify a saved geometry | `python -m examples.recipes.audit_geometry_project` | `create_selection`, `load`, `BuildSettings`, `lineage`, `export(track_in=...)`, `export_manifest`, `verify_manifest`. Reopen an Ag/Au geometry and check its exact candidate occurrence and tracked files without repeating the search. |
| Inspect an unfinished relaxation | `python -m examples.recipes.inspect_relaxation_evidence` | `Potential`, `RelaxSettings`, `relax_interface`, retained trajectory verification. One fixed-cell EMT step returns terminal geometry but no converged interface. |

The first two recipes do not need project storage. The third needs the
`project` extra but no calculator. The fourth needs the `project` extra
and uses EMT from ASE; no external calculations or models are required.
For the fourth recipe, keep the trajectory alongside the saved study;
verification checks the external file.

A closing slab size is a geometric property, not a thickness convergence
test. A completed search is complete only within its declared bounds.
A matching manifest verifies recorded evidence and local files, not the
scientific suitability of a geometry. The EMT run is intentionally
unconverged and must not be used as a relaxed reference.
