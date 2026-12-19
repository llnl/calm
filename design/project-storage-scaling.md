# P01 batched storage measurements

This experiment extends the [scientific pilot](project-storage-pilot.md).
It records the batched writer before the
[population chunk comparison](project-storage-chunks.md). The current
runner also splits the population arrays inside a search. CALM's public
project store, codecs and scientific calculations are unchanged.

## What is bounded

The [writer](../benchmarks/project_storage/measure.py) consumes the input
database in row order. It stages at most 128 snapshot rows and targets at
most 2 MiB of source JSON per batch. A larger individual record gets a batch
of its own. All node IDs exist before the writer streams edges and names.
One SQLite data transaction covers every batch. Readers cannot see a
partly published search if a later batch fails.

The [shared and block layouts](../benchmarks/project_storage/layouts.py)
retain exact bytes in a dictionary only until the next flush. For reuse across
batches, they index a SHA-256 digest in SQLite and compare the original bytes
of each matching part before sharing. Compressed matches are decompressed for
that check. Different bytes in the same digest bucket get separate IDs.
The index and digest column add to the closed file size.

The bound applies to queued records. The writer still reads and decodes
each individual JSON record, including the complete search witness. The
generator also prepares one search's witnesses at a time. Both processes
run separately. The number of searches and the number of members in a
single search have different memory implications.

## Protocol

The [seeded generator](../benchmarks/project_storage/populations.py) starts
from the 60-member LiF(100)/Li₂O(100) index-12 control and checks its
production round trip. It retains the two ordered surfaces and their
materials. Synthetic rows vary recipe keys, principal strains, occurrence
IDs, scores, ranks and search contexts using seed 20261216. They retain
template transforms and other repeated fields, which can favor compression.
They are storage inputs with synthetic IDs and a disposable schema marker.
They represent zero new scientific calculations, saved structures or recorded
attempts. The real pilot exercises scientific reconstruction separately.

Each population uses one pre-generated reference database. A fresh process
replays one layout at a time. Layout order rotates across three trials.
Every output is reopened and checked in a separate process before removal.
Checks cover SQLite integrity, foreign keys, every restored payload and ID,
ordered dependency edges, names, projection agreement and recipe counts.
The JSON results record the input digest, phase times and table sizes.

Wall time covers opening the source and destination, input reading and
JSON parsing, schema creation, encoding, writes, a durable commit and close.
It excludes seed generation, process startup, size accounting and the
independent audit. All layouts use DELETE journaling, FULL synchronization,
4 KiB pages and enabled foreign keys. Each file size includes all indexes.

## Results at a fixed search size

