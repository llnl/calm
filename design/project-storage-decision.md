# P01 storage decision and technical review

**P01 complete, 16 December 2026.** The [local studies](project-redesign-roadmap.md#workload-matrix)
support the selected direction of one optional local SQLite database per
project, compressed candidate blocks and 10,000–100,000 returned occurrences
as the primary range. The prototype can build an exact member after close
and detect a changed parent manifest relative to a trusted digest. The
300 ms direct-build target was missed on a heavily loaded host. Keep it
provisional.

This review recommends a logical contract for P02. Adopting a production
format requires a separate decision. The production schema, project files,
public API and standalone scientific path are unchanged.

## Evidence and choices

| Question | Evidence | Recommendation |
| --- | --- | --- |
| How much of a search must be loaded? | The [scientific control](project-storage-candidates.md#scientific-control) reproduced exact ordinal 428 from one candidate and four dependencies. [Checking the parent](#checking-the-parent-manifest) preserved that decode count. | Offer an exact occurrence read with local membership validation. Keep an explicit whole-search load. |
| What should be shared? | The [layout comparison](project-storage-pilot.md#cost-of-storing-the-same-graph) reduced 8.68 MiB to 6.29 MiB with sharing and 2.11 MiB with blocks. The original block writer took 49.9% longer than snapshot replay. | Share immutable inputs, recipes and identical evidence. Keep rank, source context and population evidence per occurrence. |
| How should evidence scale? | [Statement batching](project-storage-scaling.md) bounded graph staging. [Chunking](project-storage-chunks.md) reduced 100,000-member writer peaks by over 95% with some added CPU cost. | Stream ordered writes in one data transaction. Start with the tested 128-row batches, 2 MiB staging target and 128-entry evidence chunks. |
| What matters at 100,000 occurrences? | [All three shapes](project-storage-candidates.md#write-performance) wrote in median 44.15–48.43 s at 100.7–108.5 MiB peak writer RSS and 312.60–377.84 MiB per file. | Keep indexed scalar projections and measure the cost of each additional index. |
| Should structure arrays use the same compression? | [Selective compression](project-storage-structures.md#which-fields-benefit-from-compression) saved 78% of standalone write time at equal file size for 10,000 states of 500 atoms. | Compress atomic numbers and side labels. Keep positions and forces in lossless binary64 blocks. Recheck page use for other atom counts. |
| When should a batch flush? | [Periodic checkpoints](project-storage-recovery.md) preserved 80 prior records at an interrupted write and used 80 syncs across ten jobs. Per-result used 1,000 syncs and preserved 86. | Use periodic incremental output with a final flush. Keep the interval configurable. Revisit thresholds with real job durations and site measurements. |

The [optional million-occurrence run](project-storage-million.md) is partial.
No new million-scale run is required for the revised range. The studies
combine real scientific controls and synthetic scale cases. Comparisons
apply within matched trials. Earlier experiments used different writers,
so their absolute times cannot be combined into one speedup.

### Coverage and limits

The original comparison covered snapshot, shared and compressed
replays on the scientific pilot and selected scaling fixtures. After
the layout decision, only compressed blocks ran all six revised candidate
cases. There is no full cross-product of three layouts and six cases.
The studies support a recommendation for the selected layout. They cannot
rank all alternatives for each individual case. The full export measurements
cover a CSV of every candidate projection and a compact SQLite rewrite of
the complete database. A portable scientific project export, public
API turnaround at scale and a cluster trial remain unmeasured.

The [structure study](project-storage-structures.md) compared encodings
under the same logical fixture. The [batch study](project-storage-recovery.md)
compared checkpoint policies on a dedicated attempt database and synthetic
payloads. Neither implements the eventual integrated project schema.

### Direct build control

Three fresh readers of each kind used the same real LiF/Li₂O index-20
search, build inputs and graph digest with matching disabled. Order
alternated by trial. Times include open through detached build. Process
startup added 0.51–0.52 s separately.

| Workflow | Median time and range, ms | Median peak RSS MiB | Candidates decoded |
| --- | ---: | ---: | ---: |
| Public project, load named search and select ordinal 428 | 2,899.8 (2,879.0–2,910.0) | 189.2 | 429 |
| Prototype, verify membership and fetch ordinal 428 | 206.9 (206.8–207.1) | 89.5 | 1 |

The public path includes production opening checks and validates a full
search. The prototype performs a narrower read. This compares the cost of
completing the same user task through two workflows. The direct-read
budget applies to the prototype until the production path is measured.

### Checking the parent manifest

The original reader compares a candidate's scientific ID with the ordered
retained IDs in the search. A writer can change another entry in that
chunk and recompute both checksums. The selected ID still agrees. A
[regression](../tests/unit/benchmarks/test_project_storage.py) reproduces
this case and verifies rejection before the reader decodes a candidate.

The [additional control](../benchmarks/project_storage/direct_study.py)
compares the full graph with the original project and standalone scientific
expectations. In that same read transaction it saves a SHA-256 digest of
the name, search and collection IDs, codec versions, stored header hashes,
page position, width and ordered ordinal-to-content-ID edges for that page.
The independent reader receives the digest from the experiment, checks
it and loads the selected member in a single read transaction. It checks
one retained-ID chunk, the candidate fingerprint, origin and dependencies.
Changing the collection header or a selected page edge fails. Changes to
edges on other pages require a separate check. The two headers include
chunk references, so header cost still grows with the number of chunks.

Two runs each rotated all three paths over three trials in fresh processes.
Both reproduced the [pilot graph](project-storage-pilot.md#local-measurements-on-16-december-2026),
non-Pareto ordinal 428 and its detached build with matching disabled.
The first run overlapped with tests. The repeat ran without concurrent CALM
tests. Host load remained high, with a one-minute load average of 87 on
ten logical CPUs at the start of the repeat. File caches may be warm.
Times are medians and ranges from open through detached build. The
reference audit took 7.72 and 7.67 s separately, including about 0.19 ms
to compute the digest. Reader startup took 0.67–1.30 s separately.
Target selection and final oracle comparison are outside the read timer.

| Reader | First run ms | Repeat ms | Peak RSS MiB, first / repeat | Candidates decoded |
| --- | ---: | ---: | ---: | ---: |
| Public named search | 4,653.1 (4,607.2–4,704.9) | 4,854.1 (4,509.3–5,163.3) | 191.6 / 189.6 | 429 |
| Direct, stored manifest | 415.4 (368.3–460.0) | 327.4 (249.6–502.1) | 91.7 / 91.0 | 1 |
| Direct, independently supplied page digest | 283.7 (279.3–473.5) | 342.0 (312.1–414.0) | 91.7 / 91.2 | 1 |

In the repeat the checked path saved 4.51 s and 98.3 MiB against loading
the named search. The timing difference between the two direct paths
changed sign. These trials cannot isolate the incremental verification
cost. Both paths missed the proposed 300 ms median in the repeat.

For P02, compute the ordered page digests from the validated graph during
publication. Bind their ordered list to the immutable root resolved by
the saved name in the same commit. Verify that binding and the requested
page before returning the member. Require a negative test that changes
both a page and its local checksum. Retain an explicit whole-graph audit.
The experiment supplied an independent digest and did not implement the
production root binding. In-file checks alone cannot authenticate a file
whose entire contents can be replaced.

Reproduce the comparison from the checkout in the science environment.
Each invocation creates a fresh temporary project, then removes it.

```sh
export SPGLIB_OLD_ERROR_HANDLING=False
python -m benchmarks.project_storage.direct_study
python -m pytest -q tests/unit/benchmarks/test_project_storage.py
```

## Proposed persistence contract

The first P02 slice covers searches, their dependencies and direct reads.
The remaining rows guide later milestones and do not import their scope
into P02. These names describe logical roles and are independent of any
public Python spelling.

| Record | Identity, fields and integrity | Access path |
| --- | --- | --- |
| Schema and codecs | One schema identifier per database, version per evidence codec. Store numerical dtype, shape, byte order, units and conventions in the versioned contract. Refuse unknown versions before writing. | Read schema metadata first, with no automatic conversion of existing studies. |
| Science and shared content | Separate logical scientific identity from immutable stored content identity. Use the existing canonical scientific definitions. Digest exact encoded parts, then check equality before interning. | Unique content key and digest lookup for shared inputs and recipes. |
| Search and collection | Preserve the resolved request, ordered surface pair, admission and retention counts, truncation, policy, population digest and original typed identity evidence. | Resolve a saved search to its immutable root and collection. |
| Occurrence | Link the exact search, ordinal and candidate content. Retain occurrence identity, source provenance, score, rank, Pareto context, validation and buildability. Equal scientific IDs may occur in several searches. | Unique ordered membership per collection and ordinal. Index scientific ID for comparisons and reverse lookup. |
| Population evidence | Versioned manifests for admitted, typed, retained-ID and collection arrays. Bind each checksum to owner, field, chunk position, width and count. Distinguish ordered retained IDs from admitted witnesses. | Fetch referenced chunks by key. A capped search exposes only retained occurrences. |
| Scientific arrays and projections | Preserve coupled integer maps and lossless rotations and strains. Verify projected scalar values against decoded records, including units and inclusive boundaries. | Index ordered orientation and maximum absolute principal strain where plans benefit. Verify plans and measure write cost before adding combinations. |
| Provenance | Typed, directed dependency edges with role and ordinal. Preserve source and output order. An automatically captured dependency remains reachable. | Unique owner, role and ordinal. Index dependency for reverse traversal. |
| Names, operations and history | Explicit name revisions point to immutable content. Attempts carry their own identity and effective input, settings, calculator, status and reuse evidence. Never infer past executions from a standalone save. | Resolve exact revisions. Key attempts by declared work and attempt, preserving earlier failures. |
| Final states | Retain actually saved atom order, species, side identity, ASE cell rows, Cartesian positions, PBC, termination, raw energy and available final forces and stress. Keep missing values distinct from zero. | Link the exact input occurrence or attempt. Read one complete state without decoding unrelated states. |
| Batch transport | Freeze version, ordered items, input revision, controls and compatible model identity. Workers read immutable inputs and emit one checked result stream per job. | A single writer validates identity, content and attempt before collection. Reimport is idempotent. A deliberate retry receives a new attempt. |

### Required behavior before accepting P02

1. Save searches sharing dependencies in bounded batches. Publish content,
   ordered edges, evidence and names atomically. A failed commit must leave
   the previous state visible and no partial name or graph.
2. Reopen in a fresh process. Resolve one saved name and ordinal. Check
   the retained-ID chunk, candidate origin, occurrence, ordinal and content
   fingerprint, then validate only the required dependency closure. After
   close, build that exact member. Do not re-rank, substitute or repeat matching.
3. Verify identical coupled maps, order, atom identities, cell, positions,
   PBC, registry and both contacts against the standalone control. Include
   a non-Pareto member, a capped population, two ranks for one intrinsic
   candidate, an unbuildable member and corrupted references.
4. Verify the [parent binding](#checking-the-parent-manifest) using a fresh
   reader with no access to the original project or benchmark oracle.
   Measure the read and write costs of the binding at both endpoints.
5. Keep explicit full validation available. Preserve unknown stores without
   mutation. Opening or querying a project must never construct a calculator
   merely to fill missing results.

## Proposed local qualification budgets

These review targets used the first local measurements to allow headroom.
Use the same durability, fixture, timing boundaries and fresh-process
protocol as the linked studies. Compare medians of at least three matched
trials, report ranges and retain first calls and warm p95 separately.
Treat scientific or provenance mismatches as failures regardless of speed.
Re-establish production baselines when P02 includes public capture and
open-time validation. The targets are unsuitable as unconditional CI limits
on other hardware.

| Workload | Review target | Observed medians |
| --- | --- | --- |
| 10,000 candidate occurrences | ≤6 s, ≤128 MiB peak writer RSS, ≤45 MiB file | 4.63 s, 101.6 MiB, 37.27 MiB |
| 100,000 candidate occurrences | ≤60 s, ≤128 MiB peak writer RSS, ≤425 MiB file | 48.43 s, 108.5 MiB, 377.84 MiB |
| Discovery at 100,000 | ≤1 ms warm p95 for ten IDs or a checked reference, ≤5 ms warm p95 for strain count, ≤200 ms grouping | 0.021 ms first or last page, 0.347 ms reference, 1.949 ms strain, 153.85 ms grouping |
| Real LiF/Li₂O index-20 direct build | ≤300 ms from open through detached build, one candidate decoded | **Variable**. Original control 206.9 ms. With an independent digest 283.7 and 342.0 ms. One candidate in every trial. |
| 10,000 complete 500-atom states | ≤2 s, ≤150 MiB peak writer RSS, ≤275 MiB file | Selective compression took 0.960 s, 115.2 MiB, 234.57 MiB |
| The same states with 10,000 linked candidates | ≤6 s, ≤160 MiB peak writer RSS, ≤310 MiB file | Both writes took 4.929 s, 121.4 MiB, 270.23 MiB |
| 1,000-item local batch | ≤100 ms checkpoint component, ≤150 ms initial collection, ≤150 MiB worker or collector RSS, ≤25 MiB initial database | Periodic checkpoints took 24.31 ms, collection 88.32 ms. RSS was 94.97 / 104.95 MiB and the file was 19.76 MiB. |

The review recomputed each metric from three matched trials. Candidate
columns give the largest median for each metric across the three search
shapes. Page, reference and strain results summarize per-trial warm p95
measurements from 21 samples. Grouping is the median of one full grouping
per trial. These timings cover projections and local membership checks. Batch
collection sums creation, partial import and completion within each trial.
Worker startup, calculation, transfer and retries are separate. All
candidate write, discovery, structure and recovery medians met the targets.
Retain the original direct-build target for comparison and report host
load with the production measurements.

The largest separate candidate generator peak was 352.9 MiB. A writer
budget alone cannot bound an end-to-end workflow. For large studies
measure temporary space, transfer volume and startup separately. No
network latency, SLURM performance or cluster durability claim follows
from the local measurements.

### Final regression checks

The final run passed 152 benchmark, scientific, codec, calculator,
architecture and repository tests and 32 project storage tests without
skips. These include four new cases for changed manifests, collection
headers and page boundaries. Ruff lint and format checks passed. The
[recovery run](project-storage-recovery.md#reproduction-and-scope) also
covered campaign and energy tests before the final reader experiment.

## Review outcome

- **Selected for the project direction.** Keep one local database, shared
  immutable inputs, compressed candidate blocks, indexed scalar fields
  and separate ordered occurrence records. Use the revised primary range.
- **Recommended for the first production slice.** Version the schema and
  codecs separately. Atomically publish the named root and its membership
  evidence. Verify the selected page in one consistent read. Preserve
  full validation and refuse unknown stores before writing.
- **Recommended for later work.** Recheck selective structure compression
  at other atom counts. Use periodic incremental batch output and a final
  flush. Determine thresholds from real workloads and site measurements.
- **Production decision still required.** Agree on the on-disk identifier
  and policy for provisional development stores before changing production
  persistence. Review any new public spelling separately. The next bounded
  assignment is the [P02 save and exact retrieval slice](project-redesign-roadmap.md#p02--persist-a-compact-search-and-build-from-it).
