# CALM optional project and study management

**Status:** Proposed target design, Phase 5; not implemented
**Baseline:** CALM v1.0.0 (`v1.0.0` tag)
**Predecessors:** [Design requirements](design-principles.md),
[User workflows](user-workflows.md), [Domain model](domain-model.md),
[Public API](public-api.md), [Target architecture](target-architecture.md)

This document specifies how an optional project saves already valid scientific
objects and coordinates repeated calculations. It does not require a project
for any scientific operation. The design uses a single transactional SQLite
store, explicit study populations and synchronous execution. It does not add a
scheduler, generalized workflow graph, distributed execution or a new scientific
method. The schema and contracts below are proposed for maintainer approval;
Phase 6 determines the migration and implementation sequence.

## 1. Design decisions

| ID | Decision | Consequence |
| --- | --- | --- |
| PM01 | Save and load actual scientific snapshots. | No public record proxies or project-bound candidates. |
| PM02 | Use one SQLite database per project, with immutable content records and exact names. | A simple atomic save/retrieve boundary; scientific IDs are not storage keys. |
| PM03 | Version and validate stored payloads without automatic migration. | Reject incompatible old or corrupt stores before writes. |
| PM04 | Managed workflows call standalone operations. | No duplicate scientific execution, default changes or selection during persistence. |
| PM05 | Explicit case inputs, stages and selection policies; synchronous checkpoints. | Predictable results, failures, and restarts. |
| PM06 | Datasets are explicit immutable selected populations with typed projections. | No hidden queries, recomputation or mutable learning targets. |
| PM07 | Reuse scientific canonicalization and baseline grouped split algorithm. | Scientific equivalence and leakage groups remain inspectable. |

## 2. Project lifecycle and supported objects (W07)

The public interface remains Phase 4 section 9. For example:

```python
with calm.open_project("lif-li2o.calm") as project:
    project.save(matches, name="100-search")
    project.save(interface, name="selected-interface")

with calm.open_project("lif-li2o.calm") as project:
    matches = project.load("100-search")

alternative = matches.candidates[0].build(alpha=0.0, gap=1.5)
```

`ScientificObject` in `calm.types` is the closed union of `Material`, `Surface`,
`SurfaceCollection`, `InterfaceCandidate`, `CandidateCollection`,
`InterfaceSearchResult`, `Interface`, `BulkOptimizationResult`,
`StrainPartitionScan`, `RegistrySearchResult`, `RelaxationResult`, `EnergyResult`,
`ReferenceEnergySet` and `InterfacialEnergyResult`. All must support validated
round-trip saving, including partial or nonconverged typed results where allowed
by their scientific contract. No arbitrary object, lambda, live calculator or
pickle is supported. Supporting value types are serialized as fields of these
objects, not a second public storage API. `Campaign` and `Dataset` definitions
are managed types, recovered as such from the same exact-name namespace.
Accordingly extend the Phase 4 `Project.load` annotation to
`ScientificObject | Campaign | Dataset`; `save` accepts only `ScientificObject`.
`CampaignReport` is recovered via the campaign run interface below. Scientific
objects remain detached from the project; managed campaign execution requires
an open project. A dataset loaded with its members fully materialized can
validate/export after closing, without querying a closed store.

`open_project(path)` creates a directory and initializes its database only when
the path is absent or an existing directory is empty. Existing nonempty
unrecognized directories, files, invalid schemas or missing stores must fail
without modifying their contents. Inspect existing `calm.sqlite` read-only
before opening for writes. The historical project schema is `v2.0.0` (see
`calm/project/domain/schema.py`); the new snapshot schema is deliberately a
separate identifier, `calm.snapshot_project.v1`. No automatic conversion,
in-place repair or interpreting old rows as new science. A new version or
converter, if authorized, must use a distinct destination; leave original
projects readable by their original software. The package version and storage
version are independent. Phase 6 must settle whether historical migration is
required for release.

Exact names are nonempty UTF-8 strings without leading/trailing whitespace or
NUL. They are case-sensitive, not paths or UID prefixes. One namespace for
scientific snapshots, campaigns and datasets. `names()` returns all exact names
sorted in Unicode code-point order. `load` missing name raises `KeyError`.
`save`/create with identical content and same name is idempotent; same name and
different kind or content raises `ProjectPersistenceError` without overwriting.
A new name may refer to already stored content. No rename, delete, garbage
collection or mutable datasets required by the initial contract. `close()` is
idempotent; storage operations after close raise `ProjectPersistenceError`.
Context exit closes without suppressing errors or implicitly saving unsaved
objects. No global singleton or current-project context.

## 3. Storage organization

### 3.1 One database, one content model

Target on-disk layout:

```text
study.calm/
    calm.sqlite       # authoritative store, including scientific array payloads
```