Measured on 16 December 2026 with `develop/v1.1` at `a93d6bb` plus the
local pilot changes, using the [pilot environment](project-storage-pilot.md#local-measurements-on-16-december-2026)
and local APFS storage. The three populations contain 1, 10 and 100 searches
of 1,000 occurrences. The first search has 1,000 unique recipes. Each
subsequent search shares 250 recipes with its predecessor. The larger cases
contain 7,750 and 75,250 unique recipes respectively.

The table reports medians of three fresh processes per cell. Parentheses
show the observed wall-time range. Peak RSS includes interpreter, imports,
SQLite caches and the writer through database close. No attempt was made to
flush the operating system's file cache.

| Occurrences | Layout | Wall seconds (range) | Peak RSS MiB | File MiB | Occurrences/s |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1,000 | Snapshot | 0.317 (0.316–0.325) | 117.1 | 16.20 | 3,152 |
| 1,000 | Shared | 0.351 (0.347–0.359) | 117.0 | 12.24 | 2,850 |
| 1,000 | Blocks | 0.423 (0.421–0.423) | 117.4 | 4.02 | 2,367 |
| 10,000 | Snapshot | 3.024 (3.007–3.082) | 163.7 | 161.26 | 3,307 |
| 10,000 | Shared | 3.376 (3.258–3.429) | 169.3 | 112.39 | 2,962 |
| 10,000 | Blocks | 4.274 (4.139–4.361) | 144.1 | 37.05 | 2,340 |
| 100,000 | Snapshot | 30.18 (28.85–31.20) | 190.1 | 1,614.11 | 3,314 |
| 100,000 | Shared | 35.07 (33.71–35.54) | 177.9 | 1,116.89 | 2,852 |
| 100,000 | Blocks | 45.05 (44.54–46.98) | 161.7 | 372.80 | 2,220 |

At 100,000 occurrences the shared layout saved 30.8% of disk space for an
extra 4.89 s. Blocks saved 76.9% for an extra 14.87 s. Whole-file costs
were 16,925, 11,711 and 3,909 bytes per occurrence respectively. Audit
time outside the write measurement was 2.81, 29.85 and 32.58 s. The
snapshot audit can compare canonical JSON directly. Both alternatives
reassemble each record and verify projections before comparing it.

## Before and after batching

The original pilot loaded all source records and kept every unique part in
memory. It ran on the same ordered inputs through 10,000 occurrences.
The 100,000 case ran only with batching to avoid the original writer's
whole-population memory demand. Both sets below include the original
post-close file accounting in process peak RSS, since the original runner
recorded memory only after that step. Wall time still ends at close.

| Occurrences | Layout | Wall seconds before → after | Worker peak MiB before → after | File MiB before → after |
| ---: | --- | ---: | ---: | ---: |
| 514 real | Snapshot | 0.187 → 0.166 | 144.5 → 110.6 | 8.68 → 8.68 |
| 514 real | Shared | 0.204 → 0.178 | 140.7 → 105.1 | 6.29 → 6.31 |
| 514 real | Blocks | 0.241 → 0.217 | 134.1 → 102.1 | 2.11 → 2.13 |
| 1,000 | Snapshot | 0.352 → 0.317 | 201.0 → 121.2 | 16.20 → 16.20 |
| 1,000 | Shared | 0.385 → 0.351 | 183.5 → 126.4 | 12.20 → 12.24 |
| 1,000 | Blocks | 0.451 → 0.423 | 169.8 → 117.4 | 3.97 → 4.02 |
| 10,000 | Snapshot | 4.538 → 3.024 | 1,029.5 → 191.4 | 161.26 → 161.26 |
| 10,000 | Shared | 4.855 → 3.376 | 868.4 → 172.3 | 112.06 → 112.39 |
| 10,000 | Blocks | 5.538 → 4.274 | 823.6 → 144.1 | 36.70 → 37.05 |

At 10,000 occurrences, replay elapsed time fell 22.8–33.4% and peak RSS
fell 80.2–82.5%. After subtracting source reading and parsing, the remaining
write phase took 11–14% longer. The savings came from processing the input
incrementally. Repeated SQLite lookups, index maintenance and batch handling
have a cost. The digest index grew the two alternative files by less than 1%
at this size.

The post-close report originally grouped large payloads in SQLite. At
100,000 occurrences the median snapshot worker peak reached 565.3 MiB
including that report, compared with 190.1 MiB through close. The current
report streams lengths and page sizes. One additional 100,000-member run
confirmed identical per-table page totals, payload bytes, indexes and file
sizes. Peak RSS through close and after reporting was the same in that run
for each layout (180.3, 175.4 and 173.9 MiB respectively).

## Individual search width and sharing

To separate the size of each search from total population, the following
runs keep all 10,000 recipes distinct. Each cell shows median elapsed
seconds, peak writer RSS in MiB and closed file size in MiB, in that order.

| Searches × occurrences | Snapshot | Shared | Blocks |
| --- | ---: | ---: | ---: |
| 100 × 100 | 3.03 / 106.0 / 162.24 | 3.39 / 101.4 / 123.12 | 4.19 / 101.0 / 39.93 |
| 10 × 1,000 | 2.92 / 159.1 / 161.23 | 3.32 / 151.0 / 121.29 | 4.29 / 145.2 / 39.31 |
| 1 × 10,000 | 2.93 / 355.9 / 161.03 | 3.30 / 363.8 / 121.08 | 4.07 / 343.6 / 39.41 |

The largest record in the single-search case held 27,719,330 bytes of
source JSON. Even in its own batch, it needs a much larger decoded Python
tree. Compressing the output does little to lower that cost.

At ten searches of 1,000 members, increasing adjacent overlap to 900
left 1,900 distinct recipes. Snapshot size barely changed at 161.23 MiB.
The shared file fell from 121.29 to 89.21 MiB and the block file from
39.31 to 31.05 MiB. Replay took 2.94, 3.32 and 3.92 s respectively.
Across all scenarios every restored payload, dependency and name matched
the input. Each synthetic search retained its own occurrence evidence.

## Scientific and failure checks

The real 514-occurrence study reproduced the [pilot digest](project-storage-pilot.md#local-measurements-on-16-december-2026).
Each layout passed full typed reconstruction and 12 detached builds with
matching disabled. Fetching the non-Pareto member at ordinal 428 decoded
one candidate and four dependencies. Tests also exercised single-row
batches, forced hash collisions, a changed late projection, a wrong
membership edge and an interrupt on the second name. After that interrupt,
a fresh reader saw no partial nodes, parts, edges, occurrences or names.

## Implications for P01

Keep the batched writer for the next comparisons. The snapshot replay
was fastest locally. Compressed blocks are a strong candidate for reducing
project size and transfer volume. Before scaling individual searches
further, test storing the population witness and typed identity evidence in
independently verifiable chunks. This is the remaining source of large
individual records. Preserve search order, capped populations and exact
membership validation in that experiment.

The measurements cover local SQLite replays. They do not measure public
`project.save` improvements, demonstrate a million-member budget or qualify
an HPC filesystem. The production schema remains open for review.

## Run these workload shapes

Use the `calm-science` environment at the checkout root. The largest run
creates a temporary reference and one replay at a time. Allow several GiB
of free local storage. The primary comparison used about 207 GiB free at
the outset. The CLI prints progress on stderr and JSON on stdout.

```sh
export SPGLIB_OLD_ERROR_HANDLING=False
python -m benchmarks.project_storage --populations 1000 10000 100000 --trials 3
python -m benchmarks.project_storage --populations 10000 --overlap 900 --trials 3
for width in 100 1000 10000
do
    python -m benchmarks.project_storage --populations 10000 --width "$width" --overlap 0 --trials 3
done
python -m benchmarks.project_storage --samples 3
python -m pytest -q tests/unit/benchmarks/test_project_storage.py
python engineering/qualification/agent_checks.py storage
```

The whole-graph baseline came from a temporary copy of the original
uncommitted pilot, captured before editing the writer. The commands
above exercise the current batched implementation.
