# Research workflow for low-index LiF/Li₂O interfaces

For a first CALM calculation, [start with the numbered lessons](../with_project/README.md).
These manuscript scripts use shared results and some internal CALM modules.
Run them from the checkout root with compatible scientific, project, plotting
and GRACE dependencies and access to the study's GRACE-1L-OMAT model.
Keep the checkout's `benchmarks/` directory available. The method comparison
imports its analysis code from there.

The producer and refiner resolve `examples/work/lif-li2o-low-index-pareto/`
from the script location. Changing the shell directory reuses that study.
Keep `lif-li2o-low-index-grace.calm/` and `outputs-grace-eps020/` together.
For an independent run, use a fresh checkout. CALM does not convert older databases.

## Start

From the checkout root, inspect refinement options before allocating compute time.

```bash
python examples/research/lif_li2o_low_index_refine_relax.py --help
```

## Choose a script

| Script | Question | Output |
| --- | --- | --- |
| `lif_li2o_low_index_pareto.py` | Which searches supply the comparison? | Named searches and Pareto plots |
| `lif_li2o_low_index_refine_relax.py` | Which occurrences proceed to refinement? | Selection preview or saved calculations |
| `lif_li2o_low_index_strain_components.py` | How is mismatch distributed? | Strain figures |
| `lif_li2o_plot_partial_refine_relax.py` | Which results are available? | Progress summary or figures |
| `lif_li2o_low_index_redundancy_audit.py` | Which enumerated records repeat? | Redundancy audit |
| `lif_li2o_low_index_dedup_comparison.py` | How do grouping methods differ? | Comparison tables and ledger |

## Method order and interpretation

1. Produce nine searches with the Pareto script. Bulk optimization uses GRACE on CPU.
2. Run the refiner with `--selection-only`. Inspect `outputs-grace-eps020/refine-relax/selection-plan.csv`
   before starting calculations. The default `all_admitted` scope includes dominated
   matches within the 500-atom and 0.20 maximum absolute principal log strain limits.
3. Refine and relax the selected matches. Plot strain components from the searches and inspect completed relaxations with `--summary-only`.

```bash
python examples/research/lif_li2o_low_index_pareto.py
python examples/research/lif_li2o_low_index_refine_relax.py --selection-only
python examples/research/lif_li2o_low_index_refine_relax.py
python examples/research/lif_li2o_low_index_strain_components.py
python examples/research/lif_li2o_plot_partial_refine_relax.py --summary-only
```

The producer saves the optimized bulks, distinct terminations, and complete
ordered searches. Pair-local fronts use each search's saved Pareto membership;
the global front is computed on the combined population using atom count and
`d_cell`. Both strain figures preserve that membership, even when their axes
show different strain diagnostics.

Refinement builds the exact selected occurrence, including dominated candidates
in the default all-admitted scope. The canonical builder creates a periodic
bicrystal with two **1.5 Å contact separations** and no external vacuum. The
10 Å per-side vacuum setting still applies to the input surfaces, not the
bicrystal.

The registry objective is raw total potential energy divided by the in-plane
area, not an interfacial excess energy or a work of adhesion. The relaxation
plots show `(E_relaxed − E_unrelaxed) / N` in eV/atom for converged fixed-cell
relaxations. `E_unrelaxed` is the selected registry energy density times area;
`E_relaxed` is a single-point calculation on the exact terminal structure with
the same potential. The partial plotter reads committed snapshots and does not
run calculators.

## Low-index redundancy audit

Given named interface-search snapshots for the low-index LiF/Li2O pairs,
audit their persisted enumeration records without rerunning matching:

```bash
python examples/research/lif_li2o_low_index_redundancy_audit.py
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
python examples/research/lif_li2o_low_index_dedup_comparison.py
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

When that CSV is supplied, its semantics must be explicit:

```bash
python examples/research/lif_li2o_low_index_dedup_comparison.py \
  --intermatch-elastic-energies path/to/energies.csv \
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