SQLite may produce its own transient journal/locking files. A campaign may create
a stable advisory lock file as specified in section 4.3. Exported structures,
CSV tables and datasets are written only at explicit user paths. There is no
mandatory `out/` artifact directory for scientific snapshots. Reuse the current
SQLAlchemy SQLite unit-of-work and read-only schema inspection techniques where
appropriate, but not a table/service for every public scientific concept.
Choose a single SQLAlchemy-backed store (installed with the optional `project`
extra) rather than a second parallel storage implementation. The following
logical schema is normative for the initial target; physical DDL uses SQLite
foreign keys and explicit uniqueness constraints. Avoid an ORM object graph as
the authoritative scientific representation.

| Table | Required fields and constraints |
| --- | --- |
| `schema_info` | singleton marker `schema_id`, writer package version; validate exact known schema and required constraints |
| `snapshots` | `content_id` text primary key, `kind`, `codec_version` exact integer, `scientific_id` nullable (for non-state collections/managed types), `payload` strict UTF-8 JSON; immutable |
| `snapshot_edges` | `owner_id` and `dependency_id` foreign keys to snapshots, `role`, `ordinal` nonnegative integer; primary key `(owner_id, role, ordinal)`; ordered roles/multiplicity retained |
| `names` | exact `name` primary key with binary collation, `content_id` foreign key; immutable name binding |
| `campaign_runs` | `run_id` primary key, `campaign_id` foreign key, attempt index positive integer, start/end UTC metadata, status; unique `(campaign_id, attempt)` |
| `campaign_checkpoints` | `run_id` foreign key, case ordinal, stage, ordered item ordinal, status, input declaration/content IDs, output content ID or None foreign key, finite structured diagnostics; unique `(run_id, case_ordinal, stage, item_ordinal)` |

Each case/stage checkpoint must include all actual input/output references,
including any collection/selection and full effective settings. A stage/case
summary is a typed report snapshot or a reconstructible projection of these
checkpoints; do not store competing authoritative numeric values. Final case
status, including no-input or not-run cases, is recorded as a summary checkpoint
with reserved stage `case` and item ordinal zero. The database schema supports
no dynamic SQL from user names. Use bound parameters; validate type/version,
foreign keys, unique keys and integrity on open/load. Check exact schema marker
and structural invariants before any writes; database compatibility is not a
claim that every snapshot is scientifically valid.

### 3.2 Content identity and codecs

A scientific ID identifies a scientific state or result under its declared
policy (target architecture section 5). It does not identify the complete
stored payload: two equal geometric states may have different origin evidence.
`content_id` identifies the entire encoded snapshot including that evidence.
Reuse canonical v2 encoding with domain `CONTENT_FINGERPRINT` over
`{"schema": "calm.stored_snapshot", "version": 1, "kind": kind,
"codec_version": 1, "scientific_id": scientific_id, "payload": payload,
"dependencies": dependencies}`; format `snapshot:v1:<64 lowercase hex>`.
`dependencies` is a tuple of `(role, ordinal, dependency_content_id)` ordered
by role then ordinal. The payload is strict JSON-native with arrays represented
by `{ "dtype": ..., "shape": [...], "values": [...] }` (flat row-major
values). The codec defines which fields are arrays, valid shape and dtype
per scientific type; do not infer arrays from arbitrary user mappings. Numeric
geometry normalizes to float64 and exact maps/counts to validated integer
representations as in the scientific contract. ASE optional supported arrays
retain their meaningful dtype and shape; use explicit dtype tokens, no object
or arbitrary executable data. JSON encoding uses the existing sorted compact
ASCII-escaped strict serializer; the content digest hashes the normalized
logical payload, not SQL bytes or JSON whitespace. On decoding, reject duplicate
JSON keys, unexpected or missing fields, nonfinite values, overflow, invalid
shape, unsupported constraints/array state, wrong kind or version. A separate
codec per supported type constructs the same validated scientific class; no
untrusted dynamic imports, pickling, or `default=str` fallback.

Every required source, state, operation input or calculation result is a typed
edge or a self-contained validated value. Store shared structures once by
content identity rather than embedding copies per candidate. A result may
refer to an output state's content, which refers to the input state and compact
operation evidence, never back to the containing result. Preserve selection and
origin evidence even when scientific IDs agree. Reject cyclic dependencies or
unsupported state before binding the name. Validate hash, type, scientific ID,
edge roles and transitive dependencies on load. A collision or same content ID
with different canonical bytes is a corruption/conflict, not a reuse decision.
No scientifically required large arrays, traces or state are discarded to
make the store smaller. Phase 6 will define golden payload fixtures and
benchmark the JSON storage/memory cost; optimize encoding in a separately
versioned, justified change if necessary, not via hidden lossy truncation.

### 3.3 Atomic saves, loading and lifetimes

