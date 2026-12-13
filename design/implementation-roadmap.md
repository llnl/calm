# CALM implementation roadmap and qualification plan

**Status:** Proposed Phase 6 implementation plan; approval required before production changes.
**Baseline:** CALM v1.0.0 (`v1.0.0` tag). Verify the actual tagged commit locally.
**Development branch:** `develop/v1.1` (existing integration branch).
**Proposed release:** v2.0.0, subject to maintainer approval.

This document translates the target design into bounded, verifiable changes. It
is not a claim that the target API or any new regression fixture is implemented.
It does not authorize a release, change scientific tolerances or install
software. All six preceding design specifications remain applicable:

- [Design principles](design-principles.md) (CALM-D01 through D15).
- [User workflows](user-workflows.md) (W01 through W08).
- [Domain model](domain-model.md) (DM01–DM07 and DM-T01–DM-T14).
- [Public API](public-api.md) (API01–API09 and API-T01–API-T13).
- [Target architecture](target-architecture.md) (ARCH01–ARCH09 and ARCH-T01–ARCH-T08).
- [Project management](project-management.md) (PM decisions and PM-T01–PM-T08).

## 1. Release and migration decision

**Proposed decision R01:** develop the full target API without a permanent v1
compatibility layer and designate the release v2.0.0. Removing or changing
supported v1 methods, constructor contracts, defaults and project schemas is a
breaking change, even where the scientific algorithms are unchanged. A minor
release would instead require maintaining backward compatibility. Do not
choose the minor designation merely because the branch already has that name.
The maintainer must approve this policy before M01. Until then the plan is
conditional, and package version metadata remains unchanged.

Keep `develop/v1.1` to avoid disrupting existing work; its name is not a release
contract. Keep `main` stable and the annotated `v1.0.0` tag immutable. Use small
reviewable commits on the integration branch; short feature branches are
optional for parallel contributors, not required for every task. Do not merge
an unfinished refactor to `main`, rewrite published history, or create new tags
without authorization. At the release milestone the maintainer can choose a
more appropriate branch name if useful. Fixes to a maintained v1 release belong
to a separately authorized maintenance path, with necessary forward-ports.

**Proposed decision R02:** the new project schema is not a migration of the
legacy database. A legacy project opened with the new API is rejected before
writes with a clear version diagnostic and instruction to use the tagged v1
software or an explicitly approved converter. No in-place migration,
automatic conversion, or legacy dataset reader is promised. Preserve original
projects, exports, and published data. Any future conversion is a separate
scope requiring verified scientific and provenance mappings. Keep scientific
capabilities and supported calculator families within the previous scope;
breaking Python/storage compatibility does not justify dropping physics or
silently changing the meaning of calculations.

## 2. Implementation strategy and precedence

Implement a vertical scientific slice first: ASE bulk -> explicit surface ->
matching -> selected candidate -> coherent interface -> ASE export. Then add
calculator-backed workflows and only then optional project management. Do not
begin by moving every module, implementing a generalized workflow engine, or
rewriting the database. Existing kernels, independently derived tests,
canonicalization, and validated mathematical conventions are reusable assets.

Where the earlier documents contain sketches, use the explicit refinements in
`public-api.md`, `target-architecture.md`, and `project-management.md` in their
stated scope. In particular:

- W01's convenience controls resolve exactly as API section 2.1; no mixed
  typed settings and individual control keywords. `max_candidates=None`
  still means 25, not unlimited. W04 uses an explicit sufficient cap and checks
  full finite-domain enumeration and retention before an aggregate comparison.
- A candidate is an exact coupled correspondence, not a database row. Search
  occurrence and score context must survive selection but cannot alter the
  intrinsic recipe. Build from the actual chosen member, not a regenerated
  search or an independently normalized pair of supercells.
- Snapshots detach mutable ASE/NumPy inputs and outputs; share immutable source
  surfaces among candidates. No runtime calculator, session or result/state
  reference cycle. Supporting evidence types use the agreed `calm.types` paths.
- `ManualReferenceEvidence` and `ReferenceEnergySettings.evidence` follow the
  Phase 5 refinement of the Phase 4 shorthand. Free-text provenance cannot
  establish numerical or geometric compatibility.
- W08 learning rows require exact joined evidence as defined by PM section 5;
  use `LearningSample` when no unambiguous transitive relaxation exists.
  Scientific IDs, occurrences, grouping keys, stored content IDs and names
  have different contracts. Do not reuse one identifier for all five.

During M01–M03 extract validators/kernels behind the existing execution path
where feasible, and exercise new domain types through their owner modules.
Temporary internal adapters may bridge legacy orchestration during the
transition; name and scope each adapter and designate its removal in M08.
Do not expose two permanent public scientific facades or maintain duplicate
scientific implementations. At M03's integration gate, activate the new public
geometry API, replacing colliding names and updating affected consumers and
contracts in the same tested change. Subsequent milestones activate their
public capabilities in the same way. If a legacy caller cannot yet be migrated,
keep its compatibility bridge private and explicitly temporary, or migrate
that dependent slice together. Do not silently break existing internal callers
or treat the transitional branch as a release. At each milestone the applicable
public surface, examples and tests must describe what actually works; future
workflows stay in `design/` until implemented. A temporary transition may not
weaken a scientific boundary or add a second scientific algorithm. Prefer
coherent small commits and a working tree that can be tested at every handoff.

## 3. Work packages and dependency order

`M00` is a separate baseline task, not an implementation task. Each remaining
package has a bounded scientific or architectural objective. If an assignment
becomes too large, split it at an independently testable boundary without
changing its acceptance obligations. Milestone completion includes the tests
and review of that milestone; it is not just code completion.

| ID | Work package | Dependencies | Observable result |
| --- | --- | --- | --- |
| M00 | Tagged baseline and design/compatibility review | Phase 6 approval | Frozen evidence and unresolved scientific questions with independent expectations |
| M01 | Snapshot foundation and standalone surfaces | M00 initial capture, B01/B02 and applicable Q01/Q06 | Validated bulk/surface snapshots; exact termination selection and detached ASE state |
| M02 | Standalone matching and candidate selection | M01; B03-B05 and applicable Q01/Q06 | Complete bounded search, candidate identities/context, explicit collection/Pareto operations |
| M03 | Standalone construction and first-interface vertical slice | M02; B06 and applicable Q01/Q06 | W01–W04 scientific path, public geometry imports and direct ASE export, no project |
| M04 | Calculator boundary and bulk optimization | M01, M03 | Lazy provider initialization, supported direct/typed calculator parity, bulk evidence |
| M05A | Strain partition and registry refinement | M03, M04; Q02–Q04 | W05; fixed geometry controls, explicit objectives, seeded trace and complete/partial states |
| M05B | Structural relaxation and raw energy | M04, M05A | W06 terminal interface, convergence evidence, raw energy independent of references |
| M05C | References and derived interfacial quantities | M05B; Q02, Q03, Q05 | W06 all three supported formulas, explicit reference compatibility and multiplicity |
| M06 | Optional project storage and round-trip | M03–M05C; Q06 | W07 same scientific objects before/after storage and after project close |
| M07A | Synchronous campaigns | M06 | Explicit stages and selections, failure and resume behavior, managed/standalone parity |
| M07B | Datasets and exports | M06, M07A | W08 exact populations, lineage, schema validation, grouped splitting and reproducible export |
| M08 | Public cutover, packaging and documentation closeout | M01–M07B | One coherent public API; old facade retired; core-only install and supported examples |
| M09 | Release qualification | M08 and resolved scientific gates | Regression, packaging, provider/platform and usability evidence; maintainer release decision |

