# CALM documentation revision roadmap

D01–D07 completed locally on `docs/revision-roadmap` from `d1c16b6`.
The revision builds on the existing scientific prose, concept figures,
manual controls and first public-API example. Scientific behavior and
release status are unchanged.

## Audience and vocabulary

Write for computational materials scientists who may be new to CALM, not
for software engineers. Assume familiarity with structures, periodic
cells, and atomistic calculations, but not with CALM's conventions or
advanced surface-lattice matching. Introduce signed Miller indices,
strain measures, and reference-state conventions when they first affect
a decision. Define a scientific term precisely rather than replacing it
with a vague synonym.

Lead with what the scientist chooses, compares, or measures. Prefer
“save the calculation inputs and results” to “persist workflow state,”
and “the search stopped before testing every requested pair” to
“enumeration failed to complete.” Keep exact Python names and units where
the reader needs them to run a calculation or interpret a result. Reserve
implementation terms such as codec, backend dispatch, data model, and
internal class names for contributor documentation.

In reviews, read as a computational materials scientist using CALM for
the first time. Flag sentences that require knowledge of software
architecture, as well as scientific terms whose meaning depends on how
CALM defines them.

## What a reader should be able to do

Starting from Home, a new reader should be able to build an unrelaxed
interface, read the result, and tell which decisions they made and what
CALM computed. A returning reader should be able to find a particular
recipe, definition, API signature or failure explanation without reading
the tutorial again.

| Section | Owns | Leaves to other sections |
| --- | --- | --- |
| Home | The modeling problem, scope, one conceptual schematic and clear entry points | Worked materials, API inventory, detailed derivations |
| Getting started | A runnable sequence, checkpoints and first interpretation | Optional settings and derivations |
| User guide | Decisions and recipes: choose, build, inspect, recover | Full theory and exhaustive signatures |
| Theory | Assumptions, conventions, derivations and limits | Repeated setup code and parameter catalogs |
| Reference | Exact signatures, units, defaults, exceptions and supported scope | Duplicated walkthroughs |

Give each answer one primary home. Repeat a one-line definition only where
it is needed in context; link to the explanation. Preserve existing URLs
and anchors where possible. Prefer local navigation and cross-link changes
to a wholesale reorganization of `mkdocs.yml`.

## Revision sequence

### D01. Map the reader journeys and page ownership
**Owner:** documentation lead. **Review:** computational materials scientist new to CALM.
**Depends on:** current docs branch.

- [x] Walk three routes in the built site: build a first interface, adjust
  an existing candidate, and diagnose a failed or empty search. Record
  each route’s starting page, decision points and dead ends.
- [x] Mark the primary page for each repeated topic (surface selection,
  mismatch vs partition, registry, and energy references). Identify
  paragraphs to retain, link or retire before rewriting them.
- [x] Make only the navigation and cross-link changes needed to expose
  those routes. Keep the worked LiF/Li₂O example off Home.

**Done when:** a reviewer can find the first result, the strain decision
and the relevant failure help from Home without using search, and existing
inbound anchors work or have an explicit replacement.

#### Route audit and editorial decisions

On the strict build at `d1c16b6`, Home → Installation → Build your first
interface → Inspect the result reached the POSCAR and reloaded model.
Home → User guide → Build and refine reached the choice of strain sharing
and translation through Materials, with no onward explanation. Home →
Reference → Geometry troubleshooting grouped all empty searches together.
The search guide had the counts and exception, but the lesson’s progress
link bypassed them. Home now points directly to construction, search
limits and geometry help. No headings or URLs changed.

| Primary answer | Keep here | Link or trim elsewhere |
| --- | --- | --- |
| Surfaces → Generate and select | Signed face, shift and thickness decision | Keep only the chosen planes in lesson 1, derive planes in Surface models |
| Searches → Search an ordered surface pair | Mismatch limit on the unstrained pair | Link from construction, reserve deformation and endpoints for Build and refine |
| Strain and registry → Registry coordinates | Fractional translation and periodicity | Keep one build setting in the lesson and link from the guide |
| Interfacial energies → Choose a reference state | Physical comparison, sign and multiplicity | Keep reference selection in Relax and evaluate, omit energy recipes from lesson 1 |

Checked the article links and target IDs on those six built pages.
`python -m mkdocs build --strict`, Ruff and the entry and information
architecture contracts passed (22 tests).

