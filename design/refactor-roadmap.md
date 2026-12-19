# CALM maintainability work

Local follow-up to the refactor audit at `e4ab874` on `fix/release-readiness`.
These checks are independent of release qualification. Use `calm-science` with
`SPGLIB_OLD_ERROR_HANDLING=False` and disposable projects. Each change gets
separate correctness and efficiency review. Keep scientific identities,
storage contracts, public behavior and implementation fingerprint checks.

- [x] R01 — Prove checkpoint rollback and reproduce the selection defect.
- [x] R02 — Share campaign declaration encoding and respect case selections.
- [x] R03 — Prepare reference geometry once and measure copies, time and memory.
- [x] R04 — Reuse ordered recovery rows within a single locked attempt.
- [x] R05 — Name the source-to-primitive coordinate mapping.
- [x] R06 — Decompose identity validation behind the same envelope.
- [x] R07 — Give shared test inputs an owner and isolate mutable fixtures.

## R01 — Checkpoint rollback

The original test accepted an unrelated pre-write exception. The revised test
observes the first insert succeeding and the second failing on a missing foreign
key, verifies an empty batch after reopening and retries with distinct output
IDs. A read-only reopen verifies both ordinals. Reviewers were `calm_quality`
and `calm_performance`. The latter confirmed that the observers are engine-local.

A disposable Cu/Ni (100) campaign with reversed case order, four candidates per
search and explicit ordinal 3 in each case built the right two occurrences.
Saving an alias raised `ValueError` before and after reopening because the
second case overrode the default. Land the public regression with R02.

`python -m pytest -q tests/unit/project/test_campaign_execution_qualification_m07a2.py`
passed 5 tests. The same early exception now fails the test. Changed-file Ruff passed.

## R02 — Campaign selections

The public two-case test failed before the fix on saving the original name.
Creation and save now use one encoder for resolved cases. Both ordered selections
(3 then 1) survive execution, the original binding and an alias after reopening.
Invalid creation and invalid re-save leave the summary unchanged. A separate
comparison to e4ab874 matched the declaration ID, all six ordered dependency
triples and both occurrence IDs. The project still owns scope and publication.

`agent_checks.py campaign` passed 59 tests. The final selection regression
including the rejected re-save and `test_snapshot_public_api_m08a.py` passed
6 together. Ruff passed. Reviewers were `calm_architecture` and `calm_performance`.

## R03 — Reference preparation

Compared 1777514 with this change on Darwin arm64, Python 3.12.16, ASE 3.30.0,
NumPy 2.5.5. Set OMP, OpenBLAS, MKL and Accelerate thread limits to 1 and
PYTHONHASHSEED=0. Cu/Ni (100), two layers, 8 Å vacuum, identity-only search
(index 2, strain 0.1, 100 atoms, cap 4), ordinal 3, alpha 0.4, gaps 2.4/2.8 Å,
registry (0.2, 0.35). Each of seven fresh processes per version evaluated
strained bulk then unrelaxed separation with new EMT calculators. Exclude
build/setup from timing. Report median [range] of process means over 20 warm
calls per formula. Measure whole-process high-water RSS including setup and
both formulas. Count calls in separate processes.

| Metric | Before | After |
|---|---|---|
| Bulk ms | 11.321 [11.151–12.128] | 6.592 [6.381–6.742] |
| Separation ms | 5.944 [5.755–6.256] | 5.228 [4.958–5.353] |
| Peak MiB | 93.047 [91.422–94.062] | 93.094 [90.047–94.391] |
| Interface copies, bulk / separation | 12 / 7 | 1 / 1 |
| Conventional bulk copies | 6 | 2 |

First bulk call medians were 32.114 and 29.210 ms. No clear RSS change.
Each formula validated deformation once instead of twice. Exact digests matched
across runs for the occurrence, target ID, calculator, compatibility, geometry
fingerprints, energies and side evidence. Both copy-bound tests failed before
the change. Mutating calculator cells and positions leaves detached results intact.

