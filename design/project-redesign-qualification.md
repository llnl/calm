# P11 local workflow qualification

**17 December 2026, develop/v1.1.** The [roadmap](project-redesign-roadmap.md#p11--qualify-the-integrated-workflows)
requires both technical evidence and observation of people using CALM. These
runs provide automated evidence. No participant sessions have taken place.
Release readiness remains open.

## Three reference workflows

The [local workflow controls](../benchmarks/project_batch/workflows.py)
run in temporary directories. Durations below are single machine runs
including setup and assertions. They cannot measure how long a user takes to
understand a query, recover from an error or find an output.

| Task | Verified outcome | Seconds |
| --- | --- | ---: |
| Notebook without a project | The Pareto plot of 13 Cu/Ni candidates selected non-Pareto position 1. Building kept the occurrence. The POSCAR and JSON companion preserved the cell, species, Cartesian positions and order mapping. SQLite access was forbidden. | 0.58 |
| Reopen an energy study | Two searches shared two surfaces. Orientation and strain filtering followed by expansion recovered both occurrences of the chosen identity. The read-only project reported 26 occurrences, 13 identities and two completed managed operations. History exposed the relaxation and lineage included the ordered reference states. | 1.33 |
| Return jobs to a laptop | A fixed selection supplied three job positions. One succeeded, one had an injected failure and one was absent. Collection kept two attempts. Recollection added none. Default restart chose position 2. A copy of the closed database reopened without the trajectory and retained the final energy and selected geometry. | 1.08 |

The portable case moved 16,112 input bytes and 4,421 bytes in two job
files between local directories. The closed project occupied 196,608 bytes.
The offline check compared species, cell, periodic flags, positions
and energy against the verified terminal worker frame read before transfer.
No trajectory was transferred. Worker SQLite access was forbidden.

Projecting coordinates onto the positive cell normal gave Cu on A, Ni on B
and a 7.165 Å periodic height for two 1.8 Å gaps. Making only the boundary
gap 2.3 Å increased the height to 7.665 Å. Both contacts and the sum of
the slab spans and gaps agreed to 1e-12 Å. The isolated slabs had 8 Å of
vacuum. Historical vacuum builds remain separate controls. The
[reduced B05 tests](../tests/unit/interface/test_m02d_reduced_b05.py)
compare canonical candidates and enumeration with the v1.0.0 fixtures.

For the study, ASE EMT relaxed the target and two cleavage references in
fixed cells with a 0.03 eV/Å force threshold and 500-step limit. The
reopened work of adhesion was 0.1691320029 eV/Å². This compares the sum
of the two converged reference totals less the raw interface total,
divided by twice the interface area. It describes the pair of contacts.
Checks preserved the exact occurrence, source rank and Pareto evidence,
ordered reference fingerprints, calculator identity and convergence.
[Independent ASE tests](../tests/unit/interface/test_fixed_cell_adhesion.py)
also check the relaxed surface structures. Results from different tutorial
settings provide workflow coverage only.

## Conditions and interpretation

The starting revision was `ee72a93` with the P11 working changes. The
local Apple M1 Max had 32 GiB RAM and about 230 GiB free on APFS. macOS
27.3 ran Python 3.12.16, NumPy 2.5.5, SciPy 1.18.1, ASE 3.30.0, spglib
2.8.0, SQLAlchemy 2.1.10, SQLite 3.55.0 and zlib 1.3.2. Thread settings
were inherited. The storage measurements use the [P01 review targets](project-storage-decision.md#proposed-local-qualification-budgets)
as local comparisons. Each scale case uses three sequential fresh writer
processes and independent checks. Ranges follow medians. The filesystem
cache may be warm. Some regression and profile checks ran concurrently
with the candidate replay. Differences between days include machine load.

There are two different measurements. The P01 replay times encode and
write a pregenerated graph, including indexing, one durable commit and
close. The end-to-end v3 runs use CALM's supported project services,
including scientific validation and project scope. Synthetic stress inputs
have no claim to scientific validity. Their replay does not establish v3
performance for a public save of 100,000 real candidates or 10,000 relaxed
structures.

## Candidate replay

The [P01 cases](project-storage-candidates.md#study-inputs) used seed
20261216 and the selected compressed blocks. Ten large searches and 100
orientation searches use 25% overlap. The latter rotate through five
ordered surface pairs. The 1,000 screening searches use 90% overlap.
The two endpoints have 7,750 and 77,500 distinct recipes for large
searches, 7,625 and 76,250 for orientation, and 1,009 and 10,090 for
screening. Writes used 128-row batches, 128-entry chunks, DELETE
journaling, FULL synchronization, 4 KiB pages and a 2,000 KiB cache.

| Shape and count | P01 → P11 write s | P01 → P11 writer peak MiB | Closed MiB | Rows/s | Bytes per occurrence / recipe |
| --- | ---: | ---: | ---: | ---: | ---: |
| Large 10,000 | 4.40 → 4.03 (4.03–4.03) | 101.6 → 101.6 (101.0–101.8) | 37.27 | 2,482 | 3,908 / 5,043 |
| Large 100,000 | 48.43 → 42.76 (42.54–44.19) | 108.5 → 110.6 (107.8–112.2) | 377.84 | 2,339 | 3,962 / 5,112 |
| Orientation 10,000 | 4.42 → 4.06 (4.01–4.07) | 97.6 → 97.5 (97.5–98.4) | 36.78 | 2,466 | 3,857 / 5,058 |
| Orientation 100,000 | 46.65 → 44.81 (44.57–45.02) | 106.4 → 111.2 (109.3–111.6) | 368.29 | 2,231 | 3,862 / 5,065 |
| Screening 10,000 | 4.63 → 4.28 (4.27–4.41) | 93.4 → 94.0 (91.9–94.0) | 37.16 | 2,339 | 3,897 / 38,622 |
| Screening 100,000 | 44.15 → 41.51 (40.95–41.75) | 100.7 → 102.4 (101.8–102.5) | 312.60 | 2,409 | 3,278 / 32,486 |

The file sizes agree with P01 at the displayed precision. Timing variation
here cannot establish a production speedup. For the 10,000 and 100,000
cases, the respective review targets are 6 and 60 seconds, 128 MiB writer
RSS at either size, and 45 and 425 MiB closed.

Each triple gives the first call, warm median and warm p95 in milliseconds.
There were 21 warm samples per fresh reader. Pages contain ten IDs. A
checked ID includes the parent check. Grouping is one full operation per
trial. The 100,000-row targets are 1 ms warm p95 for a page or checked ID,
5 ms for a strain count and 200 ms for grouping.

| Shape and count | First page | Last page | Checked ID | Strain count | Group ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| Large 10,000 | 0.120 / 0.015 / 0.018 | 0.035 / 0.015 / 0.016 | 0.551 / 0.187 / 0.210 | 0.230 / 0.157 / 0.160 | 9.73 |
| Large 100,000 | 0.129 / 0.017 / 0.019 | 0.045 / 0.016 / 0.018 | 0.641 / 0.257 / 0.282 | 2.058 / 1.513 / 1.528 | 129.26 |
| Orientation 10,000 | 0.119 / 0.016 / 0.018 | 0.035 / 0.015 / 0.016 | 0.520 / 0.155 / 0.178 | 0.227 / 0.153 / 0.157 | 9.82 |
| Orientation 100,000 | 0.131 / 0.017 / 0.019 | 0.053 / 0.017 / 0.018 | 0.560 / 0.178 / 0.202 | 2.056 / 1.543 / 1.578 | 133.36 |
| Screening 10,000 | 0.121 / 0.015 / 0.018 | 0.017 / 0.015 / 0.016 | 0.501 / 0.133 / 0.164 | 0.240 / 0.153 / 0.156 | 10.73 |
| Screening 100,000 | 0.140 / 0.017 / 0.020 | 0.048 / 0.016 / 0.018 | 0.551 / 0.178 / 0.202 | 2.105 / 1.526 / 1.598 | 117.75 |

Generation and writer startup are separate from the write timer.
The CSV contains the complete scalar projection. Audits checked the
ordered graph and the rewrite of each closed database.

| Shape and count | Fixture SHA-256 prefix | Input MiB | Generator peak MiB | Writer startup s | Commit s | CSV s / bytes |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Large 10,000 | `6844c21163fd` | 161.3 | 127.8 | 0.470 | 0.013 | 0.054 / 2,306,660 |
| Large 100,000 | `651953306836` | 1612.4 | 269.8 | 0.493 | 0.104 | 0.674 / 23,266,386 |
| Orientation 10,000 | `d9c1b45d12e2` | 158.8 | 105.9 | 0.467 | 0.012 | 0.054 / 2,286,794 |
| Orientation 100,000 | `60070b509787` | 1573.9 | 178.1 | 0.499 | 0.102 | 0.701 / 23,066,353 |
| Screening 10,000 | `5658066c0c2e` | 177.8 | 93.4 | 0.473 | 0.012 | 0.059 / 2,268,704 |
| Screening 100,000 | `be536621e507` | 1624.2 | 102.0 | 0.476 | 0.088 | 0.697 / 22,868,026 |

All 18 replay trials verified the graph. All six medians met the write,
memory and file targets. At 100,000 rows the largest warm p95 was 0.020 ms
for a page, 0.282 ms for a checked ID and 1.598 ms for a strain count.
Grouping took at most 133.36 ms by median. The writer stayed within budget
even where its RSS increased. The generator is a separate cost. Its measured
peak reached 269.8 MiB.

The [binding study](../benchmarks/project_storage/binding_study.py)
separately exercised CALM's compact membership code with synthetic IDs.
At 10,000 and 100,000 occurrences the median combined page-hash and
binding costs were 5.25 and 44.03 ms. At 100,000 the last verified
reference took 0.929 ms on first read, 0.403 ms on warm median and
0.456 ms on warm p95 across 21 repeats. This check excludes scientific
object decoding.

## Structure and result replay

The [Cu/Ni controls](../benchmarks/project_storage/emt.py) agreed with
independent ASE EMT calculations including the 500-atom repeat. With the
same 20-atom geometry and settings as [P01](project-storage-structures.md#real-cuni-ase-emt-controls),
the raw single point gave 1.27461861 eV, the step-limited relaxation
1.27270625 eV after one step, and the converged relaxation 1.21101319 eV
after 25 steps. Each state reopened with matching disabled and EMT calls
forbidden. These settings differ from the workflow adhesion example.

The 10,000 synthetic 500-atom final states used seed 20261216 and input
digest prefix `27ec1f6e6019`. Each includes energy, forces and stress.
The selected layout compresses species and side membership, preserving
positions and forces as binary64. The linked case adds 10,000 candidate
occurrences. Both checks verified every state.

| Workload | P01 → P11 write s | P01 → P11 writer peak MiB | Closed MiB | Direct read ms, first / median / p95 |
| --- | ---: | ---: | ---: | ---: |
| States | 0.960 → 0.858 (0.853–0.874) | 115.2 → 109.3 (100.3–111.7) | 234.57 | 0.176 / 0.039 / 0.045 |
| Linked | 4.929 → 4.534 (4.485–4.570) | 121.4 → 108.7 (103.6–115.7) | 270.23 | 0.175 / 0.040 / 0.044 |

Sizes agreed with P01. Both cases met the respective time (2 and 6 s),
memory (150 and 160 MiB) and file (275 and 310 MiB) targets.

## Checkpoints and transfer

The [P01 transport replay](project-storage-recovery.md) staged 1,000
positions in ten independent local jobs. An injected incomplete checkpoint
left 0, 86 and 80 recoverable records in job 0 for end, per-result and
periodic policies respectively. Initial collection includes creation,
partial collection and completion. RSS shows independent worker and
initial collector process peaks. Each trial ran all three policies. The order rotated between trials.

| Policy | P01 → P11 checkpoint ms | P01 → P11 collection ms | Worker / collector MiB | Initial return bytes | Return ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| End | 24.59 → 20.65 (20.39–26.63) | 86.62 → 70.47 (69.23–70.74) | 99.9 / 102.8 | 20,277,710 | 9.21 |
| Per result | 70.55 → 54.42 (54.05–54.42) | 89.78 → 75.56 (74.52–85.18) | 84.0 / 92.4 | 20,352,950 | 9.00 |
| Periodic | 24.31 → 19.82 (19.38–19.87) | 88.32 → 74.97 (68.99–78.33) | 87.9 / 94.9 | 20,283,030 | 8.83 |

All nine trials met the reviewed median targets for checkpoints (100 ms),
collection (150 ms), process RSS (150 MiB) and initial database (25 MiB).
Input bytes (5,360), return sizes and 19.76 MiB initial databases were
unchanged from P01. Periodic replay added 5,320 bytes over end-only.
Two periodic retry jobs returned 2,438,607 bytes. Local return includes
copying and syncing the destination files on the same APFS volume.
These timings exclude network and queue delays.

## Scientific replay and production projects

The separate single-trial scientific replay covered LiF/Li₂O at indices 12
and 20, the capped reranking and all nine reduced B05 pairs. Across 514
retained occurrences there were 430 intrinsic IDs and 59 reranked IDs.
All three readers preserved 12 detached builds apiece.

| Disposable layout | Write s | Writer peak MiB | Closed MiB |
| --- | ---: | ---: | ---: |
| Flat snapshot | 0.169 | 95.0 | 8.69 |
| Shared | 0.179 | 94.8 | 6.32 |
| Compressed blocks | 0.221 | 92.4 | 2.14 |

The [production search study](../benchmarks/project_storage/search_study.py)
saved three LiF/Li₂O searches of 60, 24 and 429 members. Each fresh reader
opened the same project, retrieved non-Pareto ordinal 428 of the last
search, then closed the project and built with matching disabled. The
public page path requested one exact row and passed it to `project.load`.
Every reader preserved the occurrence evidence and the digest of both
coupled maps, atom order, Cartesian coordinates, cell and periodic flags.
Reader order rotated between trials. Save timing starts after enumeration.
Save RSS includes input calculation, and reader timing includes opening,
closing, building and hashing. The [v2 comparison](project-storage-v2.md)
provides historical measurements on this host.

| Operation | P02 v2 s | P11 v3 s | P11 peak MiB |
| --- | ---: | ---: | ---: |
| Save all 513 occurrences | 3.265 | 3.008 (3.001–3.015) | 168.7 (166.4–169.4) |
| Full search load and build | 2.677 | 2.401 (2.391–2.441) | 168.6 (168.3–171.7) |
| Internal exact read and build | 0.314 | 0.214 (0.209–0.216) | 104.3 (102.4–104.5) |
| Public inventory page, load and build | Unavailable | 0.207 (0.207–0.208) | 103.1 (101.1–103.6) |

Closed size grew from 2.273 to 2.281 MiB. Save RSS rose 1.4 MiB from
the historical median. The public single-item path used 65.5 MiB less
peak memory than the full reader and ran about 11.6 times as fast here.
Both single-member paths met the 300 ms review target. Process startup
added 505–513 ms by median across modes. The target excludes that startup.
The [decode-count regression](../tests/unit/project/test_compact_search_p02.py)
checks the internal path reads one member and one retained-ID chunk.

For each public inspection run both candidate and search decoders were
forbidden. The read-only project opened in 90.26 ms by median. These are
complete CALM operations on 513 occurrences, including scope checks.
Each line gives the first call and the median and p95 of 21 warm calls,
summarized by median across the three fresh processes.

| Read-only operation | First ms | Median ms | p95 ms |
| --- | ---: | ---: | ---: |
| Summary | 0.998 | 0.533 | 0.565 |
| First ten detailed rows | 2.079 | 1.325 | 1.357 |
| Last ten detailed rows | 1.220 | 1.149 | 1.161 |
| Count by orientation and inclusive strain | 2.334 | 2.201 | 2.226 |
| Count grouped candidate identities | 0.297 | 0.197 | 0.207 |

Reverse lineage to the saved search took 4.62 ms. A full verified
511,839-byte gzip manifest took 1.468 s to export, excluding subsequent
verification. Opening a writer and then timing the save and readback of
the ordered selection 428, 128, 127, 128 gave 5.03 ms. All four
occurrences, including the repeat, matched the standalone sequence.

## Production batch behavior

The [100-job run](../benchmarks/project_batch/worker.py) prepared 10,000
positions in 0.091 s. It reused a copper material for a deterministic
characterization test. Workers finished in 3.348 s in one local process
with SQLite access forbidden, peaking at 87.3 MiB. Two shared inputs
totaled 70,652 bytes. There were 500 checkpoints and 100 job files totaling
1,571,752 bytes. This measures worker execution without scheduler overhead.

The [1,000-position recovery case](../benchmarks/project_batch/recovery.py)
replayed two real Cu/Ni ASE EMT relaxation outcomes with injected failures
and interruption. Three fresh processes agreed on 800 completed, 100
interrupted, 60 failed and 40 unconverged positions. Initial collection
in reverse job order imported 900 attempts. Recollection imported zero.
Default restart selected exactly 100 positions. A separate deliberate
retry of failed position 901 succeeded and preserved both attempts.

| Production measurement | Median (range) |
| --- | ---: |
| Encode and write ten result files, s | 0.206 (0.206–0.209) |
| Initial project collection, s | 1.077 (1.026–1.098) |
| Verified reimport, s | 1.183 (1.080–1.201) |
| Whole-process peak MiB | 118.9 (118.0–119.3) |
| Initial database MiB | 2.586 (2.578–2.586) |
| Initial returned bytes | 1,112,746 (1,112,497–1,113,067) |

The production plan and input archive used 19,734 bytes. Compression
benefits from repeated evidence here. P01 used different generated result
payloads and a simpler collector. Its checkpoint and import time targets
would both be exceeded if applied directly to the production totals.
The production writer measurement includes record construction. The
collector checks graph, input, result and attempt consistency against
the plan. Checksums detect changes. Worker identity and execution still
depend on trusted inputs and a trusted execution environment.
Profiling showed repeated normalization and verification on reimport.
Any future attempt to reduce this work must detect conflicting evidence
and account for concurrent writes. The production timings are a separate
baseline. The matching P01 replay remains the budget comparison.

A 100 ms file-length sampler covered the later 100,000-row trials, state
and checkpoint replays. Observed temporary directory peaks were about
2,322, 679 and 67 MiB respectively, including local reference files.
Brief peaks can be missed. Sampling started during the orientation case,
so no whole-run transient maximum is claimed. The runners removed the
disposable databases. The million-occurrence stress case was outside this qualification.

## Portability and recovery of failed checks

The wheel was built with the installed setuptools backend in a temporary
copy. Fresh `python -I -S` processes used the unpacked wheel and links to
only the required installed distributions for each profile. Base (NumPy),
science, science with project storage, plot, dataframe and the console
entry point with science and project storage all passed. This exercised
the wheel and dependency boundaries without a new package resolution.
It does not qualify other Python versions or optional provider runtimes.
The [CLI workflow](../docs/use/projects.md#run-calm-from-a-shell) ran
through the wheel entry point in a disposable directory. Two simulated
array tasks and local collection passed. Submission syntax was checked
without submitting anything.

- The first scale run stopped before trial 1 because the original three-field
  benchmark header was copied from the five-field production schema.
  The disposable replay now declares its own header. Production databases
  and schema identifiers are unchanged. The Cu/Ni control creates its
  project with the EMT potential fixed from the start.
- A plot-only installation failed on an ASE import while drawing a detached
  campaign comparison. Campaign dispatch now precedes scientific imports.
  The installed-package check renders known data and verifies a PNG.
- The first offline example accessed a nonexistent nested final state.
  The corrected check reads `retained.energy_eV` and checks the missing
  trajectory independently. It passed after moving the closed database.
- The initial regression run had 134 passes and a packaging failure from
  a hard-coded count of 62 exports. The replacement checks all 69 names
  and their order against the public contract. The combined run passed
  823 tests with no skips, including scientific controls, storage,
  campaigns, recovery, plotting, CLI, packaging, API and documentation.
  A final focused rerun passed 159 tests without skips. These overlap
  the combined suite. Ruff, the public API contract, repository ownership
  and the science environment checks also passed.

## External observation still required

The three tasks below are ready for observation. No participant success
rate, task duration or usability result is inferred from automated runs.
For each consented run, record the participant's anonymous identifier,
equipment, start and finish, success, errors, unnecessary steps, requests
for help and time spent locating each output. Ask what they believe the
result represents. Compare the chosen occurrence and reported status with
the saved evidence before recording success.

| Task for the participant | Evidence for the observer |
| --- | --- |
| Use a notebook to choose a buildable point off the Pareto front and put a POSCAR in a directory of your choice. | Check occurrence, output path and geometry. Record any confusion about rank, selection or coincidence. |
| Reopen a study, find the same candidate across searches, and explain the calculation behind a relaxed energy. | Check both occurrences, history, reference states, two-contact normalization and units. |
| Recover a batch with a failed and a missing item. On a second machine inspect final results with no trajectory files. | Check the retry list, prior failed attempt, final state, output locations and the missing-file explanation. |

No participant was contacted and no live cluster was used. Site-specific
transfer latency, scheduler behavior and shared filesystem durability
require a separate authorized run. A release decision remains separate.

## Reproduction

Use the science environment and fresh output paths. Follow the six
three-trial [P01 candidate commands](project-storage-candidates.md#reproduction)
and the scientific control on that page. The selected state cases and
all batch policies use the following commands. JSON lines and benchmark
logs go outside the checkout. Temporary databases are removed by the
runners.

```sh
export SPGLIB_OLD_ERROR_HANDLING=False
export MPLBACKEND=Agg
out=$(mktemp -d)
python -m benchmarks.project_storage.structure_study --count 10000 --trials 3 \
  --cases labels mixed-labels --trial-log "$out/states.jsonl"
python -m benchmarks.project_storage.batch_study --count 1000 --trials 3 \
  --trial-log "$out/batch.jsonl"
python -m benchmarks.project_storage.binding_study > "$out/binding.jsonl"
python -m benchmarks.project_storage.search_study > "$out/search.jsonl"
python -m benchmarks.project_batch.worker > "$out/worker.json"
for i in 1 2 3
do
  python -m benchmarks.project_batch.recovery > "$out/recovery-$i.json"
done
python -m benchmarks.project_batch.workflows > "$out/workflows.jsonl"
```
