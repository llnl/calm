# Build, compare and refine with a project

Use these lessons to preserve a calculation and return to an exact candidate.
Each runs independently and creates its own project. Read them in numerical
order to follow the scientific decisions. Lessons 01 and 02 use LiF/Li₂O.
Lesson 03 starts a separate Cu/Ni calculation with ASE EMT.

## Start

From the checkout root in an activated environment, run

```bash
python -m pip install -e ".[science,project]"
python examples/with_project/01_first_interface.py
```

The numbered scripts moved here from the examples root. Keep their sibling
`_support.py` with them. Each name below links to the complete script.

## Choose a script

| Script | Question | Inspect under `examples/work/` |
| --- | --- | --- |
| [01 Build](01_first_interface.py) | Which planes meet at each contact? | `first-interface/outputs/first-interface_0000.vasp` and companion |
| [02 Compare](02_compare_candidates.py) | Which retained occurrence meets the strain budget? | `compare-candidates/outputs/candidates-shortlist.csv` and `selected.vasp` |
| [03 Refine](03_refine_relax_evaluate.py) | How do registry and relaxation affect the model used for adhesion? | `refine-relax-evaluate/outputs/work-of-adhesion.csv` and reference energies |

## Method order and interpretation

Read `run()` in each script from top to bottom. It contains the scientific workflow.
The shared helper handles command-line options, directories and file formatting.

CALM starts quiet. Look at the bottom of 01 and 03 for
`calm.set_verbosity("summary")`. Lesson 02 uses `calm.verbosity("progress")`
just for the larger search. Lesson 03 uses `calm.verbosity("quiet")` during
the saves. On the command line, blank lines separate the lesson stages.
Stage headings and CALM updates go to standard error. The scripts print
results and file locations to standard output. See [Follow a calculation](../../sphinx-manual/source/selection.rst#follow-a-calculation)
to capture the two streams separately.

The default working directories are under `examples/work/`. To repeat a
lesson, pass a fresh `--work-dir` path. Only use `--reset` if you intend to delete **everything**
in the selected directory.

## 01 · Build your first interface

Follow `calm.generate_surfaces` from bulk LiF and Li₂O to the chosen contact faces.
`calm.search_interfaces` finds 60 matches. Follow `search.best.build()` to
the 88-atom bicrystal, then inspect the unrelaxed structure written by `calm.export()` in
`examples/work/first-interface/outputs/first-interface_0000.vasp`.
Both interfaces have a 1.5 Å gap. Look for one inside the cell and the other
where the cell repeats. Check the atom count and area against `interfaces.csv`.
The companion `.vasp.json` maps the VASP atom order to the saved structure.

The geometry exists before the project opens. Try loading it again without
rerunning the search.

```python
import calm

with calm.open_project("examples/work/first-interface/first-interface.calm", read_only=True) as project:
    interface = project.load("first-interface_0000")
    print(interface.stage, interface.n_atoms, interface.area_A2)
```

[Walk through the build](../../sphinx-manual/source/first-interface.rst) or continue to
[02_compare_candidates.py](02_compare_candidates.py).

## 02 · Compare candidates without a calculator

```bash
python examples/with_project/02_compare_candidates.py
```

Reopen the larger LiF/Li₂O search with `calm.open_project`. Follow
`project.candidates(...).where(...)` from 429 matches to 52 with strain
at most 0.08. Three also belong to the original Pareto front.
`project.load(shortlist[0])` retrieves the exact match to build.

Open `examples/work/compare-candidates/outputs/candidates-shortlist.csv`.
Compare the 88-atom and 224-atom choices. Try `strain_limit = 0.01` in a
fresh run and inspect `selected.vasp`. If no match qualifies, the script
stops and leaves the saved search available.

For a plot, install the `plot` extra and add `--plot` to the command above.
Choose a new `--work-dir` if you already ran this example.
`search.plot("pareto")` highlights the full front in `outputs/candidate-pareto.png`.
[Explore the selection rules](../../sphinx-manual/source/compare.rst)
or continue to [03_refine_relax_evaluate.py](03_refine_relax_evaluate.py).

## 03 · Refine, relax and evaluate with ASE EMT

```bash
python examples/with_project/03_refine_relax_evaluate.py
```

Follow the two `best_interface` results in `run()`. The strain scan picks
how Cu and Ni share the strain. The registry search uses that cell to
find an in-plane shift. The bicrystal starts with **2.4 Å at both contacts**.
`calm.relax_interface` moves the atoms at fixed cell, so the gaps can change.

Check the maximum force before interpreting the energy. In this ASE EMT
demonstration the relaxed bicrystal and its two isolated slabs give
about **2.02 J/m²**. Validate a potential for your system before drawing
scientific conclusions.

Only the surface reference calculation requests `reference_vacuum=8.0`.
It adds 8 Å on each side of each separated slab. You can vary this padding
without repeating the registry search or interface relaxation.

In `examples/work/refine-relax-evaluate/outputs/`, check convergence in
`relaxation-results.csv` first. Compare `raw-energies.csv` and
`reference-energies.csv` with `work-of-adhesion.csv`. The latter reports
energy per area averaged over two periodic contacts. To check the value in
eV/Å², subtract the raw interface energy from the sum of both reference
energies and divide by twice the contact area printed by the script.
[Review the reference calculation](../../sphinx-manual/source/adhesion.rst).

## Reference

The [public API reference](../../sphinx-manual/source/api.rst) lists the supported operations.

Each lesson writes `outputs/run-summary.json` beside its exports. The
[expected results](expected/) describe the files and checks for each lesson.
