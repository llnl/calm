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

Read `run()` in `examples/02_compare_candidates.py`. To follow the excerpts
in a notebook, start in a fresh directory. Set `plot = True` if you have
the `plot` extra and want a PNG.

```python
from pathlib import Path
import calm

root = Path("my-candidate-comparison")
output = root / "outputs"
output.mkdir(parents=True)
plot = False
```

Keep the same LiF and Li₂O faces as in [Lesson 1](first-interface.md).
Raising the supercell index limit from 12 to 20 and the atom limit from
1,000 to 1,500 allows larger cells to compete.

```python
--8<-- "examples/02_compare_candidates.py:compare-candidates-search"
```

The `with calm.verbosity("progress")` block reports the chosen faces and
index limit when the search starts. At completion, check for **429 of 429
matches retained** and **4 retained on front**. Longer searches also report
completed index pairs. Leaving the block restores the previous setting,
so the rest of the script runs with CALM's quiet default.

## Query the saved search and build one match

A candidate belongs to the **size–mismatch Pareto front** if no other
match improves either atom count or cell mismatch (`d_cell`) without
making the other worse. A larger cell can earn its place by reducing
mismatch. The search score is not a thermodynamic quantity.

Save once. The second `with` block can run again on its own, even in a
later [project session](../use/projects.md#query-a-study).

```python
--8<-- "examples/02_compare_candidates.py:compare-candidates-select"
```

1. `.where("strain", "<=", strain_limit)` limits the largest absolute principal Hencky strain to 0.08. Of 429 matches, 52 pass.
2. `is_pareto` tests membership in the **original** front. Three of its four members pass the limit.
3. `.order_by("rank").limit(5).page()` retrieves up to five entries in saved rank order.
   `project.load(shortlist[0])` turns the first entry into the exact candidate to build.
   An empty shortlist stops the example. The project remains available to query.

## Export the model and plot the tradeoff

```python
--8<-- "examples/02_compare_candidates.py:compare-candidates-export"
```

`calm.export` writes the built structure and a JSON record of its identity
and atom order. With `--plot`, `search.plot("pareto")` shows all retained
matches and highlights the full front, including the 20-atom match that
exceeds the strain limit. `view.export` saves the plot as a PNG.

## Inspect the result

Search progress goes to standard error. The script prints the query results
and the size of the selected model to standard output.

```text
52 saved matches meet the strain limit.
Shortlisted 3 of 4 Pareto matches.
Built 88 atoms at maximum strain 0.01916.
```

In `examples/work/compare-candidates/outputs/`, follow the `occurrence_id`
from `selected.vasp.json` through the tables from the same search.

| Output | What to check |
|---|---|
| `candidates-all.csv` | All 429 matches, with atom count, strain and mismatch. |
| `candidates-pareto.csv` | The four original size–mismatch tradeoffs. |
| `candidates-shortlist.csv` | The script copies the qualifying rows in query order. |
| `selected.vasp` and `selected.vasp.json` | The built bicrystal and the mapping from VASP order to CALM sites. |
| `run-summary.json` | The chosen occurrence under `selected_candidate`. |
| `candidate-pareto.png` | The full front when you request `--plot`. |

## Which model would you build?

Compare `n_atoms_estimate` and `max_principal_strain` in the shortlist.

| Saved rank | Estimated size | Maximum absolute principal strain |
|---|---|---|
| 0 | 88 atoms | 0.01916 |
| 1 | 224 atoms | 0.00045 |
| 2 | 224 atoms | 0.00045 |

**Try a stricter limit.** Set `strain_limit = 0.01` and rerun just the
read-only block and the build in your notebook. Check `interface.n_atoms`.
The 88-atom cell drops out. The two remaining matches have different
correspondences despite coinciding in the plot. Compare their
`occurrence_id` values before choosing one. Setting the limit to zero
leaves no qualifying match for these inputs.

Continue to the [Cu/Ni example](refine-relax-evaluate.md) to explore
how strain partition and registry affect the calculated energy.