M05A may use the already-supported energy and strain/reference kernels needed
for its gamma objective, but owns only the scan adapter and sample semantics.
Do not implement another reference engine there. Extract the shared evaluator
and its necessary reference validation as a bounded prerequisite if required;
M05C owns the final general public reference and derived-quantity contracts.
Do not claim gamma support before the relevant independent checks. M04 can be
prepared after M01 if it does not overlap M02/M03 writes, but serial execution
is recommended initially to reduce integration complexity.

### M00 — Baseline capture and qualification preparation

**Scope:** evidence and, if needed, a small read-only baseline capture harness
and fixture tests. No changes to production `calm/`, target scientific methods,
legacy defaults, or current public docs. Capture the *actual tagged release*,
not merely the uploaded archive or an arbitrary current checkout. Record the maintainer-approved version/compatibility decision. Treat the
existing design specifications as inputs; investigate contradictions only when
they affect the assigned case. Check actual installed dependencies and obtain
approval for any missing environment or calculator resources. Preserve user changes and
stashes. Keep capture outputs out of published docs and normal source trees.

Deliver the baseline evidence manifest and the fixtures in section 4, or a
precise blocked/partial report. Start with geometry, then bounded Cu/Ni EMT
and legacy persistence evidence in separate authorized subassignments as
needed. Capture baseline families just ahead of their consuming milestones,
always against the unchanged tag and never regenerated from target code.
B01 and B02, with the applicable portions of Q01 and Q06, gate M01; B03-B05
and their applicable gates must be complete before M02; B06 and its applicable
gates must be complete before M03. If an earlier milestone affects another
fixture's behavior, capture and qualify that fixture before the affected edit.
M00 is not complete for release until every required capture and review is
recorded. An unavailable backend is not a passing check. This staging changes
the scheduling, not the scientific acceptance requirements.

**Exit:** tagged SHA, source/dependency identities, baseline commands and
results, independent fixture expectations, comparison rules, known baseline
failures, approval of R01/R02, and status of Q01–Q06. Geometry baselines must
be usable and independently reviewed. Keep unknown quantities unknown;
no numerical baselines from example screenshots or unexecuted code.

### M01 — Snapshot ownership and surfaces (W01–W02)

**Source owners:** `calm/bulk/`, `calm/slab/`, `calm/structure/`,
`calm/symmetry/`, `calm/keys/`; extract the required behavior from
`calm/project/application/slabs.py` and `calm/public/workflows/surfaces.py`.
Introduce only shared snapshot, settings and identity helpers used in this
slice. No matching rewrite, calculator work or storage schema work.

**Deliver:** validated `Material`/`Surface`/`SurfaceCollection`, raw ASE input,
exact surface size and termination selection, supported typed controls and
meaningful representations. Specify per-type identity payloads and golden
vectors before adding identities; use existing canonicalization helpers.
Check nonorthogonal frames, copy semantics, source transforms, orientation,
termination ambiguity, invalid cell/PBC/data, and same scientific input through
both raw ASE and Material forms. Reuse immutable source state.

**Baseline tests:** `tests/unit/bulk/`, `tests/unit/slab/`,
`tests/test_atoms_validation.py`, `tests/test_bulk_standardization_on_creation.py`,
`tests/regression/test_slab_vacuum_and_vasp.py`,
`tests/test_reference_frame_guardrails.py`, `tests/unit/keys/`.
**Target exit:** DM-T01–03, API-T02–03 (applicable controls), ARCH-T03–04
(snapshot/surface slice). No mandatory project imports from new scientific owners.

### M02 — Matching, identities and collections (W03–W04)

**Source owners:** `calm/interface/matching/`, `calm/math2d/`, `calm/keys/`,
`calm/analysis/`, existing candidate collections and search projections under
`calm/public/`. Extract search orchestration without changing enumeration,
coupled equivalence, symmetry, score or Pareto policy. Do not reorder side
roles or normalize independent supercells as a substitute for coupled identity.

**Deliver:** storage-independent search/result/candidate context; deterministic
ordering under the existing policy; distinct canonical, exact and occurrence
identities; correct counts, requested/effective settings and finite-domain
completeness. Empty complete search, incomplete enumeration, cap zero and
truncation have distinct outcomes. Selection preserves order/multiplicity,
reports original scope, and rejects mixed-origin score ranking when invalid.
`pareto(scope='search')` and `pareto(scope='collection')` have the exact Phase 4
semantics. Implement CSV, optional plotting and table interoperability only
as required by those contracts, not a general table framework.

**Baseline tests:** `tests/interface/`, `tests/unit/math2d/`, `tests/unit/keys/`,
`tests/unit/analysis/test_strain_size_pareto_policy.py`,
`tests/test_analysis_pareto.py`, `tests/test_interface_enumeration_audit.py`,
`tests/unit/interface/test_equivalence_deduplication_invariants.py`,
`tests/public/test_authoritative_pareto_projection.py`,
`tests/public/test_candidate_collection.py`.
**Target exit:** DM-T05–06, API-T04–05, ARCH-T04; compare complete bounded
populations against independent small-cell oracle and nine-case geometry
fixture. Test exact search/occurrence identity across new contexts, not just
counts. Profile shared slab memory at realistic candidate counts.

### M03 — Build exact candidates and activate geometry API (W01–W04)

The approved standalone convention is a fully periodic two-contact bicrystal:
retain vacuum on isolated surfaces only, and specify `gap` and `periodic_gap`
for the two distinct normal junctions. Historical vacuum-bearing build
fixtures document the former algorithm and must not be silently rewritten.

**Source owners:** `calm/interface/building/`, `calm/interface/model.py` (target),
`calm/interface/refinement/contract.py`, current `calm/public/workflows/interface_build.py`.
Reuse the build kernel and coupled recipe; remove the mandatory search lookup
and implicit Pareto/top selection from the standalone path. Keep all legacy
single-side behavior tests until endpoint parity is independently established.

**Deliver:** `candidate.build()` from an extracted candidate including an
explicitly selected non-Pareto member, correct exact maps, atom accounting,
common cell, side membership and unrelaxed geometry. Validate alpha endpoints,
periodic translation, gap/vacuum and ASE export. Public geometry imports now
exercise W01 through W04 with no project or calculator. Coordinate transitional
legacy callers, tests, exports and the implemented subset of documentation.

