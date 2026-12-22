# P01 million-occurrence storage studies

**Partial qualification.** One complete trial of the large-search workload
passed on all three layouts. The run was stopped during the next shared write
at the user's request. That write is excluded. The orientation and screening
studies were only exercised at smaller sizes.

Each original stress workload targeted one million candidate **memberships**
before scientific deduplication. The [revised roadmap](project-redesign-roadmap.md#workload-matrix)
selects compressed blocks for qualification at 10,000–100,000 occurrences
and makes the million-occurrence studies optional.
No structures were saved in the stress test. The [three disposable layouts](project-storage-pilot.md) all use
[batched writes](project-storage-scaling.md) and [chunked population evidence](project-storage-chunks.md).
The snapshot replay uses JSON chunks. Shared also factors out identical parts
and indexes query fields. Blocks adds binary64 packing and independent zlib
compression. The production store and public API are unchanged.

## Verified large searches

| Layout | Write through close (s) | Peak writer RSS (MiB) | Closed file (GiB) | Occurrences/s | Bytes/occurrence |
| --- | ---: | ---: | ---: | ---: | ---: |
| Snapshot | 512.47 | 119.9 | 15.779 | 1,951 | 16,943 |
| Shared | 939.88 | 116.5 | 11.013 | 1,064 | 11,826 |
| Blocks | 562.64 | 112.9 | 3.705 | 1,777 | 3,978 |

Against snapshot, blocks saved 12.074 GiB (76.5%) and took 50.17 s
longer (9.8%). Shared saved 4.766 GiB (30.2%) and took 427.41 s longer
(83.4%). The peak writer RSS spread was 7 MiB. Including the reference
database, one replay and their journals, the largest sampled temporary
footprint was 31.53 GiB. The one-second file-length samples may miss
short peaks. The smallest closed database was about 3.98 decimal GB,
above the roadmap's tentative 1–2 GB range for this workload.

Blocks saved the most space in this trial. This
single trial cannot establish timing variability, explain the slower
shared write or determine the best layout for typical projects. Use the
[smaller repeated measurements](project-storage-scaling.md) alongside
the [chunked writer results](project-storage-chunks.md) when deciding
which sizes to prioritize. The qualification range is a design choice.

## Workload definitions

Only the first row was measured at this scale. Counts for the last two
rows describe the generator settings and expected graph.

| Study | Searches × width | Overlap per repeated pair | Unique recipes | Ordered pairs | Surfaces | Edges |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Large searches | 10 × 100,000 | 25,000 | 775,000 | 1 | 2 | 3,000,032 |
| Orientation | 100 × 10,000 | 2,500 | 762,500 | 5 | 6 | 3,000,306 |
| Screening | 1,000 × 1,000 | 900 | 100,900 | 1 | 2 | 3,003,002 |

Each study uses two materials, zero saved structures and zero operation
attempts. The [generator](../benchmarks/project_storage/populations.py)
first round-trips real templates through a temporary project. Large searches
and screening start from the 60-member index-12 LiF(100)/Li₂O(100) tutorial.
Orientation cycles through five index-9 pairs in order, 20 searches each.

| LiF top / Li₂O bottom | Terminations | Template members |
| --- | --- | ---: |
| (100) / (100) | LiF / O | 20 |
| (100) / (110) | LiF / Li₂O | 22 |
| (110) / (100) | LiF / O | 46 |
| (110) / (110) | LiF / Li₂O | 75 |
| (111) / (111) | Li / O | 28 |

Each pair has its own sequence of recipe IDs. A new search advances its
window by the width less the overlap. Reused recipes keep their IDs and
acquire new occurrences, origins, ranks and scores. The 25% overlap in the
first two studies and 90% in screening are stress assumptions. Differences
across studies reflect sharing and template data as well as width. Seed
20261216 varies keys, scalar strains and scores. Repeated transforms and
witness fields may favor compression. The synthetic rows exercise storage
only and cannot establish scientific equivalence.

## Measurement boundaries

Measured on 16 December 2026 on `develop/v1.1` at `a93d6bb` plus the local
P01 sources. The local Apple M1 Max host has ten logical CPUs, 32 GiB RAM
and APFS on solid-state storage, with about 206 GiB initially free. The
[science environment](project-storage-pilot.md#local-measurements-on-16-december-2026)
uses Python 3.12.16 and SQLite 3.55.0. Thread settings used environment
defaults. The runner replayed one ordered input in fresh sequential
processes in snapshot, shared, blocks order. OS caches could persist.

Writer wall time runs from opening both databases through closing them.
It includes schema creation, source reads, JSON parsing, encoding, indexing,
one durable data commit and close. SQLite used 4 KiB pages, FULL
synchronization, DELETE journaling and foreign keys. The writer staged up
to 128 rows per batch with a 2 MiB payload target. Each evidence chunk
held up to 128 items. Peak writer RSS is the operating system high-water
mark at close, including interpreter imports and SQLite caches. File bytes
include all indexes. Generation, process startup, size accounting, queries
and independent verification are separate.

## Verification and gaps

All three files passed SQLite integrity and foreign key checks. The
independent reader compared every restored payload, identity, name and
dependency edge with the reference. It checked the counts of one million
memberships and 775,000 unique recipes. The [study probes](../benchmarks/project_storage/studies.py)
verified the first and last ten entries of the last search, random
ordinals and the two reverse memberships for a shared recipe. These
queries retrieve identifiers. Scientific reconstruction is tested separately.

The runner emits a progress line after verification and the detailed JSON
only after all trials finish. The table uses the three completed progress
lines and sampled file lengths. The interruption left no detailed million-row
JSON, input digest, phase timings, query percentiles, generation peak RSS
or repeat statistics. The temporary databases were removed. There was no
cluster trial or production schema decision.

Two small mixed trials on all layouts passed at 10 × 100, with 875 unique
recipes and 200 memberships matching the (111)/(111) filter. A unit case
verified ten reverse memberships across overlapping searches. In the real
scientific control, the [original graph digest](project-storage-pilot.md#local-measurements-on-16-december-2026)
matched for 514 occurrences and 430 scientific IDs. Each layout reproduced
12 detached builds. Ordinal 428 of the index-20 search required decoding
one candidate with matching disabled. The focused regression selection
passed 53 tests and the project storage suite passed 32.

The following command reproduces just the completed large trial in the
science environment. It is a heavy, explicitly opt-in local run.

```sh
SPGLIB_OLD_ERROR_HANDLING=False python -m benchmarks.project_storage \
  --populations 1000000 --width 100000 --overlap 25000 --study-checks --trials 1
```
