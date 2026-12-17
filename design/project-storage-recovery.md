# P01 batch recovery and local transfer

**Periodic checkpoints preserved 80 of 86 fully generated records** when a
write was cut halfway through item 87. Per-result checkpoints preserved all
86 at the cost of 1,000 file syncs across ten jobs. Periodic checkpointing
needed 80 syncs, and its local write time was close to end-only. This
supports the [S12 periodic policy](project-redesign.md#s12--portable-batch-work-and-recovery)
for future design work. The tested thresholds are workload assumptions.

## Workload and interruption

The [runner](../benchmarks/project_storage/batch_study.py) prepared 1,000
planned items as ten jobs of 100 after a single-job pilot. Each job declares
the ordered work IDs, attempt, synthetic model, settings, input revision,
seed and version. The deterministic outcomes are distributed across every
job. The study uses zero candidate searches and zero scientific calculations.
It exercises 840 synthetic final payloads containing binary64 total energy,
row cell, six stresses, positions and forces for a nominal 500-atom input.
Each carries 24,128 numerical bytes. The input revision identifies the shared
composition and order. The other 160 records carry status only. These are
transfer fixtures with no scientific interpretation.

One fresh process executes all ten jobs serially with just their staged
declarations. Each writes one append-only output file. A test forbids
SQLite connections during that operation. The [transport fixture](../benchmarks/project_storage/batch.py)
binds the file to its declaration. Each incremental checkpoint has a starting
ordinal, record count, byte length, a separate checksum covering those fields
and a digest covering the payload and its job and header. Checking the
header first detects an altered length before treating a short body as an
interruption. This checks accidental corruption relative to a trusted
declaration. It does not authenticate a hostile sender.

| Policy | Trigger per job | Syncs across ten jobs | Mean bytes per checkpoint | Complete records recovered in job 0 |
| --- | --- | ---: | ---: | ---: |
| End only | Final record | 10 | 2,027,728 | 0 |
| Per result | Every recorded status | 1,000 | 20,353 | 86 |
| Periodic | 20 results or 30 logical seconds, then flush on exit | 80 | 253,533 | 80 |

For reproducibility the first 40 items each advance a simulated clock
by one second and the remainder by three. The periodic policy flushes at
20, 40, 50, 60, 70, 80, 90 and 100. Timings below use actual elapsed time.
Each flush writes only new data, flushes the stream and syncs the file.
The sizes above exclude the 43-byte file prefix.

The test copies each intact output locally. It then constructs a short copy
of job 0 ending halfway through record 87. The collector receives this copy
plus four complete jobs. A new process reopens the database, processes five
withheld jobs in reverse order, and accepts the intact job 0 without
duplicating previously accepted attempts. This is a deterministic short-write
test. It does not time recomputation of lost work, simulate power loss or
establish an expected loss rate for a cluster.

## Results

Medians of three rotated trials with observed ranges in parentheses. All
times in the next two tables are milliseconds. Worker time includes synthetic
payload generation, reading manifests and writing outputs. The checkpoint
component includes framing, hashing, writing, flushing and file sync. Peak
RSS includes interpreter imports. The collector value is the largest peak
across the partial, completion and repeated-import processes per trial.

| Policy | Whole worker | Checkpoint component | Worker peak MiB | Collector peak MiB |
| --- | ---: | ---: | ---: | ---: |
| End only | 55.21 (54.09–55.95) | 24.59 (23.59–24.69) | 121.2 (115.8–122.9) | 115.4 (110.8–118.2) |
| Per result | 106.11 (97.41–106.85) | 70.55 (64.94–70.95) | 84.9 (84.6–85.1) | 95.3 (94.5–96.0) |
| Periodic | 55.60 (54.65–55.97) | 24.31 (24.02–24.57) | 95.0 (94.5–96.4) | 105.0 (103.9–105.3) |

| Policy | Create | Partial import | Finish | Combined per trial | Reimport all |
| --- | ---: | ---: | ---: | ---: | ---: |
| End only | 3.78 | 33.54 | 48.23 | 86.62 (82.78–86.90) | 42.52 (42.50–43.70) |
| Per result | 4.21 | 38.31 | 47.51 | 89.78 (87.63–91.23) | 43.98 (43.93–45.90) |
| Periodic | 4.11 | 37.90 | 45.70 | 88.32 (83.77–89.29) | 41.32 (41.19–41.80) |

Partial imports accepted 400, 486 and 480 attempts respectively. The
corresponding restart lists at that point held 640, 562 and 568 missing
or interrupted items. The work done in each stage therefore varies.
Combined time sums the three phases per trial before taking the median.
It excludes the short-copy injection, restart selection and subsequent
audits. A median of 3.77–3.81 s per trial went to seven fresh worker
startups. Total trial wall times including verification and retries ranged
from 4.54 to 4.65 s. No concurrent memory budget is implied.

### Transfer and disk

The runner staged ten input files totaling 5,360 bytes. Transfers used
buffered copies with file sync between directories on the same APFS volume.
They include neither directory sync nor network, scheduler, queueing or
retransmission costs. Counts below exclude the extra local fault-injection
copy. Actual physical storage traffic can differ from logical file sizes.

| Policy | Ten output files, bytes | Stage inputs ms | Return outputs ms | Two retry output files, bytes |
| --- | ---: | ---: | ---: | ---: |
| End only | 20,277,710 | 2.53 | 16.66 | 2,438,075 |
| Per result | 20,352,950 | 2.50 | 12.39 | 2,445,599 |
| Periodic | 20,283,030 | 2.35 | 11.99 | 2,438,607 |

The two retry manifests added 688 input bytes. Periodic checkpoints added
5,320 bytes across all ten initial outputs relative to end-only. With the
same logical population, all policies produced a **19.76 MiB** project
database before retries and **22.13 MiB** after. The largest temporary
footprint sampled every 50 ms was 67.32 MiB, including staged copies,
returned files and the database. Brief peaks can be missed. Temporary
directories were removed after each trial.

### Correctness and failure boundaries

The [collector](../benchmarks/project_storage/collection.py) verifies
the registered declaration, job identity, membership, order, attempt,
status, numerical size, finiteness and checksums. A short final checkpoint
leaves its verified prefix available. A conflicting result or malformed
complete frame rolls back new records from that file. Previously committed
attempts survive. The [regressions](../tests/unit/benchmarks/test_batch_storage.py)
also check altered settings, model, input revision, seed, version and
membership, invalid digests, duplicate items, late corruption, trailing
data and refusal to overwrite a job output.

All nine trials gave 800 completed, 100 interrupted, 60 failed and 40
unconverged items after initial collection. Reimporting all ten files in
reverse order recognized 1,000 duplicates, added zero rows and preserved
the database SHA-256. Default selection returned exactly the 100
interrupted IDs. After a preceding status read, first / warm median /
warm p95 selection latencies in ms were 1.358 / 1.227 / 1.583 for end-only,
1.213 / 1.235 / 1.490 for per-result and 1.361 / 1.185 / 1.536 for periodic.
Each trial used 21 warm calls.

The study executed the default restart and separately retried one failed
item by explicit selection. All 101 synthetic second attempts completed.
The project retained all **1,101 attempts**. Current status was 901
completed, 59 failed and 40 unconverged, with no remaining automatic
restarts. A separate fresh reader validated every payload against its
seeded inputs and checked database integrity and foreign keys. Digests
of the ordered attempt evidence agreed across all policies and trials.

## Reproduction and scope

Measured 16 December 2026 on `develop/v1.1` at `a93d6bb` plus local P01
changes, in the [candidate study environment](project-storage-candidates.md#protocol).
The local volume had about 184 GiB free. SQLite used DELETE journaling,
FULL synchronization, enabled foreign keys and 4 KiB pages. Git recorded
the expected revision despite Xcode cache and file-event warnings during
metadata collection in the isolated temporary directory.

The final local regression run passed 273 tests without skips. These
included 148 benchmark, scientific, codec, calculator, repository and
architecture checks, 58 campaign tests, 32 storage tests and 35 energy
tests. Ruff checks and formatting passed.

```sh
export SPGLIB_OLD_ERROR_HANDLING=False
out=$(mktemp -d)
python -m benchmarks.project_storage.batch_study --count 100 --trial-log "$out/pilot.jsonl"
python -m benchmarks.project_storage.batch_study --count 1000 --trials 3 --trial-log "$out/batch.jsonl"
python -m pytest -q tests/unit/benchmarks/test_batch_storage.py
python engineering/qualification/agent_checks.py campaign
```

This is a disposable transport and collection experiment. The existing
campaign implementation is unchanged. Production work declarations,
blocked dependencies, scientific reuse decisions, worker isolation on a
cluster and scheduler examples belong to their respective later milestones.