**Baseline tests:** `tests/test_interface_build_kernel.py`,
`tests/test_interface_strain_partition_gauge.py`, `tests/unit/interface/`,
`tests/public/test_candidate_build_contract.py`,
`tests/public/test_build_top_authoritative_strict.py`,
`tests/integration/project/test_authoritative_interface_build.py`.
**Target exit:** DM-T04,07, API-T01,06, ARCH-T01 (geometry slice), and W01–W04.
Run the first interface and exact-selection examples from a clean temporary
working directory. Verify no DB/session/provider imports or implicit writes;
exercise with project dependencies blocked in a fresh process. Full wheel
installation and package contract migration are finalized at M08.

### M04 — Calculator lifecycle and bulk optimization (W05)

**Source owners:** `calm/calculators/`, `calm/bulk/`, legacy optimization
workflow and calculator provenance in `calm/project/application/`. Establish
one resource boundary for direct live ASE calculators and lazy typed Potential.
No new provider families, implicit model download or mutable calculator in a
scientific snapshot. Retain supported provider options and eligibility rules.

**Deliver:** identified or explicitly unknown calculator evidence, validated
capabilities, resource ownership, deterministic supported configuration
normalization, and `BulkOptimizationResult` including actual terminal state and
stopping residual. Same calculator identity is required where the scientific
protocol needs compatible references. A missing or unidentifiable calculator
must not magically become an identified reference. Force/stress requirements
and fixed/variable bulk cell controls are explicit.

**Baseline tests:** `tests/test_calculator_identity.py`,
`tests/test_calculators_spec.py`, `tests/test_calculators_registry.py`,
`tests/unit/public/test_material_optimization_workflow_service.py`,
`tests/integration/project/test_public_material_calculator_provenance.py`,
`tests/integration/project/test_calculator_repository_lookup_parity.py`.
**Target exit:** DM-T08,12, API-T07 and bulk part of API-T09, ARCH-T06;
bounded actual ASE EMT and deterministic test-calculator checks. Verify geometry
still works without optional providers and project imports.

### M04b/M04c follow-up — optimized-cell surface limitation

On perturbed Cu relaxed with ASE EMT and `FrechetCellFilter`, both
`generate_surfaces(optimized_material, ...)` and a direct
`enumerate_all_terminations(Bulk(optimized_material.to_ase()), ...)` comparison
fail with “Unable to establish a finite stacking-translation order” at
`max_order=96`. The optimized cell is slightly sheared; the direct and standalone
paths receive identical optimized arrays and fail identically. This is an
existing crystallographic representation/finite-order limitation, not an
optimization adapter defect. Investigate the applicability and numerics of the
stacking-translation order test in a future surface-science assignment; do not
silently relax its tolerance or order bound in M04.

### M05A — Strain and registry (W05)

**Source owners:** `calm/interface/refinement/`, existing followup services in
`calm/project/application/followups/`. Extract scientific evaluation without
project IDs, resume semantics or hidden reconstruction. Gate on Q02–Q04.
Retain exact source interfaces, recipe, fixed controls and scan/proposal
settings. Resolve reference requirements before implementing gamma selection.

**Deliver:** immutable strain samples, trace and best-state selection,
nonconverged/partial evidence, complete settings, objective and units, and
explicit seed derivation/proposal protocol. Each alpha sample preserves gap,
vacuum and initial registry; registry varies only the permitted translations.
Reject relaxed-state reconstruction. Compare old/new stream under common
effective seed, then independently test target seed vectors and repeatability.

**Baseline tests:** `tests/test_interface_strain_partition_scan.py`,
`tests/test_interface_registry_search_mc_zpadding.py`,
`tests/test_registry_search_monte_carlo.py`,
`tests/unit/interface/test_registry_search_reproducibility_contract.py`,
`tests/unit/project/test_strain_partition_objective_invariants.py`,
`tests/unit/project/test_registry_evaluator_preparation.py`,
`tests/integration/project/test_registry_search_service.py`.
**Target exit:** DM-T07–09 (refinement portions), API-T08, ARCH-T05.

### M05B — Relaxation and single-point energy (W06)

**Source owners:** `calm/interface/energy/`,
`calm/project/domain/contracts/relaxation.py`, legacy relaxation and energy
application services. Use common calculator boundary and actual input state.
Preserve atom membership, exact cell and allowed in-plane relaxation modes;
never silently rebuild a relaxed state. A terminal snapshot is not convergence.
Do not make reference calculations an implicit side effect of raw evaluation.

**Deliver:** `RelaxationResult` with actual stopping evidence and output state,
`EnergyResult` bound to exact geometry and calculator, documented failure
outcomes; nonconverged terminal state where supported, no fabricated energies.
Verify optimizer-space residual for variable-cell relaxation separately from
atomic force. Preserve boundary vector for the supported in-plane mode.

**Baseline tests:** `tests/unit/project/test_structural_relaxation_invariants.py`,
`tests/unit/project/test_deterministic_relaxation_structure.py`,
`tests/integration/test_real_relaxation_backend.py`,
`tests/integration/project/test_structural_relaxation_real_backend.py`,
`tests/unit/project/test_energy_backends.py`, `tests/test_interface_energy_hardening.py`,
`tests/integration/project/test_energy_backend_identity_and_failure.py`.
**Target exit:** DM-T09, API-T09, raw-energy part of API-T10, ARCH-T06–07.
Required deterministic failure and actual supported backend evidence are
separate; real-backend opt-in must be authorized and reported.

### M05C — Reference states and derived energies (W06)

**Source owners:** `calm/interface/energy/contract.py`,
`calm/interface/energy/reference.py`, `calm/interface/energy/` and reference
execution paths in the legacy project application. Reuse common evaluator
extracted for M05A. Resolve Q02, Q03 and Q05 with the maintainer and independent
scientific reviewer before fixing numerical expectations.

**Deliver:** compatible calculated reference sets, validated manual reference
evidence, explicit convention and three supported formulas. Bind target and
references to actual exact structures, counts, deformation and calculator
identity. Require actual eligible relaxation for relaxed-surface adhesion.
Reject incompatible or unsupported variable-cell reference workflows; never
infer a missing surface or chemical reservoir. Demonstrate formula signs,
area, interface multiplicity, units and convergence independently of providers.

**Baseline tests:** `tests/test_interfacial_energy_kernel.py`,
`tests/test_interface_strained_bulk_construction.py`,
`tests/unit/interface/test_interface_excess_energy_contract.py`,
`tests/unit/project/test_energy_thermodynamic_invariants.py`,
`tests/unit/project/test_reference_energy_deformation_accounting.py`,
`tests/unit/project/test_relaxed_reference_state_invariants.py`,
`tests/integration/project/test_reference_energy_post_relaxation.py`.
**Target exit:** DM-T10, API-T10, ARCH-T07; complete W05–W06 Cu/Ni demonstration
with separately qualified reference construction (EMT is not validation of
physical adhesion for arbitrary real interfaces).

### M06 — Optional persistent scientific snapshots (W07)