### D02. Finish the first tutorial at a result the reader can inspect
**Owner:** documentation lead. **Review:** API/test reviewer and a computational materials scientist new to CALM. **Depends on:** D01.

- [x] Revise `docs/learn/first-interface.md` and its numbered example
  together. Use explicit checkpoints: input structures → signed surfaces
  and selected faces → completed search → chosen candidate → unrelaxed
  periodic structure.
- [x] After each checkpoint, state what to inspect and why: sidedness,
  admitted vs retained counts, paired supercells and mismatch, then
  actual atom count, cell, and two contact gaps.
- [x] Give one obvious path each to compare candidates, save/export, and
  diagnose an empty or incomplete search. Keep relaxation and optional
  calculators out of the first lesson.

**Done when:** a clean run from a fresh directory using only supported
imports produces the documented structure and the outputs named in the
text. Check discrete geometry and invariant quantities; do not promise
identical floating-point-derived IDs across environments.

Fresh-directory script and rendered notebook cells gave 60/60 admitted
and retained, indices 5 and 4, maximum mismatch 0.01916, 88 atoms,
42.49 Å² and cell lengths 6.5186, 6.5186, 17.2691 Å. After first-reader
and regression review, included the inspections in the excerpts and
measured all 12 plane compositions and both 1.5 Å gaps in the POSCAR.
One duplicate-boundary test initially targeted a superseded excerpt
boundary. Retargeted it to the current first statement. Learn, preparation
and first execution checks passed (22), as did strict build and Ruff.
The initial broader selection skipped the opt-in EMT run, covered in D07.

### D03. Put decisions and recovery in the user guide
**Owner:** documentation lead. **Review:** science and API reviewers.
**Depends on:** D01; use D02's outputs when ready.

- [x] Refine the surface, search, build, and project guides around the
  reader’s decision. Explain what changes when varying orientation,
  termination, thickness, index bound, strain partition, registry or gap.
- [x] Add concise outcome/action guidance for: completed with zero
  admitted, admitted but zero retained, incomplete enumeration, and a
  relaxation that stopped before convergence. Keep reported payloads
  distinct from computed inferences.
- [x] Verify how a user can save and reopen the same selected candidate
  and verify exported files. Link to exact reference sections instead of
  repeating signatures.

**Done when:** each recovery route names the public status or exception,
the field to inspect, and a reasonable next action. Example evidence
distinguishes a scientific limit from a software or resource failure.

Reopened lesson 1 in a new process. The guide’s occurrence, checksum,
atom permutation and build checks passed. The unequal-gap variant kept
the same occurrence for the selected 88-atom and off-front rank-2
204-atom matches. Reproduced completed 0/0 and 60/0, and an intentionally
excessive strain bound raised `IncompleteSearchError` with no numeric
entry bounds. A one-step Cu/Ni EMT run gave `nonconverged` and
`maximum_steps_reached`, terminal geometry only. Review separated zero
and ambiguous face selection and removed an unsupported force trend.
Entry, use, reference and scientific reporting tests passed (33), along
with Ruff, route checks and strict build.

### D04. Rebuild the theory in three small passes
**Owner:** theory writer. **Review:** independent crystallography and
mechanics reviewer. **Depends on:** D01. Check off each pass separately.

- [x] **D04a | Cut and repeat.** In the overview, surface and supercell
  pages, proceed from signed planes and terminations to primitive
  translations and integer supercells. Explain that perpendicular
  closure and finite slab construction are different geometric
  questions, without advertising the experimental finite-cut branch as
  public behavior.
- [x] **D04b | Correspondence and strain.** Start with a one-direction
  length example, then a 2D shear example, then the general metric.
  Separate rotation/gauge, mismatch, and A/B deformation. Define the
  matrix convention and each symbol before using it; check the two
  endpoints of the strain-partition parameter and one skew case.
- [x] **D04c | Registry and energy.** First explain in-plane periodic
  translation and the two ordered contacts. Then introduce what total
  energy with consistent references does and does not identify. Avoid
  implying a geometric rank predicts adhesion, stability or equilibrium
  termination.

**D04a verification.** Independent crystallography review and direct
ASE/CALM checks agree on the two-step normal repeat, both oxide shifts,
primitive areas and 6.1251/8.1440 Å occupied spans. Clarified the
determinant-one exception. Theory, attribution, navigation and entry
contracts passed (25) and the strict build passed.

