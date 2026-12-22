# P02 compact saved searches

**Implemented on 16 December 2026.** The maintainer selected
`calm.snapshot_project.v2` for new projects and rejection of older and
unknown stores without modification. Exact retrieval by saved search name
and zero-based ordinal stays internal. The public method inventory is
unchanged. `project.load(name)` still validates and returns the complete
named scientific object.

## What changed

The [project](../calm/project/snapshot_project.py) streams the validated
search into one [SQLite transaction](../calm/project/storage/store.py).
The writer flushes candidate batches at 128 rows or a 2 MiB staging target
and writes ordered edges in groups of up to 128. A single large record
can exceed the byte target. The search object, its admitted population
and the ordered content IDs still scale with the input. This bounds staged
candidate writes only.

The [physical codec](../calm/project/storage/compact.py) keeps the existing
logical snapshot fingerprints and scientific identities. It adds three
tables alongside the existing named graph and campaign tables.

| Table | Contents and checks |
| --- | --- |
| `snapshot_blocks` | Versioned zlib blocks for exact recipes, ordered surface evidence and population chunks. Check the kind and SHA-256 of uncompressed bytes, then compare bytes before sharing. Each recipe packs two 2 × 2 rotations and two dimensionless principal Hencky strains as little-endian binary64. Coupled integer maps retain their logical encoding. |
| `candidate_occurrences` | Each candidate snapshot points to its recipe and ordered surfaces. Occurrence ID, rank, score, maximum absolute principal strain, ordered Miller pair and buildability agree with the restored payload. Rank, source and Pareto context are local to each occurrence. |
| `search_bindings` | The name binds the immutable search ID, scientific identity, codec versions, ordered root edges and both stored headers. The collection header binds each aligned page of up to 128 ordered candidate content IDs. The search header binds separately checked admitted, typed and retained evidence. |

The internal reader checks the binding, one membership page and one
retained-ID chunk within a single SQLite read transaction. It verifies
the selected content fingerprint, exact ordered surfaces, occurrence
identity, ordinal, search and population context. Scientific decoding
visits the selected dependency closure only. The other pages are checked
on a full load. These checks detect inconsistent data relative to the
committed root. Replacing a whole database and all its digests is outside
their scope.

Opening validates the format and constraints without copying the entire
database to memory. The initial marker inspection avoids creating journal
sidecars on incompatible files. The internal `check_integrity()` performs
the separate full SQLite page and foreign-key scans. An unrelated damaged
chunk can go undetected until its owner or the full search is loaded.

## Real LiF/Li₂O comparison