**Source owners:** `calm/project/`, `calm/serialization/`, `calm/keys/`.
Use the six-table PM section 3 design; no new generic repository framework.
Stage the work as schema/store transactions, typed codecs and public save/load
plus lineage if needed. Scientific owners validate decoded scientific state;
store checks format, content IDs, edges, dependencies and transactional integrity.
The store must not run a scientific calculation. Establish Q06 fixtures first.

**Deliver:** lazy optional project dependency, explicit open/save/load/names/
lineage/close, detached objects usable after close and a fresh-process round-trip
for all supported scientific types, shared snapshots, strict codecs, name
conflict and corruption errors, transaction failure injection and schema checks.
Do not migrate, rewrite or create hidden copies of legacy projects. Test actual
one-writer behavior, dependency ordering and exact evidence; do not rely solely
on equality of legacy database row IDs.

**Baseline tests:** `tests/test_schema_versioning.py`,
`tests/integration/project/test_uow_transaction_atomicity.py`,
`tests/integration/project/test_artifact_read_integrity.py`,
`tests/integration/project/test_built_interface_persistence.py`,
`tests/integration/project/test_reference_energy_provenance_roundtrip.py`,
`tests/integration/project/test_public_lineage_query.py`,
`tests/unit/project/test_sqlite_reproducibility_snapshot.py`.
**Target exit:** DM-T11–12, API-T11, PM-T01–02, storage portion of PM-T08,
ARCH-T03,07. Byte-check a disposable old-schema project before and after a
rejected open (including journal/sidecar handling); never test on user projects.

### M07A — Managed campaigns (W04, W08)

**Source owners:** `calm/project/` campaign coordinator and existing campaign
contracts/workflows. Implement synchronous explicit stage execution on the
same scientific operations. No scheduler, TORC integration, arbitrary DAG
framework or implicit dependency calculations. Follow PM section 4 exactly.

**Deliver:** typed case/stage/settings declarations, explicit build selection,
case overrides, structured outcomes, checkpointing and resume eligibility,
failure policies and comparison. Separate changed inputs/settings/new attempts
from exact resume. Recover interrupted attempts using committed checkpoints;
never treat a partial stage as completed. A geometry-only search campaign
cannot initialize a calculator or construct interfaces.

**Baseline tests:** `tests/public/test_campaign_public_contract.py`,
`tests/integration/project/test_campaign_roundtrip.py`,
`tests/integration/project/test_campaign_resume_downstream.py`,
`tests/integration/project/test_campaign_provenance_links.py`,
`tests/unit/project/test_campaign_identity_contract.py`.
**Target exit:** campaign portion of DM-T13/API-T12, PM-T03–04, ARCH-T02;
standalone loop vs managed complete nine-pair evidence, explicit candidate
selection and injected failure/interruption/resume cases.

### M07B — Dataset assembly, grouping and export (W08)

**Source owners:** `calm/project/`, `calm/analysis/`,
`calm/project/domain/contracts/dataset.py` and existing dataset code.
Implement the four supported schemas and PM section 5 projection, group and
split contracts. Use explicit source populations and exact joined evidence;
not a database query guessing rows from labels. No additional calculation.

**Deliver:** validated immutable populations, explicit learning samples,
duplicate/failure policies, quantity/unit compatibility, grouping and split
v2 golden vectors, no prototype leakage across splits, deterministic export
including manifest/structure/checksums. Handle insufficient groups and zero
fractions per contract; never silently invent features, targets or units.

**Baseline tests:** `tests/public/test_dataset_public_contract.py`,
`tests/public/test_dataset_model_expansion.py`,
`tests/integration/project/test_dataset_roundtrip.py`,
`tests/unit/project/test_dataset_assembly_grouping_split_invariants.py`,
`tests/unit/project/test_dataset_split_contract_v2.py`.
**Target exit:** dataset portion of DM-T13/API-T12, PM-T05–08. Test scientific
parity, exact source references, joined-state compatibility and failure rows
without treating an incomplete calculation as a successful learning sample.

### M08 — Package and documentation closeout (W01–W08)

Remove transitional internal adapters and unused legacy layers only after
consumer migration and replacement tests. Enforce the final API inventory and
stable `calm.types` paths, no scientific->project import, no duplicate owner
or permanent legacy facade. Move SQLAlchemy to optional project extras and
promote core scientific dependencies as Phase 5 specifies. Preserve supported
Python/platform constraints unless explicitly revised; retain or deliberately
reconcile optional provider and visualization extras. No unrequested provider
or dependency expansion. Use `pip install .` and actual built artifacts for
onboarding checks; do not claim a public package-index distribution exists.

Update source environments, conda recipe, packaging metadata, current API
document, MkDocs public site, examples and qualification matrix together.
Keep maintainer guidance/design docs out of user site and distributions; do
not remove valid documentation merely because its old examples need migration.
Test all public snippets and actual installation in isolated environments;
optional dependencies fail with actionable installation guidance. Core wheel
W01 must work without project, plotting, ML providers or repo on sys.path.
Update version metadata consistently only after approved R01 and at the
assigned release-preparation step, not during geometry extraction.

**Baseline tests/tools:** `tests/architecture/`, `tests/repository/`,
`tests/test_public_api_contract.py`, `tests/examples/`,
`engineering/qualification/check_package_organization.py`,
`engineering/qualification/check_public_api_consistency.py`,
`engineering/qualification/check_packaging_contract.py`,
`engineering/qualification/check_install_artifacts.py`.
**Target exit:** API-T13, ARCH-T01–08, DM-T14, W01–W08 documentation and
D05,D08–D10,D13–D14. M08 is not publication or release authorization.

### M09 — Qualification and release decision

Run the target qualification matrix and comparisons in sections 4–7 against
a clean exact commit, not the source archive. Review all open risks, baseline
scientific changes, platform/provider exclusions and migration guidance.
Obtain independent scientific/architectural verification and human usability
results. Demonstrate both standalone and managed scientific equivalence;
report actual resource cost and remaining limitations. Only the maintainer
approves merging, tagging, publishing or release status. A skipped required
check, unexplained regression, incompatible reference or blocked usability
task prevents declaring full qualification.

## 4. Scientific regression baseline

### 4.1 Source and environment identification

Capture results in a clean detached worktree at the actual annotated tag.
Do not switch the active development worktree to the baseline or apply
Phase 1–6 patches to the tag. An example maintainer-operated preparation is:

```sh
git status --short --branch
git rev-parse 'v1.0.0^{commit}'
git worktree list
git worktree add --detach ../calm-v1-baseline v1.0.0
```

The destination must not already exist. Verify `git status --porcelain` is
empty and HEAD equals the peeled tag in that separate worktree. A clean tag
is not evidence that the user's current working branch is clean. Use the
existing supported Python environment when compatible; record interpreter,
platform/architecture, NumPy, SciPy, ASE, spglib, SQLAlchemy and any relevant
BLAS, calculator/provider/version/weights identity. Ensure Python is loading
CALM from the baseline worktree rather than a different editable install
(check `calm.__file__` and distribution/source version). Do not modify global
configuration, install missing dependencies or obtain model weights without
approval. Use one disposable output directory outside the scientific source
and both worktrees for execution artifacts. Never reset or overwrite user
example outputs or projects. The stashed low-index example edit is not part
of the tagged baseline.