`save(obj, name=...)` validates and serializes the transitive closure from
immutable in-memory state. In one database transaction insert missing
snapshots/edges (verify existing content) then bind exact name. All inserts and
name binding roll back on failure; no visible partial scientific graph or
orphan content from a failed save. No external file moves required. Read each
load/lineage from a consistent read transaction, use a per-load memo keyed by
content ID to share immutable surfaces and source states, and return complete
objects without live DB references. No reexecution, optimizer/provider
initialization, database lookup during a subsequent `candidate.build()`, or
identity modification. A scientific result saved under a different name must
not change its origin. Do not hold a database transaction during calculation.

The initial project API supports serialized write transactions, not parallel scientific execution within a campaign. The campaign
lock in section 4.3 additionally excludes simultaneous managed attempts. SQLite
transactions and uniqueness constraints protect concurrent attempts; use an
explicit bounded busy timeout and raise an actionable persistence error if
locked. No promise of concurrent campaign execution or network-filesystem
safety; do not remove lock files or force recovery. Use normal SQLite recovery
for interrupted transactions. No persistent in-memory global cache; release
connection resources at close. A project reader/writer must not hold or mutate
scientific snapshots belonging to the caller. Qualify failure injection at
serialization, dependency insertion, final name binding and commit. Check
old-schema opening leaves the source unchanged. User-visible storage errors
retain underlying cause.

### 3.4 Lineage

`project.lineage(obj_or_name)` returns `LineageSummary` containing root
content ID, scientific ID where applicable, typed nodes (kind, scientific ID,
content ID, operation/protocol and status) and ordered role edges. A name is
resolved exactly. A scientific object is resolved by its complete content,
not by first matching scientific ID; absent content raises `KeyError` rather
than saving it. Preserve input vs output relations and distinct occurrences.
Display a bounded readable summary and expose `to_rows()` for detached node
and edge projections (each row includes role, ordinal and endpoint IDs).
Do not infer lineage from label prefixes or collapse roles on shared geometry.
This is not an execution dependency graph or a new scientific object model.

## 4. Synchronous campaigns (W04, W08)

A normal Python loop is still the simplest multi-system workflow. A campaign
adds named immutable case declarations, per-case controls, execution/checkpoint
evidence and comparison. It calls the standalone functions and methods directly.
It never requires a user to register each input, guess a record ID, or execute
an undeclared stage.

### 4.1 Typed definitions

`CampaignCase` accepts the following fields. A string input is an exact saved
name of the stated type; resolve once at creation to validated immutable objects
and store their content references. No prefix or search-name query. Case names
are unique, exact and nonempty; case ordering is declaration order. Use a finite
materialized tuple of cases.

| Field | Type / default |
| --- | --- |
| `name` | str, required |
| `surface_a`, `surface_b` | Surface or exact name, both required |
| `dimensions` | immutable mapping str to str, default empty, for reporting only |
| `initial_search` | InterfaceSearchResult or name or None, default None |
| `initial_interfaces` | tuple of Interface or name, default empty |
| `initial_relaxations` | tuple of RelaxationResult or name, default empty |
| `initial_dataset_results` | tuple of supported dataset source objects (including LearningSample) or exact saved scientific-object names, default empty |

The case also accepts an optional override (default None = inherit) for each of
`search_settings`, `build_selection`, `build_settings`, `strain_settings`,
`registry_settings`, `strain_convention`, `relax_settings`, `potential`,
`energy_settings`, `energy_convention`, `reference_settings`,
`surface_relaxation`, `dataset_settings`, `dataset_source` and `dataset_name`.
None inherits; overrides replace whole typed values, not merge arbitrary maps.
Cases needing different enabled stage sets belong in separate campaigns; no
per-case stage override. Explicit inputs must match the same ordered surfaces
and eligible scientific state. Reject unused initial inputs or contradictory
inputs (e.g. `initial_search` plus `search` stage). Do not infer missing initial
interfaces from all stored interfaces of the same pair.

`CampaignSettings` fields:

| Field | Type / default |
| --- | --- |
| `stages` | tuple[str,...], required nonempty ordered subsequence of search, build, refine, relax, energy, dataset |
| `search_settings` | SearchSettings, default SearchSettings() |
| `build_selection` | CampaignBuildSelection or None, default None; required for build |
| `build_settings` | BuildSettings, default BuildSettings() |
| `strain_settings` | StrainPartitionSettings or None, default None |
| `registry_settings` | RegistrySettings or None, default None |
| `strain_convention` | EnergyConvention or None, default None |
| `relax_settings` | RelaxSettings, default RelaxSettings() |
| `potential` | Potential or None, default None; required for calculator-backed stages |
| `energy_settings` | EnergySettings, default EnergySettings() |
| `energy_convention` | EnergyConvention or None, default None; None means raw only |
| `reference_settings` | ReferenceEnergySettings or None, default None; None means calculated references if a convention is set |
| `surface_relaxation` | RelaxSettings or None, default None; per Phase 4 required for calculated adhesion only |
| `dataset_settings` | DatasetSettings or None, default None |
| `dataset_source` | Literal['interface','raw_energy','thermodynamic','learning','explicit'] or None, default None |
| `dataset_name_template` | str, default '{campaign}_{case}_dataset'; only these two named substitutions, no attribute/index evaluation |
| `on_error` | Literal['raise','record','skip'], default 'record' |

