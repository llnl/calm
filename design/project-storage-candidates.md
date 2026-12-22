# P01 compressed-block candidate qualification

**All six cases passed on 16 December 2026.** Increasing the candidate
population tenfold raised median write time by 9.54–11.00×, closed size
by 8.41–10.14× and peak writer memory by 6.9–8.8 MiB. At 100,000 occurrences,
the three median writes took 44.15–48.43 s. The largest file was 377.84 MiB.
The largest generator peak was 352.9 MiB in a separate process.

This [roadmap](project-redesign-roadmap.md#workload-matrix) comparison holds
the selected layout fixed and increases the returned population tenfold.
Each occurrence is a membership in a search, with its own origin and rank.
The stress databases contain two materials, zero stored atomistic structures
and zero operation attempts. The production schema and scientific API are
unchanged.

## Study inputs

| Study | Searches | Width at 10,000 → 100,000 | Overlap | Distinct recipes at 10,000 → 100,000 |
| --- | ---: | ---: | ---: | ---: |
| Large searches | 10 | 1,000 → 10,000 | 25% | 7,750 → 77,500 |
| Orientation | 100 | 100 → 1,000 | 25% | 7,625 → 76,250 |
| Screening | 1,000 | 10 → 100 | 90% | 1,009 → 10,090 |

The [seeded generator](../benchmarks/project_storage/populations.py)
uses seed 20261216 and the [validated LiF/Li₂O templates](project-storage-million.md#workload-definitions).
Large searches and screening share two ordered surfaces. Orientation
cycles through five pairs on six surfaces with distinct orientations and
terminations. The overlap applies between successive searches of the same
pair. These are stress assumptions. Differences between studies also reflect
the number of searches and template data. Synthetic strains, scores and IDs
exercise storage. Repeated template fields can favor compression.

## Protocol

The runner prepared a single reference database per case. Each of three
sequential trials used a fresh writer and separate processes for queries,
the graph audit and [candidate checks](../benchmarks/project_storage/candidates.py).
The reported write time includes opening the source and destination,
schema creation, reading, parsing, encoding, indexing, one durable commit
and close. The writer used the [batched replay](project-storage-scaling.md)
and [128-entry evidence chunks](project-storage-chunks.md). Its peak
resident memory includes interpreter imports and SQLite caches through
close. File lengths include indexes. Fixture generation, startup, size
accounting, validation and exports are separate.

The host ran macOS 27.3 on an Apple M1 Max with ten logical CPUs, 32 GiB RAM
and a local APFS solid-state volume. The run began with about 186 GiB free.
The [science environment](project-storage-pilot.md#local-measurements-on-16-december-2026)
used Python 3.12.16, SQLite 3.55.0, zlib 1.3.2 and default thread settings.
SQLite used DELETE journaling, FULL synchronization, 4 KiB pages, a 2,000 KiB
cache setting and foreign keys. Filesystem caches may persist between trials.
The checkout was `develop/v1.1` at `a93d6bb` with local P01 changes.

## Write performance

Values are medians across three fresh writers. Parentheses give the full
observed range. All three trials produced the same file length in each case.
Per-occurrence and per-recipe costs each divide the entire database.

| Study and occurrences | Write seconds | Peak writer MiB | File MiB | Occurrences/s | Bytes per occurrence / recipe |
| --- | ---: | ---: | ---: | ---: | ---: |
| Large 10,000 | 4.40 (4.40–4.45) | 101.6 (100.9–102.2) | 37.27 | 2,271 | 3,908 / 5,043 |
| Large 100,000 | 48.43 (47.18–56.71) | 108.5 (106.5–109.9) | 377.84 | 2,065 | 3,962 / 5,112 |
| Orientation 10,000 | 4.42 (4.41–4.74) | 97.6 (97.0–98.2) | 36.78 | 2,264 | 3,857 / 5,058 |
| Orientation 100,000 | 46.65 (46.11–50.31) | 106.4 (105.9–109.6) | 368.29 | 2,143 | 3,862 / 5,065 |
| Screening 10,000 | 4.63 (4.61–4.76) | 93.4 (92.6–93.5) | 37.16 | 2,161 | 3,897 / 38,622 |
| Screening 100,000 | 44.15 (43.65–44.51) | 100.7 (99.3–101.6) | 312.60 | 2,265 | 3,278 / 32,486 |

### Interpretation

The ten large searches took 44.03 s more to write at the upper endpoint.
Orientation added 42.24 s and screening added 39.53 s. The respective
files grew by 340.57, 331.51 and 275.43 MiB. Changes use unrounded data.
Encoding and input parsing together accounted for most of the time.
At 100,000 occurrences, writing indexes and rows took about 5 s and the
final commit took 0.10–0.13 s. Worker startup added about 0.53 s separately.

At 10,000 occurrences, the screening study saved 6.60 MiB of shared parts
relative to the large searches. Extra snapshots, short evidence chunks,
edges and indexes largely offset those savings. At 100,000 occurrences,
the shared parts occupied 9.88 MiB for screening and 75.88 MiB for large
searches. The screening file was 65.24 MiB smaller overall. Indexes
occupied 98–99 MiB across the three larger databases, 26–31% of each file.
Review index costs against the actual lookup workload before adding more.

### Cost breakdown

Phase times are medians in seconds. Input includes parsing. Encoding includes
compression, part lookups and chunk storage. Insert includes index updates.
Small initialization costs and independent medians mean that phases need
not sum to the median total. The reference generator ran once per case.

| Study and occurrences | Input | Encode | Insert | Commit | Index MiB | Generate s / peak MiB | Working files MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Large 10,000 | 1.401 | 2.719 | 0.274 | 0.013 | 9.72 | 2.05 / 138.8 | 238.2 |
| Large 100,000 | 14.287 | 28.426 | 5.531 | 0.130 | 98.13 | 20.72 / 352.9 | 2,381.9 |
| Orientation 10,000 | 1.390 | 2.697 | 0.295 | 0.012 | 10.04 | 2.15 / 110.1 | 236.6 |
| Orientation 100,000 | 13.949 | 27.080 | 5.527 | 0.111 | 99.09 | 21.36 / 191.3 | 2,325.2 |
| Screening 10,000 | 1.434 | 2.779 | 0.279 | 0.013 | 10.75 | 2.29 / 93.5 | 254.1 |
| Screening 100,000 | 13.658 | 25.255 | 4.960 | 0.100 | 98.00 | 20.62 / 102.4 | 2,261.0 |

The working file estimate samples logical file sizes every 250 ms in the
private temporary directory, including reference, template, replay, journals,
CSV and compact copy. Short peaks can be missed. Total elapsed time includes
template construction, generation, all three trials, validation and worker
startup. Validation peak is the largest separate reader or audit process.

| Study and occurrences | Reference MiB | Total elapsed s | Validation peak MiB | Bytes decompressed per checked ID | Edges |
| --- | ---: | ---: | ---: | ---: | ---: |
| Large 10,000 | 161.26 | 32.8 | 103.7 | 26,871 | 30,032 |
| Large 100,000 | 1,612.44 | 237.5 | 111.4 | 35,008 | 300,032 |
| Orientation 10,000 | 158.83 | 36.7 | 102.7 | 22,001 | 30,306 |
| Orientation 100,000 | 1,573.88 | 231.5 | 109.1 | 23,913 | 300,306 |
| Screening 10,000 | 177.85 | 33.9 | 101.2 | 17,149 | 33,002 |
| Screening 100,000 | 1,624.23 | 213.8 | 108.8 | 24,986 | 303,002 |

## Candidate access

Milliseconds for first call / repeated median / repeated p95. Each fresh
reader measured one first call and 21 further calls. Cells show the median
of each statistic over three trials. First and last pages contain up to ten
IDs from the last search. They coincide for ten-member searches. Random
lookups draw new search and ordinal pairs from a seeded sequence. Checked
ID includes verification against the parent. Strain is an inclusive count
at the first recipe's maximum absolute principal strain.

| Study and occurrences | First page | Last page | Random ID | Checked ID | Strain |
| --- | ---: | ---: | ---: | ---: | ---: |
| Large 10,000 | 0.134 / 0.015 / 0.022 | 0.047 / 0.015 / 0.016 | 0.043 / 0.017 / 0.024 | 0.602 / 0.190 / 0.241 | 0.276 / 0.160 / 0.166 |
| Large 100,000 | 0.146 / 0.018 / 0.021 | 0.058 / 0.018 / 0.021 | 0.052 / 0.021 / 0.027 | 1.382 / 0.288 / 0.347 | 2.244 / 1.625 / 1.730 |
| Orientation 10,000 | 0.144 / 0.016 / 0.019 | 0.045 / 0.015 / 0.018 | 0.051 / 0.019 / 0.023 | 0.541 / 0.157 / 0.204 | 0.274 / 0.159 / 0.208 |
| Orientation 100,000 | 0.137 / 0.016 / 0.020 | 0.057 / 0.016 / 0.017 | 0.052 / 0.025 / 0.029 | 0.579 / 0.189 / 0.264 | 2.162 / 1.637 / 1.949 |
| Screening 10,000 | 0.127 / 0.015 / 0.018 | 0.017 / 0.015 / 0.015 | 0.049 / 0.020 / 0.024 | 0.530 / 0.133 / 0.172 | 0.329 / 0.153 / 0.167 |
| Screening 100,000 | 0.151 / 0.016 / 0.020 | 0.055 / 0.016 / 0.019 | 0.051 / 0.025 / 0.028 | 0.589 / 0.196 / 0.261 | 2.106 / 1.602 / 1.854 |

Each entry below is the median of three single measurements. Open counts
names on a read-only connection. Reverse resolves one candidate to all its
searches and ordinals, two in large and orientation studies and ten in
screening. Group computes the histogram of occurrences per scientific ID.

| Study and occurrences | Open ms | Reverse ms | Group ms | Strain matches | Export s / MiB | Rewrite s / MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Large 10,000 | 0.478 | 0.079 | 11.13 | 7,974 | 0.063 / 2.20 | 0.086 / 36.35 |
| Large 100,000 | 0.494 | 0.103 | 153.85 | 79,800 | 0.820 / 22.19 | 0.860 / 368.40 |
| Orientation 10,000 | 0.549 | 0.826 | 11.19 | 7,898 | 0.062 / 2.18 | 0.084 / 35.61 |
| Orientation 100,000 | 0.472 | 0.715 | 151.10 | 79,617 | 0.801 / 22.00 | 0.833 / 357.87 |
| Screening 10,000 | 0.514 | 1.256 | 11.32 | 7,838 | 0.067 / 2.16 | 0.085 / 35.89 |
| Screening 100,000 | 0.480 | 0.790 | 139.92 | 79,610 | 0.798 / 21.81 | 0.708 / 301.25 |

The (111)/(111) orientation filter returned 2,000 of 10,000 and 20,000
of 100,000 memberships in median times of 0.136 and 0.641 ms. The
repeated p95 for a checked reference stayed below 0.35 ms in the median
trial for each case. Typed scientific retrieval is measured separately.

The CSV includes all returned occurrences with search, ordinal, content ID,
scientific ID, rank, strain and ordered orientation. Timing includes a file
sync. The reader checks every field against the seed and window offsets
afterward. The rewrite uses SQLite `VACUUM INTO` to produce a compact copy
of the complete database. It preserves the compressed representation.
Separate validation compares schema, indexes and all table rows, then
checks database integrity and foreign keys. This measures local copying
and compaction. It does not measure scientific re-encoding, structure
export or transfer to a cluster.

## What is verified

The 18 trial records matched the final JSON results. In each case all three
closed files had the same SHA-256 digest. The temporary databases, exports
and compact copies were removed after measurement. No studies were opened
outside the temporary workspaces.

The runner closes each database before opening it in separate readers.
The full audit compares every decoded payload and ID, ordered edge, name
and evidence array with the reference. It also checks projected fields,
recipe counts, SQLite integrity and foreign keys. A fresh SHA-256 digest
of the entire file allows a byte-identical repeat to reuse that audit.
Each replay still runs its own queries, export and rewrite checks. The
runner flushes a JSON Lines record after each verified replay.

The [reader](../benchmarks/project_storage/layouts.py) seeks the name and
ordinal through the collection edge and compares the candidate scientific
ID with the corresponding retained-ID chunk. The checksum binds the chunk
to the search, field, position and count. The actual scientific read also
verifies the candidate's content fingerprint, search origin and ordinal.
This protects against a wrong edge, including a different occurrence of
the same recipe. It assumes the stored parent manifest is trustworthy.
A full audit checks the complete parent fingerprint on real inputs.

The large studies time the last retained-ID reference of the last search.
A separate check restores that synthetic candidate's packed data and tests
its origin. The timed reference lookup decodes no scientific candidates.
A SQL trace regression corrupts the preceding chunk and verifies that
ordinal 128 still reads exactly one chunk and ordinal 127 fails. Tests also
exercise the wrong retained ID, projection corruption during export, zero
and complete sharing, and interruption after one logged trial.

### Scientific control

One separate LiF/Li₂O and reduced B05 run reproduced the
[pilot graph digest](project-storage-pilot.md#local-measurements-on-16-december-2026),
514 occurrences, 430 scientific IDs and 1,586 edges. Each layout reproduced
12 detached builds with matching disabled. The compressed reader selected
non-Pareto ordinal 428 from the index-20 search, validated one candidate
and four dependencies and decompressed 64,410 bytes including the parent
check. Opening through detached construction took 209 ms in that run.
The first typed lookup took 188.8 ms and 21 subsequent calls gave a median
of 187.2 ms and p95 of 188.2 ms. Scientific reconstruction accounts for
most of that latency. These timings concern the real control alone.

The qualification applies to the disposable local storage prototype.
Production save and load, retained atom arrays and calculator results,
batch recovery and cluster filesystems require separate evidence.

The benchmark, reduced B05, architecture and repository checks passed
61 tests. The project storage suite passed 32 more. No tests were skipped.
Ruff checks and formatting passed. During metadata capture, macOS Xcode
reported file-event and cache-directory warnings in the isolated temporary
directories. Git still returned the expected commit in all six cases.

## Reproduction

Run from the repository root in the CALM science environment. Each invocation
uses a new log path. Temporary reference, replay and export files are
removed on exit. The example retains the small JSON evidence.

```sh
export SPGLIB_OLD_ERROR_HANDLING=False
out=$(mktemp -d)
for n in 10000 100000
do
    python -m benchmarks.project_storage --layout blocks --study-checks --trials 3 \
        --populations "$n" --width "$((n/10))" --overlap "$((n/40))" \
        --trial-log "$out/large-$n.jsonl" > "$out/large-$n.json"
    python -m benchmarks.project_storage --layout blocks --study-checks --trials 3 \
        --populations "$n" --width "$((n/100))" --overlap "$((n/400))" \
        --mixed-orientations --trial-log "$out/orientation-$n.jsonl" > "$out/orientation-$n.json"
    python -m benchmarks.project_storage --layout blocks --study-checks --trials 3 \
        --populations "$n" --width "$((n/1000))" --overlap "$((9*n/10000))" \
        --trial-log "$out/screening-$n.jsonl" > "$out/screening-$n.json"
done
python -m benchmarks.project_storage --samples 21 --trials 1 > "$out/scientific.json"
python -m pytest -q tests/unit/benchmarks/test_project_storage.py tests/unit/interface/test_m02d_reduced_b05.py
python engineering/qualification/agent_checks.py storage
```