Existing tooling, from the tagged worktree:

```sh
python environments/validate_environment.py --profile science
python engineering/qualification/qualify.py --list
```

Start with focused tests in M01–M07B; run broader existing profiles only
when scoped and resourced. The current qualification matrix requires an exact
clean commit for release evidence; do not alter it to label an archive capture
a release qualification. The new harness should drive baseline public
workflows and read the necessary baseline scientific evidence without changing
its algorithms. Archive original input fixtures and raw output, and normalize
comparison fields separately, not by modifying the original artifacts.

### 4.2 Required case inventory

The fixtures below are a proposed inventory, not executed results. Use the
existing independent reference modules in `tests/reference/` and the analytic
checks in 4.4 before adopting baseline outputs as expected values. Capturing a
legacy value does not establish it as scientifically correct.

| Fixture | Source/inputs | Compare | Consuming milestone |
| --- | --- | --- | --- |
| B01 | Package-owned LiF/Li2O structures, tutorial (100)/(100), W01 settings, exact face/shift selection | Source bulk/slab structures, transforms, face identities, search evidence, retained candidates, selected build, ASE export | M01–M03 |
| B02 | Nonorthogonal periodic cell and decorated/ambiguous termination fixtures in `tests/unit/slab/` | Fractional/Cartesian frames, handedness, atom accounting, primitive/conventional and slab maps, zero/ambiguous selectors | M01 |
| B03 | Equal-square index-5 exact oracle, cumulative inventory through index 30; nonorthogonal/skew and anisotropic cells | Complete coupled classes, symmetry policy, finite bound, repeat witnesses, gates, exact maps, strain values | M02 |
| B04 | Search with cap 0, 1, None and a cap sufficient for all admitted matches; empty search; deterministic ties | Enumeration vs retention counts, Pareto membership on full population, score context, order, repeated occurrences, no candidate substitution | M02–M03 |
| B05 | **Full release qualification:** W04 nine ordered LiF/Li2O low-index cases: package-owned unoptimized bulk states, (100)/(110)/(111), explicit faces, layers 3, vacuum 10 Å, strain 0.10, max index 50, max atoms 1000, cap 1,000,000 | Actual per-case inputs, complete admitted occurrence and coupled-key sets, all quantitative fields, local and aggregate Pareto; ordinary vs managed parity | M02, M03, M07A |
| B06 | Exact selected candidates (including a buildable non-Pareto member) at alpha 0, 0.5, 1; nondefault unequal periodic contact gaps and nonzero registry | Common cell/deformation, realized composition, exact atom membership and count, both contacts and periodic cell length; preserve historical vacuum fixtures as legacy evidence | M03 |
| B07 | Existing Cu/Ni EMT tutorial bulk optimization and declared W05 controls; deterministic test calculator and forced failure/nonconvergence | Calculator evidence, actual stopping conditions, bulk state, alpha scan points/objectives and geometry, seed/trace, registry bounds | M04–M05A |
| B08 | W06 fixed-cell interface/cleaved sides and supported in-plane cell relaxation, compatible and incompatible references, arithmetic oracle | Actual input/output states, cell/force or optimizer residual, reference energies, area, multiplicity, three formula signs, units, failure | M05B–M05C |
| B09 | Disposable v1 project, supported structure/result types, reopen/resume/failure tests | Original v1 bytes and schema, scientific content/lineage, rejection of old schema by target without mutation; fresh target round-trip uses its own codec fixtures | M06 |
| B10 | Explicit populations and learning evidence, group/split v2 boundary cases, campaign interrupted and failed stage fixtures | Exact source membership, quantities, grouping and split, stage transitions and checkpoints, export content | M07A–M07B |
| B11 | Fixed representative small and realistic workloads drawn from existing correspondence, registry and performance qualification matrices | Time, peak memory, scaling with candidate count, shared snapshots, storage size, and evidence completeness | M02, M05A, M06, M09 |

B05 is deliberately geometry-only; the existing `lif_li2o_low_index_pareto.py`
uses GRACE-optimized bulk states. Do not compare a raw-structure population
with an optimized population and declare a regression. Capture a separate
GRACE case only if the actual approved provider and resources are available,
using the exact inputs/settings/effective provider identity. Never infer a
10% versus 20% gate from a filename or comment: trace actual settings. For
ambiguous/unavailable W04 face labels, capture the available terminations and
obtain explicit selection before executing; no silent first-match fallback.
A reduced-index run may serve as a rapid smoke fixture, but cannot replace the
full nine-case workload. If a resource limit is reached, mark that evidence
partial, not complete. The Phase 2/4 cap policy applies throughout.

M02d's `tests/fixtures/material/m02d_reduced_b05.json` is reduced-cost
qualification evidence only: the same six unoptimized surface families,
explicit face selections, and nine ordered pairs are tested at
`max_supercell_index=3`. It validates termination/geometry correspondence and
the integrated matcher on this bounded population; it does not replace B05's
`max_supercell_index=50` full release qualification or establish completeness
outside the reduced search domain.

### 4.3 Regression artifact contract and comparison rules

Use a small, versioned manifest (schema identifier
`calm.refactor_baseline.v1`) in the evidence directory. The format is intended
for capture/verification, not a new public CALM serialization API. At minimum:

| Field | Contract |
| --- | --- |
| `schema`, `source_commit`, `source_tag` | Exact schema, peeled SHA and tag; clean-source check recorded |
| `environment` | Interpreter, platform, relevant distribution versions, provider identity/options/resource digests and runtime details; absent values explicitly marked |
| `cases` | Ordered records with stable Bxx/variant identifier, actual command, declared and resolved inputs/settings, status, log path, and artifact references |
| `artifacts` | Relative paths, role, format/version, SHA-256, actual units and shape/dtype where applicable; no absolute machine paths in scientific comparisons |
| `comparisons` | Field-level exact/invariant/tolerance criterion, expected source, result, review status and deviations |
| `limitations` | Missing resources, baseline defects, exclusions, incomplete checks, unresolved scientific interpretation |

Use strict UTF-8 JSON for structured evidence (finite values, explicit null
with diagnostics, no `default=str`); CSV for complete ordered candidate rows
with exact integer keys represented losslessly, and NPZ or another explicitly
approved non-pickle numeric format for large arrays. Use `allow_pickle=False`
when loading NPZ and validate dtype/shape. Preserve atom order, atomic numbers,
ASE row cells, Cartesian positions, PBC, side membership and supported
scientific arrays/constraints; include basis/frame tags for column-cell maps.
Write full precision, not rounded presentation tables or lossy structure
exports as the sole authority. Exact identity keys must not pass through
floating-point CSV columns. Record hashes of fixture inputs and artifact
bytes, not as proof of scientific correctness. Check manifest paths stay
inside the evidence root and preserve raw logs. Do not commit machine-specific
absolute paths, credentials, model weights, or huge raw project databases.
Keep small reviewed regression fixtures under `tests/fixtures/` with tests;
large evidence lives in the authorized external evidence directory. Review
which fixtures are small enough to retain before committing them.

