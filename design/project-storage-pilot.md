# P01 storage pilot

This first [roadmap experiment](project-redesign-roadmap.md#2-p01--prototype-and-qualify-the-database)
covers local scientific search results. Production code, existing projects
and the production schema are unchanged. This report
records the original whole-graph writer. The current runner uses the
[batched writer](project-storage-scaling.md) and
[population chunks](project-storage-chunks.md) on the same scientific cases.

## Run the scientific controls

Run from the checkout root with the CALM science environment, SQLAlchemy,
SQLite JSON and dbstat support, and a Unix platform with process RSS reporting.
The runner creates a private temporary directory per trial, removes it on
exit and writes measurements and query plans to standard output.

```sh
SPGLIB_OLD_ERROR_HANDLING=False python -m benchmarks.project_storage --trials 3 --samples 21
python -m pytest -q tests/unit/benchmarks/test_project_storage.py
```

The [workload](../benchmarks/project_storage/workload.py) uses deterministic
standalone searches without random sampling. Two LiF(100)/Li₂O(100) tutorials
retain 60 and 429 candidates at maximum indices 12 and 20. An index-12
reranking changes the mismatch weight from 0.5 to 0.8 and retains 24 of 60.
Nine ordered reduced B05 pairs add eight empty searches and one single-member
search. The B05 regression fixture is based on `v1.0.0` at `682e096`.
The current standalone results supply the geometry and occurrence oracles.

The [three layouts](../benchmarks/project_storage/layouts.py) replay the same
validated production graph. Each uses one SQLite file, foreign keys, 4 KiB
pages, DELETE journaling, FULL synchronization and a single data transaction.
The snapshot replay keeps the existing schema and canonical JSON. The shared
layout separates equal recipe, ordered surface evidence and population bytes,
keeps source and Pareto context per occurrence, and adds projections and
indexes. The block layout also packs rotations and principal strains as ten
little-endian binary64 values and compresses individual payloads and parts
with zlib. The typed search identity payload stays intact in both prototypes.

The [runner](../benchmarks/project_storage/__main__.py) rotates the layout
order over three trials and spawns a fresh process for each writer, direct
reader and query suite. OS caches can persist. Every direct read starts with
the same name and ordinal, closes the database, then builds the chosen
non-Pareto member. The build timer includes conversion to ASE and hashing.
Every reader disables the matching entry point. Process startup is separate.

## Local measurements on 16 December 2026

The trial used `develop/v1.1` at `a93d6bb` plus the pilot sources, a local
APFS volume with about 207 GiB free, macOS 27.3 on ARM64 with 10 logical
CPUs and 32 GiB RAM, Python 3.12.16, SQLite 3.55.0 and zlib 1.3.2. The
environment supplied NumPy 2.5.5, SciPy 1.18.1, ASE 3.30.0, spglib 2.8.0
and SQLAlchemy 2.1.10. BLAS and OpenMP thread counts used environment
defaults. The physical disk model was unavailable.

The SHA-256 digest of the sorted name and root content ID pairs was
`3fbe49c937dd3f8603b4b78c3f037552372de86411362c58434a5f2dedfbfb2f`
in all trials. There were 514 memberships, 430 distinct scientific candidate
IDs, 59 IDs with different ranks, eight surfaces, two materials and 1,586
dependency edges. Each alternative stored 430 distinct recipe parts, two
sets of candidate surface evidence and five distinct population witnesses.

### What changes when a scientist builds one member?

The production control saved all 12 searches through `project.save` in
4.38 s and loaded them individually in 5.38 s, measured as the median of
each trial's summed operations. Standalone input preparation and matching
took 4.49 s. Saving the 429-member search alone took 3.44 s.

Opening the production project, loading that named search, taking ordinal
428, closing and building took **2.93 s** (2.88–2.95 s) with a median
peak RSS of **189.8 MiB**. The public load materializes all 429 candidates.
The experimental direct readers validate one candidate, its ordered
surfaces and two materials, then check the origin search ID and ordinal.
The block reader decompressed 35,623 bytes for this selection.

| Direct reader | Open through detached build, median (range) | Median peak RSS |
| --- | ---: | ---: |
| Snapshot replay | 209 ms (207–211) | 88.9 MiB |
| Shared | 212 ms (209–215) | 88.5 MiB |
| Blocks | 211 ms (211–213) | 89.5 MiB |

Fresh worker startup added about 0.54–0.55 s separately. The public path
includes production open checks and whole-search validation. The direct
path uses a lighter SQLite open and verifies the parent graph separately.
These are different workflows. A production implementation would need to
define how to verify membership efficiently before promising this latency.

### Cost of storing the same graph

Replay starts from validated logical records. Write time includes layout
encoding, inserts, index maintenance and commit. It excludes input loading
and schema initialization. Writer RSS includes the entire source fixture in
memory. Times and memory are medians across three fresh workers.

| Layout | File MiB | Bytes per membership / per distinct recipe | Write ms (range) | Memberships/s | Peak RSS MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Snapshot | 8.68 | 17,715 / 21,175 | 97.9 (96.6–102.6) | 5,253 | 147.1 |
| Shared | 6.29 | 12,830 / 15,336 | 111.7 (111.5–111.8) | 4,601 | 140.2 |
| Blocks | 2.11 | 4,303 / 5,144 | 146.7 (144.5–147.7) | 3,505 | 134.6 |

The shared file shrank 27.6% and took 14.2% longer to write. The block
file shrank 75.7% and took 49.9% longer. Layout encoding accounted for
76.6, 92.2 and 135.2 ms respectively. The replay through close, including
input and schema preparation, took 193, 205 and 240 ms. These comparisons
isolate layout costs from production graph capture and transactional checks.

The snapshot, shared and block files contained 7,424,554, 3,834,684 and
987,677 payload bytes respectively. Indexes occupied 252, 552 and 552 KiB.
Each edge table occupied 280 KiB. Remaining bytes cover keys, projections,
other tables and SQLite overhead. No free pages remained. The per-member
and per-recipe values both divide the entire file, including fixed costs.

### Discovery and exact selection

Each cell reports milliseconds for the first execution in query sequence,
then the warm median and warm p95. Each trial used 21 warm samples per
query. The table takes the median of each statistic across the three trials.

| Operation | Snapshot | Shared | Blocks |
| --- | ---: | ---: | ---: |
| First 10 rows | 0.490 / 0.181 / 0.216 | 0.354 / 0.020 / 0.024 | 0.297 / 0.020 / 0.022 |
| Last 10 rows | 0.218 / 0.178 / 0.181 | 0.060 / 0.020 / 0.022 | 0.043 / 0.020 / 0.022 |
| Inclusive strain filter, 7 rows | 9.90 / 9.54 / 10.23 | 0.480 / 0.314 / 0.358 | 0.462 / 0.310 / 0.340 |
| Ordered orientations, 513 rows | 10.62 / 10.28 / 11.01 | 1.92 / 1.46 / 1.77 | 1.34 / 0.992 / 1.05 |
| Group by scientific ID | 1.31 / 1.03 / 1.27 | 1.02 / 0.999 / 1.07 | 0.680 / 0.575 / 0.609 |
| Reverse membership, 3 rows | 0.756 / 0.571 / 0.780 | 0.121 / 0.017 / 0.021 | 0.101 / 0.017 / 0.018 |
| All 514 projected rows | 10.00 / 10.26 / 10.85 | 1.50 / 1.25 / 1.53 | 0.840 / 0.764 / 0.804 |
| One typed member without building | 191.6 / 188.9 / 192.0 | 190.0 / 188.4 / 191.2 | 191.2 / 189.2 / 191.4 |

The page plans seek by collection and ordinal. Pages instantiate zero
scientific candidates. SQLite extracts JSON fields in the snapshot replay.
Both alternatives use scalar columns. The strain plan still walks the
memberships, so these results establish the value of projections but do
not establish an optimal index. The 12-member shortlist took 2.28–2.29 s
to decode across layouts. Full typed decodes summed to 5.00–5.04 s.

## Correctness and next experiment

Each layout matched the production IDs, ordered edges and names, passed
SQLite integrity and foreign key checks, and reconstructed every search
through the CALM codecs. Every projected row and filter result matched
standalone expectations. Twelve detached builds per layout and trial
preserved occurrence identity, coupled integer maps, atom order, cell,
positions and periodicity. This includes the same intrinsic candidate
under different ranks and the last non-Pareto member. The regression
suite also checks a swapped membership, corrupt scalar and binary data,
rollback during name publication and refusal to reuse an existing directory.

**Prioritize direct retrieval and searchable scalar fields.** Keep both
sharing and compression in the next comparison. Compression saved space
but offered no material improvement in single-member latency. Measure the
cost of validating a member independently and reusing validated surfaces
across a shortlist. The [follow-up comparison](project-storage-scaling.md)
replaces the whole-graph replay and measures increasing populations.

The [current roadmap](project-redesign-roadmap.md#p01-evidence-and-review)
links subsequent evidence and the proposed storage contract. This
pilot supplies no cluster timings or production size budget. The physical
schema and P02 remain subject to design review.
