# CALM examples

Run the canonical tutorials, the dataset and campaign follow-ups, or the standalone analysis examples. See the [public API reference](../docs/reference/public-api.md) for supported operations.

## Canonical greenfield tutorials

The three tutorial programs are independent: each creates its own project, uses
package-owned structures through `calm.tutorial_structure`, accepts an explicit
output directory, and writes `outputs/run-summary.json` for verification.

```bash
python examples/tutorials/first_interface.py \
  --work-dir examples/work/first-interface --reset

python examples/tutorials/compare_candidates.py \
  --work-dir examples/work/compare-candidates --reset

python examples/tutorials/refine_relax_evaluate.py \
  --work-dir examples/work/refine-relax-evaluate --reset
```

The first two programs use packaged LiF and Li2O structures and require no
calculator. The third uses packaged Cu and Ni structures with the registered ASE
provider and EMT. EMT demonstrates workflow mechanics and reference bookkeeping;
it is not evidence that EMT is scientifically suitable for another interface.

Expected-output contracts are stored under `examples/tutorials/expected/`. Set
`CALM_RUN_CALCULATOR_TUTORIAL=1` only when opting the calculator-backed program
into the automated test suite. The programs are the canonical executable sources for the published
[Learn tutorials](../docs/learn/first-interface.md); handwritten parallel
notebook implementations are not maintained.

## Standalone deformation-accounting example

Run the NumPy-only mathematical walkthrough from the repository root:

```bash
python examples/deformation_accounting.py
```

It distinguishes a rigid matching gauge from physical construction shear,
incremental coherent matching, and later cell relaxation. It prints the
composed deformation gradients, principal Hencky strains, and the equivalent
ASE row-cell update. The derivation is in [Frames, gauges, and deformation
accounting](../docs/understand/coherent-matching.md).

## Standalone first interface

Generate two surfaces from ASE bulk structures, select their exact contact
terminations, search coherent correspondences, build the first candidate, and
export its geometry without a Project or database:

```bash
SPGLIB_OLD_ERROR_HANDLING=False python -m examples.standalone_first_interface
```

Install the scientific dependencies before running the script. It reproduces
the B01 LiF(100)/Li2O(100) workflow using the package's example bulk structures;
`generate_surfaces()` accepts ASE bulk structures directly. The output is
written to `first-interface.vasp` in the current directory.

## Standalone bulk optimization

Run a calculator-backed bulk optimization without creating a Project:

```bash
PYTHONPATH=. SPGLIB_OLD_ERROR_HANDLING=False python examples/standalone_bulk_optimization.py
```

The script wraps tutorial ASE Cu as `calm.Material`, optimizes it with EMT, and
reports convergence,
energy and optimized lattice parameters, creates (100) surfaces from the
converged `Material`, and writes
the optimized bulk as `optimized-cu.extxyz` in the current directory. EMT is a
demonstration calculator, not a general recommendation for physical Cu studies.

## Low-index LiF/Li2O manuscript workflow

Run these scripts from the repository root. The first two use GRACE-1L-OMAT
on CPU and can be expensive. Use a fresh work directory for the snapshot-based
workflow; archive any old project and outputs separately. Existing legacy
databases are not converted.

```bash
python examples/lif_li2o_low_index_pareto.py
python examples/lif_li2o_low_index_refine_relax.py --selection-only
python examples/lif_li2o_low_index_refine_relax.py
python examples/lif_li2o_low_index_strain_components.py
python examples/lif_li2o_plot_partial_refine_relax.py --summary-only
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
bicrystal. The old managed builder passed the second separation through its
legacy vacuum construction path. Historical refinement results are not
interchangeable with the new snapshots; do not combine their traces or assume
numerical energy parity. The seed policy retains the same base seed, but new
occurrence and operation identities need not reproduce the old proposal stream.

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
python examples/lif_li2o_low_index_redundancy_audit.py
```

The script writes separate tables for the finite HNF-pair filters, enumeration
work counters, and exact coupled-identity quotient. Keeping those populations
separate prevents unlike units from being presented as one reduction funnel.
The readers require an initialized snapshot project. Use the producer's saved
names or pass `--search-name` for individual snapshots. Exact funnel counts
require the v2 enumeration audit and the full retained candidate population.

## Dataset and campaign follow-ups

Run the Cu/Ni energetics tutorial first. The follow-ups take its snapshot project and a new output directory:

```bash
python examples/tutorials/refine_relax_evaluate.py --work-dir examples/work/refine-relax-evaluate
project=examples/work/refine-relax-evaluate/refine-relax-evaluate.calm
python examples/09_build_interface_dataset.py "$project" examples/work/learning
python examples/10_run_interface_campaign.py "$project" examples/work/campaign
```

- `09_build_interface_dataset.py` joins the exact relaxation, raw energy and adhesion results, validates the learning dataset and exports its manifest and structure. The single prototype group is assigned to training only; there is no held-out assessment.
- `10_run_interface_campaign.py` declares the saved adhesion result as the exact campaign input, then reopens the project to verify the report and export the resulting dataset. It also writes the case summary and ranked comparison as CSV.

Use fresh output paths for a new run. The numbered Examples 01–08 have been retired in favor of the tutorials above.

## Low-index method comparison

The manuscript-oriented comparison reruns the nine named LiF/Li2O
low-index search snapshots while recording every correspondence admitted
before CALM aggregates equivalent descriptions:

```bash
python examples/lif_li2o_low_index_dedup_comparison.py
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
python examples/lif_li2o_low_index_dedup_comparison.py \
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
