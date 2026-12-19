# P01 population evidence in independently verified chunks

This [batched writer follow-up](project-storage-scaling.md) covers the three
disposable SQLite replays. The production snapshot store continues to generate
the scientific control. The experiment changes no public API, existing project
or production schema.

## Storage and verification

The [splitter](../benchmarks/project_storage/evidence.py) reads 64 KiB at a
time from the canonical SQLite text payload. It uses Python's JSON decoder
for individual elements, preserving typed tuple wrappers. Four arrays move
out of the parent record.

| Array | Count checked against |
| --- | --- |
| Search population witness | Admitted population |
| Typed search identity witness | Admitted population |
| Ordered retained candidate IDs | Retained population |
| Collection search witness | Population of the originating search |

Each parent stores a small manifest per array. It specifies a format
version, total count, chunk width and ordered references. A reference
binds a SHA-256 digest of the stored bytes to the parent content ID, field,
zero-based chunk index, width and total count. Each chunk holds up to 128
entries. An empty array has zero references.

The snapshot replay stores separate JSON chunks. Shared and compressed
replays reuse matching bytes after checking equality. Compressed chunks
use zlib independently. All changes share the transaction that publishes
the graph and names. The synthetic input database retains the original
whole-record format.

`Reader.read_population_chunk` takes a parent content ID, field and chunk
index. It reads the parent manifest and only the requested chunk. It
checks the binding, checksum and exact length. This detects corruption
relative to the stored parent. It does not authenticate a database against
deliberate rewriting of both the parent and its data. Full scientific
reconstruction still verifies the original CALM content fingerprint.

## Matched write comparison

Before and after refer to the same [pilot layouts](project-storage-pilot.md)
with batched writes, first with whole evidence arrays and then with chunks.
Each row below shows **before → after**. The total is 10,000 distinct
synthetic recipes with zero overlap. The trials vary the number of
occurrences in each search to isolate the effect of population width.

| Searches × candidates | Layout | Wall seconds | Peak writer RSS MiB | Closed file MiB |
| --- | --- | ---: | ---: | ---: |
| 100 × 100 | Snapshot | 2.971 → 3.228 | 104.1 → 103.6 | 162.24 → 162.24 |
| 100 × 100 | Shared | 3.316 → 3.618 | 99.4 → 100.0 | 123.12 → 123.13 |
| 100 × 100 | Blocks | 4.096 → 4.440 | 99.7 → 98.0 | 39.93 → 40.07 |
| 10 × 1,000 | Snapshot | 2.918 → 3.159 | 153.2 → 107.8 | 161.23 → 161.53 |
| 10 × 1,000 | Shared | 3.303 → 3.580 | 150.7 → 104.8 | 121.29 → 121.54 |
| 10 × 1,000 | Blocks | 4.168 → 4.432 | 141.9 → 103.2 | 39.31 → 39.54 |
| 1 × 10,000 | Snapshot | 2.989 → 3.104 | 364.3 → 107.4 | 161.03 → 161.35 |
| 1 × 10,000 | Shared | 3.357 → 3.507 | 364.2 → 104.1 | 121.08 → 121.38 |
| 1 × 10,000 | Blocks | 4.078 → 4.281 | 352.1 → 100.8 | 39.41 → 39.64 |

These are medians over three fresh processes with rotated layout order.
For the single search, elapsed ranges in seconds were 2.95–2.99 → 3.09–3.14
for snapshot, 3.34–3.37 → 3.47–3.55 for shared and 4.06–4.17 → 4.25–4.31
for blocks. Peak RSS fell by 70.5–71.4%. The small 100-member searches
saw little memory benefit and took 8.4–9.1% longer. Across the nine cases
the largest relative file increase was 0.61% or less.

For the 10,000-member search, 79 slices per array yielded 316 stored chunks
for snapshot and 237 for each alternative. The plain witness is identical
across search and collection. The largest stored chunk was 240,120 bytes
in the uncompressed layouts and 13,675 bytes in blocks.

## One search with 100,000 distinct recipes

This larger check used **one run per layout per version**. It exercises
the size of a single witness. The earlier scaling study instead distributed
100,000 occurrences across 100 searches. The input SHA-256 for this trial
was `f766dcf60656ad8cc2950cd75eaa7d3666ba71afb7f370c950397c874b79c9b6`
on both versions. All 100,000 candidates and 300,005 edges matched.

