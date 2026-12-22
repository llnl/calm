# Follow one Cu/Ni occurrence across processes

From `examples/with_project/` with [CALM installed](../README.md#install-once), run

```bash
python 01_start_study.py
python 02_reopen_and_select.py
python 03_add_orientations.py
python 04_compare_saved_searches.py
# Optional scan. Leave USE_SCAN = False for the fixed route.
python 05_scan_strain_partition.py
# EMT calculations on the original pick
python 06_refine_registry.py
python 07_relax_interface.py
python 08_work_of_adhesion.py
python 09_interfacial_energy.py
```

Start at 01 even after the [in-memory lessons](../in_memory/README.md).
The project prepares its own bulks and records exact occurrences in
`outputs/cu-ni.calm`. Keep `_study.py` beside the scripts. It sets the path,
ordered pairs, layer count, bounds, scan, registry and joined force target
(`JOINED_FMAX`). Choose the build in 02 and relaxation budget in 07 before starting.

## Contents

- [01 · Prepare and search](01_start_study.py) and [02 · Freeze the match](02_reopen_and_select.py)
- [03 · Extend the study](03_add_orientations.py) and [04 · Compare populations](04_compare_saved_searches.py)
- [05 · Scan strain partition](05_scan_strain_partition.py) (optional)
- [06 · Refine registry](06_refine_registry.py) and [07 · Relax](07_relax_interface.py)
- [08 · Work of adhesion](08_work_of_adhesion.py) and [09 · Interfacial energy](09_interfacial_energy.py)
- [Restart and recovery](#restart-and-recovery)

## 01 · Start with two ordered searches

Use the supplied conventional Miller bases, four stacking repeats, shift
zero and no added vacuum. The later registry calculation needs calculator
provenance, so prepare Cu and Ni with ASE EMT at fixed bulk cell now.
The settings in `_study.py` limit each supercell index to 6, the cell to
48 atoms and the maximum absolute principal Hencky strain to 0.05.
Check both admitted and retained counts. The default effective cap of
25 covers these small populations.

Lesson 01 saves the fixed-cell calculations as `cu-prep` and `ni-prep`
before starting the matcher. On restart, `project.calculate(..., reuse=True)`
checks each named result against the tutorial input, settings and calculator.

Store Cu(100)/Ni(110) as `100-110` and Cu(100)/Ni(111) as `100-111`.
`project.orientations("")` uses these bare pair names. A named study such as
`project.orientations("cu-ni")` prefixes each name with `cu-ni/`. Only individual
searches persist for the orientation sweep. Inspect `search.requested_settings.max_candidates` and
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

The black outline marks the fixed rank. Two maps share that point.
To save a new shortlist in a writable handle to the same project, use
`view = comparison.plot()`, select a rectangle, then call
`view.save_selection(project, "ties")`. Clicking a Pareto marker includes
the tied occurrences once each. `view.select_point(x, y)` compares exact
coordinates and can miss a tied map because of roundoff. Inspect
`view.table` for positions and `view.selected` for both signed maps.

## 05 · Scan the strain partition (optional)

After 02 you can skip 03 and 04 for either energy calculation.
[Lesson 05](05_scan_strain_partition.py) keeps the signed maps, 28 atoms,
initial translation and both gaps. The two slabs must share one in-plane
cell. At α = 0 Cu is unstretched in plane and Ni takes the mismatch.
At α = 1 Ni is unstretched. At α = 0.5 the two sides share the log strain
equally in magnitude.

In `_study.py`, `SCAN` samples 0, 0.25, 0.5, 0.75 and 1. Compare the
unrelaxed joined energy divided by the area at **each** α in
`outputs/partition/samples.csv`. The minimum on this grid is
0.20193843 eV/Å² at α = 0. The area and elastic energy both change.
Even a constant offset to each total energy can change the ordering after
division by area.
This metric includes the bulk contributions and samples only five states
at one shift, before relaxation. It cannot establish equilibrium.

## 06 · Choose the registry input

- **Fixed** is the default. Leave `USE_SCAN = False` in `_study.py` and run
  06 after 02. Even if you ran 05, 06 starts from `built` at α = 0.5.
- **Scanned** uses the result of 05. Set `USE_SCAN = True` in `_study.py`
  and run 06–09 with that setting. The same study keeps `pick` and `built`.
  Scanned results have names such as `scanned-registry` and
  `scanned-relaxed` and files under `outputs/scanned/`. You can run both
  routes in either order.

Here is the scanned handoff in an open project with the lesson settings.
Use the saved scan, even if you also exported its best geometry to
`partition/POSCAR`. An incomplete scan cannot supply a minimum.

```python
built = project.load("built")
scan = project.load("strain-scan").require_source(
    built, settings=SCAN, calculator_uid=project.potential.identity()["calculator_uid"],
)
source = scan.require_best_interface()
registry = project.calculate(source, operation="search_registry", settings=REGISTRY,
                             name="scanned-registry", reuse=True)
```

[Lesson 06](06_refine_registry.py) holds α fixed. Compare the initial row
and 16 proposals in `registry/samples.csv`. Fractional shifts repeat modulo
one. The best sampled shift in `registry/POSCAR` may differ from the last
proposal. A finite sample cannot establish the global minimum.

## 07 · Relax at fixed cell

[Lesson 07](07_relax_interface.py) starts from
`registry.require_best_interface()`. Check the maximum force against
0.05 eV/Å. Atoms can move and both gaps can change. Only a converged
result produces `relaxed/POSCAR`. Each handoff checks the source and the
saved geometry, so a different shift of the same occurrence is rejected.

## 08 · Calculate work of adhesion

[Lesson 08](08_work_of_adhesion.py) compares the relaxed joined cell with
two independently relaxed slabs at the same in-plane strain. Each slab
receives 8 Å of vacuum per face. In `adhesion.csv`, calculate
`(E_Cu_slab + E_Ni_slab − E_joined) / (2 A)`. Positive work means joining
the relaxed free surfaces lowers the energy. The saved references and
result are `refs` and `adhesion` on the fixed route.

## 09 · Calculate interfacial energy

[Lesson 09](09_interfacial_energy.py) can follow 07 directly. Lessons 08
and 09 share one joined energy, `raw`. Whichever runs second checks the
named calculation against the exact converged geometry and ASE EMT.
They keep separate references and results.

For the excess, use periodic bulk Cu and Ni deformed to the coherent
strain of each side. There are no free surfaces or vacuum in this comparison.
Each conventional reference cell has four formula units. Divide its energy
by four to get μ in eV per formula unit (one atom here). Count **16 Cu and
12 Ni** in the joined cell. Reproduce `interfacial-energy.csv` with
`(E_joined − 16 μ_Cu − 12 μ_Ni) / (2 A)`. Positive excess places the
joined system above the strained bulks. The study stores `strained-bulks`
and `interface-excess` for this calculation.

Both quantities use the in-plane area A of one contact. Multiplying by
16.02176634 converts eV/Å² to J/m². The Cu-top/Ni-bottom and
Ni-top/Cu-bottom contacts can be inequivalent, so each result is a mean.

| Route | A (Å²) | Joined (eV) | Adhesion (J/m²) | Excess (J/m²) |
| --- | ---: | ---: | ---: | ---: |
| Fixed α = 0.5 | 26.173873 | 3.805187 | 1.846904 | 1.207107 |
| Scanned α = 0 | 26.064200 | 3.518350 | 1.939364 | 1.130011 |

These EMT results illustrate the workflow. Geometry rank alone predicts
neither quantity. Quantitative work requires a validated model and checks
on thickness, sampling, forces and, for isolated slabs, vacuum.

## Restart and recovery

Lessons 01 and 03 keep fully retained searches, including empty ones.
Correct the failed input and rerun with unchanged bounds. Lesson 01 can
reuse verified preparations before any pair finishes, or check the bulks
from a lone initial search without named preparations. Lesson 04 requires
all four searches. Start a separate study if truncation requires new bounds.

After saving the pick, rerun 02 to verify the search and ordinal and finish
the build. Rerun 05 or 06 with unchanged settings to recover a named
calculation. Resolve failed scan points before using the scanned route.
Lesson 06 checks any existing samples CSV against the saved registry.

Rerun 07 to verify a saved relaxation and restore a missing alias or export.
Incomplete files stay intact beside a new `retry-1/` pair. Lessons 08 and 09
check saved references with `refs.require_source` before deriving energies.
Lesson 08 checks the 8 Å vacuum and surface relaxation settings even when
two adhesion values round identically. Existing files are protected.

**Earlier studies.** Registry, relaxation and adhesion moved from 05–07
to 06–08. Keep the same `OUTPUT` and leave `USE_SCAN = False`. Their saved
names and paths are unchanged. If you already finished relaxation, run
09 directly with the updated scripts and helper.

If lesson 07 stops short of convergence, inspect `relaxation-attempt-1`
in the project. Each unsuccessful run keeps its own terminal geometry and
force evidence. Increase `steps` in `07_relax_interface.py` (the default is
200) and run the following commands from this folder.

```bash
python 07_relax_interface.py
python 08_work_of_adhesion.py
python 09_interfacial_energy.py
```

The retry starts from the saved `refined` geometry. Matching and registry
sampling are already complete. Only a converged fixed-cell result receives
the names `relaxation` and `relaxed`. Run 08 or 09 only after 07 converges.

To start a separate study, change `OUTPUT` in `_study.py` to `Path(__file__).resolve().parent / "outputs-2"`
and run 01 again. Keep the same setting throughout the sequence.
The commands leave previous output directories intact. Earlier studies
under `../work/cu-ni-study/` remain there. To inspect one with 04, point
`OUTPUT` at its directory and check that `comparison/` is unused.

See [the manual and downloads](../../sphinx-manual/source/cu-ni.rst),
[project queries](../../sphinx-manual/source/queries.rst) and
[energy conventions](../../sphinx-manual/source/energies.rst).
