# P01 structure and calculator-result storage

**Recommendation for review.** Keep compressed candidate blocks. For
500-atom final states, compress the species and side labels and retain
positions and forces as binary64 blocks without zlib. This gave the same
closed database size as compressing all four arrays, with a 78% reduction
in standalone write time. Keep available final properties, including forces
and stress. The geometry-only case measures cost and sets no retention policy.

## What was measured

These [roadmap workloads](project-redesign-roadmap.md#workload-matrix)
cover final geometry and available calculator results in disposable SQLite
databases. The [Cu/Ni control](../benchmarks/project_storage/emt.py) checks
scientific meaning. The [storage benchmark](../benchmarks/project_storage/structure_study.py)
uses seeded data for the large population. Production persistence and
calculator APIs are unchanged.

### Real Cu/Ni ASE EMT controls

CALM searched Cu(100) and Ni(100) surfaces of ten layers each. The source
slabs used 8 Å of vacuum. The search admitted four candidates and retained
one, using index 2, an atom cap of 100, identity-only symmetry and maximum
absolute principal strain 0.05. The selected periodic bicrystal had ten
Cu atoms on A and ten Ni atoms on B. The fractional translation was
(0.5, 0.5). Projecting onto the cell normal verified both initial gaps
at 2.4 Å within 1e-10 Å, including the contact through the periodic boundary.

| Control | Atoms | Fixed-cell BFGS steps | Outcome | Raw energy (eV) |
| --- | ---: | ---: | --- | ---: |
| CALM single point | 20 | — | Completed | 1.27461861 |
| CALM limited relaxation | 20 | 1 | Step limit, unconverged | 1.27270625 |
| CALM relaxation | 20 | 25 of 80 | Converged | 1.21101319 |
| ASE single point on a 5 × 5 × 1 repeat | 500 | — | Completed | 31.86546535 |

Independent ASE EMT and BFGS calculations used the same initial geometry
and a force threshold of 0.02 eV/Å. The checks compared species and order,
cell, final positions (2e-10 Å absolute tolerance), step count and convergence.
The 500-atom check compared energy divided by 25, tiled forces and intensive
stress against the smaller single point. Energy, force and stress comparisons
used absolute tolerance 2e-12 in their respective units. These are total
potential energies. No interface excess energy was derived.

The real search and three CALM results were saved through the existing
project store and replayed as compressed blocks. An extra prototype table
retained the terminal states and the separate 500-atom ASE control.
The writer used the calculator's existing result cache after checking the
terminal geometry. No additional property evaluation was requested for
storage. Reopening in a fresh process with matching and EMT evaluation
disabled preserved the selected occurrence, calculator identity, terminal
geometry and all cached fields. The step-limited result retained its final
state and did not expose a converged interface.

### Large workloads

The generator perturbs the real 500-atom in-plane repeat with small
per-axis strains and individual displacements. It creates distinct IDs,
energies, forces and stresses with seed 20261216. These synthetic rows
exercise data volume, optional fields and links. They represent no actual
optimizer attempts or additional physical predictions. The authoritative
array comparisons are byte-exact for every row.

- **Geometry** stores species, side membership, cell, periodic flags and
  positions for 10,000 structures.
- **Partial** assigns 2,500 records to each of four groups. The groups
  retain geometry alone, geometry with energy, energy and forces, or all
  fields including stress. This gives 7,500 energies, 5,000 force arrays
  and 2,500 stresses. Missing fields remain SQL NULL.
- **Full** stores all final properties for 10,000 structures. Synthetic
  termination flags cover 9,000 converged and 1,000 step-limited rows.
- **Mixed** adds 10,000 Cu/Ni candidate occurrences to the full case.
  Ten searches of 1,000 memberships share 250 recipes per adjacent pair.
  The graph has 7,750 distinct recipes, two materials, two ordered surfaces
  and 30,032 edges. Each final state refers to the exact candidate snapshot.
  The audit checks all 10,000 additional links by search name and ordinal.
  The assignments exercise provenance storage and do not imply that the
  synthetic geometries were built from physically valid synthetic matches.

The [record format](../benchmarks/project_storage/structures.py) uses
little-endian binary64 positions in Å, ASE row cells in Å, force vectors
in eV/Å and stress in eV/Å³ with Voigt order xx, yy, zz, yz, xz, xy.
Atomic numbers are 16-bit unsigned integers. Side membership and PBC
are byte arrays. Each state includes a SHA-256 digest over scalar
metadata, presence markers and decoded bytes. It detects inconsistent
rows relative to the stored digest. It provides no external authentication.

## Retention costs

Values are medians across three fresh processes per row. Parentheses show
the full observed range. The first series compares retention at the same
atom count. The compressed format uses independent zlib streams for numbers,
side membership, positions and forces. Cell, PBC and stress remain raw.

| Case | Seconds through close | Peak writer RSS MiB | Closed MiB | States/s | Bytes/state |
| --- | ---: | ---: | ---: | ---: | ---: |
| Geometry, compressed | 2.526 (2.523–2.535) | 120.5 (120.0–124.2) | 117.38 | 3,959 | 12,308 |
| Full, raw binary | 0.924 (0.921–0.941) | 115.3 (112.9–115.7) | 247.54 | 10,823 | 25,956 |
| Full, compressed | 4.366 (4.357–4.415) | 124.3 (122.3–127.0) | 234.57 | 2,290 | 24,596 |
| Partial, compressed | 3.479 (3.467–3.501) | 122.9 (119.5–126.2) | 175.98 | 2,875 | 18,452 |
| Mixed, compressed | 8.592 (8.522–8.610) | 138.6 (130.2–138.7) | 270.23 | 1,164 | 28,335 |

Adding complete final properties to the compressed geometry case increased
write time by 1.84 s, peak RSS by 3.8 MiB and file size by 117.19 MiB.
The compressed forces alone occupied 109.78 MiB. Including the candidate
graph and membership links added 4.23 s and 35.66 MiB. The mixed file
includes 34.79 MiB for the candidate graph before the final states were added.
Its bytes per state include this shared cost.

## Which fields benefit from compression?

Two further matched series isolate the encoding choice. In the selective
case only atomic numbers and side membership use zlib. Coordinates and
forces remain unrounded little-endian binary64. The candidate graph always
uses the [selected compressed-block layout](project-storage-candidates.md).

| Data | Compressed fields | Write s | Peak writer RSS MiB | Closed MiB | Direct read ms, first / warm median / warm p95 |
| --- | --- | ---: | ---: | ---: | ---: |
| Full | None | 0.917 (0.916–0.926) | 116.1 (110.5–117.6) | 247.54 | 0.169 / 0.040 / 0.053 |
| Full | Numbers and sides | 0.960 (0.952–0.976) | 115.2 (111.3–118.8) | 234.57 | 0.188 / 0.042 / 0.070 |
| Full | All four | 4.355 (4.337–4.356) | 124.3 (122.8–126.5) | 234.57 | 0.288 / 0.141 / 0.249 |
| Mixed | Numbers and sides | 4.929 (4.886–4.980) | 121.4 (120.1–124.5) | 270.23 | 0.176 / 0.040 / 0.053 |
| Mixed | All four | 8.578 (8.455–8.627) | 131.1 (130.9–138.3) | 270.23 | 0.290 / 0.136 / 0.189 |

Selective compression saved 12.97 MiB (5.24%) relative to raw binary
at an additional 0.043 s. Compared with compressing all four fields, it
cut standalone write time by 78.0% and mixed write time by 42.5%. In the
mixed run the candidate writes alone took about 4.06–4.07 s. The subsequent
state writes took 0.87 s with selective compression and 4.54 s with all four
fields compressed. Phase medians need not sum to total medians.

### Physical size of the full structure database

| Component in MiB | Raw | Numbers and sides | All four |
| --- | ---: | ---: | ---: |
| Positions | 114.441 | 114.441 | 108.103 |
| Forces | 114.441 | 114.441 | 109.784 |
| Atomic numbers | 9.537 | 0.248 | 0.248 |
| Side membership | 4.768 | 0.181 | 0.181 |
| Cell | 0.687 | 0.687 | 0.687 |
| PBC | 0.029 | 0.029 | 0.029 |
| Stress | 0.458 | 0.458 | 0.458 |
| All array bytes | 244.360 | 230.484 | 219.489 |
| Scalar results, IDs, checksums, indexes and SQLite overhead | 3.179 | 4.086 | 15.081 |
| File total | 247.539 | 234.570 | 234.570 |

At 500 atoms, both positions and forces occupy exactly 120,000,000 bytes
each before compression. Compressing them saved another 10.995 MiB of
payload, but SQLite used the same number of 4 KiB pages. The remaining
bytes include unused space within allocated pages. The equal file lengths
are specific to this row size, data distribution and page configuration.
Actual relaxed forces, highly ordered structures and other atom counts
may compress differently. The direct read retrieves and verifies one row
of bytes by ordinal. It excludes ASE object construction and geometry
calculations. Each trial timed one first call and 21 repeated calls.

## Measurement and correctness boundaries

Measured 16 December 2026 on `develop/v1.1` at `a93d6bb` with local P01
changes in the [candidate study environment](project-storage-candidates.md#protocol).
The Apple M1 Max host had 32 GiB of RAM and about 184 GiB free on local APFS.
The active science environment used Python 3.12.16, SQLite 3.55.0,
ASE 3.30.0, NumPy 2.5.5 and zlib 1.3.2. Thread settings used environment
defaults. Each series ran a 100-structure pilot before the full workload.
The three full series took 119.4, 49.3 and 85.7 s overall, respectively.

- Three repetitions per case rotate the order. All 30 large writes used
  the same logical fixtures. Each writer reads and verifies the complete
  input before dropping any fields. This includes the geometry control.
  Wall time includes schema creation, input reads, checksum validation,
  encoding, inserts, FULL synchronization with DELETE journaling and close.
  Batches hold up to 128 rows inside one state transaction. The mixed
  comparison sums two writes, a committed candidate graph followed by
  the final states. A failed state write leaves that graph intact.
- Peak writer RSS is the process high-water mark through close, including
  imports and SQLite caches. The mixed writer also measures candidate
  file size between transactions. The writer timer excludes size accounting,
  startup, fixture generation, calculator calls and independent audits.
  Fresh writer startup medians ranged from 0.54 to 0.56 s. OS caches
  could persist. The largest separate input generator peak was 141.3 MiB.
- A new reader checked SQLite integrity, foreign keys, every restored
  state, counts and source digest on every trial. Mixed trials also
  audited the complete candidate graph. The final-state digest before
  field selection was `27ec1f6e6019b26df021210c60c1c8555bfd8a4ad1500c1e54387bfd965118ee`.
  The synthetic candidate payload digest was
  `8efe73e9066cdc01482e544c14f5536b2bba4e72839971db6804499baefb8844`.
- Each linked study used one output database. The harness also retained
  two input databases and two small control files during each series.
  Logical sizes sampled every 100 ms peaked at 678.4 MiB including the
  journal. Shorter peaks could be missed. Temporary databases were removed.
  No cluster jobs, trajectory files or network transfers were involved.
- During Git metadata collection, Xcode reported file-event and cache
  warnings under the isolated temporary directory. All three series
  recorded the expected commit. These measurements do not qualify public
  save performance or select a production schema.

### Regression results

All 194 checks passed with no skips. The focused benchmark, codec,
calculator, B05, architecture and repository selection passed 127 tests.
The storage and energy profiles passed 32 and 35 tests respectively.
Ruff and formatting checks passed. The [new cases](../tests/unit/benchmarks/test_structure_storage.py)
cover missing properties versus zero, exact array ordering and units,
corrupt compressed bytes, wrong parent links, a late transaction failure
and refusal to overwrite an existing output. During test development,
the fixtures were corrected to isolate calculator calls after attachment
and to preserve the active encoding when injecting a wrong parent.

## Reproduction

From the checkout root in the science environment, use a new output folder.
The first command is a small smoke test. The following commands reproduce
the three measured case groups. Each verified trial is flushed separately.

```sh
export SPGLIB_OLD_ERROR_HANDLING=False
out=$(mktemp -d)
python -m benchmarks.project_storage.structure_study --count 100 --trial-log "$out/pilot.jsonl"
python -m benchmarks.project_storage.structure_study --count 10000 --trials 3 \
    --cases geometry raw blocks partial mixed --trial-log "$out/states-10000.jsonl"
python -m benchmarks.project_storage.structure_study --count 10000 --trials 3 \
    --cases raw labels blocks --trial-log "$out/compare-states-10000.jsonl"
python -m benchmarks.project_storage.structure_study --count 10000 --trials 3 \
    --cases mixed mixed-labels --trial-log "$out/mixed-states-10000.jsonl"
python -m pytest -q tests/unit/benchmarks/test_structure_storage.py tests/unit/benchmarks/test_project_storage.py
python engineering/qualification/agent_checks.py storage
python engineering/qualification/agent_checks.py energy
```
