# CALM project redesign roadmap

- **Status** — P01–P10 complete; P11 has local evidence only. Release is no-go pending the audit tasks in §6.
- **Target** — [Project redesign specification](project-redesign.md)
- **Starting point** — `develop/v1.1` at `fc46916`, with `v1.0.0` at `682e096` as the scientific baseline

Start with the cost of keeping a search usable. Demonstrate that someone can
find and build an exact candidate from a large saved population before adopting
a schema. Preserve the ability to do every scientific calculation without a
database throughout the work.

[P11 qualification](project-redesign-qualification.md) records local results and external evidence gaps. The
[earlier M00–M09 plan](implementation-roadmap.md) retains its own numbering
and completion criteria. The [scientific correctness track](#6-scientific-correctness-follow-through-c01c07)
is the ordered release-readiness checklist, with acceptance criteria, reviewers and skills for each task. See the [decision map](#5-decision-coverage) for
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

## 6. Scientific correctness follow-through (C01–C07)

**Current decision: no-go.** P01–P10 remain complete. Release qualification
requires evidence beyond the local P11 checks.

On 17 December 2026, two audits examined `develop/v1.1` at
`e1cf81bc2d1ea6ee949e86d262540c246d44d4a2`. They used `v1.0.0` for comparison
and independent calculations to check scientific correctness. The first audit
found coordinate errors at slab boundaries, demonstrated that cuts could split
synthetic carbonate groups, and identified defects that escaped the tests.
The release-readiness audit found gaps in calculator compatibility checks,
project path isolation, recovery reporting and package qualification.

The checklist below tracks the fixes and remaining verification. It retains
the original C01–C05 IDs and expands C06 into track D and C07 into track E.
Keep P11 and other historical evidence intact.

**Owner scope after cc44723.** The owner reports no existing users and
accepts breaking changes from v1.0.0. Maintain the scientific comparator.
Release approval, numbering and provisional store decisions remain on hold.
No migration, backport, notice or publication is authorized. Continue
diagnosis of caller-declared bonds on a chosen cut one task at a time.
The owner approved `surface.diagnose_molecular_cut(...)` under MOL10 and
redistributable, independently verified public controls. Keep geometric
generation unchanged. Do not distribute private inputs.
Molecular cleavage, automatic bond assignment, repair and suggestions
are future work.

### Execution rules

1. Once implementation is authorized, use one local development branch. Start with
   A01, A03 and A04 in that order; do not let the separate v1.0.0 disposition
   (A02) hold up current-branch fixes. Then take the next unblocked task in
   document order. A dash means no dependency beyond establishing the branch
   baseline; ranges refer to all tasks in the named track or interval; C01a–C05h in E01 means every task in track C.
2. The lead is the only writer and integrator. Use `$calm-milestone` for **every**
   task, plus the skills listed for the task. The named profiles are installed
   CALM reviewer roles, not new agents to create. They review read-only with
   narrow, distinct questions; the lead runs tests. Use GPT-6.3 Astra and follow
   `AGENTS.md` (including its maximum of three concurrent reviewers and
   model-availability rule). Review after implementation, not in place of it.
3. Before touching production code, record the precise expected behavior and a
   failing baseline regression for a confirmed defect. For decision/evidence
   tasks, record the unresolved question or measurement baseline instead. Use
   independent expectations where science or identity is involved. Put relevant
   experiments in disposable projects; never run destructive checks on user data.
4. After each task, give the named reviewers the diff, exact commands and
   outcomes. Resolve findings; rerun targeted checks and materially affected
   tests on the final diff. Review work/allocations for changed paths and measure
   time/RSS against matched baseline fixtures on scaling-sensitive work. If
   no meaningful performance change is expected, record why. Do not waive
   unexpected skips, lower thresholds, or substitute a smoke test for a gate.
5. Check off a task only with a short evidence entry: exact test IDs/commands,
   before/after results, reviewer dispositions, skips or unverified scope, and
   implementation commit (or decision/evidence reference). Use one reviewed
   commit per task. Pause only dependent work when a decision or environment is
   blocked; mark it explicitly and continue eligible tasks. No merge, push, tag,
   deployment or release is authorized by this checklist.

### Local evidence key

Each evidence entry belongs to the implementation commit identified by its
unique task prefix. Use `git log -1 --format=%H --grep='^A01:'` with the
corresponding ID. Commands use the existing calm-science Python on macOS
arm64, Python 3.12, with `SPGLIB_OLD_ERROR_HANDLING=False`. Pytest counts
are per invocation and overlap. These checks do not certify matrix cells.

### A. Release blockers and containment

- [x] **A01 · Isolate project database paths.** Depends on: —. Use one literal-path contract for create and reopen. Two distinct legal project names must create independent databases; names the application cannot represent must fail before creating anything. Check ordinary, Unicode and reserved-character paths, both reopen modes and the existing integrity checks.
  **Review:** `calm_storage`, `calm_quality`. **Skills:** `$calm-storage`, `$calm-quality`.
  **Evidence** — Three of five initial path cases failed. Storage review found file aliasing, confirmed by two additional failing controls. Quality accepted the isolation oracle. Both modes now use an encoded SQLite URI and refuse linked database files before opening. Only path-length work and file metadata checks are added per open. `python -m pytest -q --tb=short tests/unit/project/test_{project_paths,snapshot_storage_m06a,snapshot_project_m06c2,cleanup_p04}.py` passed 34, zero failures or skips. Ruff passed. Windows unverified.
- [x] **A02 · Decide how to protect v1.0.0 users.** Depends on: A01. Record affected released versions, a safe temporary mitigation, criteria for a maintenance patch versus a notice, and how to check data ownership before moving anything. Consider the shared path, occupancy, coordinate and near-zero screening findings. Do not edit existing projects, publish advice or start a second branch under this task.
  **Review:** `calm_storage`, `calm_ux`. **Skills:** `$calm-storage`, `$calm-ux`.
  **Owner disposition** — No existing users reported. No v1 maintenance action or publication in this work. Preserve the earlier risk findings and safeguards below. `git tag --list` identified only v1.0.0 locally. `git rev-parse 'v1.0.0^{commit}'` yielded `682e096`. Against this source the release audit's disposable path, occupancy and area probes repeated successfully. Two projects with a shared prefix before `?` put both Cu and Ni in one sibling file. Li occupancies 1 and .5 gave the same bulk UID. Exact matches numbered 0 at a limit of 1e−17 and 2 at 1e−15. The first audit also confirms two affected helper paths on the tag. Public distribution has not been independently checked.
  - Prefer a tested maintenance patch if v1 remains in use or is still distributed. The shared file can silently mix study provenance. Include a literal-path regression and an occupancy guard. Independently qualify corrected coordinates and screening against v1 controls before backporting. A notice alone may suffice if retirement and lack of active use are confirmed. An owner-approved interim warning is appropriate if an affected release remains available while a patch is evaluated.
  - For new work, use separate empty directories with plain alphanumeric paths without `?` anywhere in the resolved path. Verify `<project>/calm.sqlite` after the first write and close. Require fully occupied, explicitly ordered inputs. Check signed site displacements near a wrapping seam, use centered placement, inspect actual normal gaps and verify extreme near-zero strain exclusions independently. Preserve original inputs and settings.
  - For suspected overlap, stop all writers. Preserve every candidate directory, sibling file sharing that prefix, journals and sidecars together in a consistent backup with hashes and original locations. Keep that backup untouched. Inspect a separate disposable copy with the originals inaccessible. Identify the original build by commit or artifact provenance, since both revisions report 1.0.0. Verify the copied database exists and inspect it read-only, without reopening suspect paths through CALM. Opening may create a file or replay a journal. Compare the intended project paths, inputs, species, cells, identifiers, timestamps, run logs and exports against each recorded study. File names and SQLite integrity alone cannot establish ownership. If records are mixed or attribution is uncertain, leave all originals in place, consult the owners and rebuild separately from verified inputs. Never guess, rename over another file or open a v1 project for migration.
  - Storage and UX review clarified copy isolation, build identification and path checks. All three disposable probes exited 0. No software or performance change. Revisit if evidence of active v1 use emerges.
- [x] **A03 · Require matching calculator resource evidence.** Depends on: —. Use the analytic E=pV provider and two resource contents under the same calculator spec. Matched pairs reproduce their known excess; crossed pairs and unverifiable mutable-resource records fail before derivation or reuse. Managed-project rejection still works. Record resource-read cost and the policy for genuinely resource-free calculators.
  **Review:** `calm_science`, `calm_storage`. **Skills:** `$calm-science`, `$calm-storage`.
  **Evidence** — E=pV initially gave four failures in five public controls. Science and storage identified two more failing cases (file-valued ASE declaration and missing relative model digest with auxiliary file). Both accepted the corrections. Seven focused controls now pass, including offline ±cross checks and fixed-project rejection. Matched strained excess −.0024/−.0048 and separation +.102/+.204 eV/Å². `python -m pytest -q --tb=short tests/unit/interface/test_{resource_evidence,standalone_strained_bulk_excess_m05c,standalone_surface_work_m05c,standalone_manual_references_m05c,standalone_strain_partition_m05a1,standalone_relaxation_energy_m05b}.py tests/unit/project/test_{scope_p03,reuse_p08,snapshot_codecs_m06b3c}.py` passed 76, zero failures or skips. Ruff passed. For 8 MiB of zeros, median of nine warm resource hashes was 4.49 ms before and 4.40 ms after, ~2.94 μs per offline comparison. ASE EMT/LJ/Morse are resource-free. External providers require explicit file evidence as described in supported scope. Stable files assumed during execution. Live providers unverified.
  Wider campaign coverage exposed five UID-only manual declaration replay failures. Science and storage reviewed the correction to replay declarations while requiring full target evidence at derivation. The same isolated A03 selection plus `tests/unit/project/test_campaign_declarations_m07a1.py -k 'not campaign_declarations or managed_manual'` passed 82 with 37 deselected, no failures or skips. The final resource file alone passed eight, including UID-only rejection.
- [x] **A04 · Report case completion from durable stages.** Depends on: —. Use three ordered cases. After a handled interrupt and after abrupt process exit at a controlled checkpoint, only the committed case is complete. Case objects, rows, reports, CLI and exports agree; resume reuses exactly the committed case and completes the others once. Missing stages have a distinct unfinished state.
  **Review:** `calm_storage`, `calm_quality`. **Skills:** `$calm-storage`, `$calm-quality`.
  **Evidence** — Both three-case interruption tests initially reported false success. Storage and quality review prompted ordered CLI pagination, explicit skipped-stage checkpoints, a partial-build check and exact observed resume settings [2, 3]. Both reviewers accepted the corrections. `python -m pytest -q --tb=short tests/unit/project/test_{campaign_interruption,campaign_declarations_m07a1,campaign_execution_qualification_m07a2,campaign_dataset_m07b4,cli_p10,reuse_p08}.py` passed 78 after fixing five manual replay failures in A03. `python -m pytest -q --tb=short tests/architecture/test_package_root_ownership.py tests/test_public_api_contract.py` passed eight. No failures or skips on final runs. Ruff and public API checks passed. `calm inspect PROJECT campaigns --campaign NAME` reads latest statuses without decoding scientific results. Five local trials on 202 cases gave a median 9.48 ms for 200 rows and .74 ms for the last two. No distributed recovery claim.
- [x] **A05 · Reject nested project creation.** Depends on: A01. Reject creation inside a recognized project before any child write; a valid sibling still works and the parent reopens read/write with unchanged history.
  **Review:** `calm_storage`, `calm_architecture`. **Skills:** `$calm-storage`, `$calm-architecture`.
  **Evidence** — Direct and deeper nested creation both succeeded incorrectly before the guard. `python -m pytest -q --tb=short tests/unit/project/test_{project_paths,snapshot_project_m06c2,scope_p03}.py tests/architecture/test_{public_internal_boundary_guardrails,import_guard}.py` passed 27, no failures or skips. Byte-identical parent, unchanged history, both reopen modes and independent sibling verified. Ruff passed. Storage and architecture accepted reusing the output guard before creating directories, with one marker lookup per ancestor on creation. Any ancestor containing a `calm.sqlite` file is reserved. No existing project is moved.
- [x] **A06 · Handle an incomplete multi-file export.** Depends on: A01. Check interrupted POSCAR/metadata publication with disposable files. Partial output is detectable, is never recorded as complete, and has a documented safe retry that does not overwrite unrelated files. Choose and document the publication contract before changing layout; do not promise crash atomicity without proof.
  **Review:** `calm_storage`, `calm_ux`. **Skills:** `$calm-storage`, `$calm-ux`.
  **Evidence** — In the interrupted batch, the shared companion appeared before member two. Storage review also reproduced a handled interrupt leaving one file behind. Data files now precede companions, and inode-checked rollback covers the in-flight link. UX review added identity and history checks for recovery. `python -m pytest -q --tb=short tests/unit/test_{export_recovery,exports_p07,batch_worker_p08}.py tests/unit/project/test_{manifest_p07,batch_collection_p08,cli_p10}.py` passed 55, zero failures or skips. Ruff passed. Two linear link passes, no additional data reads. The layout is unchanged. Sudden death can leave partial files without a success record. Retry in a fresh directory after verifying inputs. No crash atomicity or remote filesystem claim.

### B. Scientific result contracts

- [x] **B01 · Validate single-point properties.** Depends on: —. Requested energy is finite and scalar, forces finite N×3, and stress finite with documented shapes and ASE ordering. Negative controls cover missing, nonfinite and malformed values; energy-only providers still work when only energy is requested. Confirm analytic force and all stress components.
  **Review:** `calm_science`, `calm_quality`. **Skills:** `$calm-science`, `$calm-quality`.
  **Evidence** — The initial property suite failed 10 of 15 cases. Science review exposed two more failures, including int8 shear +100 returned as −28. Quality review added missing-energy coverage. All 17 focused checks now pass, including fixed-site invalid forces, nine force components and all six stress derivatives within 1e−8. `python -m pytest -q --tb=short tests/unit/calculators/test_{single_point_properties,standalone_calculator_interoperability}.py tests/unit/bulk/test_material_snapshot.py tests/unit/project/test_recording_p03.py` passed 67, zero failures or skips. Ruff passed. Validation adds a linear finite-value scan and no calculator calls. Retains energy-only use. External providers untested.
- [x] **B02 · Make reference totals mean the same thing.** Depends on: A03. Manual and computed evidence expose the same reference-cell total; target contribution and multiplicity are distinct. Analytic two-contact excess stays correct. Review field/version compatibility and test persisted/read-back evidence before changing public field semantics.
  **Review:** `calm_science`, `calm_architecture`. **Skills:** `$calm-science`, `$calm-architecture`.
  **Evidence** — Two controls failed before the fix (−2.5 instead of −1.25 eV per cell and a doubled replay total). Both origins now agree for one reference versus two target units per side and 30 Å² across two contacts. Science accepted the normalization. Architecture recommended a maintained historical replay check, added alongside a disposable pre-fix v3 project check. Inconsistent totals fail on read without rewriting the database. No schema change, two scalar comparisons during existing validation. `python -m pytest -q --tb=short tests/unit/interface/test_{reference_totals,standalone_manual_references_m05c,standalone_strained_bulk_excess_m05c,thermodynamic_scalar_contract}.py tests/unit/project/test_snapshot_codecs_m06b3b.py tests/unit/project/test_campaign_declarations_m07a1.py -k 'not campaign_declarations or managed_manual'` passed 39, 37 deselected, zero failures or skips. Ruff passed.
- [x] **B03 · Reject internally inconsistent reference records.** Depends on: B02. Reject inconsistent totals, per-formula energy, formula units, area, species or contact multiplicity at derivation, including externally constructed records. Preserve independent correctly matched analytic controls.
  **Review:** `calm_science`, `calm_quality`. **Skills:** `$calm-science`, `$calm-quality`.
  **Evidence** — 18 failures in 29 initial derivation controls. Science caught a self-consistent displaced motif and quality caught contradictory manual surface composition. Both additional controls failed before corrections. Both origins now check source geometry, totals, counts, area and two-contact evidence before subtraction. `python -m pytest -q --tb=short tests/unit/interface/test_{resource_evidence,reference_totals,standalone_surface_work_m05c,standalone_manual_references_m05c,standalone_strained_bulk_excess_m05c,thermodynamic_scalar_contract}.py tests/unit/project/test_snapshot_codecs_m06b3b.py tests/unit/project/test_campaign_declarations_m07a1.py -k 'not campaign_declarations or managed_manual'` passed 77, 37 deselected, zero failures/skips. Ruff passed. LJ fixture medians (5 × 20 derivations) calculated 1.28 → 1.09 ms and manual 0.79 → 1.22 ms with identical excess, peak process RSS 104.4 → 96.0 MiB. Manual derivation now checks typed geometries. This checks consistency, not independent correctness of supplied energies.
- [x] **B04 · Define calculator cache ownership.** Depends on: B01. Use a synthetic tag-dependent provider to distinguish stale cache from a fresh evaluation. Audit each supported entry point for borrowed-instance state; require tested invalidation/isolation or document a restrictive provider contract and reject unsupported reuse. Do not claim a real-provider bug from the synthetic probe.
  **Review:** `calm_science`, `calm_architecture`. **Skills:** `$calm-science`, `$calm-architecture`.
  **Evidence** — 5 initial failures. Synthetic tag sum 6 instead of 31 eV and preloaded caches now agree with fresh calculations. Science and architecture identified snapshot loss in registry search and science found a stale nested SumCalculator. Both additional failures now pass. All ASE attachments (single point, optimization, energy, references, relaxation, both refinements and legacy runner) clear per-structure cache before use, linear in combination members, retaining same-structure results. One provider call per structure in tag tests. Snapshots rejected unchanged. Providers must honor invalidation internally. No live-provider claim. `python -m pytest -q --tb=short tests/unit/calculators tests/unit/bulk/test_standalone_bulk_optimization_m04b.py tests/unit/interface/test_standalone_*m05*.py tests/unit/interface/test_{reference_totals,resource_evidence}.py tests/test_calculator_identity.py tests/test_interface_energy_hardening.py tests/public/test_energy_public_contract.py tests/test_interfacial_energy_kernel.py tests/architecture/test_interface_energy_conversion_ownership.py` passed 176, zero failures/skips. Ruff passed.
- [x] **B04b · Guard cache-aware registry evaluation.** Depends on: B04. Retain single resolution and per-sample area checks. Require one prepared attachment before the evaluation and invalidation on failure.
  **Review:** `calm_science`, `calm_architecture`. **Skills:** `$calm-science`, `$calm-architecture`.
  **Evidence** — One obsolete assignment check failed. Science confirmed the sample energy and cache contract. Architecture requested counting nested calls too. Test only, linear AST scan. `python -m pytest -q --tb=short tests/repository/test_registry_evaluator_preparation_contract.py tests/unit/calculators/test_calculator_cache.py tests/unit/interface/test_{registry_search_reproducibility_contract,standalone_registry_search_m05a2}.py` passed 25 with zero failures/skips. Ruff passed.

### C. Molecular crystals, cell geometry and crystallographic tests

- [x] **C01a · Create an independent synthetic carbonate fixture.** Depends on: —. Use an explicit labeled C–O image-edge oracle, intact and broken cuts, shifted lateral images, repeated slabs, and POSCAR replay. Check formula units, both faces and vacuum; do not bake current broken behavior into expected results as desired behavior.
  **Review:** `calm_science`, `calm_quality`. **Skills:** `$calm-science`, `$calm-quality`.
  **Evidence** — Synthetic P1 geometry baseline and maintained public checks agree across 30 cuts and POSCAR replays, including negative and wrapped input. Signed vectors predict 2, 3, 3, 3, 1 surviving edges for one repeat and 8, 9, 9, 9, 7 for three. Science and quality accepted independent site and image matching, bounded at 72 atoms in 2×2 tiles. No production cost or molecule-preservation claim. `python -m pytest -q --tb=short tests/slab/test_{carbonate_images,motif_preservation,decorated_termination_integration,negative_miller_semantics}.py tests/unit/slab/test_{surface_snapshot,decorated_termination_identity}.py tests/unit/test_exports_p07.py` passed 56, zero failures/skips. Ruff passed.
- [x] **C01b · Verify real carbonate fixtures and redistribution.** Depends on: C01a. On authorized local files reproduce hexagonal (100), shifts 0/1 (2/3 O per C), and monoclinic (010), shift 3 (1 O per C), at one repeat and 5 Å vacuum per side. These are verified cuts, not an identification of the original reported cut. For a distributable regression, independently check occupancies, cut settings/counts and permission for [COD 2310703, revision 303130](https://www.crystallography.net/cod/2310703.html) or another cleared fixture; credit Zemann if used. Never commit the private CIFs.
  **Review:** `calm_science`, `calm_quality`. **Skills:** `$calm-science`, `$calm-quality`.
  **Initial evidence** — Verified the [public COD record and CC0 dedication](https://www.crystallography.net/cod/2310703.html) and revision 303130 CIF (SHA-256 `814eee6458acaa46d82ec1627795e98fa571786ca24cf3055b34fe88e15ccbea`). Credited J. Zemann, Acta Cryst. 10 (1957), 664–666. Four fully occupied sites expand to 24 atoms. (010) shift 3 retains one axial 1.28 Å bond per carbon, excluding two 1.27073 Å images. Removed only ASE Spacegroup for this geometry check pending C03b. Science accepted the derivation and quality requested the added outer Li height check. Bounded at 24 atoms, test only. `python -m pytest -q --tb=short tests/slab/test_{zemann_carbonate,carbonate_images}.py` passed 7, no failures/skips. Ruff passed.
  **Verification (C01b-check)** — With the authorized inputs now available, `python carbonate_check.py C01b` (local only) reproduced all three specified counts, with lateral images alone and with normal images included. Both POSCAR reimports and source slabs passed site permutation, ordered face, composition and per-side padding checks. Input hashes unchanged. Science and quality accepted the bounded cut checks and reserved exact edge identity for C02b. Same public pytest command as above passed 24, zero failures/skips. Evidence only.
- [x] **C03a · Reject unsupported partial or mixed occupancy.** Depends on: —. Preserve enough ASE occupancy/site-kind evidence to reject unsupported partial/disordered input before identity, slab construction or reference evaluation. Ordered controls pass; decorated examples must not collapse distinct occupancies into identical ordered inputs. Do not infer an ordered model or round occupancy.
  **Review:** `calm_science`, `calm_quality`. **Skills:** `$calm-science`, `$calm-quality`.
  **Evidence** — Full and half Li occupancy initially produced the same material ID with unrelated Spacegroup metadata removed. Initial negatives failed 16 of 17. Science accepted exact single-species checks before identity and standardization. Quality requested an unused partial row control, added. Checks are linear in sites and occupancy rows. Removed upstream evidence cannot be recovered. `python -m pytest -q --tb=short tests/unit/bulk tests/slab/test_{zemann_carbonate,carbonate_images}.py tests/unit/project/test_snapshot_codecs_m06b3b.py tests/unit/interface/test_reference_totals.py` passed 125 with no failures or skips. Ruff passed. Raw ordered Spacegroup handling follows in C03b.
- [x] **C03b · Normalize recognized ASE symmetry metadata.** Depends on: C03a. Accept fully occupied raw ASE-loaded CIFs, including both authorized local carbonate files, while preserving species order, positions, cell, PBC and supported metadata. Unrelated malformed metadata and partial/disordered inputs still fail; no blanket stringification.
  **Review:** `calm_science`, `calm_architecture`. **Skills:** `$calm-science`, `$calm-architecture`.
  **Initial evidence** — Four failures in 22 initial tests. Science accepted raw ordered P1 and Zemann CIF preservation. Architecture identified a JSON policy collision and invalid kinds without occupancies. Both reproduced and corrected using a dedicated schema and integer kind checks. Full public COD file now reproduces the 12 Å cell at shift 3 without stripping metadata. Normalization work is proportional to symmetry operations, with no extra atom array copy. `python -m pytest -q --tb=short tests/unit/bulk tests/slab/test_{zemann_carbonate,carbonate_images}.py tests/unit/project/test_snapshot_codecs_m06b3b.py tests/unit/interface/test_reference_totals.py` passed 130, zero failures/skips. Ruff passed.
  **Verification (C03b-check)** — `python carbonate_check.py C03b` (local only) passed both raw ASE controls against independent reads, including every site array, PBC, cell, full occupancies, explicit symmetry operations and unchanged caller data. Scientific identity and values survived read-only project reopen. Input hashes unchanged. Science accepted. Removed unused geometry work per architecture review. `python -m pytest -q --tb=short tests/unit/bulk/test_cif_occupancy.py tests/slab/test_zemann_carbonate.py` passed 25, zero failures/skips. Evidence only.
- [x] **C04a · Preserve geometry at the periodic wrapping seam.** Depends on: —. At fractions .999995, .99998 and .000005 check signed vectors modulo lattice shifts in orthogonal and skew cells. Assert wrapping, not clipping, within a documented tolerance; projected images must not become extra sites.
  **Review:** `calm_science`, `calm_quality`. **Skills:** `$calm-science`, `$calm-quality`.
  **Evidence** — 5 of 9 seam controls failed initially. Modulo wrapping restores all three 1.28 Å bonds at x=.999995, .99998 and .000005. Quality accepted signed orthogonal/skew controls. Science flagged identity drift, reproduced as two golden failures when removing rounding. Retaining 12 fractional decimals before modulo preserved both baselines, removing a solve and clipping. `python -m pytest -q --tb=short tests/test_oriented_slab_helpers.py tests/slab tests/unit/slab tests/unit/interface/test_interface_construction_invariants.py` passed 245, zero failures/skips. Ruff passed.
- [x] **C04b · Preserve uncentered slab geometry when adding vacuum.** Depends on: C04a. Check the previously failing signed +1.2 Å separation, physical span and requested per-side padding; reject impossible placement explicitly. Centered public controls and metadata agree and stay unchanged.
  **Review:** `calm_science`, `calm_quality`. **Skills:** `$calm-science`, `$calm-quality`.
  **Evidence** — Three baseline failures including +1.2 → −3.8 Å. After unwrapping, an interval that cannot fit translates rigidly to 1.9 and 3.1 Å. A fixed origin that cannot fit fails explicitly. Science and quality found an old-boundary crossing reporting 8.8 Å instead of 1.2 Å. Reproduced and fixed by measuring the actual interval, avoiding a modulo allocation. Centered controls retain the documented wrapped span and physical padding, including 10⁻⁶ Å. `python -m pytest -q --tb=short tests/test_oriented_slab_helpers.py tests/slab tests/unit/slab tests/unit/interface/test_interface_construction_invariants.py` passed 253, zero failures/skips. Ruff passed.
- [x] **C02a · Validate explicit molecular group topology.** Depends on: C01a, C04a. Represent stable site IDs and directed periodic image edges. Verify consistent finite groups, reject contradictory image cycles and distinguish percolating networks. No automatic chemistry guesses or geometry edits; runtime scales with group vertices and edges.
  **Review:** `calm_science`, `calm_performance`. **Skills:** `$calm-science`, `$calm-performance`.
  **Evidence** — New internal capability, no prior validator or public API. Science accepted finite image equations and explicit network declarations. Performance verified iterative O(sites + edges) traversal for ordinary IDs and shifts. `python -m pytest -q --tb=short tests/slab/test_{group_topology,carbonate_images,zemann_carbonate}.py tests/architecture/test_{structure_and_utility_ownership,import_layout}.py` passed 30, zero failures/skips. Ruff passed. Single-threaded fresh processes, hash seed 0, three runs each, chain i→i+1 with (0,1,−1) and exact endpoint. At 1k/10k/50k sites median setup 1.91/19.49/98.72 ms, validation 1.08 (1.03–1.19)/6.97 (6.89–7.32)/43.61 (43.59–45.63) ms, median process peak 14.61/20.23/50.25 MiB including imports and inputs. Sparse chains only.
- [x] **C02b · Report severed molecular edges on actual cuts.** Depends on: C02a, C01b, C03b, C04b. Report exact broken edges and the affected faces using the verified fixtures. Intake-to-export positions and stoichiometry do not change. Intact and lateral-image controls remain intact; no bonds restored across normal vacuum. No default strict rejection or automatic repair.
  **Review:** `calm_science`, `calm_ux`. **Skills:** `$calm-science`, `$calm-ux`.
  **Initial evidence** — Internal opt-in report on generated surfaces, with caller-verified primitive site IDs. Eight cases failed before implementation. Synthetic shifts 0/4 report 1/2 edges and opposite faces, other shifts none, across one/three repeats and zero, tiny and 5 Å padding. Public Zemann (010) reports four directed losses. Science requested signed ligand checks. UX found an exhausted iterator could return a false intact result, reproduced in six cases and corrected, with endpoint indices now verified through POSCAR permutation. Linear in slab atoms plus repeated edges, no default path cost. `python -m pytest -q --tb=short tests/slab/test_{group_topology,carbonate_images,zemann_carbonate}.py tests/architecture/test_{structure_and_utility_ownership,import_layout}.py tests/unit/test_exports_p07.py tests/unit/slab/test_surface_snapshot.py` passed 69, zero failures/skips. Ruff passed. No public binding for molecular declarations has been approved.
  **Verification (C02b-check)** — `python carbonate_check.py C02b` (local only) checked 2/0/4 severed edges in C01b order. Independent Cartesian projection of each verified primitive C–O vector, allowing lateral images only, agreed on both endpoints, directed image and faces before and after undoing POSCAR order. Input hashes unchanged. Science and UX accepted these bounded checks of the internal diagnostic. `python -m pytest -q --tb=short tests/slab/test_{group_topology,carbonate_images,zemann_carbonate}.py tests/unit/test_exports_p07.py` passed 43, zero failures/skips. Evidence only.

- [x] **C02c · Specify molecular graph and fixture qualification.** Depends on: C02b. Define the algorithm checks and individually reviewable candidate controls below. This is a roadmap assignment. The proposed M tasks require separate implementation authorization. Keep existing C01–C05 gates, scientific defaults and public names unchanged.
  **Review:** `calm_science`, `calm_quality`. **Skills:** `$calm-science`, `$calm-quality`.
  **Evidence** — Catalog metadata reviewed, no new CIFs acquired. Internal synthetic shift 0 gave 1/1/2/2 directed records in `python edge_counts.py`, confirming the need for MOL02 before treating declarations as unique physical bonds. Science clarified long bonds and network rejection. Quality requested explicit counts and bounded oracles. `python -m pytest -q --tb=short tests/slab/test_{group_topology,carbonate_images,zemann_carbonate}.py tests/unit/bulk/test_cif_occupancy.py` passed 55, zero failures/skips. Planning only, no runtime changes. MOL01 and MOL02 were proposed in that order.

#### Molecular crystals — diagnostic prerequisites and proposed follow-ups

Build on `calm/structure/_molecular.py` and `calm/slab/_molecular.py`.
All M tasks here use `$calm-milestone`, `$calm-science` and `$calm-quality`,
with independent `calm_science` and `calm_quality` reviews and one commit each.
MOL01–MOL04 qualify the internal diagnostic before the MOL10 public API
decision. Retain the synthetic carbonate, Zemann and authorized local
controls. Do not copy private inputs into fixtures.

- [x] **MOL01 · Verify group topology and directed evidence.** Depends on: C02a.
  Use curated bonds and a checked mapping into the standardized primitive
  motif. For ASE cell rows A, an edge (i,j,t) joins i to j+tA, with signed
  integer t. Reverse traversal uses −t. Anchoring one site at image zero,
  solve uⱼ−uᵢ=t. A connected component is finite exactly when every cycle
  sum is zero. Check using independent spanning-tree paths and every chord,
  including a contractible ring, reverse edges, an inconsistent chord and
  a periodic self-image. Nonzero winding needs an explicit network interpretation
  or rejection. Do not infer chemistry from topology.
  **Baseline** — On cc44723 the internal check reported zero on synthetic
  shift 0 for a lone site with no bonds. A caller could also supply computed
  images and winding to bypass validation. Require derived evidence and at
  least one bond per checked group. Reject unavailable evidence separately
  from a successful check of a declared subset.
  **Evidence** — Original focused suite 32 passes. Added controls reproduced
  both false successes (2 failures, 39 passes) before the fix. Image lifts
  and winding now come only from the validated graph. A singleton remains a
  valid graph but supplies no bond evidence for a cut. Science checked the
  independent tree, ring, reversed directions and four perturbed chords.
  Quality requested testing fabricated evidence with an explicit finite
  declaration as well. One iterative O(sites + edges) traversal per
  declaration, constant extra checks per group per cut, no generation cost.
  - `python -m pytest -q --tb=short tests/slab/test_{group_topology,carbonate_images,zemann_carbonate}.py`
    passed 41. In the skew P1 control the checked input-to-primitive image
    translations preserve all signed C–O vectors. Shift 2 retains all three
    bonds. Shift 4 exposes C at the bottom and O2/O3 at the top, including
    an O3→C declaration. Local `python carbonate_check.py C02b` reproduced
    2/0/4 directed losses on the three C01b cuts. Input hashes unchanged.
  - `python -m pytest -q --tb=short tests/slab/test_{group_topology,carbonate_images,zemann_carbonate}.py tests/slab/test_{stacking_limit,signed_frames}.py tests/unit/bulk/test_cif_occupancy.py tests/unit/slab/test_surface_snapshot.py tests/unit/interface/test_m02d_reduced_b05.py tests/unit/test_exports_p07.py tests/architecture/test_{structure_and_utility_ownership,interface_slab_public_layout,import_layout}.py tests/repository/test_documentation_{greenfield_understand_contract,site_integrity,public_content}.py`
    passed 142 including the focused cases, zero failures/skips. Ruff and
    `python engineering/qualification/check_public_api_consistency.py` passed.
    `python -m mkdocs build --strict --site-dir <scratch>` could not start
    because MkDocs is absent. No public molecular API.
- [x] **MOL02 · Count physical cuts once per face.** Depends on: MOL01, C02b.
  Recover actual retained image labels after the selected cut. For a primitive
  signed Miller covector h and a source image n, test membership of the
  target order h·(n+t) in that site's retained orders. Allow arbitrary
  in-plane lattice translations and no normal wrap. Compare with a separate
  explicit integer tiling clipped in Cartesian space. Keep the selected
  half-open interval [lower,upper), snap boundary ties consistently before
  assignment, and test exactly on and just either side of the tolerance.
  Keep the 2×10⁻⁸ Å reconstruction check separate from exact integer membership.
  A cut leaves a source end and a complementary target end. Count each
  distinct physical bond once on each affected face. Canonicalize reversal
  and repeated declarations across groups while retaining the original
  directed sites, signed shifts, occurrence and face evidence. Preserve
  distinct shifts and physical repeats. For bonds longer than the slab
  count severed ends at retained sites only. Exclude segments passing
  through with both ends outside. Synthetic shift 0 must give one break
  per face for forward, reversed, both and duplicate declarations of C–O1.
  Bound the tiling oracle to small cases. Measure diagnostic visits to
  confirm linear work in retained sites and repeated edges.
  **Evidence** — Local commit identified by `git log -1 --grep='^MOL02:'`.
  On f750d17 the prior 41 tests passed. The first 31 new cases gave 26
  failures and 5 passes. Failures included missing evidence fields. For synthetic
  shift 0, `python edge_counts.py` changed from 1/1/2/2 to 1/1/1/1 breaks
  per face. Grouping equivalent directed edges before testing retained
  orders preserves each declaration and both retained ASE indices and faces.
  Independent Cartesian clipping checked one and three layers and signed
  offsets up to six repeats. Local `python carbonate_check.py C02b` verified
  2/0/4 losses per face on the three C01b cuts, including site and POSCAR
  checks. Input hashes unchanged. No change to generation or public API.
  - Opened `$calm-milestone`, `$calm-science`, `$calm-quality`, `$calm-performance`.
    Read-only post-implementation reviews by `calm_science` (identity and
    long bonds) and `calm_performance` (shared evidence and visit counts)
    found no blockers. Added both `calm_quality` controls. Each failed as
    intended in isolation when removing the padding cap or doubling the
    reconstruction tolerance (`python mol02_controls.py`). Quality confirmed
    both controls resolved its findings.
  - `python mol02_visits.py` recorded 6/96/384 sites and 3/48/192 membership
    tests at 1/16/64 layers for either 3 or 192 declarations of the same
    three bonds. Local `python mol02_bench.py` on macOS arm64, Python 3.12.16,
    one BLAS thread, three processes per revision, 31 warm checks per case
    on prepared shift 0. Median of warm medians in µs at those depths
    went from 251.8/266.8/348.1 to 252.2/273.8/359.5 for one group and
    402.1/535.5/931.7 to 384.4/391.6/476.0 for 64 overlapping groups.
    Only the latter removes duplicate results. Median peak process RSS
    including imports and setup went from 90.6 to 91.0 MiB.
  - `python -m pytest -q --tb=short tests/slab/test_molecular_cut_counts.py tests/slab/test_{group_topology,carbonate_images,zemann_carbonate}.py`
    passed 74. `python -m pytest -q --tb=short tests/slab/test_molecular_cut_counts.py tests/slab/test_{group_topology,carbonate_images,zemann_carbonate}.py tests/slab/test_{stacking_limit,signed_frames}.py tests/unit/bulk/test_cif_occupancy.py tests/unit/slab/test_surface_snapshot.py tests/unit/interface/test_m02d_reduced_b05.py tests/unit/test_exports_p07.py tests/architecture/test_{structure_and_utility_ownership,interface_slab_public_layout,import_layout}.py tests/repository/test_documentation_{greenfield_understand_contract,site_integrity,public_content}.py`
    passed 175 including those 74, zero failures/skips.
    `python -m ruff check calm/slab/_molecular.py tests/slab/test_molecular_cut_counts.py`
    and `python engineering/qualification/check_public_api_consistency.py` passed.
    `python -m mkdocs build --strict --site-dir <scratch>` could not start
    because MkDocs is absent.
- [x] **MOL03 · Transport images through a change of representation.** Depends on: MOL02.
  For x′ᵢ=xᵢ+sᵢA use t′=t+sᵢ−sⱼ. For A′=UA use t′=tU⁻¹ and h′=Uh
  with row shifts and column indices. Check origin translations with the cut
  transported, signed normal reversal with exchanged faces, unimodular basis
  changes and a skew in-plane supercell of index d. Explicitly enumerate
  cosets. Counts scale by d and per-area counts agree. Undo the POSCAR
  permutation and verify both endpoint identities, distances, face labels,
  composition, thickness and padding. Fail on dropped shifts or z wrapping.
  **Evidence** — `git log -1 --grep='^MOL03:'`. Baseline 842fd66 passed
  the 74 MOL02 focused cases. Added tests only. A translated P1 carbonate
  under both signs and an integer shear kept 1/0/2 breaks per face at
  the three physical phases. Checked both endpoints against Cartesian
  clipping and actual reordered POSCAR sites. With explicit index-three
  skew cosets the counts were 3/0/6 at 93 Å². The expanded motif is a
  kernel test. Public generation still reduces to a primitive repeat.
  - Opened `$calm-milestone`, `$calm-science`, `$calm-quality` and
    `$calm-performance`. After review added the direct sheared reference
    requested by `calm_science` and signed edge and nonidentity permutation
    assertions requested by `calm_quality`. `calm_performance` confirmed the
    bounded 12 × 12 site comparison and 18-site coset control. No production
    time or allocation change. Local `python mol03_controls.py` in isolated
    processes caused 5, 6 and 2 failures out of nine when dropping the
    image step, wrapping through z and ignoring lateral terms respectively.
  - `python -m pytest -q --tb=short tests/slab/test_molecular_transport.py` passed 9.
    `python -m pytest -q --tb=short tests/slab/test_molecular_transport.py tests/slab/test_molecular_cut_counts.py tests/slab/test_{group_topology,carbonate_images,zemann_carbonate}.py tests/slab/test_{stacking_limit,signed_frames}.py tests/unit/bulk/test_cif_occupancy.py tests/unit/slab/test_surface_snapshot.py tests/unit/interface/test_m02d_reduced_b05.py tests/unit/test_exports_p07.py tests/architecture/test_{structure_and_utility_ownership,interface_slab_public_layout,import_layout}.py tests/repository/test_documentation_{greenfield_understand_contract,site_integrity,public_content}.py`
    passed 184 including those nine, zero failures/skips.
    `python -m ruff check tests/slab/test_molecular_transport.py` passed.
- [x] **MOL04 · Exercise disorder and unsupported classification.** Depends on: C03b, C05a1.
  Retain raw ASE occupancy metadata. Require an explicit ordered model for
  partial occupancy or mixed species. Pair an ordered control with a split
  site showing the same displayed element. Verify a valid cut with zero
  breaks, invalid group input and unsupported classification remain distinguishable.
  **Evidence** — `git log -1 --grep='^MOL04:'`. On 2ffba69 the existing
  occupancy, stacking and carbonate tests passed 51. Added raw ASE CIF
  controls for 75% O, O/F sharing a position and two O sites separated
  by 0.2 Å with 75/25 occupancy. Material and surface creation require
  an ordered model. The ordered motif retained all three signed vectors
  on (001) shift 2. An unknown declared site failed separately. On (100)
  all 96 order residuals exceed 0.001, best at 34. Verified the specific
  classification failure and retained occupancy and kind metadata.
  - Opened `$calm-milestone`, `$calm-science`, `$calm-quality` and
    `$calm-performance`. Post-implementation reviewers `calm_science`,
    `calm_quality` and `calm_performance` confirmed the projection, distinct
    outcomes and bounded in-memory controls. No production change or
    timing comparison needed.
  - `python -m pytest -q --tb=short tests/slab/test_molecular_evidence.py tests/unit/bulk/test_cif_occupancy.py tests/slab/test_stacking_limit.py tests/slab/test_carbonate_images.py`
    passed 55. `python -m pytest -q --tb=short tests/slab/test_molecular_evidence.py tests/slab/test_molecular_transport.py tests/slab/test_molecular_cut_counts.py tests/slab/test_{group_topology,carbonate_images,zemann_carbonate}.py tests/slab/test_{stacking_limit,signed_frames}.py tests/unit/bulk/test_cif_occupancy.py tests/unit/slab/test_surface_snapshot.py tests/unit/interface/test_m02d_reduced_b05.py tests/unit/test_exports_p07.py tests/architecture/test_{structure_and_utility_ownership,interface_slab_public_layout,import_layout}.py tests/repository/test_documentation_{greenfield_understand_contract,site_integrity,public_content}.py`
    passed 188 including the focused cases, zero failures/skips.
    `python -m ruff check tests/slab/test_molecular_evidence.py` passed.

**Admission for every candidate below.** Each task depends on MOL03 and
MOL04 and can run independently for verified redistributable sources. Use
[COD's CC0 terms](https://www.crystallography.net/cod/) and credit the
original authors. Proposed repository snapshot pins below are acquisition
targets, not assertions about downloaded bytes. Before accepting a fixture,
confirm its revision and license, record the exact source and SHA-256,
verify the phase and experimental conditions, site occupancy, explicit H
positions where relevant, symmetry operations and expanded composition.
Independently derive the signed integer edge list and image oracle from the
curated motif. Record the plane, two faces, cut shift, repeats, padding,
per-face counts and expected Cartesian evidence before comparing to CALM.
Reject or defer ambiguous chemistry, missing required H or unresolved disorder.
Do not generate missing H atoms. Record the actual revision in each test.

- [x] **MOL05 · Urea.** [COD 1008785](https://qiserver.ugr.es/cod/1008785.html), target r303130.
  H. Guth, G. Heger, S. Klein, W. Treutmann and C. Scheringer.
  Verify individual CO(NH₂)₂ molecules across images. Exclude intermolecular
  hydrogen bonds. Compare a severed cut with an intact cut if available.
  **Evidence** — `git log -1 --grep='^MOL05:'`. On 93b10fd the [CC0
  mirror](https://qiserver.ugr.es/cod/1008785.cif) supplied r301771
  (main connection reset). Pinned that revision and original SHA-256 in
  the test. Tetragonal 293 K, group 113, full occupancy. Raw ASE warned
  about interpreting the tetragonal setting. Verified all 16 expanded
  sites including eight explicit H and 14 signed covalent vectors against
  independent fractional lifts for both raw and reduced inputs.
  (001) shifts 0–6 gave 4/1/2/1/4/2/2 breaks per face. The two molecular
  spans cover the entire c period. No intact phase on this plane.
  `calm_science` corrected the rotoinversion description, `calm_quality`
  requested the signed vector checks and `calm_performance` confirmed the
  bounded oracle. No unresolved review findings.
  - Opened `$calm-milestone`, `$calm-science`, `$calm-quality` and `$calm-performance`.
    `python -m pytest -q --tb=short tests/slab/test_urea_molecular_cut.py` passed 1.
    `python -m pytest -q --tb=short tests/slab/test_urea_molecular_cut.py tests/slab/test_molecular_report.py tests/slab/test_molecular_evidence.py tests/slab/test_molecular_transport.py tests/slab/test_molecular_cut_counts.py tests/slab/test_{group_topology,carbonate_images,zemann_carbonate}.py`
    passed 114 including focused checks, zero failures/skips.
    `python -m ruff check tests/slab/test_urea_molecular_cut.py` passed. Test-only change.
- [x] **MOL06 · Naphthalene.** [COD 2100606](https://qiserver.ugr.es/cod/2100606.html), target r303130.
  F. P. A. Fabbiani, D. R. Allan, S. Parsons and C. R. Pulham.
  Check both fused cycles and the shared C–C edge once per occurrence,
  plus the C–H assignments. Record pressure and phase.
  **Evidence** — `git log -1 --grep='^MOL06:'`. On 82308c1 verified
  [COD 2100606](https://qiserver.ugr.es/cod/2100606.cif), CC0 r301802,
  with IUCr article attribution and SHA-256 in the test. Monoclinic P 21/a,
  2.1 GPa, 298(2) K. Raw ASE warned about interpreting the monoclinic
  setting. Explicit operations reproduced all 36 source positions and
  full occupancies, including 16 deposited riding H. Signed inversion
  mates and independent ring walks agree with the deposited bond lengths.
  (010) shift 12 exposes three C–C edges per face. Shift 5 exposes three
  C–C and one C–H. `calm_science` verified opposite traversal of the shared
  edge and its single count, `calm_quality` requested the added check of
  top padding and `calm_performance` confirmed bounded work.
  - Opened `$calm-milestone`, `$calm-science`, `$calm-quality` and `$calm-performance`.
    `python -m pytest -q --tb=short tests/slab/test_naphthalene_molecular_cut.py` passed 1.
    `python -m pytest -q --tb=short tests/slab/test_naphthalene_molecular_cut.py tests/slab/test_urea_molecular_cut.py tests/slab/test_molecular_report.py tests/slab/test_molecular_evidence.py tests/slab/test_molecular_transport.py tests/slab/test_molecular_cut_counts.py tests/slab/test_{group_topology,carbonate_images,zemann_carbonate}.py`
    passed 115 including focused checks, zero failures/skips.
    `python -m ruff check tests/slab/test_naphthalene_molecular_cut.py` passed. Test-only change.
- [x] **MOL07 · Orthorhombic α-S₈.** [COD 9011362](https://www.crystallography.net/9011362.html), target r293656.
  S. J. Rettig and J. Trotter. Verify eight distinct ring sites, closure
  with zero winding and a negative control with one incorrect image.
  **Evidence** — `git log -1 --grep='^MOL07:'`. On 4b8bbd7 verified
  [COD 9011362](https://qiserver.ugr.es/cod/9011362.cif) CC0 r293656
  at 298 K, Fddd origin choice 2, article and SHA-256 in the test.
  No occupancy column or reported disorder. Confirmed the S₈ formula,
  Z = 16 and the full 128-site expansion against the raw CIF. Matched
  four eight-site cycles per primitive repeat and 2.038–2.049 Å edges.
  (001) shifts 0–3 gave 2/4/4/2 breaks per face. A single lateral shift
  changed an intact ring to an invalid finite declaration. `calm_science`
  checked the F cosets, `calm_quality` the negative control and
  `calm_performance` the bounded 640 bond-copy checks. No open findings.
  - Opened `$calm-milestone`, `$calm-science`, `$calm-quality` and `$calm-performance`.
    `python -m pytest -q --tb=short tests/slab/test_sulfur_molecular_cut.py` passed 1.
    `python -m pytest -q --tb=short tests/slab/test_sulfur_molecular_cut.py tests/slab/test_naphthalene_molecular_cut.py tests/slab/test_urea_molecular_cut.py tests/slab/test_molecular_report.py tests/slab/test_molecular_evidence.py tests/slab/test_molecular_transport.py tests/slab/test_molecular_cut_counts.py tests/slab/test_{group_topology,carbonate_images,zemann_carbonate}.py`
    passed 116 including focused checks, zero failures/skips.
    `python -m ruff check tests/slab/test_sulfur_molecular_cut.py` passed. Test-only change.
- [x] **MOL08 · α-quartz network.** [COD 1011172](https://www.crystallography.net/cod/1011172.html), target r130149.
  R. Brill, C. Hermann and C. Peters. Exhibit a nonzero Si–O cycle
  translation and require rejection as a finite group even for a connected
  motif. The winding witness and rejection replace finite-cut checks here.
  **Evidence** — `git log -1 --grep='^MOL08:'`. On 6f69b38 verified
  [COD 1011172](https://qiserver.ugr.es/cod/1011172.cif) r130149, public
  domain, low quartz. SHA-256 and citation in test. No pressure or
  temperature supplied. Raw ASE warned about the trigonal setting. All
  nine occupied sites, species and cell matched using explicit operations.
  CIF declares 152. With deposited Si z = 0.3333, standardization infers
  144. A separate disposable copy at exactly 1/3 gives 152. Both reject
  the 12-edge connected motif at (001) shift 0 with winding (−1,−1,0).
  The opposite walk translates by a+b (4.913 Å). Preserved raw precision
  for this network-only control. `calm_science` and `calm_quality` confirmed
  the witness and scope, `calm_performance` confirmed bounded work.
  - Opened `$calm-milestone`, `$calm-science`, `$calm-quality` and `$calm-performance`.
    `python -m pytest -q --tb=short tests/slab/test_quartz_molecular_cut.py` passed 1.
    `python -m pytest -q --tb=short tests/slab/test_quartz_molecular_cut.py tests/slab/test_sulfur_molecular_cut.py tests/slab/test_naphthalene_molecular_cut.py tests/slab/test_urea_molecular_cut.py tests/slab/test_molecular_report.py tests/slab/test_molecular_evidence.py tests/slab/test_molecular_transport.py tests/slab/test_molecular_cut_counts.py tests/slab/test_{group_topology,carbonate_images,zemann_carbonate}.py`
    passed 117 including focused checks, zero failures/skips.
    `python -m ruff check tests/slab/test_quartz_molecular_cut.py` passed. Test-only change.
- [ ] **MOL09 · Calcium nitrate tetrahydrate (stretch).** [COD 1001741](https://www.crystallography.net/cod/1001741.html), target r303130.
  A. Leclaire and J. C. Monier. Distinguish nitrate and water groups from
  Ca coordination and intermolecular contacts. Require an ordered proton model.
  **Blocked at admission** — On dc8fae2 the [original CIF](https://www.crystallography.net/cod/1001741.cif)
  and [mirror](https://qiserver.ugr.es/cod/1001741.cif) supplied public-domain
  r303120, differing only in the date comment. SHA-256 respectively
  `d88558950c5a72399cf2560b8dc0cfbdfe72fd82e4388c208b39ffae33cd4305`
  and `7b8ecdcb3a2501054e8d2e74f1bb705d90b0305c094584fed7c7547903f0df75`.
  [Leclaire and Monier (1977)](https://doi.org/10.1107/S0567740877007213),
  synthetic α phase, P 2₁/c, no temperature or pressure specified in the CIF.
  - Despite the [catalog flag](https://qiserver.ugr.es/cod/1001741.html),
    H4 and H5 each have occupancy 0.5. Raw ASE warned about the monoclinic
    setting. Parsed 22 raw rows separately from ASE. Applying the four
    listed operations matched all 88 sites. ASE displays Ca₄N₈O₄₀H₃₆
    with only 32 occupancy-weighted H.
    Asymmetric-unit N–O distances were 1.227–1.273 Å, minimum Ca–O over
    27 images was 2.426 Å. O8 to H3/H4/H5 was 0.709/0.803/1.174 Å.
    The last also failed an exploratory 1.15 Å screen. Partial occupancy
    alone rules out an ordered water declaration.
  - Local `python reject_hydrate.py 1001741-main.cif 1001741.cif` verified
    both rejections for each file. With
    `source = ase.io.read(path, format="cif", fractional_occupancies=True)`,
    `calm.Material.from_ase(source)` and
    `calm.generate_surfaces(source, miller=(0, 1, 0), layers=1, vacuum=5)`
    require an explicitly ordered structure. No geometry or break count
    obtained. No hydrate fixture admitted or proton assignment made.
    Next eligible step requires an independently verified redistributable
    ordered α-tetrahydrate model with explicit H sites.
  - Evidence commit `git log -1 --grep='^MOL09:'`. Opened `$calm-milestone`,
    `$calm-science`, `$calm-quality` and `$calm-performance`. After review by
    `calm_science` and `calm_quality` replaced the ASE-derived asymmetric
    coordinates in the local expansion check with direct CIF row parsing.
    `calm_performance` confirmed bounded work. No production changes.
    `python -m pytest -q --tb=short tests/slab/test_molecular_evidence.py tests/unit/bulk/test_cif_occupancy.py`
    passed 27. No failed or skipped tests.

**Diagnostics checkpoint** — Tested dc8fae2 with only the MOL09 evidence
update pending. All eligible diagnostics tasks are complete. MOL09 remains
open for an ordered source. MOL11 selection is outside the approved scope.
The release hold remains in force.

- `python -m pytest -q -ra --tb=short tests/slab tests/unit/bulk/test_cif_occupancy.py tests/unit/slab/test_surface_snapshot.py tests/unit/interface/test_m02d_reduced_b05.py tests/unit/test_exports_p07.py tests/architecture/test_{structure_and_utility_ownership,interface_slab_public_layout,import_layout}.py tests/repository/test_documentation_{greenfield_understand_contract,site_integrity,public_content}.py tests/architecture/test_{public_api_consistency,single_public_api_contract,api_export_ownership,public_internal_boundary_guardrails,import_guard,structure_conversion_failure_policy}.py tests/repository/test_documentation_{greenfield_api_reference_contract,mathematical_navigation_contract,scientific_attribution_and_glossary_contract}.py`
  passed 328, zero failures or skips. This includes all slab tests.
- `python -m ruff check calm/slab/surface.py calm/slab/_molecular_report.py calm/structure/_molecular.py calm/structure/io.py calm/operations/export.py tests/slab/test_molecular_report.py tests/architecture/test_interface_slab_public_layout.py tests/slab/test_molecular_transport.py tests/slab/test_molecular_evidence.py tests/slab/test_urea_molecular_cut.py tests/slab/test_naphthalene_molecular_cut.py tests/slab/test_sulfur_molecular_cut.py tests/slab/test_quartz_molecular_cut.py`,
  `python engineering/qualification/check_public_api_consistency.py` and
  `git diff --check 842fd66` passed. The strict MkDocs build remains
  unverified because the module is unavailable in calm-science.

#### Continued release checks

- [x] **C02d · Separate diagnosis from optional intact-cut selection.** Depends on: C02c. Specify the proposed user decisions below, reserving names and public contracts for approval.
  **Review:** `calm_architecture`, `calm_ux`. **Skills:** `$calm-architecture`, `$calm-ux`.
  **Evidence** — No public binding found. `python -m pytest -q --tb=short tests/unit/test_exports_p07.py tests/slab/test_group_topology.py` passed 19, zero failures/skips. Architecture requested one topology validation per declaration. UX clarified fixed shifts, scope of zero counts and explicit comparison. Design only. MOL10 requires the mapping controls and a public API decision. MOL11 remains proposed under E02.

The next two tasks use `calm_architecture` and `calm_ux` review with
`$calm-architecture` and `$calm-ux`. Neither changes current generation,
requires a calculator or project, or blocks independent lattice tasks.

- [x] **MOL10 · Approve or defer a standalone diagnostic contract.** Depends on: MOL03, MOL04.
  Bind curated edges to the ordered source and verify their transport to
  the selected surface. Reuse C02a/b for that exact cut. Expose both faces,
  entered direction and image, retained endpoint indices, unique per-face
  counts and the mapping to exported sites on demand. Inspect only this
  cut, with no file writes. A zero result covers only declared bonds.
  Require a valid declaration.
  Missing evidence, disorder requiring an ordered model, invalid mapping,
  networks and exhausted classification cannot yield a zero-break result.
  Preserve selection, coordinates, labels, cell, ordering and composition.
  Demonstrate on intact and severed controls. Require owner approval before
  public naming or implementation.
  **Evidence** — `git log -1 --grep='^MOL10:'`. Approved and implemented
  `surface.diagnose_molecular_cut(source=bulk, groups=groups)`. On 489e2fa
  all 24 initial public tests failed for the missing method. The documented
  standalone example now gives 1/0/2 breaks per face for shifts 0/2/4.
  The published Zemann control gives four, including translated aliases
  without double counting. Commands below used local calm-science.
  - A private control initially failed at 2.69 × 10⁻⁸ Å bulk idealization.
    The source must match the input exactly. Apply the material's existing
    unique-site criterion at symprec to that source, report the maximum
    residual and keep 2 × 10⁻⁸ Å for primitive-to-slab reconstruction.
    A perturbed Zemann control independently enumerates the source images.
    Local `python mol10_carbonate.py C02b` verified 2/0/4 breaks per face,
    retained identities and POSCAR controls. Input hashes unchanged.
  - Opened `$calm-milestone`, `$calm-science`, `$calm-quality`,
    `$calm-performance`, `$calm-architecture` and `$calm-ux`. Following
    read-only reviews, checked each centered directed vector (`calm_science`),
    folded aliases and winding across groups (`calm_quality`), multilayer
    POSCAR indices (`calm_architecture`) and actionable group errors and
    both index pairs in the example (`calm_ux`). `calm_performance` identified
    the cost of rebuilding source mappings. The report is opt-in and
    export sorting runs only for requested, nonempty breaks.
  - `python m10bench.py <source repeats> <layers> <include POSCAR 0/1>`,
    macOS arm64, one BLAS thread, three fresh processes each, prepared
    carbonate shift 0. Median first call / warm median (21 calls) in ms
    and median process peak MiB including setup were 5.24/0.57 and 88.3
    at 1/1/0, 5.15/0.67 and 90.7 at 1/64/0, 7.25/1.03 and 90.4 at
    1/64/1, 5.44/0.70 and 89.6 at 8/1/0. At 64 layers the warm ranges
    were 0.67–0.73 and 0.99–1.38 ms respectively. No prior public method.
  - `python -m pytest -q --tb=short tests/slab/test_molecular_report.py` passed 26.
    `python -m pytest -q --tb=short tests/slab/test_molecular_report.py tests/slab/test_molecular_evidence.py tests/slab/test_molecular_transport.py tests/slab/test_molecular_cut_counts.py tests/slab/test_{group_topology,carbonate_images,zemann_carbonate}.py tests/slab/test_{stacking_limit,signed_frames}.py tests/unit/bulk/test_cif_occupancy.py tests/unit/slab/test_surface_snapshot.py tests/unit/interface/test_m02d_reduced_b05.py tests/unit/test_exports_p07.py tests/architecture/test_{structure_and_utility_ownership,interface_slab_public_layout,import_layout}.py tests/repository/test_documentation_{greenfield_understand_contract,site_integrity,public_content}.py tests/architecture/test_{public_api_consistency,single_public_api_contract,api_export_ownership,public_internal_boundary_guardrails,import_guard,structure_conversion_failure_policy}.py tests/repository/test_documentation_{greenfield_api_reference_contract,mathematical_navigation_contract,scientific_attribution_and_glossary_contract}.py`
    passed 243 including the focused cases, zero failures/skips.
    `python -m ruff check calm/slab/surface.py calm/slab/_molecular_report.py calm/structure/_molecular.py calm/structure/io.py calm/operations/export.py tests/slab/test_molecular_report.py tests/architecture/test_interface_slab_public_layout.py` and
    `python engineering/qualification/check_public_api_consistency.py` passed.
    Ran the updated MkDocs Python example. Strict build unavailable
    (`python -m mkdocs build --strict --site-dir <scratch>`, MkDocs absent).
- [ ] **MOL11 · Decide on opt-in intact termination selection under E02.** Depends on: MOL10, E01.
  Keep a fixed shift fixed. Compare alternatives only on explicit request.
  Validate topology once and recheck image transport for each cut.
  Only consider already registered, successfully classified terminations
  satisfying the user's constraints. Require zero severed protected bonds
  on **both** faces. Present every eligible tie in deterministic order,
  with shift, ordered faces, layers, thickness, formula, atom counts,
  area and differences from the requested cut. Require explicit selection.
  Require a choice even for one alternative. List excluded and unresolved
  cuts separately. Distinguish “no registered intact cut” from incomplete classification
  and state the set actually checked. Never replace a requested cut, alter
  stoichiometry or infer stability from counts. An approved implementation
  needs separate acceptance tests for ties, none, one and partial evidence.
  This registered-only scope cannot rule out intact physical shifts that
  atom-only symmetry removed. Do not claim a complete search.

  **Acceptance case for MOL11 and E02.** Keep identical layers at z = 1, 3,
  5 and 7 Å in an 8 Å repeat. Protect only the 1–3 and 5–7 dimers, repeated
  every 8 Å. Translating by 2 Å preserves the sites but exchanges protected
  and unprotected intervals. For [c,c+8), c = 0 and 4 Å expose no ends,
  while c = 2 and 6 Å sever one protected bond per face. Checking a single
  atom-only representative could discard both intact choices. Preserve all
  existing atom-only IDs. Any future claim of completeness must assess the
  physical phases before geometry deduplication or quotient only by operations
  preserving the declared graph, including image shifts. Require the same
  result under origin transport and independent integer tiling. If the
  larger chemical repeat cannot be represented, report that limitation.

Defer whole-molecule repositioning and automatic bond inference. Either would
require a separate scientific choice and independent controls. A protected
bond count has no energy units and cannot rank surface stability.

- [x] **C02e · Explain molecular cuts in the public scientific manual.** Depends on: C02d. Link the chapter from MkDocs and surface guidance. Describe verified behavior and limits without promising an API. Check the navigation contract, links, examples and strict build availability.
  **Review:** `calm_architecture`, `calm_ux`. **Skills:** `$calm-architecture`, `$calm-ux`.
  **Evidence** — Added `docs/understand/molecular-cuts.md`. Two inventory checks failed before navigation and ownership updates. Architecture accepted scope, UX clarified conventional versus primitive indices. Executed the chapter's Python block in calm-science. Shifts 0/2/4 gave 2/3/1 intact bonds. `python -m pytest -q --tb=short tests/repository/test_documentation_{greenfield_understand_contract,information_architecture_contract,scientific_attribution_and_glossary_contract,mathematical_navigation_contract,site_integrity,public_content,greenfield_entry_contract}.py tests/slab/test_{signed_frames,carbonate_images}.py` passed 80, zero failures/skips. Ruff passed. No production cost. `python -m mkdocs build --strict --site-dir <scratch>` could not run because MkDocs is absent. Rendering and strict build remain open under D02/D07.
- [x] **C02f · Document the limitation of canonical shifts for a decorated repeat.** Depends on: C02e. Verify the MOL11 dimer example independently and restrict conclusions to the cuts actually assessed.
  **Review:** `calm_science`, `calm_quality`, `calm_ux`. **Skills:** `$calm-science`, `$calm-quality`, `$calm-ux`.
  **Evidence** — Local `python dimer_oracle.py` tiled four integer repeats. Ends per face at 0/2/4/6 Å were 0/1/0/1. Science accepted, quality and UX clarified the 4 Å protected repeat and physical height versus shift index. `python -m pytest -q --tb=short tests/repository/test_documentation_{greenfield_understand_contract,information_architecture_contract,scientific_attribution_and_glossary_contract,mathematical_navigation_contract,site_integrity,public_content,greenfield_entry_contract}.py tests/slab/test_group_topology.py` passed 58, zero failures/skips. Strict rendering still unavailable. No search, identity or performance change.
- [x] **C02g · Verify the cut diagnostic's package boundary.** Depends on: C02b. Keep the exact slab inventory and check the private diagnostic stays out of default generation and public imports.
  **Review:** `calm_architecture`, `calm_quality`. **Skills:** `$calm-architecture`, `$calm-quality`.
  **Evidence** — The full run starting at 4b65a84 exposed one stale exact inventory. The updated guard names the one new module and checks topology reuse and opt-in imports. Both reviewers identified relative imports, now covered by checking module components and imported names. `python -m pytest -q --tb=short tests/architecture/test_interface_slab_public_layout.py tests/architecture/test_{structure_and_utility_ownership,import_layout}.py tests/slab/test_{group_topology,carbonate_images,zemann_carbonate}.py` passed 43, zero failures/skips. Ruff passed. Static checks only.
- [x] **C05a1 · Distinguish classification exhaustion from invalid geometry.** Depends on: C03b. Reproduce the triclinic (112) case at the existing order bound and rejected cuts on both carbonate structures. Verify finite geometry independently and return a specific exhaustion diagnostic. Keep known finite-order results and limits unchanged.
  **Review:** `calm_science`, `calm_ux`. **Skills:** `$calm-science`, `$calm-ux`.
  **Initial evidence** — Three failed diagnostic controls before implementation. Independent projections give minimum residual 0.0239427 at 15 for triclinic (112), 0.00362984 at 34 and 0.00674841 at 50 for synthetic and Zemann (100). Finite two-repeat blocks agree on counts, height and area. Science accepted the bounded oracle. UX requested independent exception-type checks and conventional-frame guidance, added. Same 96-order limit, one running minimum. `python -m pytest -q --tb=short tests/test_oriented_slab_helpers.py tests/slab tests/unit/slab tests/unit/interface/test_interface_construction_invariants.py` passed 273, zero failures/skips. Ruff passed.
  **Verification (C05a1-check)** — `python carbonate_check.py C05a1` (local only) confirmed classification exhaustion at (112) on both requested inputs. Independently checked the primitive normal step, area, finite one-repeat geometry and all orders 1–96, including the best order and residual reported by the public exception. Hashes unchanged. Science and UX accepted the bounded checks. `python -m pytest -q --tb=short tests/slab/test_stacking_limit.py tests/unit/slab/test_decorated_termination_identity.py` passed 14, zero failures/skips. Evidence only.
- [x] **C05a2 · Decide whether to expose an unclassified geometric cut.** Depends on: C05a1. Record explicit defer/approve decision and rationale. If approved, add a separate task before release with signed normal, both faces, counts, span/padding, provenance and unchanged classified controls; never substitute a cut or relax a bound silently.
  **Review:** `calm_science`, `calm_architecture`. **Skills:** `$calm-science`, `$calm-architecture`.
  **Deferred by scope** — An unclassified cut is a finite slab whose termination CALM could not identify within its stacking limit. The owner requested diagnostics on chosen cuts first. Preserve the classification error and expose no fallback geometry. A finite block alone establishes neither a decorated termination identity nor a stable ordered pair for matching or replay. No new entry point or fallback, no performance impact. If approved, qualify the separate geometric contract above before exposing it. At C05a1, `python -m pytest -q --tb=short tests/slab/test_stacking_limit.py tests/unit/slab/test_decorated_termination_identity.py` passed 14 with no failures or skips.
- [x] **C05b · Prevent silent physical reflections.** Depends on: —. Keep shape-only reflection equivalence separate from atom placement. Proper physical rotations preserve signed tetrahedral volume through slab, interface and reordered POSCAR export; an improper placement is rejected explicitly. Cell volume or pair distances alone do not pass.
  **Review:** `calm_science`, `calm_quality`. **Skills:** `$calm-science`, `$calm-quality`.
  **Evidence** — Both improper one-sided placements were accepted before the guard. Updated the conflicting internal acceptance test to retain shape and signed-basis checks while requiring rejection for physical placement. Both public matches retain signed volume +0.698506/6 Å³ for both sides through reordered POSCAR. Science accepted the physical boundary. Quality flagged wasted supercell work, so the existing determinant check now rejects reflections before allocation. Two fixed matrix checks remain at rotation. `python -m pytest -q --tb=short tests/unit/interface tests/interface/test_primitive_prototype_model.py tests/test_interface_build_kernel.py tests/test_interface_energy_hardening.py tests/slab/test_interface_ready_crystal_system_matrix.py tests/unit/test_exports_p07.py` passed 367, zero failures/skips. Ruff passed.
- [x] **C05c1 · Qualify the bounded stacking-shear search.** Depends on: —. Compare to independent finite enumeration at declared bounds, including skew, ties and scaling. Capture default and wider time/RSS on matched inputs, and show where a wider range improves the result. No global claim or higher default cost.
  **Review:** `calm_science`, `calm_performance`. **Skills:** `$calm-science`, `$calm-performance`.
  **Evidence** — At 333abe9, before and after adding qualification only, skew rows (1,0,0), (2.9,.1,0), (−.39,−.01,2) give 2.037695 → 2.019950 Å at (0,0) → (6,−2). `python -m engineering.qualification.surface_gauges --radius R` for R=2,18 verified 144 exact finite minima or boundary rejections (91,1). Three fresh processes per radius, hash seed 0, BLAS/OMP/Accelerate threads 1. Median loop ms 19.14 (18.78–19.36) → 741.28 (729.95–753.14), median process peak including imports and fixtures 27.59 → 28.03 MiB. Performance accepted the matched stress cases. Science requested counting only boundary exceptions, implemented. `python -m pytest -q --tb=short tests/unit/slab/test_{gauge_oracles,bounded_surface_gauges,oriented_slab_construction_invariants}.py tests/slab/test_primitive_math.py` passed 44, zero failures/skips. Ruff passed. Default cost unchanged, no global claim.
- [x] **C05c2 · Qualify the bounded c-tilt search.** Depends on: —. Use an independent finite oracle for tilt minima and boundary rejections, including skew, ties and scaling; match perf inputs and document the limit separately from stacking shear.
  **Review:** `calm_science`, `calm_performance`. **Skills:** `$calm-science`, `$calm-performance`.
  **Evidence** — Four tilt controls failed on 3db2acf. Exact comparison of binary input lengths and center rounding restores the specified tie and boundary decisions. Both reviewers requested the documented zero-center restriction on the workload oracle. Added separate translated and out-of-range tests. `python -m engineering.qualification.surface_gauges --tilt --radius R` (R=6,18, same 144 inputs and profile as C05c1) mismatches 2/5 → 0/0, boundary rejections 12/1 → 13/1. Median loop ms 110.61 (109.57–112.61) → 10.98 (10.94–11.20) and 850.18 (848.58–857.57) → 66.73 (66.31–67.39). Median whole-process peaks 28.06 → 29.36 and 27.66 → 29.22 MiB. The wider square improves one lateral length 0.295296 → 0.288444 Å. `python -m pytest -q --tb=short tests/test_oriented_slab_helpers.py tests/slab tests/unit/slab tests/unit/interface/test_interface_construction_invariants.py tests/unit/project/test_snapshot_codecs_m06b{1,2,3a,3b}.py` passed 323, zero failures/skips. Ruff passed. Changed near-tie representatives can change derived identities.
- [x] **C05c3 · Preserve the v1 slab origin at crystallographic tilt ties.** Depends on: C05c2. Require exact source-lattice minima and unchanged v1 face coordinates and transforms. Keep the standalone projected gauge and boundary checks. At ef81957, `python -m pytest -q tests/unit/interface/test_m02d_reduced_b05.py` failed one of three tests. LiF (100), (110) and Li₂O (110) shifted by a sixth of an in-plane repeat modulo the lattice. The competing source lengths agree exactly before rotation.
  **Review:** `calm_science`, `calm_performance`, `calm_quality`. **Skills:** `$calm-science`, `$calm-performance`, `$calm-quality`.
  **Evidence** — Science accepted the exact source Gram calculation, quality requested the added one-step boundary control, performance found no material regression. Historical normalized projections decide only exact physical ties. `python -m pytest -q --tb=short tests/unit/interface/test_m02d_reduced_b05.py tests/test_oriented_slab_helpers.py tests/slab tests/unit/slab tests/unit/interface/test_interface_construction_invariants.py tests/unit/project/test_snapshot_codecs_m06b{1,2,3a,3b}.py` passed 349 with no failures or skips, including unchanged v1 fixtures. Ruff passed. Local C02b replay preserved 2/0/4 severed edges and both input hashes. `python -m engineering.qualification.surface_gauges --tilt --radius R` (6,18) matched 144/144 each for the projected helper. For the full builder, `test_m02d_reduced_b05.qualification.__wrapped__()` across six families, hash 42, one thread, three processes each with one warmup and four timed calls, median 799.35 → 802.09 ms (ranges 797.54–808.55, 799.32–813.54), median peak RSS 93.92 → 92.75 MiB. Constant-size integer metric, unchanged search square.
- [x] **C05d · Document verified ASE/POSCAR periodicity.** Depends on: C02b, C04b. Test ASE PBC flags and the exported cell, state per-side vacuum versus total normal gap, and distinguish isolated connectivity from periodic simulation. Do not change default PBC while clarifying it.
  **Review:** `calm_science`, `calm_ux`. **Skills:** `$calm-science`, `$calm-ux`.
  **Evidence** — Two pages incorrectly described a nonperiodic stacking axis. The six existing `-k labeled` cases already showed full PBC. Added explicit 5 Å/side and 10 Å total assertions before and after POSCAR replay. Science accepted, UX suggested the tutorial example. `sed -n '8,19p' docs/use/surfaces.md | python` printed 15.0 and 30.0. `python -m pytest -q --tb=short tests/slab/test_{carbonate_images,zemann_carbonate}.py tests/repository/test_documentation_{greenfield_use_contract,greenfield_reference_contract,greenfield_understand_contract,public_content,site_integrity}.py` passed 56, zero failures/skips. Ruff passed. Documentation and linear test assertions only.
- [x] **C05e1 · Verify noncommuting frame maps and the rotational gauge.** Depends on: C05b. Use independent signed Cartesian expectations across primitive/conventional frames, including transported signed Miller normals, near-symmetry standardization ties, and face order. A swapped map order must fail its focused regression; verify absolute signed orientation and strain, not just lengths.
  **Review:** `calm_science`, `calm_quality`. **Skills:** `$calm-science`, `$calm-quality`.
  **Evidence** — In disposable copies, `python mutant.py gauge old tests/unit/slab/test_interface_ready_cell_contract.py` passed 17 despite reversing the product. `python mutant.py gauge focus tests/slab/test_signed_frames.py -k noncommuting` failed as required on all nine entries (max error 0.494). The local harness checks the import origin and runs pytest. `python -m pytest -q --tb=short tests/slab/test_signed_frames.py tests/unit/slab/test_interface_ready_cell_contract.py tests/unit/interface/test_standalone_strained_bulk_excess_m05c.py tests/test_interface_strained_bulk_construction.py tests/unit/interface/test_interface_cartesian_transform_helper_conformance.py` passed 36, zero failures/skips. Ruff passed. Both reviews accepted the small controls. Checked quality’s rounding concern against the retained 12-decimal wrap. The triclinic representative still needs matrix coverage. Tests only.
- [x] **C05e2 · Verify signed slab-layer order.** Depends on: C04b. Use labeled species at known signed heights in a non-symmetric slab; check both faces and replay. Reversing layer order must fail the specific test.
  **Review:** `calm_science`, `calm_quality`. **Skills:** `$calm-science`, `$calm-quality`.
  **Evidence** — Reversing A about its midpoint in a disposable copy escaped 14 M03a checks. `python mutant.py inverted focus tests/unit/project/test_compact_search_p02.py -k signed_layers` failed as required on Li in place of O. The unmodified 12-site build verified both ordered spans and gaps before and after read-only reopen. Science and quality accepted. `python -m pytest -q --tb=short tests/unit/project/test_compact_search_p02.py tests/unit/interface/test_interface_construction_m03a.py tests/unit/project/test_snapshot_codecs_m06b2.py` passed 51, zero failures/skips. Ruff passed. One small test only.
- [x] **C05e3 · Verify exact supercell image cosets.** Depends on: —. Use a separate integer enumeration and labeled motif. Test determinant-scaled species counts and uniqueness without depending on CALM transforms. A duplicate-image mutation must fail.
  **Review:** `calm_science`, `calm_quality`. **Skills:** `$calm-science`, `$calm-quality`.
  **Evidence** — Duplicating the first image over the last in a disposable copy passed all four original motif tests. `python mutant.py coset focus tests/slab/test_motif_preservation.py -k distinct_integer` failed as required on duplicate residues for all four labels. Independent triangular division checks 12 distinct images per label. Science and quality accepted. `python -m pytest -q --tb=short tests/slab/test_motif_preservation.py tests/slab/test_surface_supercell_relation.py tests/slab/test_carbonate_images.py` passed 39, zero failures/skips. Ruff passed. Linear test work only.
- [x] **C05e4 · Verify the seam test rejects coordinate clipping.** Depends on: C04a. Run the named clipping mutation in a disposable copy. Record baseline/mutant/candidate evidence. Close the first audit’s four-mutation gate only after this and C05e1–3 catch all four.
  **Review:** `calm_quality`, `calm_science`. **Skills:** `$calm-quality`, `$calm-science`.
  **Evidence** — `python -m pytest -q --tb=short tests/slab/test_carbonate_images.py -k seam` against 69f4669 with the current tests gave 5 failures/4 passes. `python mutant.py clamp focus tests/slab/test_carbonate_images.py -k seam` zeroing fractional x below 0.0001 gave 7 failures/2 passes, including the public 0.000005 case. Candidate a0d01d2 passed all 9 with zero failures/skips (13 deselected per run). Quality and science accepted the four dedicated mutation detections across C05e1–4. Disposable copies only, no runtime change.
- [x] **C05f · Make near-zero strain screening conservative.** Depends on: —. Compare the area prefilter to an independent integer/SVD oracle at exact commensurability, across scales and both sides of the limit. Retain true matches or reject unsupported precision before claiming a complete search; existing ordinary thresholds and matched performance remain valid.
  **Review:** `calm_science`, `calm_performance`. **Skills:** `$calm-science`, `$calm-performance`.
  **Evidence** — Four focused failures before, 11 passes after. Both public search and `find_prototypes` now return the two exact maps at 1e−17. Determinant-two enumeration and SVD cover both sides of expansion and contraction. `python -m pytest -q --tb=short tests/interface/test_area_screen.py tests/unit/interface/test_surface_cell_matching_invariants.py tests/public/test_surface_matching_mathematical_invariants.py tests/interface/test_{coupled_matching_orchestrator,coupled_matching_audit,equal_square_coupled_oracle}.py` passed 69, zero failures/skips. Ruff passed. Science and performance accepted the scalar guard, limited to screening. Local `python search_bench.py` ×3 per revision (78beb3d vs change, hash seed 42, single thread, E01 index 3) preserved the ordered 82/6 digest. Median elapsed 290.67 → 295.42 ms (ranges 287.58–291.12, 288.84–297.39), process peak 92.39 → 92.12 MiB. No new grid allocation. Near-boundary workloads may evaluate more pairs.
- [x] **C05g · Validate Miller indices before narrowing.** Depends on: —. Exercise signed/unsigned and out-of-range inputs through helper and public paths. A positive index cannot silently flip the signed normal. Preserve ordinary signed conventions and document accepted ranges.
  **Review:** `calm_science`, `calm_quality`. **Skills:** `$calm-science`, `$calm-quality`.
  **Evidence** — Eight initial focused failures including unsigned 2⁶³ reversing a normal. Restored the zero-index diagnostic after one affected failure. Reproduced and fixed two more review findings, thickness planning before validation and a wrapped HNF product at (2,5,2⁶²+1). Science and quality accepted the recheck. Python integers for fixed 3×3 steps and GCD preserve large removable factors. Reduced components and the transform must fit in either orientation. `python -m pytest -q --tb=short tests/slab tests/unit/slab tests/test_oriented_slab_helpers.py tests/repository/test_documentation_greenfield_understand_contract.py tests/architecture/test_import_layout.py` passed 301, zero failures/skips. Ruff passed. Does not certify arbitrary downstream gauge growth.
- [x] **C05h · Make Pareto rounding independent of ambient decimal context.** Depends on: —. Check exact half-even tie boundaries under normal and low precision; preserve deterministic order and existing keys for ordinary input. No global context mutation.
  **Review:** `calm_science`, `calm_quality`. **Skills:** `$calm-science`, `$calm-quality`.
  **Evidence** — 2 of 13 focused tests failed initially. Both half-even boundaries and adjacent floats now pass under precision 8 and 28 with an inexact trap. C05f’s index-3 ordered 82/6 digest also matched under precision 8. Science and quality accepted. `python -m pytest -q --tb=short tests/unit/analysis tests/unit/interface/test_m00a_matching_fixture.py tests/interface/test_{equal_square_coupled_oracle,coupled_matching_orchestrator}.py tests/public/test_surface_matching_mathematical_invariants.py` passed 64, zero failures/skips. Ruff passed. Avoided a 152 ms fresh-context implementation. Local `python key_bench.py` ×3 per version on 100k random keys, seed 42, single thread, identical digest. Median time 101.77 → 99.89 ms (101.08–108.95, 98.68–102.03), median peak RSS 36.02 → 37.02 MiB including imports.

### D. Qualification repair and versioning (C06)

- [x] **D01 · Fix benchmark checkpoint instrumentation.** Depends on: A04. Observe real callbacks without replacing the routine whose identity is checked. Run all public parity benchmark cases; durable completed work is reused once and untouched work is not counted.
  **Review:** `calm_quality`, `calm_storage`. **Skills:** `$calm-quality`, `$calm-storage`.
  **Evidence** — Benchmark tests initially 4 passed/1 failed. `python -m benchmarks.run_public_api_parity_qualification --profile standard --outdir <scratch> --no-reset-project` passed all 7 fixtures and 35 comparisons. One real search entry per resume, only the first checkpoint reused. Both reviews requested explicit completion and one result for each live and reloaded stage, now enforced. `python -m pytest -q --tb=short tests/unit/benchmarks/test_public_api_parity.py tests/unit/project/test_{campaign_interruption,reuse_p08}.py` passed 18 including untouched-case and hook cleanup tests, zero failures/skips. Ruff passed. Profiling affects benchmark elapsed time only. Use this for parity, not search speed.
- [x] **D02 · Make generated SVG checks reproducible.** Depends on: —. Identify why the three existing drawings differ, pin or document relevant rendering inputs, and regenerate only if justified. Clean re-generation matches checked assets and figures are readable; build strict docs as a separate gate.
  **Review:** `calm_ui`, `calm_quality`. **Skills:** `$calm-ui`, `$calm-quality`.
  **Evidence** — Three drawings differed in glyph IDs, layout and clipped markers. The original renderer version is unknown. Scoped defaults, DejaVu Sans paths and fixed salt with Matplotlib 3.11.2/FreeType 2.15.0. Regenerated those three only. All 14 marker collections in or near the panels retained normalized positions within 1e−8. UI reviewed three 1100 px renders. Moved labels and legend clear of marks and clarified coincident corners. Quality accepted the perturbed-settings control with no extra render. `python engineering/documentation/figures/generate_understand_figures.py --check` matched all eight with empty caches. `python -m pytest -q --tb=short tests/repository/test_documentation_{understand_figure_tool,lattice_figure_tool,site_integrity,greenfield_understand_contract}.py` passed 24, zero failures/skips. Ruff passed. `python -m mkdocs build --strict --site-dir <scratch>` unavailable. Strict docs remain open under D07. Matplotlib 3.11.2 requires Python ≥3.11, so cross-version rendering including Python 3.10 is unresolved under E04.
- [x] **D02b · Preserve scientific reference guidance through regeneration.** Depends on: B01, B02. Include the validated single-point output and strained-cell totals in the generator and verify exact regenerated pages.
  **Review:** `calm_architecture`, `calm_quality`. **Skills:** `$calm-architecture`, `$calm-quality`.
  **Evidence** — One regeneration failure across two pages. Updated the generator and existing descriptions with unchanged exports. Quality requested independent stress-order and formula checks, architecture accepted ownership. `python -m pytest -q --tb=short tests/repository/test_documentation_{generated_api_reference_contract,greenfield_api_reference_contract,site_integrity}.py tests/architecture/test_{current_public_contract,single_public_api_contract}.py tests/unit/interface/test_reference_totals.py` passed 60, zero failures/skips. `python engineering/qualification/check_public_api_consistency.py` verified 69 imports and 23 project operations. Ruff passed. Generation only.
- [x] **D03 · Repair JUnit skip-accounting commands.** Depends on: —. The matrix invokes the checker with valid arguments. Demonstrate pass for exact authorized skips, fail for an unexpected skip, collection loss, failure and malformed/missing evidence; no blanket allowance.
  **Review:** `calm_quality`. **Skills:** `$calm-quality`.
  **Evidence** — The invalid bare flag exited 2. The old checker also accepted an actual failed report. The command now requires at least 2,640 distinct tests and zero skips. `python -m pytest --collect-only -q --timeout=300 -m 'not real_backend'` selected 2,640 of 2,641. `python -m pytest -q --tb=short tests/unit/engineering/test_qualification_harness.py tests/repository/test_public_api_qualification_contract.py` passed 18, zero failures/skips, including command-level positive, exact allowance and negative controls. Quality identified missing error totals, reproduced and fixed. Real 18 and 165 test reports passed their own thresholds. Ruff passed. Linear scan. A count floor cannot detect replacement of a lost test with a different one.
- [x] **D04 · Require project dependencies in persistence CI shards.** Depends on: D03. Verify resolved dependencies and collection counts for project tests. Deliberately omit SQLAlchemy in an isolated control and require an early failure rather than apparent success with skipped tests.
  **Review:** `calm_architecture`, `calm_quality`. **Skills:** `$calm-architecture`, `$calm-quality`.
  **Evidence** — Isolated omission reproduced 5 passes/4 skips/1 backend deselection directly. `python -S engineering/ci/run_pytest_shard.py --index 1 --count 3 --manifest <scratch> -- --collect-only` with that profile now exits 2 before discovery. Local project extra resolves to installed SQLAlchemy 2.1.10. `python engineering/ci/run_pytest_shard.py --index N --count 3 --manifest <scratch> -- --collect-only -q -m 'not real_backend'` for N=1,2,3 collected 887/997/757, including 180/125/148 unit project tests. Exact disjoint union equals 2,641 unsharded nodes. `python -m pytest -q --tb=short tests/unit/engineering/test_ci_test_sharding.py tests/repository/test_gitlab_ci_environment_contract.py tests/repository/test_public_api_qualification_contract.py` passed 20 and `python -m pytest -q --tb=short tests/unit/project/test_{snapshot_storage_m06a,cleanup_p04}.py` passed 22, zero failures/skips. Architecture and quality accepted one import per shard. Ruff passed. No clean CI resolver or live Linux run.
- [x] **D05 · Fix the wheel and sdist artifact contract.** Depends on: —. Run with the supported build-tool range. Verify exact console entry point, SOURCES inventory, licenses, test/fixture exclusions and RECORD. Negative controls fail on altered entry point and unexpected files; rebuild wheel from sdist.
  **Review:** `calm_architecture`, `calm_quality`. **Skills:** `$calm-architecture`, `$calm-quality`.
  **Evidence** — Built from `git archive ab0aebe` in isolation with cached setuptools 82.0.1 and wheel 0.48.0. Used `setuptools.build_meta.build_sdist`, then `build_wheel` in its extracted tree. `python engineering/qualification/check_python_distribution_artifacts.py --dist-dir <scratch>` went from three errors to zero (180 package files, 187 wheel, 194 sdist). Extracted wheel entry point `calm --help` succeeded. Architecture confirmed byte reuse for RECORD. Quality requested the added isolated digest failure. Changed targets, extra files, duplicate SOURCES, stale package bytes and altered RECORD rejected. `python -m pytest -q --tb=short tests/unit/engineering/test_python_distribution_artifact_checker.py tests/unit/engineering/test_install_artifact_qualification.py tests/repository/test_{python_distribution_contract,packaging_tooling_boundary,packaging_docs_consistency}.py` passed 42, zero failures/skips. Static packaging and Ruff passed. Only this backend profile qualified. No clean installs, generated wrapper or Twine evidence. Artifacts still use the unapproved 1.0.0 development version.
- [ ] **D06 · Record and apply the approved release version.** Depends on: D05. Obtain the release owner’s version and compatibility decision. Verify wheel, sdist, installed metadata, CLI and planned tag agree and do not collide with v1.0.0. Document project-format compatibility and rejection; no tagging or upload.
  **Review:** `calm_architecture`, `calm_quality`. **Skills:** `$calm-architecture`, `$calm-quality`.
  **Open** — Breaking changes from v1 are acceptable. The release version and provisional project-format policy remain on hold. No metadata or tag change. `git tag --list` includes v1.0.0 (682e096). At e2cb9d0 the source, local installed metadata and disposable D05-style rebuild still report 1.0.0. `python engineering/qualification/check_python_distribution_artifacts.py --dist-dir <scratch>` passed. From the extracted wheel, `distribution("calm").entry_points["calm"].load()(["--version"])` exited 2, with no version display. The current store requires calm.snapshot_project.v3. `python -m pytest -q --tb=short tests/unit/project/test_snapshot_storage_m06a.py tests/unit/project/test_scope_p03.py` passed 21, zero failures/skips, including synthetic legacy refusal with unchanged files. No release compatibility claim or migration. Evidence only, no runtime change. Architecture and quality confirmed the CLI and compatibility limits.
- [ ] **D07 · Prove clean package installability.** Depends on: D04, D05, D06. Install artifacts outside the checkout against current and minimum-direct dependency tracks; exercise the generated console wrapper, advertised extras and strict docs. Test useful failure when optional dependencies are absent. Record exact resolver, tool and dependency versions; obtain environment/network approval where needed.
  **Review:** `calm_architecture`, `calm_quality`. **Skills:** `$calm-architecture`, `$calm-quality`.
  **Open** — D06 and authorized clean environments for current and minimum-direct installs are missing. CPython 3.12.16, pip 26.3.1, setuptools 82.0.1 from cache for D05-style build (84.2.1 installed), wheel 0.48.0. At e2cb9d0 extracted a wheel with SHA-256 `5571fbd74732e9bf1917f4a2809721e2bf6d2c4fde6c96392095876e32cee40c` from sdist `f8c1706b3c453ef34d6c528e88d64a917e1b48ce1bdedc8458239b72dbf65d95`. Using separate views of installed dependencies outside the checkout, `python -S engineering/qualification/check_installed_package.py --mode MODE --expected-version 1.0.0 --forbidden-source-root <checkout>` passed base/science/project (science + project)/plot/dataframe. Metadata entry point help 7/7. LiF loaded in three ASE profiles, four without ASE requested science as did project-only open. `python -m mkdocs build --strict --site-dir <scratch>` exited 1 (module absent). Build frontend, Twine, Plotly and seaborn also absent. Installed wrapper, viz and resolver tracks unverified. No environment or runtime change. Architecture and quality confirmed the documented combined profile and the limits of extracted-wheel checks.

### E. Release-candidate verification (C07 and P11)

- [ ] **E01 · Replay the public science and recovery workflows.** Depends on: A01, A03–A06, B01–B04, C01a–C05h, D01–D04. On an identified candidate, replay bulk→surface→POSCAR, matching→exact off-front selection→build→export→save/reopen, analytic reference energies, changed resources, and batch/campaign interruption. Verify signed normals, both faces, registry, gaps and lineage. Replay the primitive-plane and decorated-lattice oracles and the independently enumerated 82-match/6-Pareto control; verify total deformation, handedness and selected occurrence. Capture command results separately from inference.
  **Review:** `calm_science`, `calm_storage`, `calm_quality`. **Skills:** `$calm-science`, `$calm-storage`, `$calm-quality`.
  **Open** — Awaiting the final candidate. Local source e2cb9d0a3b177d7903ea9391b6363f7a2f1de8a5, macOS 27.3 arm64, Python 3.12.16, NumPy 2.5.5, SciPy 1.18.1, ASE 3.30.0, spglib 2.8.0, SQLAlchemy 2.1.10, pytest 9.2.0. Only the two local audit drafts untracked. First suite on 4b65a84 had 4 failures, 2,640 passes, 1 deselection. C02g, D02b, B04b and C05c3 addressed these. `python -m pytest -q --timeout=300 -m 'not real_backend' --tb=short --junitxml=<report>` passed 2,647 in 341.33 s, 1 deselected, zero failures/skips. `python engineering/qualification/check_pytest_junit.py <report> --minimum-tests 2640` exited 0. `CALM_RUN_CALCULATOR_TUTORIAL=1 python -m pytest -q --tb=short tests/examples/test_greenfield_tutorials.py::test_refine_relax_evaluate_tutorial_executes` passed separately.
  - `python -m pytest -q --tb=short tests/unit/project/test_{project_paths,campaign_interruption,compact_search_p02,batch_collection_p08,scope_p03}.py tests/unit/test_{batch_worker_p08,export_recovery}.py tests/unit/interface/test_{resource_evidence,reference_totals,standalone_strained_bulk_excess_m05c}.py tests/slab/test_{signed_frames,motif_preservation,carbonate_images,zemann_carbonate}.py` passed 151, zero failures/skips. Includes changed resource rejection, a handled worker interruption, handled and abrupt campaign exits and export recovery. No claim about power loss, cluster storage or live providers.
  - Local audit scripts `python planes.py` and `python match.py` verified 992 plane cases, 264 reductions, 128 decorated blocks and 96 correspondences → 82 primitive matches → 6 front members. No missing or extra keys. Nine retention caps. Reordered inputs preserve physical keys and ranks, IDs may change.
  - A03 rejected the original unregistered ASE toy. `python workflow_verified.py` used a registered local provider reading the same two coefficients. Signed frames, tensor covariance, noncommuting reference transforms, α endpoints and gaps 2.2/2.2 and 2.2/3.1 Å passed. Recomputed 7.25/(2 × 24.7281601385) = 0.1465940 eV/Å² after reopen. `python offfront.py` exported both surfaces and the reordered non-Pareto rank 21 build (24 sites, registry .31/.89 and both gaps 1.77 Å). `python track.py write` then `python track.py check` verified the interface → occurrence → ordinal 21 search edge, both file hashes and POSCAR site map across processes.
  - `python -m benchmarks.project_batch.workflows` passed all three automated controls including stored EMT adhesion 0.1691320 eV/Å² and local collection of two attempts (one completed, one failed) with a third job reported missing. `python -m pytest -q --tb=short tests/unit/interface/test_fixed_cell_adhesion.py` passed 3, zero failures/skips. Science distinguished recomputation from persistence. Storage and quality requested the explicit lineage check above. Evidence only, no runtime change.
- [ ] **E02 · Decide whether to suggest intact cuts.** Depends on: E01. Decide or defer based on real and synthetic diagnostics. Apply the MOL11 dimer control and distinguish the registered set from a complete search of physical phases. If approved, scope a new task with explicit user selection, both faces, thickness, composition and ties. Never silently replace a user’s cut. A suggestion UI is optional.
  **Review:** `calm_science`, `calm_ux`. **Skills:** `$calm-science`, `$calm-ux`.
- [ ] **E03 · Recheck matched performance and determinism.** Depends on: E01. Record peak RSS, time and ordered results with fixed inputs and stated seeds, dependency builds and thread limits. Re-run the bounded matching cases and applicable P11 storage/lookup budgets. Investigate capped-retention intermediate memory and any material regression before declaring the gate passed.
  **Review:** `calm_performance`, `calm_quality`. **Skills:** `$calm-performance`, `$calm-quality`.
  **Open** — E01 pending. Bounded local checks on e2cb9d0, using the E01 environment with SQLite 3.55.0 and zlib 1.3.2. No change to the production algorithm in this task. Measurements are median (range) across three fresh processes.
  - `python bench.py K` used the release audit's inputs, seed/thread caps (1/1, 732/2, 41/1) and extracted D07 wheel. One run per profile and index, so each median spans three profiles. Caps applied to OMP, OpenBLAS, MKL and Accelerate. Worker counts unmeasured. All twelve ordered digests matched e1cf81b including IDs, ranks, scores, maps and Pareto state. The last retained builds also matched. Timings cover search. Process peak RSS includes imports and preparation.

  | Index | Admitted / kept / front | Audit → current seconds | Audit → current peak MiB |
  | --- | --- | --- | --- |
  | 3 synthetic | 82 / 82 / 6 | .334 → .335 (.331–.344) | 97.08 → 97.56 (97.16–98.64) |
  | 12 | 60 / 60 / 2 | .508 → .505 (.497–.507) | 99.94 → 98.17 (98.16–98.53) |
  | 24 | 829 / 829 / 4 | 4.913 → 4.853 (4.839–4.863) | 165.16 → 169.73 (167.81–171.86) |
  | 32 | 2,499 / 1,000 / 4 | 12.046 → 11.779 (11.712–11.809) | 275.42 → 277.11 (256.25–285.84) |

  - Separate index 32 stage probes `python peak.py CAP` used seed 1 and a one-thread limit, one process per retention cap. At 1,000/10 retained, high-water RSS at enumeration return was 150.8/153.9 MiB, after prototype and population preparation 174.3/179.6, at public return 284.6/240.0. Both classify all 2,499. `calm/interface/search.py` and `results.py` materialize and validate full population evidence. Profile those copies before optimizing. High-water readings cannot attribute live bytes to individual allocations.
  - P11 commands used d5b6c29 (only checklist differences), inherited thread settings. `python -m benchmarks.project_storage.search_study` saved 513 real occurrences in 3.194 s (3.161–3.195), 173.3 MiB (167.0–183.6), 2.281 MiB closed. Save RSS includes enumeration, save timing starts afterwards. Loading and building ordinal 428 took 2.542 s full (2.536–2.591), .223 direct (.219–.230) and .221 public inventory (.221–.222), with median process peaks 180.9/114.6/110.8 MiB. Both single reads met .300 s excluding startup. First page first/median/p95 2.345/1.353/1.775 ms and last page 1.582/1.175/1.587. Each number is the median of three process summaries with one first and 21 warm calls per process.
  - `python -m benchmarks.project_storage.structure_study --count 10000 --trials 3 --cases labels mixed-labels --trial-log <scratch>` passed Cu/Ni EMT controls and every synthetic 500-atom state (seed 20261216). States alone 0.978 s (.978–1.062), 120.6 MiB (116.0–122.1), 234.57 MiB closed. With candidate links 4.990 s (4.986–5.096), 127.5 MiB (125.4–128.5), 270.23 MiB closed. First/median/p95 direct read .194/.042/.047 and .191/.040/.050 ms. Writes slower than historical P11 .858/4.534 s, within 2/6 s targets and both RSS/size limits. These are disposable storage replays.
  - `python -m benchmarks.project_storage.batch_study --count 1000 --trials 3 --trial-log <scratch>` passed nine local trials. End, per-result and periodic median checkpoint ms 24.13 (24.06–24.23), 61.99 (61.35–70.77), 23.69 (23.29–24.75). Initial collection ms 85.28 (83.42–87.21), 88.07 (87.52–94.07), 85.29 (84.75–88.06). Median worker/collector MiB 135.0/114.6, 96.1/100.0, 105.2/109.0. Initial database 19.76 MiB. Recovered 0/86/80 records from job zero in each trial. All within 100/150 ms, 150 MiB and 25 MiB targets. No network transfer.
  - To check the slowdown relative to historical P11, repeated search_study, structure_study and batch_study here using the unchanged runner and `python -P` with `git archive e1cf81b -- calm` first on PYTHONPATH. Baseline medians 3.218 s save, 2.537 full, .223 direct and .223 public, 176.4/183.1/115.0/115.3 MiB. State writes .968 and 5.006 s, 118.5/125.5 MiB. Baseline checkpoint medians 24.76/64.77/24.09 ms, collection 87.15/88.53/85.99 ms, worker/collector 127.5/125.2, 102.5/104.0, 107.4/109.9 MiB. Current checkpoint and collection medians exceed historical P11 by 14–21%, but are below the corresponding archive medians. The end-policy worker rose from 127.5 to 135.0 MiB. No causal claim across different process launches. All compared member evidence, geometry, state and recovery digests and file sizes matched. No material slowdown evident in the matched real search and state checks. Startup excluded. Git metadata capture reported macOS file-event/cache warnings. Verified source paths, revision and outputs. Temporary storage runners removed their databases. The six synthetic population cases at 10,000–100,000 remain for the candidate after E01. No million-occurrence run. Quality clarified sampling. Performance requested the added batch comparison and the save and memory boundaries.
- [ ] **E04 · Qualify every required clean matrix cell.** Depends on: E01, D07. Track six independent cells below. Each records all six configured profiles, test counts (including skips), exact commit, tools/resolver, platform and artifacts. A failure blocks that cell; an unavailable platform is unqualified, not skipped. Re-run affected cells if the candidate changes.
  **Review:** `calm_quality`, `calm_architecture`. **Skills:** `$calm-quality`, `$calm-architecture`.
  - [ ] **E04a · `macos-arm64-py310-core`.** Same acceptance and routing as E04: `calm_quality`, `calm_architecture`; `$calm-quality`, `$calm-architecture`.
  - [ ] **E04b · `macos-arm64-py311-core`.** Same acceptance and routing as E04: `calm_quality`, `calm_architecture`; `$calm-quality`, `$calm-architecture`.
  - [ ] **E04c · `macos-arm64-py312-core`.** Same acceptance and routing as E04: `calm_quality`, `calm_architecture`; `$calm-quality`, `$calm-architecture`.
  - [ ] **E04d · `linux-x86_64-py310-core`.** Same acceptance and routing as E04: `calm_quality`, `calm_architecture`; `$calm-quality`, `$calm-architecture`.
  - [ ] **E04e · `linux-x86_64-py311-core`.** Same acceptance and routing as E04: `calm_quality`, `calm_architecture`; `$calm-quality`, `$calm-architecture`.
  - [ ] **E04f · `linux-x86_64-py312-core`.** Same acceptance and routing as E04: `calm_quality`, `calm_architecture`; `$calm-quality`, `$calm-architecture`.
- [ ] **E05 · Record P11 participant observations.** Depends on: E01. Observe notebook selection and exact export, rediscovery and energy interpretation, and recovery on another machine. Record outcomes and gaps, including live notebook/GUI usability. A tutorial run is not participant evidence.
  **Review:** `calm_ux`, `calm_ui`. **Skills:** `$calm-ux`, `$calm-ui`.
- [ ] **E06 · Decide scope of unqualified deployment claims.** Depends on: E04. Record explicit exclusions or separate verification plans for Windows, HPC shared filesystems/schedulers, live provider inference and durability conditions not exercised locally. Do not represent disposable local recovery as power-loss/disk-full or cluster qualification.
  **Review:** `calm_storage`, `calm_ux`. **Skills:** `$calm-storage`, `$calm-ux`.
- [ ] **E07 · Record release go/no-go.** Depends on: A02, E01–E06. Require resolved release-blocking defects, exact tested clean candidate, artifact hashes, complete required matrix, verified evidence and explicit dispositions for remaining risks, optional follow-ups and unqualified claims. If evidence is missing the decision is no-go. Do not tag, push, publish or announce under this task.
  **Review:** `calm_quality`, `calm_architecture`. **Skills:** `$calm-quality`, `$calm-architecture`.
  **Open** — **NO-GO** on the local evidence. The last source tested end to end is e2cb9d0 (E01). Subsequent molecular diagnostics used affected regressions. D07 identifies the two disposable artifacts. Their version conflicts with v1.0.0. Neither artifact qualifies for distribution.
  - **Owner decisions.** See the scope update above. A02 records no v1 action, C05a2 is deferred and D06 stays on hold.
  - **Next checks.** Rerun E01 and finish E03 on the chosen candidate after the release hold. E02 suggestions are outside the diagnostics-only scope. Keep the C02f/MOL11 distinction between registered shifts and all physical cuts. MOL10 diagnoses one chosen cut. Selection remains out of scope.
  - **External evidence.** After D06 rebuild and hash the chosen artifacts for D07. This requires authorized clean installs on both dependency tracks and a strict documentation build. E04 requires both E01 and D07 and has 0/6 qualified cells. The matrix requires clean Git and all six profiles per cell. E05 lacks all three participant observations. After E04, E06 needs a separate decision on exclusions or verification for Windows, HPC filesystems/schedulers, providers and untested durability conditions. Local scripts cannot supply that evidence.
  - **Verification.** Cross-checked `engineering/qualification/qualification-matrix.json` against the six E04 entries, `git status --short` and `git diff --name-only e2cb9d0 HEAD`. Architecture clarified sequencing. Both architecture and quality support the interim no-go. No performance changes. `python engineering/qualification/check_repository_root.py --show-current` passed.

## 7. Release scope split after R07

The owner deferred campaign declaration, execution, recovery and reporting,
independent job orchestration, and learning datasets. The complete implementation
and tests remain on `develop/campaigns` at `fd00b4ff98debb15fd18490a0d515e1a025a813a`.
The following work on `fix/v1.1-release-scope` supersedes references to these
features in the release checks above. Prior evidence remains historical.
D06 and the release decision remain on hold. No version, migration or tag change.

- [x] **Scope and storage.** Retain the three scientific tutorials, standalone
  science, the chosen-cut diagnostic, projects with optional fixed potential,
  exact selections, calculation reuse, provenance, plots, tables and exports.
  The CLI offers summary, inspect, validate and export. Remove examples 09/10,
  deferred execution modules and public bindings. Preserve the v3 layout, null
  query scope, advisory cleanup lock, manifest verification and collected
  operation history. Reject experimental declarations, samples, runs, queries
  and selections before mutation. The schema check now scans snapshot kinds at
  open and rechecks after another connection commits, with a per-connection
  cache. No claim of unchanged cold-open performance on large projects.
- [x] **Review and focused checks.** Used calm-milestone, calm-architecture,
  calm-storage, calm-science and calm-quality. Independent reviewers
  `science_scope`, `storage_scope` and `quality_scope` reviewed parity, storage
  and installation respectively. Fixed stale names and cleanup checks, WAL
  sidecar creation, CLI POSCAR order checks and optional dependency isolation.
  Replaying the original Cu/Ni tutorial with examples 09 and 10 on separate
  copies, a search-only campaign, an empty campaign query and an empty dynamic
  dataset selection gave five rejected projects with identical files in both
  modes. One imported Cu characterization retained its exact history.
  Focused pytest runs passed 147 project/science checks, 197 architecture,
  docs, parity and example checks after fixing stale projections, and 95
  installation, query, manifest, cleanup, export and reuse checks. Counts
  overlap. The strict docs build passed in a disposable environment.
- [x] **Regression inventory.** Of 2,743 original node IDs, 2,567 are unchanged.
  Fifteen retired files account for 148 IDs, including a lock check now using
  an ordinary v3 project. Of 28 other retired IDs, nine have renamed retained
  equivalents (snapshot, C6 parity, two cleanup, CLI inspection, selection
  export, plotting, tutorial inventory and typed follow-up calls). The other
  19 are confined to deferred features.
  Added eight scope checks including the lock replacement. Collection gives
  2,584 tests including the opt-in EMT tutorial. The science profile now
  requires all 2,583 ordinary tests, with unchanged skip, failure and duplicate
  checks. C6 still verifies seven fixtures and 21 direct comparisons across
  standalone, saved and reopened results. Campaign resume comparisons remain
  on the campaign branch. The synthetic P01 storage benchmark is independent
  of the removed production worker.
- [x] **Local controls on 18fc1f2.** On macOS arm64 with Python 3.12.16,
  artifact inspection, strict MkDocs and isolated base, science, project,
  dataframe, plot and viz wheel checks passed. All three tutorials ran from
  outside the checkout in a combined installation. The Cu/Ni result agreed
  with the two-contact reference formula at 0.05627315916010206 eV/Å².
  All 37 energy checks passed. Adding a material to a copy of the earlier
  worker project preserved its operation history after reopening.
  Ag(001)/Au(001) with conventional lattice parameters 4.08/4.12 Å, three
  and four planes, index 1 and a 0.02 strain limit gave one candidate with
  both principal strains ln(4.12/4.08). The endpoint areas were 8.3232 and
  8.4872 Å². At registry (0.13, 0.37) the two gaps were 1.7 and 2.3 Å.
  The baseline, source and installed wheel agreed on selection, content IDs,
  coordinates and repeated POSCAR hashes. The largest deviation from ideal
  layer heights was 4.1 × 10⁻¹² Å, within the existing fractional rounding
  bound. Each manifest verified.
- [x] **Repository checks.** The first full run on 18fc1f2 passed 2,581,
  failed two and deselected the EMT opt-in. Replaced the obsolete numbered
  script and campaign-stage checks with exact tutorial inventory and typed
  interface checks through project calculation and the refinement tutorial.
  Independent review by `quality_scope` confirmed retained coverage including
  both dispatch paths in the runtime reuse tests. All ten affected checks
  and Ruff passed.

Record the final commit, fresh artifact hashes, exact collected and executed
test IDs, EMT opt-in and installed checks together in the qualification
handoff. These local checks do not qualify an E04 cell or authorize release.