**D04b verification.** Independent mechanics review confirmed the 2 × 3 Å shear
(±0.32745). Defined the rectangular basis and integer maps explicitly.
A regression check reconstructs both slab strains by singular values at
α = 0, ½, 1 for the 5∶4 square and exact 8∶6 skew pair (+0.08877,
−0.11500 mismatch). All 25 focused tests, Ruff and strict build passed.

**D04c verification.** Independent review confirmed opposite relative shifts at
the two contacts and energy signs and normalization. Clarified that the
multiplicity counts contacts in the repeat, including for bulk subtraction.
All 25 focused checks, two executable derivation and chapter checks
and strict build passed. No GRACE calculation was requested or run.

**Done when:** each page can be read concept → assumptions → equation →
worked check → interpretation → limits. The independent reviewer can
recover units, sign conventions and the physical meaning without
consulting implementation code. Keep LiF/Li₂O as the shared worked thread.

### D05. Replace the hardest-to-read figures
**Owner:** scientific visualization reviewer/author. **Review:** science
and first-time reader. **Depends on:** the relevant D04 pass.

- [x] Start with three figures: cut and site selection; paired supercells
  and strain sharing; the two distinct contacts across a periodic
  repeat. Sketch the visual inference first, then select data and layout.
- [x] Use side-by-side views at the same scale for discrete comparisons.
  Keep a lightweight lattice, heavier selected cell outlines and
  distinct marker/line styles for the two materials. Use actual
  structures or data generated through CALM/ASE when geometry matters;
  mark idealized diagrams as such. Keep source and render commands.
- [x] Test each figure without its caption: a reader should be able to
  tell what changed and what stayed fixed. Use the caption for units,
  definitions, and scope. Check legibility in the actual page, on a
  narrow viewport, and in print; supply meaningful alt text.
- [x] Retain manual controls only where changing a coordinate makes the
  result easier to interpret, such as the registry landscape. Do not
  reintroduce autoplay.

**Done when:** reviewers can infer the intended relationship from the
figure, the geometry is independently checked, and the core explanation
still works without JavaScript or color discrimination.

The cut moves one plane on a common nine-plane projection. Five
LiF cells and four oxide cells keep their pairing as strain is shared.
Two equal-gap windows expose O and Li. All three are static CALM/ASE
projections or plots. First-reader and science reviews used caption-free
Chrome renders. Corrected a two-pixel strain-axis scale discrepancy and
labeled the dimensionless strains. Inspected 1440 and 375 px viewports
and Chrome print pages with external requests blocked for figure layout.
The tutorial and theory generators in `engineering/documentation/figures`
passed `--check` (3 and 18 assets). Figure and site integrity tests
passed (37), including actual SVG path and plane checks. Ruff and strict
build passed. Remaining manual controls inspect different states.

### D06. Add one complementary worked example and finish the reference
**Owner:** examples author and API reference owner. **Review:** science
and API/test reviewers. **Depends on:** D02–D04; do not block D02 on it.

- [x] Use one existing, reproducible case to teach a decision that
  LiF/Li₂O does not. First choice: the Mg/ZnO comparison recipe for
  non-square surface-cell choices and the trade-off among search limits.
  Verify the actual geometry and outputs before promotion; if another
  existing recipe isolates the decision better, record why. Keep the
  three numbered lessons in pedagogical order and new recipes
  independently runnable.
- [x] Check regenerated API pages against the supported public export
  inventory: signatures, units, defaults, return types and exceptions.
  Correct generated content at its source. Cover settings objects vs
  keyword controls, round-trip/export, and what cutoff and Pareto scope
  apply to which population.
- [x] Keep unsupported or deferred features out of the supported-path
  examples, including experimental Project storage and automatic
  molecule-preserving cleavage.

**Done when:** the second example teaches a different choice without
requiring external calculators, the published code runs in a clean
directory, and every top-level public symbol is accounted for without
listing internal aliases as public APIs.

Ran `python -m examples.recipes.diagnose_search_bounds --work-dir fresh`
from an empty directory with the checkout on `PYTHONPATH`. The 60° nets
give log mismatch 0.01270. Two tied 12-atom choices survive at 0.035.
Index eight adds two 84-atom pairs with no reduction in mismatch. The
80-atom bound excludes those. Independent science review checked the
geometry and terminology. API review led to parsing generated signatures
against live parameter names and checking project defaults. Repaired
three settings tests that selected no rows. Regenerated four pages from
the manifest. The consistency checker verified 54 imports (53 names in
`calm.__all__` plus version metadata) and 18 project operations.
The site heading check initially counted a code comment as a heading.
Moved the prerequisite to prose. All 35 focused tests and two API
architecture tests, strict build and Ruff passed. AST comparison confirmed
only class docstrings changed in the two scientific modules.

