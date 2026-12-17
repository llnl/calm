# CALM project redesign roadmap

- **Status** — P01–P10 complete. P11 has local qualification evidence. User observation remains open.
- **Target** — [Project redesign specification](project-redesign.md)
- **Starting point** — `develop/v1.1` at `fc46916`, with `v1.0.0` at `682e096` as the scientific baseline

Start with the cost of keeping a search usable. Demonstrate that someone can
find and build an exact candidate from a large saved population before adopting
a schema. Preserve the ability to do every scientific calculation without a
database throughout the work.

[P11 qualification](project-redesign-qualification.md) records local results and external evidence gaps. The
[earlier M00–M09 plan](implementation-roadmap.md) retains its own numbering
and completion criteria. See the [decision map](#5-decision-coverage) for
the requirements behind each milestone.
Each implementation assignment needs its own scope and observable acceptance
criteria. P01 uses disposable databases.

## 1. Sequence and dependencies

| Milestone | Depends on | Deliverable and decision |
| --- | --- | --- |
| P01 | Existing scientific path | Disposable storage prototypes, workloads, measured trade-offs and a recommended storage contract |
| P02 | P01 decision | Compact project persistence and exact candidate retrieval |
| P03 | P02 | Permanent project scope, immutable names, recording contexts, lineage, attempt history and local concurrency |
| P04 | P03 | Discovery, typed queries, selection history and safe cleanup |
| P05 | P02 | Original ASE input and property transfer |
| P06 | P04, P05 | Characterization for materials, surfaces and interfaces |
| P07 | P03, P05 | Retention, external trajectories, portable exports and manifests |
| P08 | P04, P07 | Batch preparation, checkpoints, collection and selective recovery |
| P09 | P04, P06, P07 | Scientific plots, linked selection and large populations |
| P10 | P08 | Thin CLI and scheduler-independent examples |
| P11 | P06, P08, P09, P10 | Integrated performance, science, portability and usability evidence |

The database and provenance work comes first. P05–P10 can progress in the
dependency order above without coupling the scientific kernels to storage,
visualization or scheduling. Each milestone should leave the branch usable.
Where a milestone spans multiple owners, deliver one independently testable
workflow at a time before extending the same behavior to other types.

## 2. P01 — Prototype and qualify the database

### Question to resolve

How little data must CALM read and write while preserving scientific meaning,
query performance and exact reconstruction? The development snapshot store is
the implementation control. The v1 tag supplies scientific comparisons and
historical context. Its storage and API shape impose no compatibility target.

The earlier local LiF(100)/Li₂O(100) index-20 comparison found 429 retained
candidates on each version. Database file lengths were 3.35 MiB for v1 and
7.00 MiB for development. The development candidate records repeated two
common surface transforms across all 429 rows. The search and collection
also repeated population evidence. The stored contracts differ. Measure
scaling and HPC transfer costs separately before drawing conclusions.

### Alternatives to measure

Use a disposable location, identical logical inputs and the same correctness
checks for each layout. Keep the current checkout and existing projects intact.

1. Measure [current snapshots](../calm/project/storage/store.py) and their
   [codecs](../calm/project/storage/codecs.py). Attribute bytes to scientific
   data, indexes, edges, duplicated evidence and database overhead.
2. Prototype normalized shared dependencies, exact recipes and occurrence
   rows with indexes for the actual query workload. Keep operation attempts
   and name bindings distinct from scientific identity.
3. Compare a variant with lossless, independently addressable numerical blocks
   for larger payloads while retaining searchable scalar fields. Include
   random access, verification and rewrite costs. Test whether compression
   saves enough bytes to justify its CPU and read amplification.

**Decision, 16 December 2026.** Proceed with lossless compressed blocks,
shared immutable recipes, searchable scalar projections, separate occurrence
records and independently verified population chunks. Keep one local SQLite
database per project. The [scientific pilot](project-storage-pilot.md),
[batched comparisons](project-storage-scaling.md) and
[chunk measurements](project-storage-chunks.md) establish the controls.
Use them for matched comparisons where the workload and encoding agree.
The [technical review](project-storage-decision.md#review-outcome) distinguishes
the selected direction from production format decisions.

### Workload matrix

The primary range is **10,000–100,000 returned candidate occurrences per
project**. Count memberships before scientific deduplication. A recipe
returned by two searches contributes two occurrences. A built or relaxed
structure is a separate record. The [compressed-block candidate study](project-storage-candidates.md)
covered both endpoints for all three search workloads.

| Workload | Size and shape | What it exercises |
| --- | --- | --- |
| Scientific control | LiF/Li₂O tutorials at indices 12 and 20, reduced B05 ordered surface pairs, Cu/Ni ASE EMT | Verify exact selections and scientific round trips independently of scale |
| Large searches | 10 searches × 1,000 or 10,000 occurrences | Shared inputs, paging, random member retrieval and large search saves |
| Orientation study | 100 searches × 100 or 1,000 occurrences | Mixed orientations, terminations, filters and comparison groups |
| Screening study | 1,000 searches × 10 or 100 occurrences | Many declarations, graph traversal, repeated materials and overlapping results |
| Structure workload | 10,000 constructed or relaxed structures of about 500 atoms each | Coordinates, cells, species, final results, optional forces and stress |
| Batch recovery | 1,000 planned items with mixed completion states | Checkpoint traffic, import integrity, partial results and selective restart |

Keep the [single wide search](project-storage-chunks.md) as a separate
check on individual record size. The original [million-occurrence studies](project-storage-million.md)
are optional stress tests outside P01 and P11 completion criteria.
Record the number of unique recipes,
occurrences, attempts, structures, shared surfaces and overlap. Include smaller
prefixes for everyday use and growth curves. Measure the structure workload
separately and in a mixed study. At 500 atoms per structure, three binary64
positions require 120 MB across 10,000 structures before other data. Report
the size of the remaining fields and overhead separately.

Use real scientific examples for the correctness controls. Reuse validated
inputs and deterministic seeded populations for storage stress. Preserve
relationships and plausible payload sizes. Identify synthetic rows, vary
sharing and record how many distinct scientific objects are represented.
Repeating one identical payload a million times gives a misleading estimate.
Do not treat generated load data as new scientific evidence. Avoid requiring
one million actual lattice matches or calculator evaluations to test storage.

### Protocol and acceptance

- **Record conditions.** Capture commits, tool versions, hardware, memory,
  storage device and filesystem, fixture digest, seed, transaction and
  checkpoint settings. Separate input generation, calculation, serialization,
  commit and retrieval. Use fresh processes, comparable durability and the
  same ordered inputs. Record first access and repeated access separately.
- **Measure costs.** Report end-to-end wall time, write throughput, peak
  resident memory, closed file size, transient disk peak, bytes per
  occurrence and per unique recipe. Count files, bytes transferred and
  full objects decoded. For repeated queries report sample count, median
  and 95th percentile latency. Measure changes against the control including
  regressions.
- **Exercise decisions.** Time project open and summary, first and later
  pages, strain and orientation filters, cross-search grouping, a named
  lookup, one occurrence to built structure, a fixed shortlist, reverse
  lineage and full export. Compare results and cardinality with independent
  in-memory expectations. Measure cold process startup separately.
- **Check scaling.** Verify a small page can be retrieved without decoding
  every candidate. Reopen a project and build an unselected valid member
  without matching again. Validate all identities, edges and population
  counts. Audit representative arrays and boundary cases, including repeated
  ranks, partial results, failures and a non-Pareto choice.
- **Bound resource use.** Estimate free disk and memory needs from small
  runs before scaling. Record incomplete or infeasible scenarios explicitly.
  Local measurements cannot qualify a cluster filesystem. Record the site,
  transfer volume and collection pattern for any later authorized HPC trial.

**Exit decision.** Supply the reproducible workload descriptions, matched
layout comparisons, measurements for each scenario in the selected scope,
a correctness and failure report, proposed storage and response-time
budgets, and the recommended schema with trade-offs.
A layout that loses evidence, changes a selection or requires a full search
to load one candidate fails. Record any missing evidence before making a
scaling claim. Stop for design review before a production schema change.
The earlier 1–2 GB hypothesis concerned the million-occurrence stress case.
Propose budgets from measurements at the primary range.

### P01 evidence and review

The layout decision narrowed the original comparison. The scientific pilot
and scaling controls compare all three layouts. Only compressed blocks ran
all six revised candidate cases. The structure and recovery studies vary
encoding and checkpoint policy separately. There is no ranking of all
layouts for every workload.

| Evidence | Result |
| --- | --- |
| [Scientific pilot](project-storage-pilot.md) and [population chunks](project-storage-chunks.md) | All three replays preserved 514 occurrences and 12 detached builds each. Tests rejected corrupt evidence and checked rollback during name publication. |
| [Candidate access](project-storage-candidates.md) | 18 trials covered both endpoints, filters, grouping, reverse traversal, CSV projection export and full database rewrite. |
| [Parent verification](project-storage-decision.md#checking-the-parent-manifest) | A corruption test detected a rewritten manifest relative to a previously trusted digest. Fresh readers built ordinal 428 after close, decoding one candidate with matching disabled. |
| [Structures and calculator results](project-storage-structures.md) | Cu/Ni ASE EMT controls and 30 trials of 10,000 structures alone or linked to candidates preserved final states and available results. |
| [Local batch recovery](project-storage-recovery.md) | Nine 1,000-item trials covered three checkpoint policies, partial import, duplicate collection, selective restart and transfer volume. |

**Review outcome.** The [local budget comparison](project-storage-decision.md#proposed-local-qualification-budgets)
met the write, discovery, structure and recovery targets. The 300 ms
direct-build target was missed on a busy host. Cluster filesystems and integrated
production performance remain unqualified. The [recommended contract](project-storage-decision.md#review-outcome)
closes P01. The subsequent P02 decision adopted `calm.snapshot_project.v2`
for new projects and rejected incompatible files without migration.

## 3. Implementation acceptance criteria

### P02 — Persist a compact search and build from it

Implement the reviewed storage contract behind the existing optional project
boundary. Preserve [PM-T01, PM-T02 and PM-T08](project-management.md) and
the standalone scientific path. Version and validate all stored evidence.

- Save two searches with shared inputs. Reopen in a fresh process, load a
  selected occurrence, close the project, build it and compare the coupled
  correspondence, atom order, cell, registry and both contacts with the
  standalone result. Exercise an unselected member and an unbuildable one.
- Retain the scientific IDs, origins and ordering of every returned member.
  Keep admitted versus retained counts and truncation explicit. Prove shared
  evidence is stored once and a one-member fetch does not load the full list.
- Inject invalid inputs, corrupt references and commit failures. Verify no
  partial graph or name escapes. Opening an unknown schema leaves its original
  bytes intact. Geometry-only use requires no storage dependency.

**Implementation.** The [P02 report](project-storage-v2.md) records the
production format, fresh-process checks, qualification and limits. The
single-member operation stays internal by maintainer decision. Public
`project.load(name)` continues to load the complete named object.

### P03 — Record operations and protect history

Implement [permanent project scope and immutable names](project-redesign.md#s05--recording-access-and-lifecycle)
and [separate lineage and history views](project-redesign.md#s03--identity-and-relationships).
Keep recording internal, reject nested scopes and allow explicit read-only
opening alongside a single local writer.

- Create a geometry-only project. Generate, save, reopen and build an exact
  candidate without loading a calculator. Reject attaching a potential later,
  running a managed energy calculation or saving an energy-bearing result.
  Confirm standalone work remains independent of the open project.
- Create a separate single-potential project. Run and reopen a matching Cu/Ni
  ASE EMT calculation. Reject a conflicting potential at reopen, in a campaign
  case, during recording and in a saved result or dataset dependency. Check
  that rejected work leaves existing data intact and that read-only inspection
  requires no calculator initialization.
- Save the same object twice under one name. Confirm a different object under
  that name fails atomically. Save it under a distinct name and verify that
  all earlier consumers still resolve the original. Remove the prototype's
  object-name revisions. Keep descriptive labels and exact occurrence IDs.
- Run the same calculation standalone, explicitly saved and automatically
  recorded. Compare scientific results. Exercise each recording policy,
  exception exit and independent execution contexts. No duplicate attempt
  arises when a recorded result is named.
- Trace an interface upstream to the chosen search member and downstream to
  a relaxed structure with `project.lineage()`. Use `project.history()` on the
  same input to inspect a failed calculation and two successful attempts with
  identical outputs. Preserve all three events without inventing a structure
  for the failure. Verify both views after opening read-only. A standalone
  save with no recorded calls must have no fabricated attempts.
- Exercise multiple readers and competing writers in separate local processes.
  Verify consistent committed reads, no write from a read-only handle, a
  bounded conflict and recovery after a killed writer.

**Implemented and qualified.** The [project facade](../calm/project/snapshot_project.py)
opens new projects in `calm.snapshot_project.v3`. A project is permanently
geometry-only or bound to the potential supplied at creation. Reopening by
path adopts the stored declaration. Supplying a potential checks compatibility.
The [scope checks](../calm/project/scope.py) cover managed calculations,
campaign overrides and transitive scientific dependencies. Stored declarations
include checksums for supplied local model and parameter files. Provider aliases
carry the declared identity and options. CALM cannot attest to inaccessible
provider-managed weights from an alias alone.

- [Scope controls](../tests/unit/project/test_scope_p03.py) build an exact
  occurrence after closing a geometry-only project, reject attempts to add
  a calculator, exercise Cu/Ni EMT and reject conflicting results before
  publication. A fresh read-only process reopens energy evidence with
  calculator initialization disabled. Lightweight file fixtures cover changed
  weights, missing resources and a borrowed calculator loaded before a change.
- [Recording controls](../tests/unit/project/test_recording_p03.py) compare
  standalone, saved and recorded calculations, exercise all four internal
  policies, reject nesting, isolate threads and tasks and inject a failed
  publication during a scan. A second save of identical content under the
  same name succeeds. A conflict requires a new name. No name revisions exist.
- [Lineage and history](../calm/project/storage/history.py) expose scientific
  relationships and recorded attempts separately. Checks trace one exact
  member of a multi-member search, follow a build to its relaxed structure
  and distinguish a failure from two successes with the same output. Campaign
  history reads committed checkpoints with run times and reuse evidence.
  Explicit saves alone create no attempts.
- [Local process controls](../tests/unit/project/test_access_p03.py) exercise
  two simultaneous readers, a competing writer with a 30 ms test timeout and
  recovery after killing a writer, including uncommitted pages spilled to disk.
  The normal local wait is five seconds. A read-only handle cannot create a
  database, execute campaigns or acquire the campaign writer lock.

**Qualification in `calm-science`.** The combined project, API, documentation,
calculator and tutorial selection passed 403 tests. The surfaces, matching,
construction, refinement and energy selection passed 128 tests. The bounded
manuscript and example selection passed 17 tests. A subsequent 75-test
selection checked the final lineage cases, documentation and local recovery.
A final 67-test run covered P03, compact search retrieval, calculator
interoperability and missing local weights. These runs overlap. No tests were
skipped. A disposable copy of P02
(`76afe1d`) and the P03 checkout each rejected the other's database and
preserved every file byte for byte. No migration was added.

Comprehensive recording holds nested calls until the outer operation ends.
Only committed data survives interruption. Distributed writers, shared
cluster filesystems, provider downloads and long-running job recovery were
outside this qualification.

### P04 — Find, select and maintain a study

**Discovery implemented.** The [project guide](../docs/use/projects.md#find-a-saved-result)
walks from `project.summary()` through separate domain inventories to a named
result, an unnamed material and surface, and one exact retained occurrence.
The maintainer selected existing campaigns as studies and deferred independent
groups and tags. Study membership follows declared inputs, committed
checkpoints and their dependencies. The v3 format is unchanged.

[Discovery controls](../tests/unit/project/test_discovery_p04.py) cover
aliases, opposite terminations, shared candidate identities, campaign
isolation, visibility filters, optional DataFrames, stale pages and exact
detached loading in a fresh process. A separate LiF/Li₂O check browsed
ordinal 428 of 429, reading one retained membership chunk with zero candidate
decodes. Loading the selected non-Pareto member decoded one candidate and
reproduced the standalone build after close. This checks the selected page.
It does not establish large-project performance budgets.

**Scientific queries implemented.** The [query guide](../docs/use/projects.md#query-a-study)
covers chained filters, Boolean groups, units, limits, ordering, provenance
and explicit refresh. The [query controls](../tests/unit/project/test_queries_p04.py)
use three LiF/Li₂O searches. At supercell limits 10, 10 and 12 and mismatch
weights 1, 0 and 0.85, one identity has saved ranks 3, 17 and 8.
Its minimum rank qualifies for the top five. Restricting contributors to
scores above 0.52 leaves only rank 17, which fails. A reference loop checks
the filtered population. A separate fresh reader selects ordinals 428, 128
and 127 across membership chunks and builds the selected occurrence after close.

[Campaign controls](../tests/unit/project/test_campaign_queries_p04.py) check
repeated, completed and failed stages against history.
[Cu/Ni EMT controls](../tests/unit/project/test_comparisons_p04.py) check
raw totals, excess and separation energies, and distinct relaxation settings.
Comparison groups conservatively retain exact reference identities and areas.

**Named queries implemented.** [Persistence controls](../tests/unit/project/test_named_queries_p04.py)
check immutable names, aliases, scoped lineage, cross-project rejection,
version and parameter validation, stale pages and changed results after
adding a search. A read-only fresh process reopens a scoped query without
decoding a search, loads one occurrence and builds after close. The v3
binding index also protects query names, using a separate digest domain.
Saving a definition retains no matched population.

**Selection history implemented.** The [selection guide](../docs/use/projects.md#save-a-fixed-or-dynamic-selection)
uses `project.create_selection()` and `selection.refresh(name=...)` to
compare a copper shortlist with an updated watchlist after a Cu/Ni search.
[Selection controls](../tests/unit/project/test_selections_p04.py)
check fixed and dynamic membership across added searches, explicit refresh
and history, ordered duplicates, removed and moved positions, conflicts,
stale views and corrupted evidence. One Cu/Ni case grows from three to seven
occurrences. Both original snapshots and an earlier recorded build retain
their inputs. A LiF/Li₂O case captures 301 of 429 candidates and independently
reopens positions corresponding to search ordinals 428, 128, 127 and 128.

A dataset records the exact source selection before applying duplicate and
failure policies. Its export includes the membership and originating query
evidence. Reading earlier data does not evaluate a new population.

**Protected cleanup implemented.** [Cleanup controls](../tests/unit/project/test_cleanup_p04.py)
exercise read-only previews, new references between preview and confirmation,
immutable names, rollback, recorded inputs, shared blocks, checkpoints,
selection and dataset lineage, interrupted compaction and detached builds.
The [project guide](../docs/use/projects.md#review-and-reclaim-project-space)
demonstrates both steps on a temporary project.

A disposable LiF/Li₂O check retired the 429-occurrence index-20 search
while keeping an index-10 search of the same pair. The database decreased
from 2,195,456 to 286,720 bytes. All retained occurrence IDs in order and
the surviving upstream lineage matched the originals. In one local run,
preview took 0.80 s and confirmation including compaction took 0.036 s.
Preview checks every stored envelope. Allow for workload-dependent read
cost and temporary SQLite space during compaction.

### P05 — Preserve original ASE inputs

**Implemented.** [ASE controls](../tests/unit/bulk/test_ase_input_p05.py)
check detached Cu inputs and exports, tags, nested metadata, `FixAtoms`,
rotated and reordered LiF, a skewed cell with nonzero origin shift, periodic
replication, symmetry reduction and ordered Cu/Ni construction. Undefined
transfers require an explicit choice. [Project controls](../tests/unit/project/test_ase_roundtrip_p05.py)
cover saved inputs and slabs, EMT optimization, malformed arrays and mapping
evidence, and rejection of changed terminal properties before publication.

### P06 — Restore scientific characterization

**Implemented.** [Characterization controls](../tests/unit/test_characterization_p06.py)
cover analytical Cu cells, explicit masses, LiF, excess Li, both Li₂O cuts,
unequal periodic gaps, independent strain and cell checks, and relaxed Cu/Ni.
Saved query and selection checks include missing bulk references, construction
provenance and scalar filtering without geometry reconstruction.

Qualify the existing [structural calculations](../calm/structure/characterization.py)
against hand-counted compositions, analytical cell volumes and measured slab
geometry. Exercise stoichiometric LiF, a Li-rich test slab and opposite
Li₂O terminations. Check reservoir flags and both interface contacts. For
each new descriptor define a reproducible convention and independent fixture.
Verify object, collection, query and table values agree with units and
missing-value semantics.

### P07 — Retain results and export portable evidence

**Retention implemented.** [Counting calculator and file controls](../tests/unit/test_retention_p07.py)
compare all retention levels with independent ASE BFGS requests. Cover
missing and evicted values, per-handle and campaign defaults, calculation
overrides, fresh-process relocation, changed checksums, ownership, failed
publication and collision safety. The intrinsic scientific codecs retain
their original fingerprints. Project result envelopes carry additional evidence.

**Portable exports implemented.** [File controls](../tests/unit/test_exports_p07.py)
exercise explicit paths, zero-based atom mappings, ordered repeats, headless
plots, CSV pages, optional JSON and YAML companions, tracked history and
failure handling before and after publication.

**Manifest controls implemented.** [Selected and full manifests](../tests/unit/project/test_manifest_p07.py)
cover exact search and campaign context, missing execution evidence, software
and calculator differences, relocated and altered resources, opaque model
names, interrupted publication and checksums.

- A counting calculator must receive zero additional requests for persistence.
  Check available and missing energy, forces and stress, all three retention
  levels and the calculation-over-campaign-over-project hierarchy. Export an
  external trajectory. Move the closed project without it and verify summary,
  final-state queries and builds still work. Remap the file and detect an
  intentionally changed checksum.
- Export a plot, POSCAR and batch to explicit paths with tracking off and on.
  Verify no implicit duplicate file. With metadata enabled, verify a single
  batch companion by default and per-member JSON and YAML alternatives.
  Check mapping, order, collision handling and output paths.
- Verify a selected result manifest and a full project manifest against a
  matching environment, a changed calculator and a missing resource. Distinguish
  missing evidence from a verified match. Keep existing dataset membership,
  splits and export contracts intact.

### P08 — Run independently and recover safely

**Independent workers implemented.** The [local trial](../benchmarks/project_batch/worker.py)
repeated one Cu material 10,000 times with SQLite access forbidden. Preparation
took 0.089 s. Executing 100 jobs serially in one process took 3.29 s at
88.0 MiB peak RSS. The plan and archive used 70,652 bytes. The 100 files
used 1,570,475 bytes across 500 checkpoints averaging 3,133 bytes each.
[Separate controls](../tests/unit/test_batch_worker_p08.py) cover ordered Cu/Ni
builds, EMT energies, unconverged relaxation, trajectories, all three write
policies, interruption and integrity. These measurements exclude scheduling,
site storage latency and worker startup.

**Collection and recovery implemented.** [Recovery replay](../benchmarks/project_batch/recovery.py)
uses two Cu/Ni EMT relaxation controls to stage 800 successes and 40
unconverged results. It adds 60 synthetic failures and interrupts a job
of 100 items. Initial collection in reverse job order took 1.13 s and
reimport took 1.20 s with zero additions. Default restart selected exactly
100 items. One explicit retry left both attempts available. Peak RSS was
121.25 MiB and the final database used 2,711,552 bytes. This includes
typed graph validation and has a different payload from the P01 transport
trial. [Regression cases](../tests/unit/project/test_batch_collection_p08.py)
include missing inputs, dependency conflicts and rollback.

**Verified reuse implemented.** [Execution controls](../tests/unit/project/test_reuse_p08.py)
cover opt-in calculations and resumed stages, including redirected searches,
different runtime implementations, requested retention, missing or changed
trajectories, preserved seeds and original attempts. Only the built-in ASE
provider is eligible for calculator reuse. Unknown providers and wrapped
implementations cause recomputation.

- Prepare 100 independent jobs from 10,000 work items. Use deterministic
  inexpensive work for the scale test and separate small scientific controls.
  Workers must succeed without access to the database. Count one compact
  results file per job, excluding requested user exports and trajectories.
- Validate end-only, per-result and incremental timed/count checkpoints.
  Interrupt a write, recover all earlier committed items and measure bytes
  written per checkpoint. Recollect in a different order. An identical
  reimport adds zero duplicate results or attempts. A conflicting, foreign or
  partially written result must be identified without corrupting accepted data.
- In a distinct 1,000-item case, verify 800 completed, 100 interrupted,
  60 failed and 40 unconverged. The default restart selects exactly 100.
  Separately test missing inputs and blocked dependents. Explicitly retry a
  failed item and retain both attempts. Changing settings, model identity or
  input content must prevent silent reuse. Exercise opt-in individual reuse
  and verified campaign resume separately.

### P09 — Explore and select visually

**Implemented.** [Headless scientific controls](../tests/unit/test_plots_p09.py)
cover matching, structure, refinement, relaxation, energy, comparison and
provenance. They check units, ordered data, missing results, independent
energy groups, optional imports, PDF and PNG exports.

Linked views share exact ordered occurrences, including repeated positions.
The [interactive workflow](../docs/use/searches.md#select-exact-candidates-across-plots)
covers passive exploration, mouse input, fixed selection and an exact build.
The independent integer reference mask caught rounding at a sloping lasso
edge. The final implementation includes boundary points and passed both
sizes. Full selection and hover were measured before zooming.

| Synthetic observations | Draw 4,000 (s) | Select all (s) | 20 hovers (s) | Lasso and redraw (s) | Selected | Full PNG (s) | Peak MiB |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10,000 | 0.073 | 0.033 | 0.036 | 0.024 | 4,771 | 0.062 | 83.8 |
| 100,000 | 0.133 | 0.044 | 0.049 | 0.033 | 47,573 | 0.137 | 143.4 |

Run `python -m benchmarks.project_storage.plots 10000` and repeat with
`100000`. Each row is one local fresh Python 3.12 process on Agg. The
render time includes observation construction, excluding imports and
project I/O. Hover repeats one location. The lasso uses a partial viewport.
Peak RSS includes mask validation and the fresh full-population export.
These measurements characterize headless rendering only.

**Acceptance criteria.** Cover all plot families in S09 with scientific fixtures. Compare object and
module entry points, axes, labeled units, underlying points and headless file
output. Exercise missing optional dependencies and missing histories. Verify
point, rectangle and lasso selection against a full-resolution reference mask,
including coincident points and partial views. The selected table, saved
version and downstream builds must agree in order and identity. Measure large
population rendering and full export separately. Confirm that scientifically
different results remain in labeled groups.

### P10 — Expose the same workflows in scripts and the CLI

**Implemented.** The [console interface](../docs/use/projects.md#run-calm-from-a-shell)
uses the Python services for inspection, validation, export and job handling.
[Command checks](../tests/unit/project/test_cli_p10.py) cover success,
partial collection, explicit retries, changed resource identity, missing
projects and exact repeated positions. The local shell tutorial ran from a
freshly built wheel. Two simulated array tasks produced two verified imports.
The submission example passed Bash syntax checking. No scheduler was used.

**Acceptance criteria.** Check command help, exit codes, failure details, exported paths, result counts
and restart selections against Python operations. Cover summary, inspection,
validation, export, preparation, status, collection and recovery. Demonstrate a
local shell run and document equivalent user-controlled SLURM scripts.
Exercise collection when some workers failed. No scheduler installation or
live job submission is required for local checks.

### P11 — Qualify the integrated workflows

**Local evidence collected.** The [qualification report](project-redesign-qualification.md)
separates P01 matched replays from v3 public workflows and records the
remaining participant observations. The automated controls do not settle
the release decision.

**Acceptance criteria.** Repeat the P01 matrix with approved budgets. Report changes in time, memory,
storage and transferred bytes. Retain failed or incomplete cases in the report.
Use fresh processes and optional-dependency profiles to check standalone,
project, plotting and CLI installations.

Recheck canonical identities, ordering, selected correspondence and Pareto
scope against the scientific controls. Verify equal prescribed gaps, measured
periodic cell height, ordered contacts and explicit unequal-gap behavior.
Keep legacy vacuum builds as historical evidence. For energy comparisons
match geometry, settings, calculator, reference convention, convergence and
multiplicity. Two tutorials that use different settings establish workflow
coverage only.

Observe users completing the three reference workflows in the specification.
Record task success, elapsed time, errors, unnecessary steps and difficulty
locating outputs. Review unresolved scientific, safety-of-data and usability
issues before declaring readiness. This milestone provides evidence for a
separate release decision.

## 4. Existing regression anchors

Start with the affected subset at each milestone. Extend coverage using the
new acceptance cases. Preserve baseline fixtures and tolerances. Report
skips and unavailable backends separately.

| Concern | Existing starting points |
| --- | --- |
| Search, population and build | [Reduced B05](../tests/unit/interface/test_m02d_reduced_b05.py), [candidate retention](../tests/unit/interface/test_candidate_retention_m02c2.py), [construction](../tests/unit/interface/test_interface_construction_m03a.py), [identity](../tests/unit/interface/test_interface_identity_m03b.py) |
| Materials, surfaces and calculators | [Material snapshots](../tests/unit/bulk/test_material_snapshot.py), [surface snapshots](../tests/unit/slab/test_surface_snapshot.py), [calculator interoperability](../tests/unit/calculators/test_standalone_calculator_interoperability.py) |
| Relaxation and reference evidence | [Relaxation](../tests/unit/interface/test_standalone_relaxation_energy_m05b.py), [strained bulk](../tests/unit/interface/test_standalone_strained_bulk_excess_m05c.py), [surface work](../tests/unit/interface/test_standalone_surface_work_m05c.py), [manual references](../tests/unit/interface/test_standalone_manual_references_m05c.py) |
| Storage and recovery | [Store](../tests/unit/project/test_snapshot_storage_m06a.py), [fresh-process retrieval](../tests/unit/project/test_snapshot_project_m06c2.py), [campaign execution](../tests/unit/project/test_campaign_execution_qualification_m07a2.py) |
| Dataset and public boundaries | [Dataset export](../tests/unit/project/test_snapshot_dataset_export_m07b3.py), [learning samples](../tests/unit/project/test_snapshot_learning_m07b2a.py), [public API](../tests/architecture/test_snapshot_public_api_m08a.py) |

The [environment validator](../environments/validate_environment.py)
previously failed on the missing `summary()` method. Its P04 project smoke
test checks a new project's summary, closes it and verifies the same summary
and empty material inventory after read-only reopen.

## 5. Decision coverage

These numbers refer to the design discussion. The specification contains the
requirements in full. Later choices refine the original artifact, scheduler
and retention questions.

| Discussion | Decisions | Specification | Verification |
| --- | --- | --- | --- |
| Initial geometry clarification | Periodic bicrystal and equal initial gaps | S01 | P02, P11 |
| 1–4 | Reusable queries, dependency visibility, transformations and occurrences | S03, S06 | P02–P04 |
| 5–9 | Scoped recording, lazy collections, one project, composable filters | S04–S06 | P02–P04 |
| 10–16 | All plot families, Matplotlib, interactive selection, adaptive rendering, versions and compatible groups | S06, S07, S09 | P04, P09 |
| 17–18 | Characterization and two manifest scopes | S08, S11 | P06, P07 |
| 19–22 | Explicit files, optional tracking and companion metadata, consolidated batches | S11 | P07 |
| 23–26 | Checkpoints, independent jobs, external scheduler and selective restart | S12 | P08, P10 |
| 27–31 | Navigation, no legacy compatibility, ASE preservation, context and CLI | Section 1, S02, S05, S06, S12 | P03–P05, P10 |
| 32–35 | Database first, query scope, contextual ranking and verified reuse | S03, S04, S06, S10 | P01–P04, P08 |
| 36–38 | Protected cleanup, immutable names and descriptive labels | S03, S05 | P03, P04 |
| 39–43 and follow-up | Compressed blocks, three scenarios at 10,000–100,000 occurrences, optional million-occurrence stress tests, measured budgets and 10,000 structures at 500 atoms | S04, section 6 | P01, P11 |
| 44–48 | Available final evidence, retention overrides, external trajectories, relocation and one writer | S05, S10, S11 | P03, P07 |
| 49 | Specification and roadmap first | Both proposals | P01 complete |