`agent_checks.py energy` passed 37 tests. Resource evidence, signed frames
and managed campaign reference checks passed 27 (33 deselected). Ruff passed.
`calm_science` and `calm_performance` identified two further redundant copies,
removed before the final measurements.

## R04 — Campaign recovery

One ordered attempt read under the campaign lock supplies immutable batches
to geometry and calculator reuse checks. Both paths verify item order,
declaration and common diagnostics. The existing proofs, attempt boundaries,
writer and retention checks remain. The two-case interrupted Cu/Ni probe
went from 7 to 5 checkpoint SELECTs including existence checks, eliminating
two stage reads of three already-loaded rows. It still executed one search
and two builds, with the first case's two exact occurrences reused.

The new complete and partial tests first failed on redundant reads.
`test_campaign_interruption.py` passed 6 including the added second-row
input mismatch. Missing or mismatched rows recomputed both outputs with
no reuse source. `test_reuse_p08.py` passed 9. Campaign declarations,
execution qualification, datasets and queries passed 63. Ruff passed.
Reviewed by `storage_review` (storage) and `calm_performance`.

## R05 — Primitive site images

Property transfer and molecular reporting now share the primitive frame and
site lookup. A frozen coordinate record owns Python integer indices, images,
basis and mapping residual. Chemistry, finite graph validation, ordered input
checks and slab clipping stay with their prior owners. No change to the
material symprec or the separate 2e-8 Å lattice and slab checks.

The initial molecular, carbonate, signed-frame and ASE input selection passed
116 tests. With new skew-cell displacement, reversal, 2**70 label and
immutability checks plus material/surface snapshots and structure/layout
ownership, 162 passed. Ruff passed. `calm_science` and `calm_performance`
verified the signed transport and unchanged property-path solve count.

## R06 — Interface identity

Split the 570-line envelope into private ASE checks, typed metadata checks,
contact, correspondence, strain and membership validation, and payload assembly
in the existing owner. Raw type validation remains distinct from normalized
comparisons. The single envelope entry point and canonical encoding remain.

Before extraction the eight existing checks and a hand-specified asymmetric
periodic byte oracle passed. The final oracle distinguishes the two side maps
and rotations, and rejects overlapping membership and out-of-range maps.
The existing frozen bytes and digests are unchanged. Built and reopened Cu/Ni
at alpha 0, 0.4 and 1 with gaps 2.4/2.8 Å preserved exact interface and snapshot
IDs against e2f5040. Construction, identity, invariants, standalone relaxation
and registry, snapshot codecs M06B2/B3 and layout checks passed 98 tests.
Ruff passed. Review by `calm_science` and `calm_performance` led to preserving
the original nonfinite metadata error path and strengthening the map oracle.

## R07 — Test inputs and ownership

Removed all ten imports between slab test modules. Shared immutable input
data and fresh ASE builders live in `tests/slab/crystal_inputs.py`. The existing
independent Cartesian vector check is separate in `carbonate_oracle.py`.
The already tracked, public Zemann excerpt matched its original bytes. The
184 initial case IDs are unchanged. Two new checks verify independent ASE
and occupancy state and lazy diagnostics in a fresh checkout interpreter.

Six direct calls through pytest's fixture wrapper now use module-scoped EMT
setup. Unoptimized inputs remain separate, and projects remain test-local.
The initial nested conftest shadowed the repository warning policy in four
tests. Moving fixtures to the existing conftest fixed the same ordered probe
(7 passed). Reviewers `calm_quality` and `calm_performance` checked both
iterations. The final subprocess pins the checkout and verifies its import.

The molecular, frame, stacking, input property, campaign, fixture ownership,
warning and tier policy, strain partition, reuse, plot and fixed-cell adhesion
selection passed 236 tests. Changed-file Ruff passed.