For B03–B06 retain both source exact recipe and normalized comparison rows:
ordered surface-state and contact-face descriptors; coupled primitive integer
maps/gauge and canonical pair/equivalence policy; repeat/occurrence witnesses;
strain tensor/principal values and norm with frame; estimated atom count,
area, score and full-population Pareto flag; effective controls; admitted,
retained and incomplete/inconclusive counts. For B06–B08 retain realized
geometry and state transition, actual side composition, deformations,
construction settings, raw energy and normalization/reference evidence;
record selection, status, seed and trace where applicable. For B09–B10 preserve
scientific dependencies independently of legacy persistence IDs. Tests should
compare the exact population under its declared scientific scope, not arbitrary
UID strings or a truncated sample.

Comparisons use three separate classes:

- **Exact:** discrete maps, counts, face/side order, periodic flags, atom
  membership, canonical coupled grouping under a fixed policy, selection,
  completion and failure classifications, seed helper integer vectors and
  declared identity/codec bytes within one version. A changed exact identity
  policy is an explicitly reviewed versioned change, not a numerical tolerance.
- **Invariant/analytic:** independently calculated frame transforms, metric
  and deformation relationships, positive orientation/area, composition and
  count conservation, periodic equivalence, fixed-cell and boundary-vector
  constraints, reference and normalization arithmetic. Compare geometric
  gauges only after applying the documented exact correspondence; do not hide
  changed orientation or strain by an arbitrary alignment. ASE row vs CALM
  column basis conversion is explicit.
- **Numerical:** compare matching physical quantities with units and an
  independently justified absolute/relative tolerance. Start from the relevant
  existing invariant tests and their scale/conditioning, not a single global
  tolerance. Record the norm and reference scale for geometry and tensors;
  apply exact admission/tie policy at cutoffs rather than reclassifying points
  with a loose approximate tolerance. For calculator results compare like
  calculator/runtime/settings and convergence/residual evidence; do not require
  identical optimizer trajectories across different backends or assume numerical
  agreement validates the material model. Within one deterministic qualified
  runtime verify repeatability where promised.

M00 (and each owner's pre-implementation review) must bind concrete tolerances
and expected fixture values to each relevant quantity. No unmeasured numerical
performance thresholds or blanket energy/geometry tolerances are invented by
this planning document. Existing tests with explicit mathematical tolerances
remain authoritative unless a separately reviewed methodological change is
justified. Never bless a changed answer merely by regenerating reference data.

### 4.4 Independent acceptance vectors available now

These synthetic cases provide independent expectations without requiring a
material-specific potential. They complement, not replace, B01–B11.

| Case | Inputs and independently specified expectation |
| --- | --- |
| Equal square | Existing `tests/interface/test_equal_square_coupled_oracle.py` index 5: six HNFs, 36 raw member pairs, three surface orbits, nine orbit schedules, three compatible orbit pairs, 12 expanded member pairs, 32 correspondence states, two full-pair classes. Use its exact class set and distinguish full vs proper symmetry. Do not transfer the oracle's counts to a different policy or to a full search with different bounds. |
| Frame conversion | Column cell `[[4,1,0],[0,3,0],[0,0,8]]`, fractional column `(0.25,0.5,0.125)` -> Cartesian `(1.5,1.5,1.0)` Å. In-plane area is 12 Å². ASE transposed row cell must produce identical coordinates. |
| Diagonal Hencky case | For the specified identity correspondence, in-plane bases `diag(4,4)` and `diag(4.4,3.6)` Å, relative log stretches are `ln(1.1)` and `ln(0.9)` in A-to-B convention; max absolute value about 0.1053605156578263. A 0.10 gate rejects this correspondence (not necessarily every other correspondence). Alpha midpoint common lengths are `sqrt(17.6)` and `sqrt(14.4)` Å in the aligned diagonal gauge; alpha 0 leaves A unstrained, alpha 1 leaves B unstrained. Use the existing SPD/geodesic reference and analytic double-precision tolerances from `tests/unit/interface/test_geodesic_strain_partition_invariants.py` (e.g. 2e-12 absolute for its stated well-conditioned strain assertions); qualify length tolerance separately. |
| Pareto ties | Ordered points A=(10 atoms, 0.1 d_cell), B=(10,0.1), C=(11,0.2). Both A and B are on the front; C is dominated. Preserve multiplicity; score need not be comparable across searches. Keep baseline 12-decimal d_cell key and its boundary vectors in `tests/unit/analysis/test_strain_size_pareto_policy.py`; do not round Hencky strain admissions by this presentation/grouping rule. |
| Energies | Synthetic `E_int=-20 eV`, area 10 Å², one declared contact. Strained bulk: `n_a=2`, `mu_a=-4 eV`, `n_b=3`, `mu_b=-5 eV`, numerator +3 eV; `gamma=0.3 eV/Å²`. Separation: `E_a_iso=-8`, `E_b_iso=-9 eV`, numerator +3 eV. Adhesion: `E_a_rel=-9`, `E_b_rel=-10 eV`, numerator +1 eV. An arithmetic-only two-contact declaration halves each density. Multiply by 16.02176634 for J/m²; also test negative numerator without clipping. These are arithmetic fixtures, not compatible physical reference sets by themselves. |
| Registry seed helper | Synthetic base `science:operation:v1:` + 64 ASCII zero digits + `:registry`; independent SHA-256 prefix-64 big-endian modulo 2^31 gives 529180788 (requested None), 948357633 (0), 676897195 (7). This is a string-level helper vector, not an actual operation digest. Full declaration encoding and actual proposals are separate checks. |
| Group split | Preserve existing `tests/unit/project/test_dataset_split_contract_v2.py` golden hash/assignment and exact half-open boundaries: with fractions (0.5,0.25,0.25), prefix integers `2^63-1`, `2^63`, `3*2^62-1`, `3*2^62` select train, validation, validation, test. Check grouping closure and no leakage by prototype, not random individual row splits. |

For gap/vacuum tests choose unequal declared gap and boundary vacuum (e.g.
1.5 and 15 Å) and nonzero fractional translation, then independently calculate
actual normal separation and periodic boundary separation from positions/cell.
Distinguish the declared construction coordinates from remeasured relaxed
geometry. For atom accounting compute the determinant multipliers from the
*realized* source slab and exact maps; verify composition and per-side
membership, not just an estimated total. All tolerances for these realized
structures depend on the qualified slab/build convention and scale.

## 5. Scientific and format review gates

These are open gates, not findings that a numerical correction has already
been proven. For each gate, maintain one concise record containing observed
source/trace, fixture/independent expected behavior, actual baseline result,
proposed target behavior and disposition (preserved, approved intentional
change, unsupported, or blocked). Review independently before the consuming
implementation edits. Do not block unrelated geometry work on provider-only
questions, but do not declare those downstream milestones complete.

| Gate | Required decision/evidence | Blocking milestone |
| --- | --- | --- |
| Q01 | Geometry parity: ordered slab frames and face/shift semantics; exact coupled population and ranking policy; alpha 0/1 parity with legacy single-side modes; explicit cap and atom safety limit. Establish B01–B06 with independent checks and resolve unexplained baseline mismatches. | M01–M03 (each applicable part before implementation) |
| Q02 | Legacy strain scan passes `vacuum_padding=None` or gap; trace both raw-density and gamma call paths, measure sample geometry and compare to explicit nondefault vacuum. Require target preservation of input gap/vacuum/registry and document any intentional numerical difference. | M05A, M05C |
| Q03 | Cu/Ni tutorial uses two-interface normalization; inspect actual initial/refined/relaxed cell and contact topology, isolated-side cleavage, actual area and reference multiplicity. Also qualify gamma scan's implicit strained-bulk reference path. Approve explicit correct convention; do not use the baseline derived value as expected until resolved. | M05A gamma, M05C |
| Q04 | Registry old target/run UID seed versus new scientific-operation declaration: independently reproduce old/new helper, full declaration golden vectors, compare proposal stream under common effective seed and same runtime. Document changed seed policy rather than requiring old random trace equality. | M05A |
| Q05 | Manual reference eligibility: for each formula enumerate required actual input geometry, per-side composition/count/deformation, calculator identity and convergence evidence; specify typed geometry evidence and validation before accepting a manual declaration. Qualify each supported legacy use; unsupported/inadequate evidence fails closed, not via a stage string or free-text assertion. | M05C |
| Q06 | Identity and codec payload schemas: establish exact owner-specific field lists and supported ASE snapshot state, then complete stored envelopes/edges, golden vectors, SQL constraints and corruption cases. Confirm canonical prototype equivalence policy and explicit versioning for any changed key recipe. | M01+ for owner scientific identity; M06 for storage; M07 for managed codecs |

### 5.1 Required identity and codec fixtures (Q06)

Use the canonical encoder and domain constants in `calm/keys/_canonical_v2.py`
and exact existing golden vectors in `tests/unit/keys/test_canonical_identity_v2.py`.
Keep primitive encoder tests independent of scientific object construction. The
Phase 5 envelopes and domains are fixed by design. Before implementing each
owner's identity or codec, record its exact named payload fields (types, units,
axes, optionality, shape/dtype, normalization and edge roles), allowed ASE
arrays/constraints, and independent frozen bytes/digest vectors for a minimal
valid state and nontrivial state. No arbitrary `Atoms.info` object or unsupported
constraint may be implicitly discarded; reject unsupported state or explicitly
identify non-scientific metadata according to the approved snapshot contract.
The final full payload values cannot yet be frozen: the Phase 5 tables specify
minimum state-bearing fields, not complete per-type codec schemas. This is an
explicit prerequisite, not permission to invent fields after implementing the
hash or store.

