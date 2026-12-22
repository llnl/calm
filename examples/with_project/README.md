# Follow one Cu/Ni occurrence across processes

From `examples/with_project/` with [CALM installed](../README.md#install-once), run

```bash
python 01_start_study.py
python 02_reopen_and_select.py
python 03_add_orientations.py
python 04_compare_saved_searches.py
# Optional EMT calculations on the original pick
python 05_refine_registry.py
python 06_relax_interface.py
python 07_work_of_adhesion.py
```

Each command opens the same study at `outputs/cu-ni.calm`.
Keep `_study.py` beside the scripts. It contains the shared output path,
ordered pairs, layer count and bounds. Edit the build, registry and
relaxation settings in the corresponding lessons before starting a study. Start with 01 even if you ran the
[in-memory lessons](../in_memory/README.md). The geometry question carries
forward. The project uses its own prepared bulks and occurrence identities.

## 01 · Start with two ordered searches

Use the supplied conventional Miller bases, four stacking repeats, shift
zero and no added vacuum. The later registry calculation needs calculator
provenance, so prepare Cu and Ni with ASE EMT at fixed bulk cell now.
The settings in `_study.py` limit each supercell index to 6, the cell to
48 atoms and the maximum absolute principal Hencky strain to 0.05.
Check both admitted and retained counts. The default effective cap of
25 covers these small populations.

Store Cu(100)/Ni(110) as `100-110` and Cu(100)/Ni(111) as `100-111`.
`project.orientations("")` uses these bare pair names. A named study such as
`project.orientations("cu-ni")` prefixes each name with `cu-ni/`. Only individual
searches persist. Inspect `search.requested_settings.max_candidates` and
`search.settings.max_candidates` for the requested and effective caps.

## 02 · Freeze the intended correspondence

Query buildable occurrences from `100-110` within 4% principal log strain.
Inspect the integer maps of the shortlist. Require at most 32 atoms,
Cu `[[1, 0], [0, 4]]` and Ni `[[-1, 0], [0, -3]]`. This selects the
diagonal correspondence even when an equally sized alternative ranks first.

`project.load("pick").one()` recovers the saved occurrence. The `built`
model has 28 atoms, equal strain partition, fractional translation
(0.2, 0.35) and initial separations 2.1 Å inside and 2.3 Å across the
periodic boundary. Inspect `selected/POSCAR` and `selected/POSCAR.json`
under `outputs/`. Each POSCAR has a companion recording the
occurrence, geometry, source periodicity and site permutation. VASP is not run.

## 03 · Add the second Cu orientation

Run `python 03_add_orientations.py` again. The script calls `study.extend()`. It checks prior cuts and bounds,
then searches only missing pairs. A fresh extension adds two, a partial
extension adds one and a repeat adds zero. `110-110` has two matches.
`110-111` is a completed empty search. Incomplete enumeration leaves
coverage unknown. Truncation loses retained occurrences. Both stop a
complete comparison.

## 04 · Compare the saved populations

Open the three CSV and PNG pairs under `outputs/comparison/`. Compare
`is_pareto` (original search), `pooled_pareto` (current population)
and `chosen` (fixed selection). `study.compare()` reads the saved results directly. Use `project.compare_searches(names)` for a list of search names.
For the same CSVs without figures, set `make_plots = False` in lesson 04
before running it.

| File stem | Ordered pairs | Retained | On front | Pick on front |
| --- | --- | ---: | ---: | --- |
| `scope-1` | 100-110 | 2 | 2 | Yes |
| `scope-2` | Both Ni cuts against Cu(100) | 3 | 3 | Yes |
| `scope-4` | Both Cu cuts against both Ni cuts | 5 | 2 | No |

The expanded front contains 8- and 44-atom cells. Size and lattice
distance describe geometry. The original orientation constraint still
applies to the saved pick. Changing the comparison does not change it.

## 05–07 · Follow that same pick with EMT

1. Compare the initial row in `registry/samples.csv` with the lowest sampled
   total energy per area among the initial state and 16 proposals.
   `registry/POSCAR` contains the best sampled shift, which can differ from
   the final proposal. Fractional shifts repeat modulo one. Sampling does
   not establish a global minimum.
2. Inspect the maximum force against 0.05 eV/Å. Only a converged fixed-cell
   result produces `relaxed/POSCAR`. The atoms can move and the gaps can
   change. Compare the three geometries by their IDs and common occurrence.
3. Use `adhesion.csv` to reproduce the reported mean. Relax each separated
   slab at fixed cell with 8 Å of extra vacuum per side. Subtract the joined
   energy from the sum of the isolated slab energies, divide by twice the
   contact area and multiply by 16.02176634 to convert eV/Å² to J/m².
   The mean over the two periodic contacts is about 1.85 J/m² for this
   demonstration. Quantitative use requires a validated potential and
   thickness, vacuum and force convergence checks.

## Restart and recovery

Lessons 01 and 03 save each fully retained search, including a completed
empty result. If one pair fails, correct the input and rerun that lesson
with the same bounds. Lesson 01 can resume from either initial search.
Lesson 03 reuses all compatible searches. Lesson 04 requires all four.
If a retention cap truncates a pair and you need different bounds, start
a separate study so the comparison uses consistent settings.

If lesson 06 stops short of convergence, inspect `relaxation-attempt-1`
in the project. Each unsuccessful run keeps its own terminal geometry and
force evidence. Increase `steps` in `06_relax_interface.py` (the default is
200) and run the following commands from this folder.

```bash
python 06_relax_interface.py
python 07_work_of_adhesion.py
```

The retry starts from the saved `refined` geometry. Matching and registry
sampling are already complete. Only a converged fixed-cell result receives
the names `relaxation` and `relaxed`. Run 07 only after 06 converges.

To start a separate study, change `OUTPUT` in `_study.py` to `Path(__file__).resolve().parent / "outputs-2"`
and run 01 again. Keep the same setting throughout the sequence.
The commands leave previous output directories intact. Earlier studies
under `../work/cu-ni-study/` remain there. To inspect one with 04, point
`OUTPUT` at its directory and check that `comparison/` is unused.

See [the manual and downloads](../../sphinx-manual/source/cu-ni.rst),
[project queries](../../sphinx-manual/source/queries.rst) and
[energy conventions](../../sphinx-manual/source/energies.rst).