### D07. Verify the built manual and close the pass
**Owner:** integration lead. **Review:** independent documentation
reader and regression reviewer. **Depends on:** D01–D06.

- [x] Run the documentation contract tests, strict MkDocs build and
  headless browser harness. Execute all numbered lessons and any
  promoted recipe from fresh directories; record which optional
  calculator paths were and were not exercised.
- [x] Repeat the three D01 journeys on the built site as a computational
  materials scientist new to CALM. Inspect the
  affected figures at actual display size. Check cross-links, generated
  signatures, MathJax rendering, and keyboard interaction.
- [x] Record branch/commit, commands, pass/fail/skip counts, and remaining
  limitations. Do not equate documentation checks with release readiness.

#### Verification record

Checked the manual on `docs/revision-roadmap` at `9dae8ee` against the
starting documentation at `d1c16b6`. The closing commit only records
evidence. D01–D03 are `d7640c0`, `5243f84`, `e4a24a8`. D04a–c are
`e9f8d89`, `313907e`, `25464d9`. D05 and D06 are `7e727ba` and `9dae8ee`.

On this Mac, `calm-science` supplied Python 3.12.16, ASE 3.30.0, NumPy
2.5.5, spglib 2.8.0, SQLAlchemy 2.1.10 and MkDocs 1.6.1. Reproduce
from the checkout root in that environment with an unused site directory.

```bash
export PYTHONPATH="$PWD" SPGLIB_OLD_ERROR_HANDLING=False
CALM_RUN_CALCULATOR_TUTORIAL=1 MPLBACKEND=Agg python -m pytest -q \
  tests/repository/test_documentation*.py tests/repository/test_packaging_docs_consistency.py \
  tests/examples/test_greenfield_tutorials.py tests/examples/test_workflow_recipes.py \
  tests/architecture/test_public_api_consistency.py
python engineering/qualification/check_public_api_consistency.py
python -m ruff check $(git diff --name-only d1c16b6..HEAD -- '*.py')
git diff --check d1c16b6..HEAD
site_dir=$(mktemp -d)
python -m mkdocs build --strict -d "$site_dir"
python -m engineering.documentation.check_browser "$site_dir" \
  --chrome "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
recipe_dir=$(mktemp -d)
(cd "$recipe_dir" && python -m examples.recipes.diagnose_search_bounds --work-dir fresh)
```

- **181 passed, 0 failed, 0 skipped** in 39.42 s. The lesson tests ran
  the scripts in temporary directories. Lesson 1 reproduced the 88-atom
  periodic model. Lesson 2 shortlisted three of four Pareto matches and
  produced identical scientific exports with and without the optional
  plot. Lesson 3 ran Cu/Ni with ASE EMT, including relaxation and the
  relaxed-slab references, giving 2.0207 J/m² for the demonstration.
  The separate fresh Mg/ZnO run reproduced all six cases.
- **Strict build and Chrome 159 passed** on 32 pages, 181 code blocks,
  570 MathJax expressions, 12 interactive figures and 147 frames. The
  harness compares displayed code with source. Executable checks are
  separate. API consistency, generated snapshots, signature checks, Ruff
  and whitespace checks passed. Comparing the two strict builds found
  all 346 original article IDs and resolved all 675 local article links.
- **Reader and regression reviews passed.** From Home, followed installation
  through the result and file checks, reached the exact rebuild and strain
  endpoints, and followed empty-search guidance to the exception fields.
  Chrome key events (Home, arrows, Tab and End) updated the registry,
  strain comparison and linked energy readouts. Desktop, narrow and print
  figure inspections are recorded under D05. No autoplay was added.
- **Limits.** GRACE, CHGNet, MACE and LAMMPS were not run. The energy
  landscape uses the recorded GRACE data. No provider or release
  qualification, publication or integration was performed.

## Working rule

Take one checklist item at a time. Edit, review independently for the
relevant risk, fix findings, rerun the appropriate checks, and commit
before moving on. Start with D01 and D02: repairing the first path will
make the science and illustration gaps easier to judge. Avoid expanding
the software scope, redrawing every figure, or adding an example merely
for another chemistry.
