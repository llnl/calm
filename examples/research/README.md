# Low-index LiF/Li₂O interfaces

Run 01 for geometry and 02 for energies in the same CALM project.
With all nine searches saved, proceed directly to 02 or any of the
four independent analysis tools.

Run commands from `examples/research/` with the [matching CALM installation](../README.md#install-once).
Keep the shared helper `_low_index_manuscript.py` beside the scripts.
For a first calculation without a model, [start with Cu/Ni](../in_memory/README.md).

## 01 · Search nine ordered pairs and plot the Pareto front

A fresh search and a full refinement both require GRACE-1L-OMAT on CPU.
Install the provider with `python -m pip install "../..[grace]"` and
[configure model access](../../sphinx-manual/source/calculators.rst).
The model and saved study are separate from the scripts.

```bash
python 01_search_lif_li2o.py
```

Step 01 optimizes both bulks, selects terminations and matches (100), (110)
and (111) of LiF against the same three orientations of Li₂O. The search
allows up to 1,000 atoms per interface and a maximum absolute principal
log strain of 0.20. Inspect
`search-summary.csv` for the nine searches and `pareto-strain-norm-vs-atoms.png`
for the geometric trade-off. The project retains the exact search occurrences,
including dominated candidates. Each fully retained search is saved before
the next starts, even when no match is found. Check `coverage.csv` before
pooling. The catalog distinguishes the vacuum on each side from the total.

## 02 · Preview the selection, then refine and relax

Preview the workload from the saved searches without starting a calculator.

```bash
python 02_refine_and_relax.py --selection-only
```

Inspect `refine-relax/selection-plan.csv`. The default `all_admitted` scope
includes dominated matches within 500 atoms and a maximum absolute principal
log strain of 0.20. Change the settings in the script and preview again if
needed. Each position includes the effective registry seed for every possible
strain partition. Save the reviewed plan, then start GRACE.

```bash
python 02_refine_and_relax.py --save-plan
python 02_refine_and_relax.py
```

Saving checks the preview against the saved searches and current settings.
Once approved, the project fixes the order, occurrences and settings.
To restart, run 02 without either flag. It reads the approved plan and
stage results from `project.progress(..., include_results=True)`. You can
remove the preview CSV after approval. New position labels carry the
reviewed cohort and, for a pooled front, the index limit, display rank
and eligible count. These annotations are for reports only. Existing
checkpoint names stay unchanged, so older positions can have empty
cohort fields. Editing selection rules or seed
defaults will not change the saved workload.
A failed terminal evaluation leaves a converged relaxation available for
retry. Steps 01 and 02 check the saved calculation before continuing.
A changed implementation, input, setting or retention requirement blocks
reuse. GRACE implementation verification is unavailable. Independently
check the model and provider before resuming. Supply the reason for accepting
unverifiable results with `--accept-unverified "your review evidence"`.
The reason applies to each unverifiable checkpoint in that invocation and
is recorded in project history. Without a reason the script stops.

Check `refine-relax/relaxation-energy-summary.csv` for complete results and
`refine-relax/incomplete-candidates.csv` for missing stages and reasons.

## Optional analyses

Choose any applicable command. These tools run without GRACE.

| Run from this directory | Required inputs | Result |
| --- | --- | --- |
| `python plot_strain_components.py` | Nine searches from 01 | `isotropic-vs-deviatoric-strain.png` and a table of strain components |
| `python audit_search_redundancy.py` | Saved searches with enumeration audits from 01 | Counts in `redundancy-audit/` using saved records only |
| `python compare_deduplication_methods.py` | Searches from 01 and the checkout’s `benchmarks/` directory | **Reruns matching** to compare methods in `dedup-comparison/` |
| `python plot_relaxation_progress.py --summary-only` | Saved project with a plan or refinement checkpoints | Summary figures and `partial-status.csv` in `refine-relax/partial-plots/` |

To monitor a running calculation, use a second terminal in this directory.
The plotter reads counts, geometry and both total energies in one committed view.
It reports (terminal energy − registry energy) per atom in eV. The total
workload is unknown for older studies without a saved plan. A selection preview alone contains
no relaxation results. Stop watching with Ctrl-C.

```bash
python plot_relaxation_progress.py --summary-only --watch 120
```

## Review a stopped relaxation

An ordinary restart leaves a failed or unconverged relaxation in place.
From this directory, inspect the position and its last attempt in Python.
This example doubles the step budget for position zero.

```python
import calm
from _low_index_manuscript import PLAN_NAME

path = "../work/lif-li2o-low-index-pareto/lif-li2o-low-index-grace.calm"
with calm.open_project(path, create=False) as project:
    row = project.progress(PLAN_NAME)["rows"][0]
    print(row["stages"]["relaxation"]["last_attempt"])
    settings = project.load(PLAN_NAME).settings["relaxation"]
    settings["steps"] *= 2
    retry = project.revise_refinement(
        PLAN_NAME, positions=[0], relaxation=calm.RelaxSettings(**settings)
    )
    print(retry.to_rows()[0])
```

After review, reopen the same project and save the preview with
`project.save(retry, name="longer")`. Run `python 02_refine_and_relax.py --plan longer`
with the provider review reason when required. Use
`python plot_relaxation_progress.py --plan longer --summary-only` to follow it.
The revised position starts again from the same selected registry geometry.
Its original attempt and the other positions remain available.

## Files and recovery

All six scripts default to `../work/lif-li2o-low-index-pareto/` relative to
the scripts. Keep `lif-li2o-low-index-grace.calm/` and `outputs-grace-eps020/`
together. The table and figure paths above are relative to `outputs-grace-eps020/`.
Changing the shell directory still uses the same study.

Restore a missing project from the same run, or start 01 in a fresh copy
with GRACE. Rerunning 01 regenerates the tables from compatible saved
searches and matches only missing pairs. If verification fails, preserve the
project and check the reported error and the CALM version used to create it.

Figures default to 300 dpi PNG. To also refresh PDFs, set `SAVE_PDF = True`
in `_low_index_manuscript.py`. Existing PDFs stay in place when disabled.

## Interpreting the results

Each pair has its own saved Pareto membership. Step 01 computes the global
front over all nine searches using atom count and `d_cell`. The strain plots
retain that membership even when the axes show other strain components.
The front provides a geometric comparison only. The columns `rank`,
`is_pareto` and `pareto_rank` describe the original search. The aggregate
table uses `pooled_rank` for its display order and `pooled_pareto` for
membership across searches.

For a constrained global front, set `CANDIDATE_SCOPE = "global_pareto"`
and, for example, `GLOBAL_MAX_K_B = 5` in 02 before previewing a new plan.
This filters the full comparison by the B-side supercell index, then
recomputes the front. A candidate dominated in the full pool may now qualify.

Use `candidate_label` only for display. Match the full occurrence
(`candidate_uid`) and search snapshot (`search_uid`), and use
`candidate_snapshot_uid` for the stored candidate. Check
`partial-read-warnings.txt` for partial scans, even when no registry
result is ready to plot.

Step 02 builds the selected occurrence with two 1.5 Å contact separations
and no external vacuum. The 10 Å per-side vacuum applies to the input surfaces.
New plans select the lowest unrelaxed total energy at fixed composition.
Historical plans retain their recorded raw-density objective and selection.
Read the objective and units in `strain-partition-points.csv` when comparing
results. Raw-density rankings can depend on the energy zero as area varies.
The registry objective is raw total potential energy divided by in-plane area.
It cannot establish interfacial excess energy or work of adhesion.

The relaxation plots show `(E_relaxed − E_unrelaxed) / N` in eV/atom for
converged fixed-cell relaxations. `E_unrelaxed` is the selected registry
point's measured total energy, checked against its energy density times
area. `E_relaxed` is a single-point calculation on the
exact terminal structure with the same potential.

## Low-index redundancy audit

Given named interface-search snapshots for the low-index LiF/Li2O pairs,
audit their persisted enumeration records without rerunning matching:

```bash
python audit_search_redundancy.py
```

The script writes separate tables for the finite HNF-pair filters, enumeration
work counters, and exact coupled-identity quotient. Keeping those populations
separate prevents unlike units from being presented as one reduction funnel.
The readers require an initialized snapshot project. Use the producer's saved
names or pass `--search-name` for individual snapshots. Exact funnel counts
require the v2 enumeration audit and the full retained candidate population.

## Low-index method comparison

The manuscript-oriented comparison reruns the nine named LiF/Li2O
low-index search snapshots while recording every correspondence admitted
before CALM aggregates equivalent descriptions:

```bash
python compare_deduplication_methods.py
```

Pass `--project-dir` when the completed low-index project is elsewhere. The
script applies each comparator to the same recorded population and writes
method-typed tables beneath its output directory. Before reporting a search,
it requires the exact persisted candidate pair-key set to equal the fresh
rerun's final pair-key set; both set digests are retained in `run-metadata.json`.
CALM rows are exact equivalence quotients; InterOptimus- and Ogre-style rows
are heuristic clusters; the Jelver-style row is a generation filter; and
InterMat and InterMatch rows are selectors. These counts have different
meanings and must not all be described as numbers of unique matches. The
current-source InterMat selector is not applicable because the CALM ledger
does not contain native JARVIS traversal ranks; a separate paper-text proxy is
reported explicitly. InterMatch selection is not applicable unless an
`entry_id,elastic_energy` CSV is supplied.

For an optional CSV named `energies.csv` in this directory, supply its actual units and normalization. The following command assumes the stated conventions.

```bash
python compare_deduplication_methods.py \
  --intermatch-elastic-energies energies.csv \
  --intermatch-energy-units "eV" \
  --intermatch-energy-normalization "per source supercell" \
  --intermatch-strained-side A \
  --intermatch-thickness-convention "3.45 angstrom effective thickness"
```

The script does not convert these values. It records the declarations, file
SHA256, size, and row count in the run metadata and each InterMatch method-run
record. `method-run-diagnostics.jsonl` contains one record per method and
search, including all adapter parameters and outcomes; for the InterOptimus
analogue this includes the complete class membership and representative maps.

The adapters operationalize selected paper- and source-described rules on
CALM's fixed-surface two-dimensional ledger. They do not execute or claim
bitwise parity with the external packages. The output metadata records this
fidelity limitation and the exact CALM search settings, surface identities,
and surface-symmetry groups used for every comparison. In particular, the
InterOptimus analogue uses a documented deterministic CALM-ledger order for
greedy representative selection and omits the external code's atomistic
structure-matching fallback.
