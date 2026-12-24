# CALM next-release checklist

The maintainer authorized the CALM v2.0.0 GitHub release on December 23, subject to required final PR checks and exact merge-tree and artifact verification. The maintainer approved 2.0.0 as the release version, and the qualification scope is recorded below. Development integrates on `main`. [Development PR #12](https://github.com/llnl/calm/pull/12) merged at `3d5b3c1`. [Promotion PR #7](https://github.com/llnl/calm/pull/7), the [implementation roadmap](implementation-roadmap.md), and the [completed documentation revision](documentation-revision-roadmap.md) record earlier work. The [qualification matrix](../engineering/qualification/qualification-matrix.json) applies to the exact release candidate.

## Release promise and boundary

A computational materials scientist can prepare two supported crystal surfaces, compare coherent matches within stated bounds, and build, inspect, and export the exact model they chose. They can use that workflow without a project or calculator. Document and qualify existing optional paths only where they are claimed. This is a library release, not a graphical workbench.

The approved **2.0.0** version reflects breaking public workflow and project-format changes. The [v1.0.0 tutorial](https://github.com/llnl/calm/blob/v1.0.0/examples/tutorials/first_interface.py) uses `Project.add_material`, `generate_surfaces`, and `build_interfaces`, which the new snapshot project lacks. Campaign and dataset settings exports are also gone, and legacy projects are not migrated. The version decision leaves promotion, publication and documentation deployment subject to RC-06b.

### P0: freeze the supported scope

- [x] **RC-01a · Compatibility ledger**. The [migration guide](../sphinx-manual/source/migration.rst) compares the tagged tutorial and ports it to the two-contact workflow. See the [authentic legacy refusal and replay](#rc-01a-and-rc-01b-audit-evidence).
- [x] **RC-01b · Environment decision**. The [installation guide](../sphinx-manual/source/install.rst) records the approved Python, platform and package scope. Exact release artifact and environment checks remain under RC-06a.
- [x] **RC-01c · Restore the public exception contract**. Commit `8eae839` consolidates the shared exception base in [calm/exceptions.py](../calm/exceptions.py). The [public catch regression](../tests/unit/test_exceptions.py) covers representative subclasses.

### P1: prove the scientific and user contracts

Inspect existing coverage first; add missing cases only. Use analytic, Cartesian, or independent expectations rather than CALM goldens alone. Record the tested SHA and get one independent reviewer for consequential changes.

- [x] **RC-02a · Frame and cut** (crystallography reviewer). See the [signed-frame audit](#rc-02a-and-rc-03-audit-evidence) and the [finite-cut oracle](#rc-02c-audit-evidence).
- [x] **RC-02b · Mismatch and partition** (lattice-math reviewer). See the [skew-cell oracle and strain-objective results](#rc-02b-audit-evidence).
- [x] **RC-02c · Independent cut and correspondence oracles** (crystallography and lattice-math review). See the [tested domains, oracles and results](#rc-02c-audit-evidence).
  1. Reproduce layer grouping through the public API on a synthetic P1 `Atoms("CuNiAg", scaled_positions=[[.10,.12,.10],[.32,.29,.14],[.61,.67,.50]], cell=[4,5,6], pbc=True)`. With `miller=(0,0,1), layers=1, vacuum=4`, check the reported two cuts against three distinct height planes. The Cu/Ni separation is 0.24 Å. Use independent Cartesian cuts at the 0.3 Å threshold and across the periodic seam. Decide whether cuts refer to individual planes or physical layer groups and expose or report the applicable tolerance.
  2. Compare bounded stacking and c-tilt choices with an independent closest-vector oracle. Include the existing skew cases where an interior minimum in a narrow search square misses the global minimum. Any claim of global optimality requires a proof or exact oracle. Otherwise declare the bound and test the diagnostic or refusal when it is inadequate.
  3. Test decorated near-degenerate Gauss gauges under seeded random unimodular basis changes with consistently transformed signed Miller indices. Compare ordered species and site correspondences modulo lattice translations and proper rotations. Gram agreement alone cannot identify the decorated structure.
  4. Enumerate small HNF pairs and relative SL(2,Z) maps independently within explicit bounds. Compare the resulting physical equivalence classes, including threshold ties, skew nets and symmetry-broken or chiral motifs. Require a diagnostic for unresolved enumeration.
  5. Check finite-slab versus bounded-stacking classification and the exclusions in molecular-cut diagnostics. General oblique coverage and molecule-aware cleavage remain future work under [F02](future-release-roadmap.md#f02) and [R01](future-release-roadmap.md#r01).

  The audit resolved two supported termination defects. The approved `cut_phase` selector preserves access to specific physical cuts alongside automatic grouping. The bounded gauge policy remains in use. Release qualification proceeds under RC-06a and RC-06b.
- [x] **RC-03 · Match identity and search status** (search reviewer). See the [exact pairing and search status audit](#rc-02a-and-rc-03-audit-evidence).
- [x] **RC-04a · Two-contact geometry and energetics** (interface reviewer). See the [ordered geometry and reference-energy oracle](#rc-04a-and-rc-04b-audit-evidence).
- [x] **RC-04b · Exact candidate and protective failures** (persistence reviewer). See the [fresh-process replay and protective checks](#rc-04a-and-rc-04b-audit-evidence).
- [ ] **RC-05 · Interpretation guide** (docs owner; independent reader). The [result-reading guide](../sphinx-manual/source/read-results.rst) and reader exercise are ready. On December 23 the maintainer deferred the independent first-time scientist walkthrough until after 2.0. The author replay and independent technical review establish the exercise's expected result. The walkthrough is unverified and tracked under [F10f](future-release-roadmap.md#f10).

- [ ] **RC-05a · Runnable examples**. The [installed script replay](#rc-05a-and-rc-05b-audit-evidence) passed. The independent reader component is deferred under RC-05.
- [x] **RC-05b · Console readability**. See the [installed lesson and console evidence](#rc-05a-and-rc-05b-audit-evidence).

### P2: qualify and decide

- [x] **RC-06a · Candidate evidence** (release lead). Pin actual base and candidate SHAs, not the older SHA in PR #7's title. Run the declared contracts, science, persistence, examples, documentation, and packaging profiles on supported environments, with clean-install wheel/sdist checks. Confirm platform-specific claims, or narrow those claims explicitly. Separate fixed-input codec checks, scientific invariants, and dependency-sensitive results. Record command, environment, exact revision, checks, permitted skips with reasons, and artifacts. No unexplained failures or regenerating expected results merely to pass. Any changed candidate reruns affected evidence before approval.
- [x] **RC-06b · Go/no-go** (maintainer and independent scientific reviewer). Confirm the compatibility ledger, scope, evidence, known limitations, release notes, and approved package version. Promotion, package publication/tagging, and public docs deployment are three separate decisions. Keep the public site unchanged until its URL and deployment are authorized. An open draft PR or green docs build does not imply release readiness.

## Current qualification

The maintainer deferred two configurations from the 2.0 gate.
Both remain unverified and are scheduled under [F10d and F10e](future-release-roadmap.md#f10).

| Configuration | 2.0 disposition |
| --- | --- |
| Linux x86-64 fresh Conda, Python 3.11 and 3.12 | Deferred. Channel metadata resolution timed out. The recipe and source environment instructions remain available. |
| Linux x86-64 native LAMMPS runtime | Deferred. The qualification worker had no native executable. ASE adapter checks ran. |

The qualification baseline is `945481027b568b8942995dd6474fa5f06f44caca`.
Candidate `744d404b1fe55cd12efcd4d4946429b3bdcb4a1a` corrected only the
installation page wording. Its fresh artifact and installation checks ran
against that revision. The subsequent qualification-scope change affects
only documentation and release planning.

- **macOS arm64, Python 3.11.18 and 3.12.16.** Baseline and corrected replays
  cover 3,663 passing regression cases per interpreter, including 127
  persistence checks and 26 numbered lesson runs each. Strict Sphinx and
  6,363 local references passed. Fresh current and minimum pip wheel and
  sdist installs and fresh Conda package installs passed. ASE EMT passed.
  Selected serial native LAMMPS LJ, EAM and Cu ML-IAP fixtures agreed with
  direct runs. The fixed-cell Cu/Ni EAM adhesion study reopened in a fresh process.
- **Linux x86-64, Python 3.11 and 3.12.** The executable-identical baseline
  passed 3,662 cases per interpreter with one installation wording failure.
  Eight documentation entry-contract checks per interpreter passed after
  correction. Both versions passed 127 persistence checks, 26 numbered
  lesson runs, ASE EMT, strict Sphinx and 6,363 local references. Fresh
  current and minimum pip wheel and sdist installs passed.
- **Bidirectional portability.** Both Linux interpreters reopened the
  Mac-created Cu/Ni study and verified the exact occurrence, ordered sites,
  maps, both contacts and POSCAR. The Linux-created return fixture
  (producer `744d404b1fe55cd12efcd4d4946429b3bdcb4a1a`, archive SHA-256
  `2e2f34a2a9d6e9d2cd671c8a80c97bfdfa32c738e8d1e0c09883246591e4b5eb`)
  reopened in all four qualified macOS arm64 installations (wheel and
  Conda on Python 3.11.18 and 3.12.16). Each read-only replay recovered
  search `100-110`, ordinal `1`, with the exact occurrence and lineage,
  28 ordered sites, signed maps `[[1,0],[0,4]]` and `[[-1,0],[0,-3]]`,
  and the ordered 2.1 Å and 2.3 Å contacts. No search, relaxation or
  energy calculation ran. Database and companion bytes were unchanged,
  and scratch re-exports reproduced the Linux POSCAR and JSON companion
  byte for byte. Python 3.12 matched the producer manifest. Python 3.11
  differed only in the recorded Python and NumPy versions.

The independent scientist walkthrough is deferred until after 2.0.
The independent reviewer recommended GO within the approved scope. The maintainer authorized release after the final PR checks and exact-tree verification; publication remains contingent on those checks.
See the [release notes](release-notes-2.0.md) for the user-facing scope.

### Final candidate reconciliation (December 23)

PR #18 merged at `c1a4c8196008aa832c5a8b250533eca7291ebde1`.
The qualified executable source, tests, packaging inputs other than README
text, and qualification matrix are unchanged from `744d404`. The matrix
SHA-256 is
`92ac33db6f7fc12cbee0a8a4220c7ca5f7396dfa68f8c33fbeada3dcabdea89a`.

The archived Linux qualification evidence was re-read independently. Its
two raw JUnit suites each report 3,663 tests, one failure of the same
installation-page wording assertion, and zero errors or skips. The corrected
revision passed the eight affected entry-contract checks per interpreter;
all eight current/minimum wheel/sdist installation reports and both
two-pass lesson reports returned zero. The 127 persistence checks per
interpreter and 6,363 prior Sphinx local links passed. This is reconciled
evidence across baseline and corrected revisions, not a new full-cell run.
The archived Linux Conda and LAMMPS limitations remain explicitly deferred.

The macOS qualification and bidirectional recovery are recorded in
[PR #17](https://github.com/llnl/calm/pull/17) and
[PR #18](https://github.com/llnl/calm/pull/18). A fresh isolated macOS
arm64/Python 3.12.16 artifact replay of the proposed final release-status
wording passed both wheel and sdist distribution contracts, clean offline
installs, installed public API/CLI/project/export smoke tests and metadata
checks. The 186 wheel members and 193 sdist members match the previous
candidate's sets. All 179 runtime files are byte-identical; only README
and derived packaging metadata changed. The protected README identity
and terms are intact. This focused replay supplements the existing Mac
qualification; it does not repeat all prior Mac lanes.
The staged wording also passed 24 focused repository/documentation tests
on each Linux interpreter and strict Sphinx with 6,363 local references.
Both prepared distribution files passed strict Twine metadata checks.

An independent scientific and qualification-scope review found no new
scientific or production-code blocker within the narrowed 2.0 scope.
The independent reader walkthrough, native Linux LAMMPS runtime and
fresh Linux Conda installs remain deferred and unverified. RC-06a evidence was reconciled for this final documentation revision.
RC-06b records the maintainer's December 23 conditional GO. Before creating
the tag, verify that the eventual merge commit has this reviewed tree,
required checks pass, and the publication artifacts match the verified
source. Neither a PR merge nor documentation deployment is a software
release tag.

## Historical evidence

### RC-01a and RC-01b audit evidence

The port compares `v1.0.0` (`682e09641b7085423a8186930d61368992214501`)
with the RC-01 changes on `d8c63ff606658b341bfd82e4356d2fff30754a28`.
In scratch space, extract the tagged `calm` and `examples` with
`git archive v1.0.0 calm examples`. Put that tree on `PYTHONPATH` and
run `python examples/tutorials/first_interface.py --work-dir LEGACY`.
The tagged API reopened `LEGACY/first-interface.calm` and recovered the
built model with a 1.5 Å contact and 15 Å boundary vacuum. Its database
reported the legacy `v2.0.0` schema marker.

From an isolated candidate wheel installation, default writable,
existing-only, read-only and CLI summary opens refused copies of the legacy
project. The directory listing and SHA-256 of all five study files were
unchanged. The CLI returned JSON and exit status 2. The refusal now directs
users to the original CALM version and a separate directory for a new
study. Only the refusal messages changed. The existing
[storage regression](../tests/unit/project/test_snapshot_storage_m06a.py)
covers databases with and without retained artifacts. The port ran from the
installed wheel on macOS arm64 with Python 3.11.18 and 3.12.16. Both runs
reopened the chosen occurrence from 60 matches and verified an 88-atom
POSCAR with two 1.5 Å contacts. This checks the port's new geometry and exact
replay. The 1.0 vacuum-bearing build has a different boundary condition.

The [wheel metadata source](../pyproject.toml),
[Conda package recipe](../conda-recipe/meta.yaml) and
[source environment](../environments/calm.yml) agree on CPython 3.11–3.12
and the seven runtime dependencies. ASE starts at 3.25 and spglib is
exactly 2.8.0. [PR #11](https://github.com/llnl/calm/pull/11) closed
unmerged. Its proposed floors are historical. Earlier wheel and sdist
checks on macOS arm64 and Linux x86-64 exercised current and minimum
dependencies. The local serial LAMMPS LJ, EAM, Cu neural single-point
and Cu/Ni EAM adhesion evidence used ASE 3.30 and specific fixtures.
See the [provider matrix](../engineering/qualification/provider-matrix.json)
for backend limits. See [Current qualification](#current-qualification)
for the tested artifact revision and disposition of the Linux Conda lanes.

The focused pytest run passed 108 cases on each macOS interpreter,
including storage, CLI, environment and Conda contracts, documentation
contracts and the protected root README. The source environment and
Conda recipe checkers passed on both interpreters. The strict Sphinx
build on 3.12 passed, including 6,363 local links, anchors and assets.
Independent review checked the tagged API mapping, the refusal evidence
and the support scope.

### Earlier development evidence

The pushed baseline for this teaching pass is `2ba2923f541c4f79842e919c7cc4e43483a2308e`.
It includes the anchored representative policy (`dfe05f2`), portable scientific
checks for live snapshots (`c7083b4`) and deterministic SVG painter order
(`2ba2923`). macOS arm64 evidence at that revision includes 3,257 passing
tests and current and minimum wheel and sdist installs on Python 3.10–3.12.
The Linux qualification workstream supplies its own exact-revision results.
The independent reader exercise in RC-05 is open.

> **Historical RC-01b handoff (Dec 19).** Then-draft PR #11 at `e3214f1` proposes Python 3.11–3.12, ASE ≥3.30.0 and spglib ≥2.8.0. Its local session reported 124 affected tests on each Python version, passing Sphinx and MkDocs checks, and passing current-dependency packaging. The follow-up on the same PR SHA passed on macOS 27.3 arm64 (Python 3.11.18 and 3.12.16): per interpreter, 2/2 wheel and sdist build/metadata checks, 4/4 minimum base/science install smokes and 2/2 supplemental installed project CLI smokes, with all 12 installs clean under `pip check`. Verified NumPy 1.26.0, SciPy 1.11.2, ASE 3.30.0 and spglib 2.8.0; project CLI smokes used SQLAlchemy 2.1.10 and do not qualify its minimum. Local scratch evidence: `/private/tmp/calm-min.pGRNvb` (commands and two install reports). This qualifies neither `develop/v1.1` nor other OSes. The PR #7 note is ready but not posted; maintainer floor approval, integration, and exact-candidate qualification remain open.

### Candidate checkout when this plan was added

The integration branch was at `2a4ebf0` when this plan was added. The RC-01c fix is independently reviewed in an isolated, **uncommitted** patch on that base; the primary branch is unchanged. On Mac the new regression changed from 2 failures and 1 pass to 3 passes; 20 API/caller tests, 140 matching/codec/figure checks and 11 historical fixed-input vectors passed. The historical SVG, match-score and live-ID failures did not reproduce on that Mac candidate. Linux on the exact patched candidate remains unverified. Integrate deliberately and qualify before checking off the gate.

### RC-02a and RC-03 audit evidence

The [signed-frame test](../tests/public/test_signed_frame_rc02a.py)
uses a decorated skew P1 cell with ASE rows (4, 0, 0), (0.65, 5, 0)
and (1.2, 0, 6) Å. For row-basis change M, the signed Miller column
transforms as M h. The input and rotated Cartesian normals agree with
the slab frame computed from the public cut. The rotation is proper,
both lateral rows lie in the signed plane, and the two-layer motif
matches direct integer image lifts at an absolute tolerance of
2 × 10⁻⁸ in the compared units. The test reverses the normal, compares
both sides of the source phase seam, and cuts on either side of one
occupied plane to move its species through the full tilted stacking
image. It checks the ordered faces and all six sites. Qualification
also reran the existing finite-cut,
centered-cell and unsupported-stacking controls.

For the [match identity test](../tests/public/test_match_identity_rc03.py),
both primitive nets are 4 Å squares. Distinct labels anchor a
three-site motif on each side. No nonidentity square point operation
preserves its relative site vectors modulo integer translations. With
integer maps A and B, the exact zero-strain relation Q = B A⁻¹ is a
proper square rotation. Its first column (x/q, y/q) satisfies
x² + y² = q² with q dividing det(A). Entries of QᵀQ − I are multiples
of 1/det(A)². The smallest nonzero entry magnitude at these indices
is at least 1/25, above the metric deviation allowed by the
10⁻¹⁰ principal-strain tolerance. At index at most five, the four
quarter-turns and eight signed permutations of (3/5, 4/5) exhaust the
distinct rational rotation relations. The former appear at index one
with six atoms and the latter require the index-five congruence
sublattice and 30 atoms. A common unimodular basis change preserves Q
and the gcd of the six two-row minors. A common determinant-two repeat
preserves Q and doubles that gcd. The solver retained four classes at
indices one and two, then twelve at index five, with the expected
repeat provenance and four tied Pareto members. The undecorated
control collapses the same relations into two symmetry classes.
Each retained build preserves the signed placement of its repeated
species and the separate 2.1 and 2.3 Å contact gaps.

Public and project searches agreed on 12 admitted and 12 retained,
caps of one and zero with 12 admitted, and a completed 0/0 pair whose
area ratio 11/10 cannot be compensated within the tested bounds. An
excessive strain request gave an incomplete enumeration diagnostic
with unknown counts and wrote no completed binding. A corrected
request saved successfully under the same study name. Reopening
reused completed and empty pairs, preserved exact signed maps and
ordered selection entries with a repeated occurrence, and recomputed
the front for a filtered complete population. This audit covers the
tested finite correspondence and supported cut domains. No production
correction was indicated at base `48acd21`.

On macOS arm64 the affected suite passed 280 checks on each of
Python 3.11.18 and 3.12.16, with zero skips. Following independent
review, the revised and expanded oracle cases passed 13 checks on
each version, including the occupied-plane straddle, signed
index-five placement and right-handed slab area vector. Architecture,
public API documentation and repository contracts passed 100 checks.
Strict Sphinx passed and verified 6,218 local references.
From the checkout, run the affected suite and repeat the first two
selectors after changing the oracles.

```sh
SPGLIB_OLD_ERROR_HANDLING=False OPENBLAS_NUM_THREADS=1 MPLBACKEND=Agg python -m pytest -q -ra \
  tests/public/test_match_identity_rc03.py tests/public/test_signed_frame_rc02a.py \
  tests/public/test_cross_bravais_oracle.py tests/public/test_oblique_cut_oracle.py \
  tests/public/test_surface_matching_synthetic_guardrails.py \
  tests/interface/test_matching_pair_identity.py tests/interface/test_equal_square_coupled_oracle.py \
  tests/interface/test_coupled_matching_audit.py \
  tests/unit/interface/test_standalone_interface_search_m02b.py \
  tests/unit/interface/test_candidate_retention_m02c2.py tests/unit/interface/test_orientation_sweep.py \
  tests/unit/project/test_orientation_studies.py tests/unit/project/test_selections_p04.py \
  tests/unit/project/test_snapshot_content_vectors.py tests/unit/slab/test_explicit_cut.py \
  tests/unit/interface/test_scientific_reporting.py
```

### RC-02b audit evidence

The audit at `046dc70` used P1 ASE row cells with lateral vectors
`(8,0), (0.8,5)` and `(8.8,0), (-0.4,5)` Å, a 12 Å normal and four
distinct species per side. The [offset test fixture](../tests/unit/interface/test_strain_objectives.py)
records the fractional sites. For column bases A and B, write the
independent SVD as BA⁻¹ = UΣVᵀ. The common basis is Y = VΣᵅVᵀA
up to proper rotation. Both signed integer input maps were
`[[0, 1], [-1, 0]]`. Independent principal mismatch was
`(-0.08299683, 0.17830701)`. The applied logs were
`alpha * log(stretch)` on A and `(alpha - 1) * log(stretch)` on B.
Areas at α = 0, 0.37, 0.5 and 1 were 40, 41.43575770, 41.95235393
and 44 Å². The realized Gram matrices, both affine maps and ordered
sites modulo lateral images passed with absolute tolerance 2 × 10⁻¹⁰
in their respective units. The controls included signed normal reversal,
unimodular rebase with a proper rotation, a reflected input motif,
near-degenerate stretches, a strain cutoff tie and unequal 2.1/2.3 Å gaps.
These checks cover the selected coherent path and bounded correspondence.

The public ASE test obtained joined totals −100 and −105 eV in the
40 and 44 Å² cells. Adding 100 eV to both flipped the raw-density
selection from α = 0 to α = 1 while total energy selected α = 1 in
both cases. New plans and lessons explicitly use `total_energy_eV` under
fixed composition. The finite unrelaxed path holds the gap controls and
fractional registry fixed. Strained-bulk excess and fixed-area registry
retain their existing objectives. Historical scans retain their original
objective, selection and snapshot identity. The review added guards
against metric relabeling, inconsistent strain evidence and report unit
mismatches. See the [snapshot round trips](../tests/unit/project/test_snapshot_codecs_m06b3c.py)
and [exact managed handoff](../tests/unit/project/test_reuse_p08.py).

The macOS arm64 repair passed 266 affected science, persistence and
research checks and 40 lesson checks on each of Python 3.11.18 and
3.12.16, with no skips. The documentation and architecture contracts
passed 186 and 86 checks respectively, and strict Sphinx checked 6,218
local references. Exact Linux release qualification remains under RC-06.

### RC-02c audit evidence

The audit started at `3d5b3c13c3dee10cde87c14db7a906cc8401373b`. Commit `894467c` corrected the lateral projection of sites unwrapped across a tilted stacking seam. The tested candidate `2ab772cb590c848c38eb418b02dbe3dcfd59a57a` added cyclic grouping and the explicit signed conventional-cell `cut_phase` selector.

| Domain | Independent oracle and outcome |
| --- | --- |
| Layer grouping and site images | Sort P1 Cartesian heights in a 6 Å period and compute cyclic gaps directly. The five-site heights 0.10, 0.30, 0.50, 0.70 and 3.20 Å produce the same three cuts after a −0.20 Å translation. The original implementation returned four after the shift. The inclusive 0.3 Å span passes 0.299999, 0.300000 and 0.300001 Å threshold controls. Use the full stacking vector to compare oblique images. The translated Cu–Ni distance stays 1.184272 Å, while a true displacement gives 0.960469 Å and a distinct identity. [Partition](../tests/unit/slab/test_periodic_layer_partition.py), [stacking images](../tests/unit/slab/test_stacking_image_termination.py) |
| Bounded stacking and c-tilt | For in-plane rows (1, 0) and (2.9, 0.1) Å, use displacements (−0.39, −0.01) and (−1.36, −0.04) Å. Enumerate integer coefficients by bounding each projected component by the norm at the origin. Both default windows choose interior minima with shorter images outside. Boundary refusal and documented finite windows passed. [Gauge controls](../tests/unit/slab/test_gauge_oracles.py) |
| Decorated Gauss gauges | 390 cuts across five near-square, half-shear and hexagonal nets, both signs, and identity plus 12 unimodular row changes from seed 231104. Transform the input covector by the row change and then into the standardized cell. Independently compare Cartesian normals, proper rotations, ordered species and positions modulo valid images at absolute tolerance 1e-9 Å. [Signed oblique controls](../tests/public/test_oblique_cut_oracle.py) |
| HNF and relative SL(2,Z) | 18 searches through index two on square, decorated square, mirror-paired, rectangular and skew nets. Bound each integer column of the relative map by the corresponding column length of the A cell times the inverse B cell norm and exponential strain limit. Compare the exact rational graph of the paired maps modulo verified decorated symmetry and common repetition. Compare principal strains within 1e-10. The index-one rectangle yields 2, 4 and 4 classes below, at and above its strain threshold. An unrepresentable range returns an incomplete diagnostic. [Bravais oracle](../tests/public/test_cross_bravais_oracle.py) |
| Finite stacking and molecular diagnostics | A lateral advance of one (a/q) per repeat gives valid six-site finite blocks at orders 96 and 97. Classified cuts succeed at 96 and explicitly refuse 97. Declared-bond image counting rejects missing and winding evidence. Naphthalene at submitted phase 0.5 maps to standardized phase 0.0 and recovers three breaks per face through explicit selection. The automatic cut at submitted phase 0.95835 retains four breaks per face. [Stacking limit](../tests/slab/test_stacking_limit.py), [molecular cut](../tests/slab/test_naphthalene_molecular_cut.py) |

The independent review added controls for distinct ordered faces in a one-group tie, centroid cuts too close to an occupied plane, a registered origin shift when repeating a block, and the work needed to expand tied partitions with coheight sites. The [explicit cut regression](../tests/unit/slab/test_explicit_cut.py) also verifies signed phase mapping, gap identity, project recovery, POSCAR metadata and both contact gaps. Historical v2 oblique surfaces, naphthalene cuts and named studies reopened with their exact IDs and POSCAR bytes. Project extensions reused stored cuts without reclassifying them.

On macOS arm64, Python 3.11.18 and 3.12.16 each passed 957 tests with zero skips. The [architecture](../tests/architecture) and [repository](../tests/repository) suites passed 444 checks, and strict Sphinx passed with 6,220 local references. From the repository root, use the following affected selectors in Bash on both interpreters:

```sh
SPGLIB_OLD_ERROR_HANDLING=False CALM_RUN_CALCULATOR_TUTORIAL=1 MPLBACKEND=Agg \
OPENBLAS_NUM_THREADS=1 python -m pytest -q -ra \
  tests/unit/slab tests/slab \
  tests/public/test_{cross_bravais_oracle,acquired_bravais_pairs,oblique_cut_oracle}.py \
  tests/unit/project/test_snapshot_{content_vectors,codecs_m06b1,codecs_m06b2,codecs_m06b3a,codecs_m06b3b,codecs_m06b3c}.py \
  tests/unit/project/test_orientation_studies.py tests/unit/test_exports_p07.py \
  tests/unit/interface/test_{m02d_reduced_b05,orientation_sweep,sheared_energy}.py \
  tests/examples/test_numbered_cu_ni.py
python -m pytest -q tests/architecture tests/repository
python -m sphinx -n -W --keep-going -b html sphinx-manual/source "$SITE"
python engineering/documentation/add_sphinx_redirects.py "$SITE"
python engineering/documentation/check_sphinx_links.py "$SITE"
```

Set `SITE` to a fresh output directory. The results cover the stated test domains and current finite bounds. Global shortest-vector certification, general oblique classification, molecule-aware cleavage, and exact-candidate Linux release qualification remain outside this evidence.

### RC-04a and RC-04b audit evidence

The [asymmetric bicrystal test](../tests/public/test_ordered_bicrystal_rc04.py)
uses Cu/Ni/Ag and Pd/Pt labelled sites in primitive square nets of
edge 4 and 5 Å. Explicit source coordinates predict the proper 90°
placement of B, the relative fractional shift (0.23, 0.37), and the
geodesic edge at α = 0, 0.5 and 1. At the midpoint the common area is
20 Å² and the normal repeat is 9.29 Å. Ordered site coordinates give
1.9 Å at A-top/B-bottom and 2.4 Å at B-top/A-bottom across the seam.
Integer image enumeration gives a shortest distance of 1.96326259 Å
and checks all ten pair distances. The signed comparison rejects an
A/B exchange. The geometric checks use absolute tolerance 10⁻¹⁰
in the respective units.

An independent shifted Lennard-Jones pair sum uses ε = 0.03 eV,
σ = 1.8 Å and cutoff 4.2 Å. It gives −0.083820603891 eV for the
joined cell, −0.056643421238 eV for the sum of strained bulk
references, and −0.056383936592 eV for the isolated surface sum.
The direct and seam contributions differ in this pairwise oracle.
CALM agrees on the mean strained-bulk excess of −0.010885661756 J/m²
and the positive work of separation of 0.010989596815 J/m², using
2A = 40 Å² and the SI conversion. Fixed-cell relaxation at the
declared 0.5 eV/Å threshold takes zero steps for this control, so
the relaxed adhesion value equals the unrelaxed separation value.
Reference provenance binds the formula, target, ordered sites and
calculator. A separate Ag/Au regression exercises BFGS relaxation.

A second interpreter reopens the exact tied occurrence and verifies
candidate and search lineage and repeated selection positions.
After closing the project, it rebuilds the signed maps and exports
the detached model. An independent POSCAR parser checks the atom
permutation, coordinates and cell. Export verification rejects
the same geometry from a different search occurrence. A corrupted
recipe and an incompatible project potential are refused, with
project bytes checked before and after refusal.
Existing unsupported oblique and declared molecular-bond diagnostic
cases remain part of the focused suite. This audit found no
supported-domain production defect at base `83d16a7`.

The focused suite passed 400 checks on each of macOS arm64 Python
3.11.18 and 3.12.16, with zero skips. This includes architecture,
public API documentation and the root README contract. The strict Sphinx build at `83d16a7`
covers the identical published sources, examples and runtime code.
Its generated HTML passed a new check of all 6,218 local references.
Use a writable temporary `MPLCONFIGDIR` when rerunning the suite on
both supported interpreters.

```bash
SPGLIB_OLD_ERROR_HANDLING=False OPENBLAS_NUM_THREADS=1 MPLBACKEND=Agg python -m pytest -q -ra \
  tests/public/test_{ordered_bicrystal_rc04,signed_frame_rc02a,match_identity_rc03,oblique_cut_oracle}.py \
  tests/slab/test_naphthalene_molecular_cut.py tests/unit/slab/test_explicit_cut.py \
  tests/unit/interface/test_{interface_construction_m03a,interface_excess_energy_contract,standalone_relaxation_energy_m05b,standalone_manual_references_m05c,fixed_cell_adhesion,resource_evidence,sheared_energy}.py \
  tests/unit/project/test_{scope_p03,selections_p04,snapshot_content_vectors,snapshot_codecs_m06b3a,snapshot_codecs_m06b3b,snapshot_codecs_m06b3c}.py \
  tests/unit/test_exports_p07.py tests/architecture \
  tests/repository/test_{root_readme,documentation_generated_api_reference_contract,documentation_greenfield_use_contract}.py
```

### RC-05a and RC-05b audit evidence

The [interpretation guide](../sphinx-manual/source/read-results.rst)
links the asymmetric LiF/Li₂O contacts to the Mg/ZnO strain and
occurrence checks. The installed reader-task replay used an 80-atom
budget, index bound eight and a 2% mismatch cutoff for the 1% per-side
limit at the midpoint. It recovered two tied 12-atom occurrences,
selected the Mg hollow from the projected neighbors and verified
the exact POSCAR. The corresponding 1% mismatch search completed
empty. The task card and answer key are held separately for the
independent walkthrough. The technical review checked the frame,
the shared-partition strain limit and the energy normalization.
The focused documentation and geometry suite passed 38 checks
per macOS interpreter on Python 3.11 and 3.12. Strict Sphinx passed
and verified 6,362 local references.

The technical installed replay for RC-05a passed all 26 standard scripts
(13 numbered lessons and 13 recipes) in copied script directories.
The Linux x86-64 Python 3.12.16 wheel at `48acd21` confirmed
189 Cu/Ni matches, exact selections and exports, both contacts,
partial recovery and byte-identical reruns. The examples, manual and
runtime sources were identical through merge `311af12`. The cloud patch
was verified against SHA-256
`5c74fce97c5b59cc156bf655a8d5a39d3de45f6e9f5e71196793eb07e0fddbc6`
before applying. Linux reporting tests gave 52 passes at baseline and
61 with the transferred patch. The GRACE and saved nine-pair study
prerequisites for the research workflows were unavailable there.
The maintainer deferred the first-time scientist walkthrough under RC-05 and RC-05a until after 2.0.

The macOS revision makes the Mg/ZnO tables identify the **maximum log
mismatch** before partition. With an 80-atom budget, the two 12-atom
matches have log mismatch 1.269563%. At α = 0.5 each slab takes
0.634782% in magnitude. A 1% search cutoff rejects both matches.
At zero fractional translation, both have two 2 Å gaps and the atop
and hollow lateral offsets are 0 and 1.865 Å. Each POSCAR was verified
against the rebuilt occurrence matched to its CSV row.

The reviewed macOS wheel passed all 26 scripts on Python 3.11.18 and
3.12.16. Captures from the baseline and reviewed installations cover
100- and 42-column pseudo-terminals, redirected streams and a
notebook-style stream. Empty, incomplete, invalid and failed searches
are distinct. Quiet, summary, progress, nested reporting and diagnostics
were checked. The installed CLI emits one JSON line on the expected
channel for success and error. Lesson 07 announces verified reuse after
recovery succeeds. Both the POSCAR and companion bytes survive a rerun,
and interruption tests verify recovery without new EMT evaluations.
The introductory Mg/ZnO output path can wrap at 42 columns. The data
table and reporting continuations fit that width.

The final focused suites passed 68 tests per interpreter with zero
skips. Strict Sphinx passed, including the changed lesson download,
and 6,218 local references verified.

For the source replay, set `MPLBACKEND=Agg`, a writable `MPLCONFIGDIR`,
`SPGLIB_OLD_ERROR_HANDLING=False` and `OPENBLAS_NUM_THREADS=1`.

```bash
python -m pytest -q -ra tests/unit/test_reporting.py tests/unit/project/test_project_reporting.py \
  tests/unit/interface/test_scientific_reporting.py tests/architecture/test_reporting_sidecar_retirement.py \
  tests/examples/test_workflow_recipes.py \
  tests/examples/test_numbered_cu_ni.py::test_restart_between_named_saves \
  tests/examples/test_numbered_cu_ni.py::test_reject_wrong_result_source_even_with_matching_alias \
  tests/examples/test_numbered_cu_ni.py::test_excess_without_adhesion_and_restart \
  tests/unit/project/test_orientation_studies.py::test_strain_norm_round_trip_across_nine_pairs \
  tests/repository/test_root_readme.py
```

### Earlier Linux qualification

At `25fc1ab` Linux/Python 3.12 passed 120 focused scientific/codec checks, strict MkDocs, two runs of the numbered tutorials, and wheel/sdist qualification (8 current-track and 4 minimum-track installs). A fresh-process asymmetric-interface reopen and a direct corruption refusal passed. The full Linux/Python 3.12 suite had 3,193 passes and ten failures: one exact match-score check, seven exact live IDs, and two figure regeneration checks. The installed release is **not qualified**: four generated SVGs have a different circle draw order despite identical coordinates, and two persistence tests disagree on exact live EMT snapshot IDs. Keep fixed-input vectors separate from live portability. The separate PR #11 direct-floor Python 3.11 check passed 129 targeted tests; it is not an integrated release pass: a separate check of figure regeneration and live snapshot tests at those floors had 40 passes and four failures. Keep evidence tied to the SHA, address remaining failures without changing fixtures just to pass, and review the actual local state before promotion.

### Linux follow-up on the review branch (Dec 19)

At `bf1ce1f` on Linux x86-64/Python 3.12.16 (NumPy 2.3.5, SciPy 1.17.0, ASE 3.30.0, spglib 2.8.0), the focused matching, snapshot, exception and agent-settings suite was **99 passed, 8 failed**. The exception and agent tests passed. The same eight selectors also failed against the published parent `e4a6e2f` in the same environment, with identical compared values: one last-digit match-score difference and seven content-ID differences for live candidate, energy, strain and registry results. This distinguishes those failures from regressions introduced by this review branch; it does not prove all scientific results are portable or qualify the final integration branch.

**Next:** preserve exact fixed-input codec vectors and integrity checks. For the live checks, compare canonical payloads before the hash to identify the first differing fields; verify that only numerically insignificant changes are present before changing any assertion. Move corruption coverage to controlled data if it is currently blocked by a live-ID assertion. Separately check figure regeneration. Do not refresh goldens or change scientific tolerances just to pass. The broader Linux run was interrupted before a result was recoverable.

### Earlier representative-selection experiments (Dec 19)

**Hold promotion of the tie-break prototype.** With matching scientific dependency versions, the original Mac and Linux runs select mirror-related, not properly rotation-equivalent, structures for two LiF(100)/Li₂O(100) candidates. The first prototype matches the ordered candidate keys, build matrices, and Pareto results across the two platforms for 60 LiF(100)/Li₂O(100) and 148 LiF(110)/Li₂O(100) candidates. Both discrepant interfaces now agree at both periodic contacts under a single proper alignment. That is evidence for the tested cases, not a general portability claim. The subsequent rank/geometry split is rejected: ranking by one representative and reporting another's score changes the meaning of score-based queries.

Compared with the unmodified Mac run, the first prototype changes 22 build recipes (10 proper-equivalent and 12 reflection-only under each of two tested registries), 16 rank positions, and 11 top-K memberships. All 11 membership swaps introduce physically distinct alternatives, although the raw score spread at each affected cutoff is at most 7.78e-16. Linux passed the 13 new tests; the existing exact build-map and live candidate snapshot checks remain red. The full review-branch Linux rerun was interrupted before a result was recoverable. No goldens or acceptance limits were changed.

- **Historical review question · scientific contract.** Keep admission (strain, atom count, and other search limits) independent of numerical representative selection. If cross-platform reproducibility is required for supported releases, keep this gate open until it is demonstrated. Prefer one documented representative for geometry, score, rank, and provenance; do not treat reflections as identical physical interfaces or guarantee stable rank across numerical ties without a tested policy. If deferring a fix, explicitly narrow the claim and document how to reproduce a result from a persisted occurrence rather than a rank or top-K position.
- **Historical review question · qualification.** Freeze expected invariants independently of generated fixtures. Recheck both LiF/Li₂O orientations plus an asymmetric independently verified interface (both periodic contacts, species, side, termination, registry, and positive/negative alignment controls); exercise source visit order, cutoff ties and candidates separated by more than roundoff. Reconcile any intentional recipe and cutoff changes and review them before updating exact fixtures. Run full release qualification on a single integrated revision per supported platform.
- **Historical review question · saved and live evidence.** Keep exact fixed-input and corruption checks; verify save/reopen preserves the recorded occurrence and does not silently substitute today's geometry. Diagnose raw live payload differences separately from the matching policy and state what may differ across environments. Do not promise identical live snapshot IDs on the strength of matrix agreement alone.

Mac local evidence: `/private/tmp/calm-impact.bUNLoZ/REPORT.md` (public-build comparison and controls). Treat scratch evidence as temporary; preserve the necessary checked-in fixture and commands when a policy is selected.

## Cutoff

After RC-01b only an incorrect scientific result, broken supported workflow, misleading documented convention, or failed required gate may reopen scope. Fix the smallest cause, explicitly remove the unqualified claim/capability where appropriate, or hold. Improvements that are merely useful move to the [future releases backlog](future-release-roadmap.md). Work one item at a time: implement, independently check correctness/efficiency as appropriate, fix, verify, commit, then proceed. A commit is not a stopping point. This document is a plan, not a record of completed gates.