The scientific ID envelope is `calm.scientific_snapshot`, version 1, domain
`SCIENTIFIC_IDENTITY`; stored content envelope is `calm.stored_snapshot`,
version 1, domain `CONTENT_FINGERPRINT`. Use the exact Phase 5 fields, tuple
sequence policy, encoder type tags, signed int64 maps after range validation,
float64 geometry, finite values, explicit None and deterministic key order.
Preserve `prototype_uid_v3` coupled grouping semantics and independent
scientific ID vs occurrence/content distinction. Examples of mandatory fixture
families (cover every supported scientific type and then managed objects):

| Fixture family | Required typed fields/dependencies and contrast cases |
| --- | --- |
| Material and Surface | Actual ordered structure, row cell, positions, PBC, supported arrays/constraints, primitive/conventional state and transforms, generation controls, exact orientation and both faces, source material edge. Caller mutation and nonorthogonal axes; changed positions change exact ID. |
| Candidate, search and collections | Ordered source surface edges, exact coupled maps and policy, search request/completed population evidence, origin ordinal and selection order/multiplicity. Same intrinsic candidate in two searches shares scientific recipe but distinct occurrence/content. No cyclic search/occurrence dependency. |
| Interface | Candidate/source context, actual state geometry, per-side partition, construction coordinates and deformation/history. Two different origins may share scientific state but have distinct saved content. Detached ASE mutation cannot invalidate input. |
| Bulk/refinement/relaxation result | Exact input and output state edges, operation declaration/settings, calculator evidence, actual diagnostics/status and traces; absent output/failure explicit, no output->containing-result cycle. |
| Energy/reference/derived result | Target/raw energy/reference and side structure/evidence dependencies, convention/quantity/unit/count/area and complete derived values; reject mismatched target/cell/calculator/required convergence. |
| Campaign/dataset and reports | Exact declared case/source membership, ordering, settings, group/selection evidence, supported typed report/checkpoint relationships and failure diagnostics. Only supported immutable types; no hidden queries or recomputation. |

Freeze at least one valid encoded payload and dependency manifest for each
supported codec type with expected `scientific_id` (or explicit None for
non-state types), `content_id`, and canonical bytes/digests from an independently
checked encoding recipe, not simply the implementation under test. Verify
fresh-process decode, round-trip, exact equality under a fixed policy, and
changed field/role/ordinal/cell/state effects. Negative fixtures must cover
unknown versions/kinds, wrong hash/domain, duplicate JSON keys, missing and
unexpected fields, shape/dtype/overflow/nonfinite values, unsupported ASE
state, missing or conflicting dependency, edge ordering, cycles, same ID with
different bytes, invalid geometry and transactional failure. A JSON array with
shape and dtype is not a substitute for reconstructing scientific invariants.
Store codec golden payloads in small reviewed fixtures under `tests/fixtures/`;
use temporary databases and verify original old-schema bytes. Benchmark actual
shared-snapshot reuse and JSON storage overhead before optimizing.

## 6. Verification, architecture contracts and release gates

### 6.1 Tests at each handoff

The existing test file names in section 3 identify baseline tests to inspect
and run. Some assert the intentionally retired v1 API or package boundaries;
that does not mean they should pass unchanged after their contract is replaced.
Before replacing a test, record its old invariant, whether it remains valid,
the exact target requirement and replacement test path. Retain independent
scientific/negative checks even when the caller or import path changes.
Never delete whole test directories, mark failures xfail, regenerate fixtures,
weaken tolerances, suppress warnings or broaden an exception solely to make
a refactor pass. A changed file ownership check requires an approved contract
change in the same commit. Preserve `pytest.ini` warning policy and production
Ruff policy unless a separate scoped decision changes them.

For each bounded implementation assignment:

1. Confirm branch, clean or explicitly understood worktree, applicable design,
   exact scope and baseline inputs; list targeted tests/expectations before edits.
2. Run the relevant baseline checks in the tagged worktree when needed and
   characterization tests in the current worktree. Distinguish baseline defects,
   expected legacy API differences and newly introduced failures.
3. Implement a coherent vertical slice; add target tests for its public
   behavior and owner invariants. Keep actual source and test changes reviewable.