`CampaignBuildSelection` in `calm.types` is an immutable value with
`mode: Literal['pareto_top','top','explicit']`, `n: int | None = None`,
`by: str = 'score'`, `occurrence_ids: tuple[str,...] = ()`. `pareto_top`
uses `pareto(scope='search').top(n, by=by)`; `top` uses `.top` only; both require
positive `n` and no occurrence IDs. `explicit` requires a nonempty ordered
unique tuple of occurrence IDs from the exact search's retained population,
`n=None`, default `by` (unused). Reject absent/ambiguous IDs; construct exactly
those members. Explicit mode is suitable for a prior search supplied as
`initial_search` and may be used for a deterministic new search only if those
IDs actually resolve. No hidden reranking, fallback or implicit buildability
filter. A selected nonbuildable member reports its failure. The baseline
implicit `build_top=1` Pareto selection becomes an explicit policy.

Potential specs only in managed declarations, never a live calculator or
synthetic backend selector. Direct live ASE workflows remain standalone.
`CampaignSettings` is a complete typed declaration; validate per-case effective
settings and stage dependencies at creation before executing anything.
Nondefault settings that would be unused because a stage is absent are errors
(or for defaults, clearly reported unused); a convention without its matching
operation is an error. Do not silently make an optimized bulk or a relaxation
reference from a raw structure. The user may prepare the required optimized
bulk/surfaces with `optimize_bulk` beforehand.

### 4.2 Stage dependencies and execution

The following contracts describe exactly how results pass between stages. All
inputs, selections and results are scientific objects, not project queries.
Missing dependency is a preflight error where statically knowable. Failure of
actual scientific eligibility during execution is recorded; never repair by
changing scientific settings. A stage may produce multiple ordered item
outcomes. Cases do not share mutable calculators or intermediate results.

| Stage | Inputs | Operation/output |
| --- | --- | --- |
| search | ordered surfaces | `search_interfaces`; completed `InterfaceSearchResult`; empty is valid search |
| build | current completed search or explicit initial search | apply declared selector once; call `candidate.build` for each selected occurrence; no candidate = failed build stage, not fabricated interface |
| refine | built or explicit initial unrelaxed interfaces | at least one of strain/registry settings; `scan_strain_partition` then `search_registry` if declared, using valid completed best states; require explicit strain convention for gamma; retain each result and selected interface |
| relax | latest eligible interfaces (or initial interfaces) | `relax_interface`; only converged terminal states eligible for dependent steps in managed execution; preserve nonconverged result as evidence |
| energy | latest eligible interfaces, or explicit converged initial relaxation results if no upstream construction/refinement/relax | `evaluate_energy` on exact state, optional reference evaluation and derivation if declared; calculated adhesion requires actual converged fixed-cell relaxation; manual references use typed evidence and target binding, never reuse an unrelated target's declaration |
| dataset | declared source population from this case, or exact `initial_dataset_results` for explicit mode | project `create_dataset` from precisely the selected case's successful results; for learning construct explicit joined samples with actual relaxation/energy/thermodynamic evidence |

For `dataset_source='interface'`, use the latest eligible interface population;
`raw_energy` and `thermodynamic` use the corresponding completed energy stage
outputs; `learning` uses per-interface exact converged relaxation and raw
energy plus optional derived energy, not a global lookup. `explicit` uses only
`initial_dataset_results` and is permitted for dataset-only campaigns. Reject
incompatible schema/source pairing and missing upstream stage or explicit
input. No implicit dataset export. Earlier-stage outputs remain available in
reports. `refine`/`relax` may be omitted, when the energy convention does not
require their evidence. When a case starts from pre-existing interfaces or
relaxations, use only the corresponding explicit input category; no guessing
among multiple source populations. For a geometry-only search campaign none
of these later stages runs.

A campaign never implicitly continues from partial/nonconverged best states.
An expected failure in a case ends that case's dependent chain; earlier valid
results/checkpoints remain. Subsequent declared stages for that case are
`not_run` with causal diagnostic. `on_error='record'` records failed case and
continues other cases; `'skip'` records skipped case with the same failure
information and continues; `'raise'` records failed case and remaining
`not_run` cases then raises the original actionable error (with run ID and
cause preserved). Unexpected programming errors and interrupts abort and leave
recoverable evidence, not classified as normal scientific failures. No implicit
retry, tolerance adjustment, candidate replacement or synthetic fallback.
Campaign aggregation distinguishes all completed, mixed completed/failure
(`partial`), all skipped (`skipped`), none completed with failure (`failed`),
and interrupted attempt (`interrupted`). Case success requires every declared
stage to complete with its intended scientific meaning. Preserve explicitly
valid empty search as completed if search is the terminal stage.

