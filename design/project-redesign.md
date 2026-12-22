# CALM project redesign

- **Status** — P01–P10 implemented. [P11 local results](project-redesign-qualification.md) are available. User observation remains open.
- **Scope** — Standalone science, study management, analysis and batch execution
- **Implementation plan** — [Milestones and acceptance criteria](project-redesign-roadmap.md)

A researcher should be able to reopen a study, find a candidate that was never
shortlisted, build that exact interface and write a POSCAR without repeating
the search. The same code should work for a calculation that never opens a
project. A cluster job should be able to return results without opening the
researcher's database.

The requirements below capture the maintainer's choices. The
[P01 technical review](project-storage-decision.md) records the disposable
database studies. The [P02 report](project-storage-v2.md) describes the
approved and implemented compact search slice. The [P03 roadmap](project-redesign-roadmap.md#p03--record-operations-and-protect-history)
records the approved v3 project scope, immutable names, provenance views
and local access checks. Later milestones still require review.

| To review | Start here |
| --- | --- |
| Changes to earlier designs and workflows | [Scope](#1-scope-and-relationship-to-existing-calm-designs) |
| Physical model and ASE data | [Scientific boundaries](#2-scientific-boundaries) |
| Identity, storage, recording and cleanup | [Project data and provenance](#3-project-data-and-provenance) |
| Queries, characterization and plotting | [Discovery and scientific analysis](#4-discovery-and-scientific-analysis) |
| Retention, reproducibility, portable files and HPC | [Recording results and moving work](#5-recording-results-and-moving-work) |

## 1. Scope and relationship to existing CALM designs

The scientific baseline is `v1.0.0` (`682e096`). The comparison point is
`develop/v1.1` at `fc46916`. At that point the [public inventory](../public_api.md)
and [snapshot project](../calm/project/snapshot_project.py) support explicit
save and load, names, dependency lineage, campaigns and datasets. The
store at that commit used `calm.snapshot_project.v1`. The
[current store](../calm/project/storage/store.py) uses `calm.snapshot_project.v3`.
P03 introduced a distinct format so older builds reject scoped databases.
Unscoped projects are rejected unchanged. No migration is provided.

Retain [CALM-D01 through D15](design-principles.md), the [domain
model](domain-model.md) and the scientific boundaries in the
[target architecture](target-architecture.md). The following changes apply
to this proposal wherever earlier designs differ.

| Earlier design | Proposed change |
| --- | --- |
| [Project management](project-management.md) PM01–PM04, sections 2–3 | Keep detached scientific results, atomic saves and one local SQLite database. Fix the project's potential policy at creation. Use immutable names, scoped recording, separate lineage and history views, lazy queries and protected cleanup. |
| PM05, section 4 | Keep typed cases and exact selection. Add portable jobs, configurable checkpoints and category-specific restarts. A failed calculation requires deliberate retry. |
| PM06–PM07, section 5 | Keep explicit immutable dataset memberships, validation, grouped splits and checksummed exports. A dynamic query can supply a frozen input population. |
| [Public API](public-api.md) and [workflows](user-workflows.md) | Extend discovery, ASE input preservation, characterization, plotting and export. Maintain a single implementation per scientific operation. |
| [Earlier roadmap](implementation-roadmap.md) R01–R02 and M06–M09 | No v1 Python compatibility layer or legacy project migration is required. Reject incompatible stores before writing, including earlier development snapshots. Package version remains a separate decision. |

### Reference workflows

1. **Notebook.** Generate surfaces and match cells without a project. Plot a
   Pareto front, pick an exact non-Pareto candidate and write its structure at
   a chosen path. Explicitly save the result later if desired.
2. **Long-running study.** Record several searches sharing surfaces. Reopen
   read-only, inspect progress, filter by orientation and strain, then expand
   one candidate into its search occurrences. Trace a relaxed result to the
   input structures, attempted operations and reference calculations.
3. **Cluster to laptop.** Prepare independent work from a fixed selection.
   Return one compact results file per job. Collect in one process, review
   missing and failed work, then take the closed database to a laptop. Inspect
   final results without downloading trajectories.

## 2. Scientific boundaries

### S01 — Standalone operations and construction

Scientific operations accept scientific inputs without project names, sessions,
record IDs or storage imports. Use the same kernels, resolved settings, order
and validation in a script, a recording context, a campaign and a batch job.
An explicit selection preserves membership, order and occurrence identity.
An unbuildable selection must give its reason. Never silently substitute a
candidate or repeat enumeration.

Preserve the [units and conventions](../docs/reference/units-conventions.md).
CALM uses column cell vectors and ASE uses rows. Preserve handedness, periodic
fractional registry, maximum absolute principal Hencky strain and the endpoints
`alpha=0` (A unstretched) and `alpha=1` (B unstretched).

The target build is a fully periodic bicrystal. Use equal initial separations
at A-top/B-bottom and B-top/A-bottom across the periodic boundary. Set the
second separation to the first by default, with no added boundary vacuum.
Isolated slabs retain their vacuum convention. Record both effective gaps.
The existing [explicit periodic gap](../calm/interface/settings.py) remains
available for deliberate asymmetric input and regression checks. This design
does not impose equal gaps after relaxation or infer equivalent contact
chemistry, registry or energy from equal spacing.

Keep raw calculator totals separate from strained-bulk excess energy, work of
separation and work of adhesion. Preserve formula, references, composition,
area, units, calculator evidence, convergence and multiplicity. For the current
two-contact pathways use the declared two-contact normalization. Never infer
an individual junction's energy from the average alone.

### S02 — Original ASE input and standardized state

Preserve a detached original structure alongside the standardized state used
for calculations. Keep original atom order, cell, periodicity, arrays, tags,
metadata and constraint definitions for supported ASE inputs. Store the
mapping, transformation and applicable tolerances. Neither caller mutations
nor edits to an exported copy may change the saved state.

Transfer a property only through an unambiguous mapping. A symmetry reduction
that merges differently tagged sites or a constraint with no defined image
requires an explicit decision before the affected transformation. Retain the
original and record the decision. Explain unsupported serialization before a
save can lose data. Use validated codecs, exclude live calculators and avoid
arbitrary executable object deserialization.

**Implemented P05 scope.** The [material guide](../docs/use/materials.md#keep-the-original-ase-input)
specifies supported metadata, numeric arrays and `FixAtoms`. The default
maps scalar site properties using verified periodic images. Ambiguous
merges and undefined transfers require an explicit `original_only` choice.
The decision and target-to-input indices for mapped cells survive project
round trips. New site data distinguish material identities. Descriptive
metadata affects stored content. Geometry-only reference identities are unchanged.

## 3. Project data and provenance

### S03 — Identity and relationships

One project owns one local database. Queries and graph traversal stay inside
that project. Use domain canonicalization for scientific equivalence. Store
common material, surface, transform and settings evidence once when equal.
The following are logical distinctions, independent of table layout.

| Concept | Meaning and required evidence |
| --- | --- |
| Scientific object | A material, surface, exact correspondence, interface state or scientific result under its domain identity rules. Retain the ordered sides, gauge and build recipe. |
| Stored content | Immutable, versioned evidence sufficient to reconstruct the saved state. Verify equality before sharing. Equal scientific IDs can have different retained evidence. |
| Occurrence | One membership of an object in a particular search or selection. Keep the exact source, ordinal, score, rank, Pareto scope and policy, population evidence and buildability. |
| Operation and attempt | Connect ordered inputs and outputs by role and ordinal. Record requested and effective settings, seeds, calculator and model identity, software versions, times, status, convergence, failures and reuse origin. A repeat gets a distinct attempt even for identical scientific content. |
| Name and annotation | An optional, unique name binds to one immutable snapshot. Generated descriptive labels, tags and study groupings support discovery without changing scientific identity. |

For example, two searches can share one coupled candidate recipe. Their two
occurrences retain different ranks and origin evidence. Building the second
occurrence records that particular input. A repeated relaxation creates
another attempt. A reuse decision points to the existing successful result
and its original attempt. Traversing this history must distinguish repeated
events without recursively duplicating the source graph.

Index dependencies automatically, including unnamed dependencies, with
visibility and inclusion controls. Make upstream and downstream traversal
available by relation, kind and depth. Support reverse lookups from a dataset
member to the calculation, case and campaign that contributed it. A hidden
dependency remains reachable through its provenance. Explicitly saved
standalone results expose only the history they actually carry. Never invent
an execution log for earlier work.

**Approved P03 provenance interface.** Use two views of the same graph.
Both accept a saved object or its exact name and work in a read-only project.

| Question | Interface | Evidence |
| --- | --- | --- |
| Where did this structure come from, and what used it? | `project.lineage("Cu-Ni-interface")` | Follow scientific dependencies upstream and consumers downstream. Preserve ordered surfaces, the exact search occurrence and the build recipe. |
| Which calculations ran, and what happened? | `project.history("Cu-Ni-interface")` | Show recorded attempts that produced or consumed the selected object, including failed attempts with no output. Include settings, timestamps, calculator evidence, status, convergence and diagnostics as available. |

A failed relaxation belongs in the input interface's history. It contributes
no output structure to lineage. Two successful attempts that produce identical
content can share a stored structure while remaining separate history entries.
An explicitly saved standalone result can have dependencies and no recorded
attempts. Inspection must neither run science nor create history.

### S04 — Economical storage and retrieval

Preserve a compact, searchable record for **every returned candidate**.
Keep enumeration bounds, admitted and retained counts, truncation, validation
evidence and selection policy. A capped result cannot claim that every
admitted candidate is addressable. Retain the exact coupled integer transforms,
source identities and scientific data needed to reconstruct any returned
candidate without repeating matching. Share immutable inputs across occurrences.

Do not construct atom arrays for all possible builds. Persist actual scientific
states when constructed and retained. Numerical compression must be lossless
for authoritative data. Indexed projections must agree with the scientific
objects, including units, missing values, ties and boundary comparisons.
Selecting one row should materialize only its required dependencies. An
explicit full search load may materialize all its members.

The [P01 membership experiment](project-storage-decision.md#checking-the-parent-manifest)
verified a selected page against an independently supplied digest. For
production, tie the selected page to the immutable named search and its
ordered collection. Check membership and load the member from a consistent
committed view. Keep the scope of a page check distinct from a full audit.

### S05 — Recording, access and lifecycle

**Approved P03 project scope.** Each project has one permanent computational
scope, chosen at creation. Reopening the project preserves that choice.

- **Geometry only.** Generate materials, surfaces, matches and interfaces,
  inspect geometric strain and export structures without a potential. The
  project cannot acquire a potential later or accept energy-based operations
  or results.
- **One potential.** Allow the same geometry workflows and calculator-backed
  work using the declared interatomic potential. A different potential requires
  a separate project. Check the model, weights where applicable and settings
  that affect the scientific result. A shared display name alone is insufficient
  evidence of compatibility.

Apply the rule to managed calculations, automatic recording, explicit saves,
campaign cases, dataset dependencies and incoming results. Reject a conflicting
calculation before execution and conflicting evidence before publication.
An energy-bearing dependency cannot bypass the rule by being embedded in
another object. Project scope places no restriction on standalone science.
Opening for inspection must work without initializing the potential.

- **Standalone.** Outside a recording context scientific work creates no
  database, output directory or automatic file export. Explicit save remains
  available for a result and its dependencies.
- **Active project.** Offer explicit-only, completed-only, completed plus
  failed attempts (default for automatic recording), and comprehensive
  recording. Capture useful diagnostics for failed attempts with no valid
  outputs. Detailed intermediate states require an explicit retention choice.
- **Read-only.** Permit multiple readers and one writer on a supported local
  filesystem. Reads, queries and plots perform no implicit project writes.
  Return a clear conflict on a competing writer after a bounded wait. Do not
  hold a database transaction during scientific calculation or external I/O.
- **Commit.** Publish a result, required dependencies, occurrence edges,
  operation status and name binding atomically. Roll back a failed write and
  distinguish persistence failure from scientific failure. Preserve the last
  committed view after interruption. Closing releases storage resources.

**P03 context decision.** Opening either a writable project or an existing
project with `read_only=True` is passive. Recording stays internal. One
explicit scope observes a single process, thread and asynchronous task.
Entering a nested scope raises an error, even for another project. Exiting
restores the prior context on success or failure. Standalone scientific
operations have no dependency on project storage. Naming a recorded result
adds a binding without inventing another execution.

The default scope records a returned result with its actual scientific status
or a raised exception with its diagnostic. Completed-only omits exceptions.
Explicit-only leaves persistence to the caller. Comprehensive recording also
includes observed calls inside the outer operation. These calls are published
together once the outer operation ends. A storage failure cannot be mistaken
for a failed scientific sample.

**Approved P03 naming rule.** Binding the same name to identical content is
idempotent. Reject different content under that name and tell the user to
choose a new name. For example, save a six-layer surface as `Cu-100-6L` and
an eight-layer surface as `Cu-100-8L`. No object-name revisions or implicit
latest version exist. Keep the exact stored inputs and occurrence identities
on every recorded use. Repeating a calculation creates a distinct attempt
even if the output is identical.

**P04 cleanup implemented.** `project.preview_cleanup(names=[...])` checks
the stored evidence and reports payload space by category, affected counts,
protected references and estimated reclaimable bytes. Only the requested
names and their exclusive dependencies are eligible. A protected name
blocks the whole batch. Shared dependencies survive. An empty name list
requests compaction only.

`project.apply_cleanup(preview)` confirms one review. It excludes campaign
execution, rechecks the database identity, references and contents under the
writer lock and checks surviving evidence before commit. A reserved name
cannot be reused. SQLite compaction follows commit and reports measured
sizes or an explicit failure. User files are outside this operation.

## 4. Discovery and scientific analysis

### S06 — Browse, query and compare

**Implemented P04 discovery.** Start with `project.summary()` and separate
inventories for materials, surfaces, searches, candidates, structures,
results, datasets and campaigns. Follow exact inventory entries through the
material hierarchy, search order and interface stage. Show generated labels,
both sides of a contact, aliases and recorded status counts. A campaign name
defines the current study filter. Custom groups and tags are deferred.

The first count or page fixes the inventory's view. An intervening addition
or cleanup requires a fresh inventory. A selected exact entry continues to
identify its saved content while it survives.

**Implemented P04 scientific queries.** Chain `where()`, `order_by()`,
`group_by()` and `limit()` on an inventory. Boolean groups, typed ranges,
units, missing values, study and provenance relationships and individual
producer or consumer attempts are supported. Select one `aggregate()`
minimum or maximum for contextual candidate comparisons. Apply occurrence
criteria together before the aggregate. Grouped rows keep access to every
contributing occurrence. The [project guide](../docs/use/projects.md#query-a-study)
lists fields and comparison rules.

**Implemented named queries.** Use `project.save(inventory, name=...)` to
store the versioned definition, parameter values and links to explicit scope
inputs. The name is immutable and follows the same conflict rules as a
scientific snapshot. The stored definition carries no matched membership.
`project.load(name)` and `inventory.refresh()` produce fresh live inventories.
Evaluation starts with the first count or page. Prior pages remain detached.

Use lazy typed collections. Push filters, sorting, aggregation and paging to
storage when supported. Preserve deterministic ordering with a stable tie
breaker. Use a consistent population for a page sequence or report a stale
view. Provide bounded previews, optional DataFrame conversion and explicit
materialization. Only live queries need the open project. Materialized
scientific objects remain usable after close.

| Scope | Default result | Context rule |
| --- | --- | --- |
| Whole project | One row per scientific identity | Expand to exact occurrences on request. |
| Specific search | Its occurrences in search order | Preserve search-specific rank, score and Pareto status. |
| Multiple searches | Unique objects unless occurrences requested | Filtering or sorting by a contextual property requires a search or an explicit aggregation rule. Show its scope and contributing occurrences. |
| New analysis population | Explicit membership and order | Recompute ranking or Pareto only as a separate operation with declared metrics and scope. Preserve the original results. |

For a candidate with ranks 3, 17 and 8 in three searches, a project-wide
request for unique candidates ranked in the top five is ambiguous. With the
second search as context it fails the filter. With explicit minimum rank
across the three it passes. A downstream calculation must identify the chosen
occurrence whenever its context matters. Never join predicates on two
different occurrences as though both held on one.

Group comparisons by compatible scientific meaning by default. Expose
differences in quantities, calculator and model, reference states, units,
normalization and relaxation protocol. Permit deliberate comparisons across
labeled groups. Keep dimensionally incompatible quantities separate and
preserve all scientific validation rules for deriving an energy.

### S07 — Selections and membership history

A saved selection defaults to fixed, ordered occurrence membership. A saved
dynamic selection also stores its query or geometry, axes, transforms, scope
and policy. Reevaluation can produce a new membership snapshot. Preserve prior
snapshots and expose membership differences. Use a distinct name when naming
a changed snapshot. Explicitly freeze the snapshot, ordered
members and originating evidence consumed by a calculation, export or dataset.
Dynamic definitions cannot silently change earlier results.

**P04 selection history implemented.** Use `project.create_selection(name, source)`
for a fixed selection from an inventory or ordered exact rows from a single
family. Repeated positions survive. Use `dynamic=True` with an inventory to
enable explicit reevaluation with `selection.refresh(name=...)`.
A grouped identity requires an exact choice. A query-backed snapshot links
to its definition and preserves the original search context. A fixed
selection cannot refresh. A dynamic refresh with changed membership adds
a predecessor link under a new name. Unchanged membership can reuse the
same snapshot. Compare positions by exact content, pairing repetitions in
order. History follows the chosen branch from oldest to newest.

Recorded operations retain the input position and selection ID alongside
search evidence. Dataset declarations bind the ordered source IDs and the
selection before any duplicate or failure policy. Exports include this
order and the query definition where present. Plot-based selection belongs to P09.

### S08 — Characterization

P06 implements the required descriptors, frame selection and per-side
composition. Layer analysis and measured contact separations remain proposed.

Provide standalone characterization on objects and collections. Use the
same descriptors for querying, tables, plots and comparisons. Record units,
definition, source state, method version and missing-data reason.

| Object | Required coverage | Proposed extensions for qualification |
| --- | --- | --- |
| Material | Composition and reduced formula, atom and formula-unit counts, cell lengths and angles, volume, volume per atom and formula unit, mass, density, space group and crystal system | Compare original, standardized and optimized states with their mappings. |
| Surface | Parent and slab composition, Miller indices, both termination labels and shift, label agreement, layers, area, thickness, isolated slab vacuum, bulk formula-unit compatibility, excess composition and reservoir flags | Element-resolved surface density, layer compositions and spacings. |
| Interface | Ordered face pairs at both contacts, in-plane area, cell height, strain, registry, effective gaps, state and total composition | Per-side composition, layer spacing and measured contact separations distinguished from prescribed gaps. |

Keep integer stoichiometry accounting explicit. A slab with two Li and one F
relative to LiF has one complete formula unit and one excess Li. Flag the
reference limitation. No chemical potential is inferred. Define layer and
contact assignment, tolerances and reference planes before qualifying new
descriptors. Coordination, bonding analysis and automated equivalence of the
two junctions remain deferred.

### S09 — Visualization and selection

Offer methods on relevant objects and collections plus a shared visualization
module. Both paths use one implementation. Support Matplotlib by default with
user-provided axes, returned figure and axes, labeled units, styles and
publication-quality exports. Keep visualization optional and support headless
rendering. Interactive features have optional dependencies.

| Family | Requested plots |
| --- | --- |
| Matching | Pareto fronts and trade-offs, lattice mismatch and strain distributions |
| Refinement | Strain partition scans, registry energy landscapes and registry optimization history |
| Relaxation and energetics | Relaxation convergence, energy versus strain, area or thickness |
| Comparison | Orientation heatmaps, termination comparisons and campaign or material-system comparisons |
| Inspection | Atomic structures and scientific provenance graphs |

Expose the population, grouping, units and missing observations. Distinguish
sampled registry points from any interpolation. A final-only relaxation lacks
a convergence trace. Explain the required retention setting without starting
a calculation. Interactive views support zoom, hover, point, rectangle and
lasso selection, linked plots and synchronized tables. Use adaptive rendering
for large populations. Resolve selections against the underlying full dataset,
including coincident points. Support full-resolution export. Bins and display
samples must never determine scientific membership.

## 5. Recording results and moving work

### S10 — Retention and reuse

Retain completed operations and failed attempts by default in an active
recording project. Control optimization detail independently. Resolve the
individual calculation override first, then campaign, then project default.
Record the resolved policy and actual availability.

| Level | Retained evidence |
| --- | --- |
| `final` (default) | Final geometry, convergence or termination status, total energy, final forces and stress when available. Preserve units and conventions. |
| `history` | Final evidence plus available per-step numerical histories, such as energy and maximum force. |
| `trajectory` | History plus intermediate atomic states and available calculator results in an external trajectory file. |

Never request a calculator property solely for storage. Missing values stay
unavailable. Preserve evidence intrinsic to a scientific result, such as a
strain scan's sampled states or a registry search's defined trace. Optional
relaxation detail cannot erase an operation's scientific contract.

For individual calculations reuse is opt-in. For resumed campaigns reuse
verified compatible successes by default. Compare exact scientific inputs,
effective settings and seeds, constraints, implementation and applicable
calculator, model and resource identities. Require evidence sufficient for the
requested result. Unknown identity, missing required data or nonconvergence
cannot establish a reusable success. Report the reason and allow deliberate
recomputation. Preserve each original attempt and each decision to reuse it.

### S11 — Files, portability and reproducibility

A normal plot, CSV or POSCAR export writes to the requested path and returns
the paths written. Use predictable, collision-safe names for batch members and
preserve the selection order. No obligatory file catalog or copy inside the
project. A project may record lightweight export metadata on request.

| Record | Purpose and default |
| --- | --- |
| Optional companion file | JSON or YAML with source identities, units, relevant settings, paths and output metadata. For batches default to one consolidated file when enabled. Allow one per structure. |
| External trajectory reference | User-selected location, format, owning attempt, available steps and integrity information. Keep trajectory bytes outside the project database. |
| Reproducibility manifest | Export for one result and its transitive dependencies or for the full project. Include exact input snapshots and occurrences, settings, seeds, operations, attempts, software, calculator and resource evidence, conventions, external references and checksums as available. |
| Dataset export | Preserve the existing validated population, split, schema, source evidence and checksum contract independently of optional companion files. |

Prefer relative file references where meaningful. Allow explicit directory
remapping and optional verification. Open and query a moved project even if
external files are missing. On access distinguish missing, changed and
unverified files. Never silently substitute a file with a matching basename.
A manifest check against the current environment reports matches, mismatches
and unverifiable items. A scientific result must remain inspectable without
rerunning a provider, downloading weights or copying credentials.

### S12 — Portable batch work and recovery

1. **Prepare.** Freeze a work list with exact scientific inputs, settings,
   expected items and identities. Share immutable data across items. Partition
   deterministically into independent jobs. Also support ordinary standalone
   Python execution without project persistence.
2. **Execute.** Each job reads its inputs, uses local scratch when available
   and writes one compact results file for its assigned calculations. No
   worker opens the project database. Record available job and task metadata
   separately from scientific identity.
3. **Checkpoint.** Offer end-only, per-result and periodic writes. Default to
   incremental periodic checkpoints by elapsed time or completed count. Write
   newly completed work and failures. Flush on normal exit. An interrupted
   update must leave prior complete checkpoints usable.
4. **Collect.** One writer validates work identity, version, membership,
   attempt, integrity and result compatibility before publication. The same
   operation runs manually or from a dependent batch job. Reimporting the
   same attempt is idempotent. Preserve deliberate retries. Report conflicting,
   corrupt or incomplete records without overwriting valid work. Support
   partial collection and resumption without duplicating prior imports.
5. **Restart.** Report completed, missing, interrupted, failed, unconverged and
   blocked items separately. Default to missing and interrupted items. Require
   explicit selection of other categories. Changed scientific controls create
   a new declaration. Resume from committed scientific boundaries
   with verified reuse. Preserve earlier attempts and the reason for each retry.

The lightweight CLI covers inspection, validation, export, batch preparation,
collection, status and checkpoint recovery. It calls the same services as
Python. Document SLURM examples for preparation, job arrays and a collection
job that can report failures. Users control submission, monitoring, resource
allocation and cancellation. No native scheduler, queue or background service
is required.

## 6. Decisions reserved for review

The [roadmap](project-redesign-roadmap.md#workload-matrix) records the
selection of lossless compressed blocks and the primary qualification range
of 10,000–100,000 returned candidate occurrences per project.
The [P01 review](project-storage-decision.md#review-outcome) recommends
local budgets, a logical schema, indexes, numerical encodings and a
checkpoint policy. P02 adopted the v2 format and keeps exact occurrence
retrieval internal. P03 keeps scoped recording internal and rejects nesting.
P03 enforces a permanent scope and immutable names. Both lineage and history
are public. P04 uses chained filters and grouped Boolean conditions.
P08 uses a JSON plan, a shared ZIP archive and one checksummed file per job.
The initial configurable checkpoint defaults are 20 items or 30 seconds.
P09 uses Matplotlib for both static and interactive candidate plots.
P10 provides the `calm` command with JSON output and explicit exit codes. Qualify scientific
definitions before enabling new descriptors. No additional dependencies,
release designation, migration or production changes follow from this proposal.