4. Run focused checks, `git diff --check`, and applicable Ruff, then the affected
   broader scientific, API, architecture and integration checks. Report
   failed/skipped/not-run checks separately. Review actual changed code and
   independent expectations, not just the author summary.
5. Obtain independent verification under global guidance for consequential
   science, architecture or execution changes. Resolve material findings with
   bounded fixes and targeted re-verification. Do not waive unresolved failures.
6. Provide concise changed paths, requirement IDs, evidence, commands, counts,
   blockers, remaining risks and a proposed Git commit message. The maintainer
   decides when to commit/push and authorize the next milestone.

Target test paths should follow the existing test organization, with focused
scientific cases in `tests/unit/`, public examples/contracts in `tests/public/`
and `tests/examples/`, architectural import probes in `tests/architecture/`,
and storage/campaign integration cases in `tests/integration/project/`. Record
actual path and test node for each acceptance requirement in the milestone
handoff. Do not create a permanent parallel test tree for the new API.

### 6.2 Qualification matrix and coverage

The baseline matrix `engineering/qualification/qualification-matrix.json`
requires six profiles (`contracts`, `persistence`, `science`, `examples`,
`docs`, `packaging`), Python 3.10–3.12, primary macOS arm64 and secondary Linux
x86_64, current and minimum dependency tracks, and explicit provider extras
outside core-artifact smoke. Preserve the supported matrix unless the
maintainer approves a change; update outdated base-install and export counts,
provider/extra declarations and new test paths during M08. Do not retain
legacy architectural prohibitions against the new API or obsolete tutorial
commands as release gates. Do not silently shrink scientific/provider coverage.
Use `qualify.py --help` and `--list`, then explicitly approved cells/profiles
and output paths. The baseline numbered-example profile needs tensorpotential;
target W01 must not. Provider-backed and geometry-only qualification are
separate; no heavy provider run or release benchmark without scope.

At release, verify all D01–D15, W01–W08, DM-T01–14, API-T01–13,
ARCH-T01–08, PM-T01–08 against the corresponding actual tests and evidence.
Ensure target contract tests cover direct imports without implicit project or
provider initialization, one scientific owner, exact immutable state and
operation identities, and scientific parity between standalone and managed
paths. Test fresh wheel/sdist installation (core and supported extras), minimum
and current dependencies, and documented Python/platform support. Inspect
MkDocs public content, examples, links, generated pages and search index to
ensure no design/agent material leaks into the user site. Passing builds alone
do not establish executable examples or correct scientific explanations.

Performance qualification uses the existing declared workload/matrix and
threshold where applicable. Record wall time and peak memory with actual
hardware/runtime, candidate and trace counts, input structure sizes, and
storage size; compare baseline and target with equivalent inputs and scope.
Include scaling/shared slab behavior for W04, registry sampling, and one-writer
store/resume checks. Reuse existing independent reference/differential checks;
if a threshold is no longer comparable due to a changed architecture, justify
and approve a new threshold before examining target performance. No claim of
improved speed, memory or user effort until measured. Keep resource limits and
provider access explicit; record missing coverage, do not replace full runs
with a smoke run and call them equivalent.

### 6.3 Human usability

Follow Phase 2's task definitions and provisional active-user-time targets.
Recruit three to five researchers unfamiliar with CALM if practical. Observe
W01, W02, W03, W05/W06, W07 and W04/W08 with only the supported installation
and documentation. Separate setup, active user effort and compute runtime;
record success, confusing concepts, errors/recovery, help requests, unexpected
side effects and unnecessary steps. Test that explicit non-Pareto selection
and termination ambiguity are understandable and that the user can explain
what derived quantity, units and reference they obtained. Run the core W01
onboarding with no project or provider installed. Fix blocking issues and
retest affected tasks. If human testers are unavailable, report this gap; do
not label a developer self-check as unfamiliar-user usability qualification.

### 6.4 Release acceptance

- The actual approved public API is documented and tested; obsolete facades
  and transitional adapters have been retired, and project management is optional.
- The scientific comparisons and independent expectations pass for supported
  scope; all Q01–Q06 decisions and intentional methodology/policy differences
  are documented with evidence. No unresolved material scientific defect.
- Persistence preserves exact typed state and lineage; old projects are not
  modified; compatibility limitations and upgrade instructions are explicit.
- Core and optional installations, examples, platform/provider coverage,
  documentation and resource qualification meet the approved matrix; limitations
  are not hidden by skipped tests or unreported exclusions.
- User-facing workflows meet acceptance requirements and human usability
  issues are resolved or explicitly judged nonblocking by the maintainer.
- The maintainer approves the version, migration notes, merge, release tag and
  publication separately. The coding team cannot authorize those actions.

## 7. OpenCode execution protocol and first assignment

Use the existing global `build`, `plan`, `implement`, `verify` agents and
repository `AGENTS.md`/`opencode.json`. The roadmap is a design and acceptance
reference, not an instruction to invoke every agent or load every source file
on every request. `build` handles routine capture, narrow edits and execution;
`implement` handles bounded well-specified changes; `plan` resolves a specific
unsettled consequential design/scientific issue; `verify` independently reviews
consequential changes and performs approved checks. Follow the global policy
for permissions, independent acceptance expectations, retry limits and evidence.
Do not ask Sol to discover routine files or repeat the implementation agent's
work. Do not create CALM-specific duplicate agents or a new orchestration
framework. Use short handoffs containing the approved scope, paths, acceptance
IDs, relevant baseline evidence and explicit blockers. Only build delegates.

Recommended first assignment after maintainer approval (ordinary build-agent
prompt, not `/calm-design`; the detached tagged worktree must already exist):

```text
M00a: Execute the tagged v1.0.0 first-interface tutorial as an initial B01 smoke
capture. Use ../calm-v1-baseline and the current Python environment. Confirm
HEAD equals the peeled v1.0.0 tag, the tracked tree is clean, and calm imports
from that worktree. Run examples/tutorials/first_interface.py once using a new
external disposable work directory, with PYTHONPATH pointing to the baseline
checkout. Save its log, exit status, commit and environment versions there;
the tutorial outputs are authorized evidence writes. Stop after the run and
report the evidence path, result and any blocker. Do not claim full B01 or M00
qualification. No source edits, installs, additional cases, broad design
review or delegation for this routine capture. Do not begin M01.
```

The next bounded assignment completes the B01/B02 field-level captures and
independent expectations needed for M01, using existing tests and the evidence
already obtained. Scope subsequent work to one fixture family or independently
testable part at a time. Scientific review is required at the relevant gate,
not for each routine shell command. Before M01, record the approved release
and compatibility policy and the applicable Q01/Q06 dispositions. Do not
launch a single agent assignment for M01-M09.

The present roadmap was drafted against the uploaded v1.0.0 source snapshot
and Phase 1–5 patches, not a live tagged checkout. The actual baseline
scientific capture, field-level full codec fixtures, manual-reference geometry
rules, specific numerical tolerances, provider/large-workload runs and human
usability evaluation remain to be completed. No production or scientific test
has been modified by this design document.