### 4.3 Run and restart behavior

`Project.create_campaign` saves the immutable declaration and all transitive
inputs transactionally under its exact name. A changed declaration requires a
new name. `project.load(name)` returns a Campaign bound to an open project,
with read-only `name`, `cases`, `settings`. `Campaign.run(*, resume: bool =
False) -> CampaignReport` runs synchronously and commits checkpoints only after
an operation's result/evidence has been validated. `Campaign.reports() ->
tuple[CampaignReport,...]` returns attempts in attempt-index order; reports
contain actual materialized scientific results and remain inspectable after
close. These two additions refine the Phase 4 shorthand.

Default `run()` creates a new attempt and performs the declared calculations;
no hidden reuse of a prior run. `resume=True` reuses only successful committed
checkpoints from the most recent interrupted/failed/partial attempt with the
exact same immutable declaration, source content and resolved operation
identity, including required calculator/runtime resource evidence. If the latest
attempt is completed or no attempt exists, raise `ValueError` with guidance.
Record reuse and source attempt in the new attempt; never mutate a prior
attempt into apparent success. Failed/partial/nonconverged operation outcomes
are not reused as success; recompute them with identical controls, and any
subsequent dependent steps whose inputs changed. No automatic alteration of
scientific settings or continuation from partial optimizer state. Reuse applies
only when resource/identity compatibility can be established; otherwise
reexecute with explicit diagnostic or fail for incompatible declaration. No
resume within an unfinished calculator invocation. The initial implementation
can checkpoint whole stages atomically rather than every inner optimizer step.
Record interruption when detected under exclusive writer ownership; do not
mark an active other process interrupted. One active attempt per project;
no concurrent scheduler. Use an OS-backed advisory exclusive campaign lock
on a stable project-local lock file (created only on explicit campaign run);
retain the file, release the lock on exit, and rely on OS release after process
death. A second process must fail without changing the first run. If the
platform/filesystem cannot provide the required lock, reject managed execution
rather than pretend it is safe. Qualify supported local-filesystem locking
and interruption behavior in Phase 6. No database write transaction spans
calculator work.

### 4.4 Reporting and comparison

`CampaignReport` contains `campaign_name`, `run_id`, `attempt`, `status`,
`cases: tuple[CampaignCaseResult,...]`, `reused` (whether any checkpoint reused),
`failures` (case results with actual diagnostics), and `comparison() ->
CampaignComparison`. `CampaignCaseResult` exposes case name and dimensions,
resolved settings, status, ordered typed stage outcomes, exact result objects,
selected candidate/structure IDs, reused checkpoint IDs, diagnostics and
optional `dataset`. A typed stage outcome records stage, status, inputs,
results, failure and reuse evidence. No summary count substitutes for actual
result objects. Report `to_rows()` returns one row per case with stable columns:
`case_name`, `status`, `dimension_<key>`, `failure_type`, `failure_message`,
`search_n_accepted_correspondences`, `search_n_admitted`, `search_n_retained`,
`search_truncated`, `build_n_selected`, `build_n_completed`,
`refine_n_completed`, `relax_n_converged`, `energy_n_completed`,
`thermodynamic_n_completed`, `dataset_n_items`, `reused`. Missing/unrun counts
are None, not fabricated zeros. Additional numeric extrema for homogeneous
quantities must be named with quantity and units, with their source selection;
never pool different energy conventions or search-normalized scores. Per-item
metrics are accessible from actual scientific results. `to_dataframe()` is
optional pandas conversion; `write_table(path, *, overwrite=False)` follows
Phase 4 CSV rules.

`CampaignComparison.to_rows()`, `.to_dataframe()`, `.write_table(path, *,
overwrite=False)`, `.group_by(*fields) -> tuple[CampaignComparisonGroup,...]`,
`.rank_by(metric: str, *, ascending: bool=True, group_by: tuple[str,...]=()) ->
CampaignComparison` retain useful baseline comparison behavior. A group exposes
`fields`, `key`, `comparison`. Group in first-appearance order, dense-rank
finite comparable numeric values, stable input-order ties, missing values last
with no rank. Unknown fields, noncomparable quantity/convention, or no finite
metric are explicit errors. Comparison is a pure view; ranking does not alter
case execution order, selections or saved evidence. No additional reporting
framework is necessary.

## 5. Explicit datasets (W08)

A dataset is an immutable declaration plus an ordered finite selected member
population. It never triggers a calculation or gathers all stored records of a
stage. Inputs are actual typed scientific results supplied by the user (or a
campaign's explicitly declared case source). The public `Project.create_dataset`
accepts the iterable once; validation/projection occurs before name binding.
A new population requires a new name. `Dataset` exposes name, settings,
scientific members, detached `to_rows()`, `validate()`, `validate_ml()`,
`export()` as in Phase 4. Invalid declarations, incompatible source kinds or
membership policy violations fail creation. A saved dataset can still fail
ML-readiness (e.g. a split has too few groups); `validate_ml` explains why,
export requires the applicable successful readiness check. Validation does not
mutate the population or change the split to obtain passing results.

### 5.1 Supported schemas and source types

Preserve the four baseline identifiers and semantic requirements from
`calm/project/domain/contracts/dataset.py`; they identify scientific row
schemas, not the old project DB layout. Use explicit scientific IDs/result
content references rather than historical persisted-record UIDs. Version the
new row projection separately as `calm.dataset_projection.v1`; do not claim
legacy external file compatibility without qualification.

| Schema | Allowed source and required evidence |
| --- | --- |
| `calm.interface.v1` | Interface (actual structure, source candidate and stage; a relaxed state must retain relevant actual history, not imply convergence) |
| `calm.raw_energy.v1` | completed EnergyResult, exact interface and calculator, single-point settings, value and units |
| `calm.thermodynamic.v1` | InterfacialEnergyResult, exact raw energy, reference set, formula, quantity, signs, area and multiplicity; homogeneous compatible semantics |
| `calm.interface_learning.v1` | LearningSample or completed EnergyResult/InterfacialEnergyResult with all required exact joined scientific evidence available transitively |

`LearningSample` in `calm.types` is a simple frozen value with
`relaxation: RelaxationResult`, `raw_energy: EnergyResult`,
`thermodynamic: InterfacialEnergyResult | None = None`. This is not a new
scientific state; it selects the exact related results for a learning row. It
refines the Phase 4 `create_dataset` result annotation to accept
`Iterable[ScientificObject | LearningSample]`. A direct energy/thermodynamic
result may be adapted to a LearningSample **only** when its actual typed
transitive evidence contains an unambiguous converged relaxation result and
compatible raw energy, no store query or new calculation. Otherwise require
explicit LearningSample. W08's example is valid only when these conditions are
met. This avoids guessing a relaxation merely from `stage='relaxed'`. Reject
mismatched exact geometry, calculator, incomplete provenance, incompatible
reference or conflicting thermodynamic quantities. Store the complete joined
input evidence. A learning sample's identity includes the actual joint
relaxation, raw energy and optional thermodynamic result content IDs; different
legitimate measurements of the same interface are not implicitly duplicates.

### 5.2 Settings, duplicates and failures

Retain Phase 4 fields and baseline validation from
`calm/public/inputs/settings.py`:

- `DatasetSettings(schema_version='calm.interface.v1',
  duplicate_policy='error', failure_policy='error',
  require_complete_provenance=True, features=(), targets=(), group_by=(),
  split=None)`.
- `DatasetFeature` / `DatasetTarget(name, source, dtype='float', required=True,
  units=None, description=None)`; dtype one of float, int, bool, str. Exact
  nonempty names unique across features and targets. Group paths unique.
  No silent stringification or float-to-integer truncation; finite values only.
  A required missing value is an error; optional unavailable value is None with
  diagnostic. Unknown projection path or incompatible declared unit is an error
  even if optional. Unit labels do not trigger unit conversion.
- `DatasetSplitSettings(train_fraction=0.8, validation_fraction=0.1,
  test_fraction=0.1, seed=0, policy_version=2)`: finite nonnegative fractions
  summing to one within 1e-12; exact integer seed (negative allowed as baseline),
  exact policy version 2. Learning requires nonempty features, targets, group_by
  and split; complete provenance true; other schemas reject learning controls.

Duplicate detection uses source content ID (for LearningSample, exact joined
content ID) in the declared dataset schema, plus a scientific-equivalence
check for learning raw-lineage duplicates: same exact raw energy scientific
result cannot appear twice as a purported independent learning sample. If
joined lineage conflicts for one raw result, reject rather than arbitrarily
retain one. `duplicate_policy='error'` rejects duplicates transactionally;
`'skip'` retains first in declaration order and records skipped member identity
and reason. Do not deduplicate merely by canonical prototype: different
structures/refinements may share a prototype and belong to the same group.
Preserve explicit population count and exclusion/duplicate diagnostics.

Completed scientific sources are the default. A terminal failed/nonconverged
`RelaxationResult` or another allowed partial/failed result may be provided as
an explicit failure item, not converted to a successful energy or geometry
row. `failure_policy='error'` rejects it; `'exclude'` omits and records it;
`'include'` permits an explicit diagnostic row only in nonlearning schemas
with matching source/operation context (e.g. terminal relaxation for interface
schema); required completed scientific values stay None with failure status.
An otherwise unsupported type is not a failure item. Because the Phase 4 raw
energy and thermodynamic types are completed-only, failed evaluations cannot
be supplied as those scientific types; campaign failure diagnostics remain in
reports, not fabricated dataset samples. Learning never includes failed items.
Require complete provenance where specified; otherwise record known limits,
never substitute a compatible calculator/reference on behalf of the user.

### 5.3 Typed projection vocabulary

Use a closed, versioned path map from actual typed evidence. The public paths
are independent of DB record/table names. No arbitrary Python getattr chain,
SQL selector or expression evaluation. At minimum provide these paths, with
source availability and exact units shown. Additional baseline paths can be
carried forward only with explicit mapping and parity tests.

| Path | Source / unit |
| --- | --- |
| `interface.scientific_id`, `interface.stage`, `interface.formula` | exact state / string |
| `interface.n_atoms` | realized atom count / integer, dimensionless |
| `interface.area_A2` | realized Interface.area / angstrom^2 |
| `interface.alpha` | construction strain partition / dimensionless |
| `interface.gap_A`, `interface.vacuum_A` | construction coordinates, not relaxed separations / angstrom |
| `relaxation.converged`, `relaxation.n_steps` | actual joined result / bool, integer |
| `relaxation.max_force_eV_per_A` | actual atomic force residual / eV/angstrom, nullable |
| `raw_energy.total_energy_eV` | exact raw energy / eV |
| `raw_energy.calculator_id` | identified calculator evidence / string, nullable |
| `thermodynamic.quantity`, `thermodynamic.formula` | derived result and convention / string |
| `thermodynamic.normalization_area_A2`, `thermodynamic.n_interfaces`, `thermodynamic.denominator_A2` | actual normalization / angstrom^2, integer, angstrom^2 |
| `thermodynamic.value_eV_per_A2`, `thermodynamic.value_J_per_m2` | signed derived quantity / eV/angstrom^2, J/m^2 |
| `lineage.prototype` | baseline-equivalent canonical prototype grouping key on ordered surface equivalence and coupled canonical recipe / string |
| `lineage.candidate`, `lineage.occurrence`, `lineage.interface` | exact scientific candidate, origin occurrence, realized state / string |
| `lineage.material_a`, `lineage.material_b` | actual source material scientific IDs / string |
| `lineage.calculator` | identified calculator evidence / string, nullable |

`lineage.prototype` must be based on preserved canonical prototype equivalence
from matching, not a rank, exact realized structure ID, or new DB key. Use the grouping policy in the target architecture section 5.1; qualify its
exact equivalence classes against the baseline in Phase 6. Record the policy
version, never silently claim equal split assignments.
For the learning example, `thermodynamic.normalization_area_A2` with units
`angstrom^2` and `thermodynamic.value_J_per_m2` with units `J/m^2` are exact
projections. Feature/target declarations remain ordered, scalar, typed and
unit-aware. `validate` verifies source membership, compatibility, actual
geometry and evidence as applicable; `validate_ml` additionally requires
complete learning semantics, scalar validity and split/group integrity. No
mixing raw energy and derived interface energy or adhesion/separation/excess
quantities into one target column. For a homogeneous thermodynamic dataset,
formula, sign convention, reference kind, area-source policy, multiplicity
and calculator/reference eligibility must agree (actual numerical areas and
compositions may differ). If mixed conventions are required, use separate
explicit populations; do not rank incomparable values.

### 5.4 Grouping and deterministic split

Reuse the baseline `dataset_group_uid` and `dataset_split_decision` in
`calm/project/domain/contracts/dataset.py`. The declared group path/value map
is strict canonical JSON (sort keys, compact ASCII-escaped UTF-8); group ID
`dataset_group:` + SHA-256 hex. All values must be present; no placeholder
unknown groups. Exact split policy version 2 hashes
`ascii_decimal_seed + b':' + utf8_group_id`, takes first 8 bytes as unsigned
big-endian integer `u` and compares `u/2**64` using exact integer-ratio
comparisons against the binary64 thresholds `train_fraction` and
`train_fraction + validation_fraction` (half-open intervals). Do not convert
`u/2**64` to a rounded float for the comparison; preserve v2 edge cases.
Record group ID, actual hash prefix, thresholds, policy and split decision.
Assign the entire group to one split. Require canonical prototype closure:
no prototype spans multiple splits even when the user chooses finer groups.
If grouping declarations produce prototype overlap, reject ML readiness and
explain the required coarser grouping, do not move samples post hoc. Verify
nonempty groups/partitions for positive requested fractions and sufficient
independent groups for the declared partitions, including zero-fraction
handling. Hash splitting does not guarantee exact fractions, statistical
representativeness, or absence of other leakage mechanisms. Report realized
sample and group counts by split. Never change seed to obtain prettier splits.

### 5.5 Validation reports and export

`ValidationReport` in `calm.types` has `valid: bool`, `errors: tuple[str,...]`,
`warnings: tuple[str,...]`, `n_requested`, `n_included`, `n_excluded`,
`n_duplicates`, `content_fingerprint`, `split_counts` and `group_counts`
(detached mappings or None). `.raise_for_errors() -> None` raises `ValueError`
with actionable errors if not valid. Keep separate schema validity and ML
readiness; `validate_ml()` on nonlearning schema is an explicit unsupported
operation. Scientific source records are immutable and exports never alter
membership, identity or split.

`dataset.export(path, *, include_structures=False, structure_format='extxyz')`
requires a new directory destination, existing parent directory, successful
`validate` (and `validate_ml` for learning), and a supported ASE format when
structures requested. Initial guaranteed format `extxyz`, other supported
structure formats require explicit qualification of appropriate export semantics;
never claim an arbitrary format preserves all CALM evidence. Write a sibling
temporary directory and publish only after all content and checks are complete;
reject existing path, including races, without overwriting or renaming it.
Clean up only temporary files owned by this operation on failure. Layout:

```text
adhesion-learning/
    manifest.json
    checksums.sha256
    structures/               # present only if requested
        000000.xyz
        000001.xyz
        ...