The baseline was `develop/v1.1` at `5f960c6` with the v1 snapshot store.
The comparison used the same checkout plus the P02 working changes.
Three fresh trials per version used Python 3.12.16, SQLite 3.55.0,
default thread settings and the [P01 local environment](project-storage-candidates.md#protocol).
The [search study](../benchmarks/project_storage/search_study.py) saves
three already calculated LiF(100)/Li₂O(100) searches with 60, 24 and 429
members in one new project. The second is a capped reranking. There are
513 occurrences. Each reader opens the project, takes ordinal 428 of the
index-20 search, closes the project and builds it with matching disabled.
The check compares occurrence evidence and a digest of both maps, species,
cell, positions and periodic flags to the standalone result. These agreed
across versions and readers.

Timings include project open and close, and the reader includes the
detached build and geometry hash. Interpreter startup and enumeration
are excluded. Peak process RSS includes imports and, for saves, the
earlier input calculation. Filesystem caches may persist. The table shows
medians with the full range in parentheses.

| Operation | Seconds | Peak RSS MiB | Closed file MiB |
| --- | ---: | ---: | ---: |
| v1 save | 4.365 (4.308–4.397) | 196.5 (194.8–199.6) | 8.500 |
| v2 save | 3.265 (3.246–3.392) | 167.3 (166.0–171.9) | 2.273 |
| v1 full load and build | 2.870 (2.867–2.892) | 191.0 (186.4–192.8) | 8.500 |
| v2 full load and build | 2.677 (2.655–2.754) | 174.6 (173.8–178.2) | 2.273 |
| v2 internal exact read and build | 0.314 (0.312–0.316) | 102.2 (101.4–103.0) | 2.273 |

The save took 1.10 s less and used 29.2 MiB less peak RSS. The closed
file shrank by 6.23 MiB (73.3%). The public full-load workflow improved
by 6.7%. The internal read and build was 8.5 times as fast as the v2
full-load workflow. It exceeded the [provisional 300 ms target](project-storage-decision.md#proposed-local-qualification-budgets)
by 14 ms. After the incompatible-file preflight change, a separate
three-trial run of the checked-in harness gave medians of 3.177 s for
save, 2.648 s for full load and build and 312 ms (310–314 ms) for exact
read and build. The file length and scientific evidence remained identical.

## Isolated verification cost

The [binding study](../benchmarks/project_storage/binding_study.py)
uses ten synthetic searches of equal width and 25% overlap between
successive sets of candidate IDs. It uses the production page hashing,
binding insert and membership lookup. Candidate payloads are omitted and
the witnesses are small stand-ins. Each timed write component covers
all ten searches. Page hashing is measured separately by recomputing the
ordered digests and checking them against the saved pages. The binding
timer includes reading the two headers and inserting the root digest.
Both exclude graph construction, header serialization and durable commit.
A fresh reader checks the last reference of the last search. Read timers
exclude opening, scientific decoding and construction.

| Occurrences | Page hashing ms | Binding ms | Paired sum ms (range) | First read ms | Warm median / p95 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| 10,000 | 4.663 | 1.193 | 5.867 (5.703–5.876) | 0.799 | 0.296 / 0.461 |
| 100,000 | 43.843 | 2.232 | 45.986 (45.410–53.715) | 0.938 | 0.402 / 0.495 |

Values are medians of three fresh trials with 21 warm queries per trial.
The header grows with the number of chunks. This experiment isolates
verification at the primary endpoints. End-to-end production saves at
these sizes, SLURM and cluster filesystems remain unmeasured.

## Acceptance evidence

The final focused run passed 181 tests, including 19 P02 cases. The
broader project, campaign, dataset and API run passed 304 tests. A
separate documentation, distribution and scientific selection passed
72 after correcting the generated reference and guide. These selections
overlap. No tests were skipped. The public API consistency check retained
62 imports and seven Project operations. Ruff checks passed.

- [P02 regressions](../tests/unit/project/test_compact_search_p02.py)
  saved two searches with 84 memberships, 60 shared recipes and one
  ordered surface block. A shared scientific candidate kept distinct ranks
  and occurrence IDs. A fresh Python process decoded one non-Pareto member
  and one retained chunk with matching and calculator construction blocked.
  After close, both maps, rotations, atom order, cell, positions, periodic
  flags and fractional translation agreed with standalone construction.
  The two projected contact gaps were 2.4 Å, including across the boundary.
- Current matching produces buildable members. An injected stored
  restriction exercised the negative case. The loaded member retained the
  reason and refused construction without substitution. No matching rule
  changed.
- The checks rejected changed pages, projections, recipe versions, name
  redirection, missing bindings and a modified chunk with recomputed local
  checksums. A competing writer, interrupted publication and a commit
  failure left the preceding state intact. Invalid formats, including an
  unfamiliar WAL-mode file, left no new sidecars.
- A locally built wheel staged in a temporary directory with the existing
  science dependencies saved and reopened a Cu/Ni search, then built
  the selected candidate after close. Standalone geometry ran before
  SQLAlchemy was imported. The size tool counted shared blocks separately.

Run in the science environment. The real comparison can also be run
against the earlier checkout by placing the search study script outside
the repository with that checkout on `PYTHONPATH`. It omits the private
operation when the v1 schema is present.

```sh
export SPGLIB_OLD_ERROR_HANDLING=False
python -m pytest -q tests/unit/project/test_compact_search_p02.py
python engineering/qualification/agent_checks.py storage
python -m benchmarks.project_storage.search_study
python -m benchmarks.project_storage.binding_study
```
