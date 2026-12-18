# Compare interface candidates

<p class="calm-lede">How many more atoms would you simulate to reduce the mismatch? The larger LiF/Li₂O search gives four Pareto matches, but you can only see three distinct positions on the plot.</p>

This example runs without a calculator. Compare all candidates with the
size–mismatch Pareto front and then with the shortlist.

<figure class="calm-figure" markdown>

[![Four Pareto matches among 429 LiF and lithium oxide candidates. The 20-atom match exceeds the strain cutoff. The 88-atom and both 224-atom matches pass.](../assets/figures/tutorials/candidate-selection.svg)](../assets/figures/tutorials/candidate-selection.svg)
  <figcaption>The diamonds mark the three shortlisted matches. The two at 224 atoms coincide. Compare their occurrence IDs in the CSV before choosing which structure to build.</figcaption>
</figure>

## Run the example

Run from the checkout root with the `science` and `project` extras installed.

```bash
python -c "import calm, ase, spglib, sqlalchemy"
```

Run the example in a fresh directory.

```bash
python examples/02_compare_candidates.py \
  --work-dir examples/work/compare-candidates
```

For a PNG plot, install the plotting extra and use a fresh work directory.

```bash
python examples/02_compare_candidates.py \
  --work-dir examples/work/compare-candidates-plot \
  --plot
```

## Search a larger candidate space

The program recreates the two materials and selected (100) surfaces, then uses broader supercell and atom-count limits than the first tutorial:

```python
--8<-- "examples/02_compare_candidates.py:compare-candidates-search"
```

The script saves the full search. `project.candidates(search=name)` reads
the saved inventory. Calling `.where("strain", "<=", strain_limit).count()`
counts matches with maximum absolute principal Hencky strain at most 0.08.
This includes matches outside the Pareto front. You can repeat the query
after [reopening the project](../use/projects.md#query-a-study).

## Separate Pareto filtering from model selection

```python
--8<-- "examples/02_compare_candidates.py:compare-candidates-select"
```

This sequence contains three distinct decisions:

1. `candidates.pareto(scope="search")` keeps candidates on the complete search population's size–mismatch Pareto front.
2. `where(max_principal_strain=(None, 0.08))` limits the largest absolute principal Hencky strain to 0.08.
3. `top(5, by="score")` orders the eligible set using the search score and keeps at most five candidates.

If no Pareto candidate meets that threshold, the script announces the fallback and ranks up to five candidates from the full front.

The saved Pareto front uses two objectives:

- interface atom count, represented in tables by `n_atoms_estimate`; and
- the dimensionless cell mismatch measure `d_cell`.

A candidate is dominated when another candidate is no larger and no more mismatched, with a strict improvement in at least one objective. Pareto filtering removes clearly inferior size–mismatch choices. It does not determine the correct termination, registry, energy, or experimental structure.

## Export tables for different questions

```python
--8<-- "examples/02_compare_candidates.py:compare-candidates-export"
```

With `--plot`, `search.plot("pareto")` shows the retained matches and
highlights the search front. `view.export(...)` saves the figure as a PNG.
Matplotlib closes the figure when the script is done.

The tutorial always writes three CSV files.

| File | Contents | Use |
|---|---|---|
| `candidates-all.csv` | Every retained candidate | Check the returned population against the search summary. |
| `candidates-pareto.csv` | Saved Pareto candidates | Inspect nondominated size–mismatch tradeoffs. |
| `candidates-shortlist.csv` | Pareto candidates after the tutorial's strain and score rules | Choose models to build or compare. |

The default candidate table contains the most useful comparison fields:

| Field | Interpretation |
|---|---|
| `occurrence_id` | Exact identifier of a candidate occurrence in the search. |
| `n_atoms_estimate` | Estimated atom count of the constructed interface. |
| `d_cell` | Dimensionless cell mismatch measure; smaller is a closer cell match. |
| `d_area` | Area-change contribution to `d_cell`. |
| `d_shape` | Shape-change contribution to `d_cell`. |
| `max_principal_strain` | Largest absolute principal strain required by the coherent mapping. |
| `score` | Search ranking that combines configured objectives; it is not an energy. |
| `is_pareto` | Whether the candidate belongs to the saved full-population front. |

## Inspect the result

The program creates:

```text
examples/work/compare-candidates/
├── compare-candidates.calm/
└── outputs/
    ├── candidates-all.csv
    ├── candidates-pareto.csv
    ├── candidates-shortlist.csv
    ├── run-summary.json
    └── candidate-pareto.png       # only with --plot
```

Use `occurrence_id` to find the exact same match in the three tables from **one
search**. Keep the saved project if you need that precise selection later.
A fresh enumeration in another numerical environment can change identifiers
and the basis used for individual length and angle comparisons. Compare the
cell metrics and the chosen geometry as well as the rank.

Inspect the shortlist directly:

```bash
python - <<'PY'
import csv
from pathlib import Path

path = Path("examples/work/compare-candidates/outputs/candidates-shortlist.csv")
with path.open(newline="", encoding="utf-8") as handle:
    for row in csv.DictReader(handle):
        print(
            row["occurrence_id"],
            row["n_atoms_estimate"],
            row["d_cell"],
            row["max_principal_strain"],
        )
PY
```

For the structures and bounds used here, the search reports

```text
52 saved matches meet the strain limit.
429 matches, 4 on the front, 3 shortlisted.
Inspect …/outputs/candidates-shortlist.csv
```

The 52 matches meet the strain cutoff. Only three of those also lie on
the search front. The counts can change with the inputs and search bounds.

## Which model would you build?

The 88-atom match requires a maximum principal strain of 0.01916.
For 224 atoms that falls to about 0.00045. To compare the two larger
matches, select each by its own `occurrence_id`. They have different
correspondences despite coinciding in the plot. Keep both structures
if you need to test how that distinction affects their energy.

The script records the first shortlisted occurrence as `selected_candidate`
in `run-summary.json`. The search score is not a thermodynamic quantity.
Use the [Cu/Ni example](refine-relax-evaluate.md) to explore the structure
after allowing atoms to move.