```

The manifest includes schema and projection version, immutable declaration and
member/content IDs, ordered scalar rows with feature/target maps and units,
actual scientific lineage and provenance summaries, optional relative structure
paths, exclusions, split settings/decisions/counts and validation fingerprint.
Use UTF-8 strict JSON; no arbitrary object coercion. Structure files are
per-included-item detached ASE exports, named by zero-based item index (minimum
six digits); failed diagnostic rows may explicitly lack a structure, and
learning rows may not. No raw live calculator or untrusted arbitrary path is
serialized. `checksums.sha256` lists every manifest/structure file in sorted
relative-path order, SHA-256 hex followed by two spaces and the path, as in the
baseline exporter; it does not hash itself. This is integrity evidence, not
proof of scientific accuracy or an authenticity signature. Keep scientific
IDs and content fingerprints independent of destination path. Optional CSV
export uses the common row projection, not a second authoritative dataset.
JSONL and legacy manifest compatibility are separate release decisions; the
Phase 4 initial export contract specifies the JSON default only.

## 6. Qualification and remaining decisions

| ID | Observable target check | Traceability |
| --- | --- | --- |
| PM-T01 | All supported scientific types round-trip in fresh process; exact scientific/content IDs, origin/evidence and continued standalone use after close. | D01,D02,D11; API-T11 |
| PM-T02 | Transaction injection, duplicate name conflict, dependency/cycle/corruption checks, no partial names or hidden writes; old-schema rejection leaves original untouched. | D09,D11; API-T11 |
| PM-T03 | Exact candidate occurrence selection, no hidden stages, ordinary loop vs managed parity for nine ordered pairs, no unintended resource initialization. | D03,D04,D11; API-T12 |
| PM-T04 | Explicit failure/skip/raise and interruption/resume; committed valid evidence reused only for exact compatible controls; no retry changing science. | D07,D09,D11,D12 |
| PM-T05 | Explicit dataset membership, duplicate/failure policy, actual joined states and calculator/reference compatibility; no hidden queries or computation. | D03,D07,D11; API-T12 |
| PM-T06 | Group identity and baseline v2 split golden/boundary vectors, prototype closure, positive/zero fraction and insufficient-group behavior. | D07,D11,D12 |
| PM-T07 | Manifest/structure/checksum round-trip checks, declared units and feature/target mapping, no overwrite or partial publication; detached validation and report views. | D06,D08,D11,D13 |
| PM-T08 | Memory/storage growth and shared source snapshots for realistic low-index study; qualify one-writer lock behavior and fresh project installation. | D10,D14; DM-T14 |

Baseline source mapping: `calm/project/bootstrap.py`,
`calm/project/infrastructure/db/schema_version.py`,
`calm/project/infrastructure/db/uow.py`, `calm/project/domain/schema.py`,
`calm/project/domain/identity_v2.py`, `calm/public/inputs/campaigns.py`,
`calm/public/workflows/campaigns.py`, `calm/project/domain/contracts/campaign.py`,
`calm/public/inputs/settings.py`, `calm/project/domain/contracts/dataset.py`,
`calm/public/records/datasets.py`, `calm/public/records/persistence.py`,
`calm/serialization/json.py`, `calm/serialization/scientific.py`,
`docs/use/datasets-campaigns.md`. The existing code has a much broader persisted
record vocabulary and stage reuse paths. These are sources of scientific and
workflow behavior, not a mandate to preserve the old record schema or every
legacy convenience method. The proposed campaign input/selection, restart,
namespace, snapshot schema, dataset projection and export decisions need
maintainer approval. Phase 6 will specify fixture-level data formats and exact
codec validation per scientific type, determine release/compatibility policy
(including old project and external dataset readers), and schedule bounded
implementation milestones. No production change or scientific verification is
claimed by this specification.
