# Start here

Run **[01_first_interface.py](01_first_interface.py)** first. It builds a
periodic bicrystal with two interfaces. No calculator is required. Then learn how
to compare matches in 02 and evaluate a relaxed structure in 03.

Each lesson creates its own project and uses structures included with CALM.
The numbers give a learning order. You can run any lesson on its own.

## Set up once

From the checkout root, in your activated Python environment, install the
scientific and project dependencies.

```bash
python -m pip install -e ".[science,project]"
```

Read `run()` in each script from top to bottom. It contains the CALM calls.
The shared helper handles command-line options, directories and file formatting.

The default working directories are under `examples/work/`. To repeat a
lesson, pass a fresh `--work-dir` path. Only use `--reset` if you intend to delete **everything**
in the selected directory.

## 01 · Build your first interface

```bash
python examples/01_first_interface.py
```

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

[Walk through the build](../docs/learn/first-interface.md) or continue to
[02_compare_candidates.py](02_compare_candidates.py).

## 02 · Compare candidates without a calculator

```bash
python examples/02_compare_candidates.py
```

This lesson runs a larger search on the same faces. Compare the count
from the project query with the smaller Pareto shortlist.
Open `examples/work/compare-candidates/outputs/candidates-shortlist.csv`.
Find the same `occurrence_id` in `candidates-all.csv` and `candidates-pareto.csv`
from that run. How much does lowering `d_cell` cost in estimated atom
count? The shortlist limits the largest absolute principal Hencky strain to 0.08 and ranks by
score. If none qualify, the script announces that it is ranking the full
Pareto front.

For a plot, install the `plot` extra and add `--plot` on a fresh run.
`search.plot("pareto")` highlights the front in `outputs/candidate-pareto.png`.
[Explore the selection rules](../docs/learn/compare-candidates.md)
or continue to [03_refine_relax_evaluate.py](03_refine_relax_evaluate.py).

## 03 · Refine, relax and evaluate with ASE EMT

```bash
python examples/03_refine_relax_evaluate.py
```

Build a dense Cu/Ni bicrystal with 2.4 Å spacing at both interfaces. Follow
the match through strain partitioning, in-plane translation and fixed-cell
relaxation. The atoms can move during relaxation, so the gaps can change.
ASE supplies the EMT calculator.
It demonstrates the workflow. Validate a potential for your own system
before drawing scientific conclusions.

Only the surface reference calculation requests `reference_vacuum=8.0`.
It adds 8 Å on each side of each separated slab. You can vary this padding
without repeating the registry search or interface relaxation.

In `examples/work/refine-relax-evaluate/outputs/`, check convergence in
`relaxation-results.csv` first. Compare `raw-energies.csv` and
`reference-energies.csv` with `work-of-adhesion.csv`. The latter reports
energy per area averaged over two periodic contacts. To check the value in
eV/Å², subtract the raw interface energy from the sum of both reference
energies and divide by twice the contact area printed by the script.
[Review the reference calculation](../docs/learn/refine-relax-evaluate.md).

## Explore further

- [Standalone examples](standalone/README.md) cover geometry, search, bulk optimization and deformation without a project.
- [Advanced research scripts](research/README.md) reproduce the low-index LiF/Li₂O manuscript workflow and require separate preparation.
- [Public API reference](../docs/reference/public-api.md) lists the supported operations.

Each lesson writes `outputs/run-summary.json` beside its exports. The
[expected results](expected/) describe the files and checks for each lesson.