| Layout | Wall seconds | Peak writer RSS MiB | Closed file MiB |
| --- | ---: | ---: | ---: |
| Snapshot | 31.39 → 32.06 | 2,627.4 → 117.4 | 1,612.00 → 1,614.96 |
| Shared | 36.32 → 36.90 | 2,512.3 → 109.7 | 1,213.06 → 1,215.79 |
| Blocks | 43.12 → 45.13 | 2,585.3 → 107.6 | 398.95 → 401.32 |

The original largest row contained 277,249,008 bytes of JSON. With chunks,
the largest individual evidence payload measured 240,254 bytes in the
uncompressed layouts and 13,687 bytes in blocks. Across the three layouts,
writer peak RSS fell 95.5–95.8%, elapsed time rose 1.6–4.7% and files grew
0.18–0.59%. These single runs support a feasibility assessment. The smaller
repeated trials provide stronger timing evidence.

Independent audit peak RSS dropped to 99–101 MiB. The snapshot audit took
9.59 s instead of 2.81 s because it now reconstructs and checks individual
chunks. Shared and block audit times stayed near 30 and 33 s. Preparing the
synthetic control still materialized a complete input witness in another
process, peaking at 1.25–1.30 GiB. This limits end-to-end memory savings.

## Reading one verified slice

The probe uses a known search content ID and requests the 128 typed witness
entries at zero-based positions 9,856 through 9,983. The original path
decodes the parent payload and slices its typed array. The new path checks
the manifest and reads chunk 77. Both paths compare the entire result to
the same reference outside the timer. These are internal evidence reads.
They exclude candidate construction, public project open and whole-search
validation.

| Layout | First read ms | Warm median ms | Warm p95 ms | Peak reader RSS MiB |
| --- | ---: | ---: | ---: | ---: |
| Snapshot | 320.07 → 2.41 | 305.93 → 2.18 | 365.17 → 2.51 | 292.6 → 92.2 |
| Shared | 212.79 → 2.38 | 201.21 → 2.21 | 236.94 → 2.54 | 232.3 → 91.9 |
| Blocks | 235.13 → 2.52 | 216.54 → 2.36 | 254.00 → 2.77 | 290.0 → 91.3 |

Each statistic is the median of three fresh workers. Each worker measured
one first call and 21 repeated calls. OS caches could persist. A SQL trace
test separately checks that the selected read fetches exactly one chunk.

## Controls, reproducibility and limits

Measured on 16 December 2026 with `develop/v1.1` at `a93d6bb` plus the
local P01 prototypes in the [pilot environment](project-storage-pilot.md#local-measurements-on-16-december-2026).
The baseline is a copy of the batched replay immediately before the change.
The synthetic generator used seed 20261216, validated index-12 LiF/Li₂O
templates and no overlap. Input digests, row counts, SQLite settings,
128-row batch limits and layout order matched across each pair of runs.
SQLite used DELETE journaling, FULL synchronization, foreign
keys and 4 KiB pages. The 128-element evidence chunk limit is independent
of the write batch limit.

Elapsed time includes source reads, JSON decoding, database initialization,
encoding, compression where enabled, insertion and durable commit through
close. RSS is the process peak at close, including imports and SQLite
caches. File length includes indexes. Generation, process startup, size
reporting and an independent audit are separate. The audit streams the
restored arrays against the canonical source bytes, compares every node,
edge and name, checks projections and runs SQLite integrity and foreign
key checks. Synthetic population records are storage inputs only.

The real scientific control kept the same 514 occurrences and the
[pilot graph digest](project-storage-pilot.md#local-measurements-on-16-december-2026)
in both runs. All layouts reconstructed 12 standalone builds apiece,
including ordinal 428 of the index-20 search. The capped fixture retained
24 candidate IDs alongside 60 admitted witness entries. The reduced B05
cases include empty searches. Regression checks cover missing and corrupted
chunks, swapped owners, fields and positions, exact chunk boundaries,
partial reads, hash collisions and rollback during name publication.

Run in the CALM science environment from the repository root.

```sh
export SPGLIB_OLD_ERROR_HANDLING=False
for width in 100 1000 10000
do
    python -m benchmarks.project_storage --populations 10000 --width "$width" --overlap 0 --trials 3
done
python -m benchmarks.project_storage --populations 100000 --width 100000 --overlap 0
python -m benchmarks.project_storage --samples 3
python -m pytest -q tests/unit/benchmarks/test_project_storage.py
python engineering/qualification/agent_checks.py storage
```

The measurements use Python 3.12 SQLite incremental BLOB reads. The
Python 3.10 fallback uses substring queries and may have a different
memory profile. The writer still needs the parent metadata and one
reference per chunk. Explicit full scientific loads still reconstruct
entire arrays. These results do not qualify public project save or load
performance, a production schema, million-member workloads or an HPC
filesystem.
