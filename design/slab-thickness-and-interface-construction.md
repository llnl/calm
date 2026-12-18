# Slab thickness and periodic bicrystal construction

**ST01–ST08 implemented** on `develop/v1.1` from baseline `be3132868637adcdf757f1fa1e18e5bf8d67cff2`.
ST07 changes the default padding for new surfaces
and exposes construction evidence. Existing snapshots keep their recorded
geometry. Release decisions remain open.

## Scientific requirement

Changing the thickness of a model for a convergence study should add bulk
material in its interior while preserving **both interfaces**. Check the
contact inside the cell (A top with B bottom) and the contact across the cell
boundary (B top with A bottom). Equal gaps and identical face labels alone
cannot establish equal atomic arrangements.

Require a right-handed final cell with **c** perpendicular to **a** and **b**.
The in-plane vectors may be oblique. Track separately whether a vector normal
to the surface is a translation of the undeformed bulk, whether only the
boundary of a finite cut was changed, or whether the atoms were sheared.
The current finite-cut construction preserves the selected atomic positions.
It cannot certify bulk periodicity from the shape of the returned cell.

## Evidence before ST03

The unrelaxed Cu(111)/Ni(111) comparison used the tutorial bulks, three Ni
stacking steps and a 2.4 Å gap at each contact. All four builds had the same
integer maps, rotations and strain partition. Translating Ni aligned the first contact.
Coordinates below are fractional B minus A in the common surface basis,
modulo integer translations. Each outer plane in this control has one site.

| Cu steps | Cu atom span (Å) | First contact | Boundary contact |
| ---: | ---: | --- | --- |
| 3 | 4.168469 | (⅓, ⅓) | (−⅓, −⅓) |
| 4 | 6.252703 | (⅓, ⅓) | (0, 0) |
| 6 | 10.421172 | (⅓, ⅓) | (−⅓, −⅓) |
| 7 | 12.505407 | (⅓, ⅓) | (0, 0) |

To reproduce, use `vacuum=0` and search with `max_supercell_index=1`,
`max_principal_strain=0.05`, `max_atoms=30` and
`surface_symmetry_mode="identity_only"`. Build the best match at
`alpha=0.5` with zero translation. Measure the first offset \(D\) from the
outermost sites. Rebuild with translation \(((1/3,1/3)-D)\bmod 1\).
The table rounds the measured offsets within \(2\times10^{-8}\) in
fractional coordinates to allow for registry quantization. In a general
multi-site surface compare the entire decorated motif.

The three- and four-step Cu slabs have the same ordered termination digest.
Each full surface snapshot has its own identity. In a thickness series started
at four steps, the next compatible count is seven. Rounding to six would
switch the boundary contact. This result follows independently from the ABC
sequence of FCC (111) planes. One step advances the lateral stacking by a
third of a lattice translation in each fractional coordinate, up to sign.

Other measured controls using `calm.generate_surfaces(..., vacuum=0)` expose
three different sizing problems.

* A 4.168 Å minimum returns three steps for Cu(111) and four for Ni(111).
  At three steps their spans are 4.168469 and 4.064546 Å. Resolve each
  material and orientation independently.
* At three steps Li₂O(111) has three registered cuts. The O/Li and Li/O
  top/bottom pairs span 7.388755 Å. Li/Li spans 6.717050 Å. A 7 Å request
  currently returns four steps for all three. The first two already met the
  minimum at three. A common count can hide a change of stacking phase.
* Cu(210) closes after ten primitive steps. Ten span 7.264985 Å and twenty
  span 15.337190 Å. The current 7.5 Å request reaches the ten-step limit.
  An exact normal repeat can be too costly even for a cubic crystal.

The version-1 [width estimate](../calm/slab/oriented/_thickness.py) starts at
`ceil((target − tolerance) / d_hkl) + 1` using the conventional cell.
[Surface generation](../calm/slab/surface.py) previously incremented one count
until **all** cuts passed. The estimate can skip valid sizes for a multi-plane
motif. It also conflates conventional plane spacing and primitive stacking
height for some centered lattices. The [termination code](../calm/slab/oriented/terminations.py)
already measures a one-step normal period, lateral translation and stacking
order. Reuse that evidence.

## Proposed sizing rules

| Request | Resolution | Incompatible request |
| --- | --- | --- |
| Explicit `layers=N` | Keep exactly N primitive stacking steps, including the complete motif in each step. Report the number of atomic planes separately. | If exact bulk closure is required, show the nearest compatible counts, spans and atom counts. Never silently round, strain or replace the selected cut. |
| New minimum `thickness` in Å | Find the smallest admissible count for each registered cut. Prefer an exact normal bulk repeat for a new study. Report the actual span and overshoot before matching. | Enforce the approved maximum span, step and atom limits. Report the limiting constraint and the next possible count. Preserve evidence for every cut. |
| Growth from an existing model | Lock the signed orientation, cut, decorated stacking phase, in-plane maps, deformation and both contacts. Grow each side independently by complete compatible periods. | If any invariant changes, flag a different model. Do not pool it into a convergence series. |

An explicit finite slab can be physically meaningful even when its bulk
continuation would need a lateral shift. Preserve that distinction in results.
Increasing the count changes the exact structure ID and total composition.
For a comparable series require the same boundary motifs, the expected
integer addition of the bulk formula per surface cell, and no changed
termination excess. Require one common origin for comparing both faces.

### Discrete calculation

1. Use the existing primitive basis and transported signed Miller covector.
   Write one stacking translation as \(d\hat n+A_\parallel u\), with
   \(d>0\) in Å and fractional \(u\) in the primitive surface basis.
   Seek the least positive integer \(q\) with \(qu\in\mathbb Z^2\).
   Subtract the integer in-plane translation and verify the remaining
   Cartesian vector is normal. Verify that the species-labelled motif and
   any supported site or declared group mapping repeat. Extend the period
   if the decoration requires it. Use the verified full period for growth.
2. Distinguish an exact lattice certificate, a numerical near coincidence
   and an exhausted search. For cubic conventional cells, a translation
   along the reduced Miller direction provides a constructive upper bound.
   Check smaller translations admitted by the primitive lattice. Require
   a metric check in the actual standardized cell. A nearly cubic metric
   or a fractional residual below tolerance alone cannot certify exactness.
   With a general metric there may be no finite exact period.
3. For one fixed half-open cut, measure the one-step atom span \(w_1\)
   from actual projected site heights. Complete steps give
   \(w(N)=w_1+(N-1)d\). The bulk repeat height is \(Nd\).
   Exclude both contact gaps and all vacuum from the target. With span
   tolerance \(\epsilon\), the lower bound is
   \(N_{min}=1+\max(0,\lceil(T-\epsilon-w_1)/d\rceil)\).
4. For a new exactly closing model take the first multiple of \(q\) at
   least \(N_{min}\). For growth from \(N_0\), take the first
   \(N_0+kq\), \(k\geq0\), satisfying the bound. An anchor in a different
   stacking phase stays in that phase. Recheck the selected geometry, the
   previous admissible count, both face motifs and the actual span. A single plane
   has zero atom span and still needs a positive cell height.
5. Enforce limits before allocating atoms. Count atoms again after applying
   the selected in-plane supercells. If a cap rules out a selected candidate,
   report that result without silently substituting another match.

## Implementation sequence

Each item is a separate review and local test checkpoint. Start with the
existing public entry points and keep the historical fixtures intact.

1. **ST01 — Establish independent controls.** Turn the Cu/Ni and Li₂O cases
   above into executable tests. Check FCC and BCC conventional versus
   primitive inputs, signed and noncoprime indices, multiple species,
   cut translations, one plane, tolerance boundaries and cap exhaustion.
   Compare fixed maps and site images, including a deliberate one-step
   phase error. Preserve the current behavior as baseline evidence.
2. **ST02 — Certify the normal repeat.** Extend the existing
   [primitive basis](../calm/slab/oriented/_primitive.py) and
   [stacking order](../calm/slab/oriented/termination_identity.py) evidence.
   Cross-check minimality with independent small integer enumeration.
   Require Cu(100), Cu(111) and Cu(210) orders of 2, 3 and 10. Keep the
   96-step classification bound separate from the size budget. Exhaustion
   establishes only that classification failed within the bound.
3. **ST03 — Resolve size and cut together.** Implement one private planner
   shared by the supported surface path and relevant internal callers.
   Reuse the one-step analysis across cuts. Compute admissible counts
   arithmetically and group builds by distinct count. Materialize and
   verify the chosen images before replacing any boundary. Test the
   current 10-step target cap and 0.0001 Å span tolerance explicitly.
   A 7 Å Li₂O(111) request under exact closure gives three steps on shifts
   0 and 2 and six on shift 1. The latter spans 14.777510 Å. Flag the
   overshoot and reject it if outside the user's upper bound. Measure build counts,
   elapsed time and peak memory against the current retry loop. Gate changes
   to public defaults and collection behavior on the decisions below.
4. **ST04 — Verify both contacts at construction.** Transport the original
   build maps and translation into the new basis. An identical numerical
   translation in a different origin can select a different registry.
   Compare ordered, species-resolved surface and subsurface sites in one
   matched frame modulo in-plane lattice translations. Verify 3→6 and
   4→7 preserve both contacts, and 3→4 changes one. Vary B independently,
   test unequal gaps and reverse the ordered pair. Keep matching and
   registry optimization separate from fixed-geometry comparisons.
5. **ST05 — Qualify an explicit low-symmetry approximation.** For a
   classified cut lacking a practical exact repeat, minimize the residual
   in-plane vector \(r\) of the chosen bulk repeat using integer translations.
   Reuse [the shear implementation](../calm/slab/oriented/builder.py).
   In the slab frame with normal height \(H\), apply
   \(F_c=I-r\otimes\hat n/H\) to the lattice and selected atomic images
   before any padding. Require \(\det F_c=1\), unchanged in-plane vectors,
   normal **c**, and verified site and cut correspondence. Report
   \(\|r\|/H\) and principal logarithmic strains separately from matching
   strain. Require explicit consent and an approved limit. Freeze the
   derivative lattice and deformation for a series. Re-optimizing shear
   with thickness changes the reference material. Verify the derivative
   repeat, both faces and declared bond images after deformation. Keep
   unclassified cuts blocked pending a separate scientific decision.
6. **ST06 — Verify deformation and energy together.** Exercise nonzero
   construction shear through public construction and evaluation. In one
   Cartesian frame compose each side's construction, matching and any
   homogeneous relaxation maps in physical order,
   \(F_{total}=F_{relax}F_{match}F_c\). Verify the total map
   against transformed sites and conventional strained-bulk references.
   For adhesion, separate the actual target blocks and relax them under the
   declared reference convention. Test analytic position- and cell-sensitive
   energies, correct composition, area and contact count. Division by
   \(2A\) gives a two-contact average, with no assumption of equivalent
   contacts. Check convergence only among comparable models.
7. **ST07 — Simplify spacing and verify replay.** Keep `build(gap=...)`
   for both initial contacts, with `periodic_gap` as the explicit asymmetric
   override. Keep `reference_vacuum` independent at 10 Å per side by
   default. Test 2.4 Å at both contacts and 16 Å between reference images
   for 8 Å per side. Default to zero added slab padding. Keep padding for
   isolated export independent. Verify candidate maps, registry trials,
   snapshot IDs, exact reopen and POSCAR
   site order. Include the sizing rule, achieved span, cut, phase, closure
   evidence and any physical deformation in scientific provenance before
   exposing new behavior. Reject incompatible reuse.
8. **ST08 — Qualify and document.** Run the seven-crystal-system matrix,
   matching fixtures, molecular cut checks, ASE EMT workflow, project
   replay, all three tutorials, Ruff and strict MkDocs. Include worked
   examples of a thickness series and a rejected request in the local docs.
   Report changes in atom count, candidate retention, runtime and memory.
   Review scientific correctness and efficiency before each implementation
   commit. No release action is part of this plan.

## Decisions for the owner before public behavior changes

* **Sizing.** The approved thickness preview reports both policies per cut
  and the current shared generation count. Explicit counts remain hard.
  Choosing a policy for automatic construction and configuring its size
  limits are separate follow-up work.
* **Approximation (approved for ST05).** Shear requires an explicit request
  and a caller-supplied dimensionless upper bound on \(\|r\|/H\). Report
  principal logarithmic strains separately. Require a classified cut and
  an explicit size budget that excludes the next exact repeat. Stop on
  missing evidence or excessive shear. There is no automatic fallback.
* **Spacing and evidence (approved for ST07).** Omit `vacuum` for no
  added slab padding. Retain explicit `vacuum` for isolated slabs. Show
  derived construction evidence in `Surface.generation["construction"]`
  and optional POSCAR metadata. Preserve recorded IDs and cells.
* **Thickness series.** Public anchoring, exact-closure requests and
  handling changed identities for future sizing rules remain open.
  No implicit migration or reclassification.

## Thickness workflow after ST08

- [x] **Preview sizes.** The approved
  [`calm.preview_thickness`](../docs/use/surfaces.md#preview-thickness-before-building)
  returns detached rows in registered order. Each compares the finite
  minimum, the first whole parent repeat meeting the target and the shared
  count required by generation. The ten-step limit governs automatic
  generation. Larger counts are projections only. No changes to surface
  selection, construction defaults, scientific IDs or storage were required.
  - On `dfcda1e`, 154 baseline checks passed. Cu(111) at 8 Å gave five
    steps. The preview additionally reports six for exact closure.
    Li₂O(111) at 7 Å gives minima 3/4/3, exact counts 3/6/3 and a shared
    count of four. At 5.7 Å every minimum is three, while the conventional
    estimate still requires four. For Cu(210) at 7.5 Å, the preview
    reports 11 and 20 steps even though generation rejects the request.
  - [Build-count checks](../tests/slab/test_cut_sizing.py) observed one
    classification block per ordinary or oversized request. At 9.0251 Å
    Cu(100) also needed a six-step block for the rounding tie. Its measured
    span fell just below the tolerance and the preview correctly gave seven.
    The exact repeat order is never an allocation bound.
  - [Regression controls](../tests/slab/test_thickness_preview.py) cover
    signed and noncoprime indices, site extrema, detached results, closure,
    classification, limits and numerical precision. Science and quality
    review prompted the extreme-target guard and controls where the shared
    count alone exceeds the cap. Architecture review checked that ordinary
    generation and the preview share verified image construction.
  - A disposable comparison used Cu, Ni, LiF and Li₂O on (100), (111)
    and (210) at 0.0001, 5.7, 7.5, 9.0251 and 14 Å. Explicit builds for
    counts 1 through 10 verified the first admissible minimum and exact
    repeat against all 85 cut rows from 60 requests. All 51 successful
    generation requests (75 cuts) matched in shift, step and atom counts
    and within 2 × 10⁻⁸ Å in span. All nine predicted rejections occurred.
  - The first focused run caught a stale documentation export count
    (206 passed, one failed). Updating just the count gave 208 passes
    with the additional cap test. The first wider run caught a duplicated
    block construction path (931 passed, one failed). Sharing the block
    builder and span measurement preserved the provenance check. After
    the fix 48 targeted checks passed, then 933 tests passed in 70.72 s
    with no failures, errors or skips in a disposable source copy with
    ASE/EMT enabled. This covered slabs, symmetry, public workflows,
    architecture, matching, fixed contacts, energy, replay, regression,
    tutorials and affected documentation contracts. Ruff, the public API
    consistency checker and strict MkDocs passed. All nine surface guide
    examples ran and the selected six-step Li/Li build gave 18 atoms
    spanning 14.777510 Å.
- [ ] **Next, grow from an existing unrelaxed interface.** Preserve the
  chosen cuts, stacking phases, in-plane maps, deformation and both
  contacts. Follow with configurable sizing policies, then thickness
  series and energy convergence workflows.

## Implementation evidence

- [x] **ST01** added [40 crystallographic controls](../tests/slab/test_thickness_identity.py).
  The science and quality reviews prompted additional area, rotation,
  single-plane, shift, identity and explicit-count checks. Shared Cu and Ni
  cuts are prepared once per step count. The aligned boundary offsets for
  3→4→6→7 Cu steps follow the table above, including a changed second
  contact despite equal termination digests. Translation of the Li₂O input
  can renumber the shifts, so the test also compares actual motifs.
  In `calm-science` the baseline command below plus
  `tests/slab/test_{centered_miller_transforms,negative_miller_semantics,stacking_limit}.py`
  passed 223 tests. Adding the ST01 file passed 263 with zero failures or
  skips. Ruff passed on the new test file.
- [x] **ST02** added [37 normal-repeat controls](../tests/slab/test_normal_repeat.py).
  In the standardized primitive column basis \(A\), the shortest integer
  vector \(t\) along \((A^T A)^{-1}m\) for the reduced signed covector
  \(m\) gives \(q=m^Tt\). The calculation uses the exact values stored
  in the unrotated binary64 cell. A rounded cell can have an impractically
  large formal order. CALM never expands a motif to that order on the
  strength of this calculation. The bounded classifier still controls
  enumeration and identities. Its internal metadata distinguishes exact
  from near closure. Exhaustion still raises `StackingOrderExhausted`.
  - Independent FCC/BCC enumeration verified the signed Cartesian vector
    and minimum order, including Cu(100), (111) and (210) at 2, 3 and 10.
    Li₂O(111) has three steps and nine planes per full repeat for each cut.
    In a skew cell the same integer translation preserves a declared
    carbonate's relative images. As the science review emphasized, this
    assumes the declaration repeats on every primitive cell. Any additional
    periodicity in a decoration needs separate verification before growth.
  - A lateral step of ¼ + 2⁻³⁴ gives a near hit at four steps and a formal
    order of 2³⁴. The quality review prompted a check that the same search
    exhausts at four with a 10⁻¹² tolerance. A separate 128-step repeat
    exceeds the 96-step classification bound even for a one-step slab.
    ST03 should reuse one analysis across cuts and sizing attempts.
  - Adding the ST02 file to the ST01 selection passed 300 tests with zero
    failures or skips in `calm-science`. Nine public Cu, Ni and Li₂O cuts
    matched `b71a158` exactly in scientific IDs, ordered termination
    identities, species, cells and positions. Ruff passed on changed Python.
  - The broader slab, symmetry, interface, regression, selected project
    and material, public API, examples (including ASE/EMT), architecture
    and repository run passed 1,615 tests with zero failures or skips.
    The final inventory added only the tighter-tolerance case above,
    which passed in the focused run.
- [x] **ST03** added [cut planning and image controls](../tests/slab/test_cut_sizing.py).
  The public path keeps the version-1 conventional count floor, a common
  count across shifts, the 10-step width cap and the 0.0001 Å tolerance.
  Explicit counts remain hard. The private planner measures the actual
  one-step site heights at each cut. Each distinct count shares a periodic
  block. The final span decides ties at the builder's fractional rounding
  precision. At 9.0251 Å on Cu(100), the measured six-step span falls
  about 4 × 10⁻¹² Å short after tolerance, so seven steps are required.
  - The private exact-closure policy resolves 7 Å Li₂O(111) to 3, 6, 3
    steps in shift order. The middle cut spans 14.777510 Å and overshoots by
    7.777510 Å. A 10 Å upper bound rejects the collection before allocating
    a repeated block. The supported call still returns 4, 4, 4. Exposing
    different counts or new limits remains an owner decision.
  - Science and quality reviews prompted checks of ordered images before
    boundary replacement, upper-limit ties, independent mutable outputs
    and near-boundary wrapping. The internal `Slab` path also uses the
    planner, measures its own largest-gap cut when padded and preserves
    selected normal images during final wrapping. With 10⁻⁷ Å per side on
    two Cu(111) steps, the returned atom span now agrees with the 2.084234 Å
    recorded width. Previously the final wrap left a 2 × 10⁻⁷ Å atom span.
  - All 118 initial controls passed before and after changing the surface
    path. The final ST02 selection plus `tests/slab/test_cut_sizing.py`
    passed 322 tests including 22 new cases. The broader slab, interface,
    symmetry, regression, identity, selected project and material, public,
    examples (including ASE/EMT) and architecture selection passed 1,414
    tests. Both runs had zero failures and skips. Ruff passed on changed
    Python files.
  - Compared 96 public requests with `0b7f0d0` across Cu(100), Cu(210),
    Ni(−2,−2,−2), W(110), LiF(100) and Li₂O(111), (−1,−1,−1), (100).
    Targets were 0.0001, 0.5, 4.168, 7, 9.0251 and 12 Å with 0 or 5 Å
    padding per side. The 152 returned surfaces agreed exactly in count,
    shift, scientific ID, span and positions. Both rejected the same four
    Cu(210) requests at the ten-step limit.
- [x] **ST04** added a [private thickness comparison](../calm/interface/building/_contacts.py)
  and [fixed-contact regressions](../tests/unit/interface/test_fixed_contacts.py).
  An unrelaxed public candidate build supplies the ordered materials,
  signed orientations, registered cuts, maps, rotations, strain and gaps.
  The comparison builds the supplied surfaces once without another match
  or registry search. It creates no new candidate or stored identity.
  - For each side, certify the unimodular map \(U\) satisfying
    \(Q B_{new} U=B_{old}\), with \(Q\) a proper change of slab frame.
    A common basis change \(W\) gives \(N_{new}=U N_{old} W\) and
    \(R_{new}=R_{old}Q\). If \(d_A,d_B\) are the old minus new
    Cartesian positions of corresponding sites at the first contact,
    transport \(Xq+d_B-d_A\) to the new common basis \(XW\).
    Use the same origin correction \(d_A\) at both contacts.
  - Compare species and each primitive site's images through all steps
    available in both slabs, working inward from each face. Check heights
    within 2 × 10⁻⁸ Å and lateral positions modulo the common cell within
    2 × 10⁻⁸ fractional units. For index \(k\), in-plane copies have
    fractional offsets in multiples of \(1/k\) by the integer adjugate
    formula. Comparing their distinct residues avoids all-pairs distances.
  - Cu(111)/Ni(111) at 2.4 and 3.1 Å preserves both contacts for 3→6
    and 4→7. For 4→7 Cu steps with Ni fixed at three steps and
    \(\alpha=0.37\), the transported translation changes from
    (0.23, 0.67) to (0.24785714, 0.75928571). A one-step change preserves
    the aligned first contact and changes the boundary. Growing from 3/3
    to 4/5 cancels the *relative* boundary offset change while both
    boundary motifs move in the shared frame. The comparison flags both.
  - Science review caught amplified rounding under a shear of the
    coordinate basis. Quantize once in the anchor frame and transport
    the integer grid exactly. Quality review caught a stale height
    counterexample. Measure both gaps from the returned ASE cell and
    coordinates and verify the final basis, periodicity and membership.
    The 3/4-index Li₂O/LiF control detects a single wrong subsurface
    species, depth, lateral displacement or duplicate image.
  - A separate check covered 108 (−2,−2,−2) Cu/Ni cases in both orders at
    \(\alpha=0,0.37,1\), with 2.4 and 1.7 Å gaps and a common unimodular
    basis change. Each side agreed with the analytical FCC stacking period.
    Six more Cu/Ni checks grew Cu from three steps by either one step or
    a full repeat on (100), (110) and (210), with periods 2, 2 and 10.
    Twelve Li₂O(111)/LiF(111) checks covered all three Li₂O cuts at
    three and four initial steps, adding one or three steps. Only growth
    by a full repeat preserved the boundary in these 18 checks.
  - The first wider run passed 1,434 tests and caught one missing entry
    in the matrix helper's caller list. Registering the new caller keeps
    the build kernel as the sole owner of the transform.
  - In `calm-science`, 117 focused tests passed. The wider rerun passed
    1,435 tests including 21 new contact tests, slab, symmetry, interface,
    regression, identity, selected project and material checks, public
    workflows, all three tutorials (ASE/EMT enabled) and architecture.
    Both final runs had zero failures and skips. Ruff passed on the four
    changed Python files.
- [x] **ST05** added a [private construction shear](../calm/slab/_shear.py)
  and [derivative repeat controls](../tests/slab/test_construction_shear.py).
  The caller selects one signed orientation, registered parent shift and
  starting count \(N\). The explicit size limit counts primitive steps.
  If \(q\lceil N/q\rceil\) fits, where \(q\) is the exact ST02 order,
  the shear request fails. The same cap applies to the entire series.
  - Certify the builder's integer choice in the original primitive metric.
    Orient the signs of \(a,b\) to make \(a,b,-a-b\) pairwise obtuse or
    perpendicular. For \(v=a,b,a+b\) check \(2|c\cdot v|\le v\cdot v\)
    using integer arithmetic. Every planar translation is a nonnegative
    integer combination of two signed neighbors with nonnegative dot
    product, so these inequalities exclude any shorter residual.
  - Apply the existing shear to the verified cut before padding. Check
    its determinant, lattice, positions and species. Record the full map,
    unpadded height, residual, \(\gamma=\|r\|/H\) and logarithmic strains
    \((-\operatorname{asinh}(\gamma/2),0,\operatorname{asinh}(\gamma/2))\).
    Grow by whole copies of the chosen derivative repeat. Keep the
    parent termination evidence and distinguish different derivative
    repeats at the same final count in interface prototype grouping.
  - On the synthetic skew carbonate with \(c_{xy}=-(5a+b)/16\), six
    steps give \(H=48\) Å. Adding \(2a\) leaves (1.06375, −2.325) Å.
    The measured shear was 0.05326652 with extreme strains ±0.02663011.
    A 0.03 limit rejected this case. At 0.055, doubling preserved both
    contacts with gaps of 2.4 and 3.1 Å. Refitting twelve steps would
    add \(4a+b\) and change the reference. These are test limits only.
  - Science and quality reviews prompted checks of source and output
    isolation, reversed normals, signed bond images with 0, 10⁻⁶ and
    5 Å padding, integer overflow, repeated provenance and growth without
    reclassification. The three carbonate cuts gave one, zero and two
    severed declared bonds per face. An initial interface probe exposed
    missing classification settings. Both paths now share those settings.
  - Compared 30 ordinary generation requests with `4add627` on Cu(111),
    Cu(210), Li₂O(111), Ni(−2,−2,−2) and LiF(100) at three or seven steps
    or a 4 Å target, with 0 or 5 Å padding. All 42 surfaces had identical
    scientific IDs, shifts, ASE cells, species and positions.
  - A mixed Cu/Ni(210) stress test used a three-step Cu derivative
    (shear cap 0.34, nine-step budget) and ten unsheared Ni steps.
    All 24 comparisons preserved both contacts at 2.4 and 1.7 Å for
    six or nine Cu steps, either signed normal, both material orders
    and strain partitions 0, 0.37 and 1. This tests geometry only.
  - In `calm-science` the pre-change selection passed 157 tests. After
    review, 259 focused tests passed. The wider selection passed 1,473
    tests, including all 38 in `tests/slab/test_construction_shear.py`,
    the ST04 regression areas and three tutorials with ASE/EMT enabled.
    All three runs had zero failures or skips. Ruff passed on the six
    changed Python files.
- [x] **ST06** bound [energy references](../calm/interface/energy/standalone.py)
  to the selected construction and terminal relaxation. The
  [FCC(210) controls](../tests/unit/interface/test_sheared_energy.py)
  use ST05's private preparation followed by public search, build,
  relaxation, reference evaluation and energy derivation.
  - Freeze a three-step Cu derivative, repeat it three times and pair it
    with seven Ni steps. The test budget is nine steps and the explicit
    shear limit is 0.4. The signed local shear components are −1/3 and
    +1/7. Rotate Ni by π in plane, use \(\alpha=0.37\) and start with
    gaps of 2.4 and 1.7 Å. For each side, the independent FCC step
    \(a[011]/2\) checks site advances. With \(Q\) mapping conventional
    axes into the shared frame, the bulk gradient is
    \(Q^T F_{relax} F_{match} F_c Q\). Check all four conventional sites,
    the cell and the 9/4 and 7/4 energy weights. Ionic displacements are
    separate from homogeneous cell changes.
  - For ST05's synthetic P1 carbonate, the residual has two lateral
    components. At 12 and six Li₂CO₃ units on the two sides the one-unit
    reference cells and sites match the same analytical shear. The
    numerator subtracts 18 conventional-cell energies, and the two
    contacts give 62 Å² in the denominator.
  - A spring calculator with position, species, area and height terms gave
    excesses of −0.42761715 and −0.33775451 eV/Å² before and after
    in-plane cell relaxation (14.30064586 → 15 Å²). For a separate
    fixed-cell relaxation, isolate the actual terminal blocks with 8 Å
    padding per side. Unrelaxed separation and relaxed adhesion gave
    0.05098030 and 0.04806687 eV/Å². Independent pair sums and the
    analytical spring minima reproduce the two-contact averages over
    \(2A\). Valid results were unchanged from `b0bfe4a`.
  - The baseline accepted a refitted nine-step Cu reference, changing
    the initial excess to −0.33713843 eV/Å². Check the selected maps even
    if the in-plane vectors agree. Reject substituted gradients or
    provenance, a different terminal state and inconsistent force or
    convergence evidence. Science and quality reviews prompted controls
    with both copies of a stale record in agreement and two distinct
    converged targets. Reuse the target geometry for both gradients
    without extra calculator calls.
  - For an ASE/EMT illustration, keep the seven Ni steps and grow Cu
    from three to six to nine steps. Verify both decorated contacts and
    compare the public build with the transported geometry at each count.
    The unrelaxed excess was 0.15142659, 0.15058629 and 0.15057799 eV/Å².
    Work of separation was 0.04646595, 0.04435047 and 0.04434879 eV/Å².
    These large test shears and one-sided thickness changes establish
    comparability only. No physical convergence criterion was chosen.
  - Compared 24 valid Cu/Ni(210) evaluations with `b0bfe4a` across both
    signs, both material orders, strain partitions 0, 0.37 and 1, and
    strained-bulk excess or unrelaxed separation. Interface identities,
    reference structure fingerprints, energy densities and call counts
    matched exactly. Each pair used two reference calculations, one
    target ASE copy during preparation and one during derivation. Neither
    derivation invoked the calculator.
  - In `calm-science`, 145 existing tests passed before implementation.
    On the same baseline the ten new cases passed five positive controls
    and failed all five rejection tests. After review, 204 focused tests
    passed. The wider ST05 selection including all ten ST06 cases and
    the three tutorials with ASE/EMT enabled passed 1,483 tests in
    138.79 s. Both final runs had zero failures or skips. Ruff passed on
    both changed Python files.

- [x] **ST07** separated [standalone slab padding](../docs/use/surfaces.md)
  from both contact gaps and the vacuum used for isolated energy references.
  - Omission now gives the same surface as explicit `vacuum=0`. A caller
    reproducing the previous default can specify `vacuum=10`. The source
    slab cell participates in scientific identity, so new default calls
    can change IDs even when the final bicrystal has the same geometry.
  - The [construction record](../calm/slab/surface.py) derives the sizing
    rule, achieved span, cut, parent phase, shortest normal translation
    and physical gradient from the bound material and slab snapshot.
    It adds no stored identity fields. [FCC checks](../tests/slab/test_zero_vacuum_surfaces.py)
    distinguish an orthogonal cell from exact parent closure. Four
    Cu(111) steps have phase one modulo three with either 0 or 8 Å padding.
  - [Replay controls](../tests/unit/project/test_spacing_replay.py) used
    an explicitly selected second Ni/Cu(111) occurrence. Both gaps
    measured 2.4 Å, or 2.4 and 1.7 Å with the override. Cleaving either
    the ordinary or padded build left 20 Å between reference images by
    default and 16 Å with `reference_vacuum=8`. Matched maps, rotations,
    registry trials and energies agreed across padding. Reuse required
    the exact saved calculation. POSCAR metadata preserved the two source
    cuts and the output-to-source atom permutation after species sorting.
  - With ASE/EMT and seed 17, nine Cu(210) steps grown from three and
    nine refitted steps against seven Ni steps gave initial energies of
    6.24211435 and 8.20512976 eV. On `c526f8a` both sampling declarations
    gave seed 900627332. New sheared searches include the construction
    map in sampling policy v3 and gave 591291116 and 1533660701.
    Padding the first derivative by 8 Å retained 591291116. Ordinary
    searches keep v2. These are reproducibility checks only.
  - The science and storage reviews prompted validation of historical
    declarations, counts, raw draws and reported states against saved
    scores. Substituted sources, occurrences, seeds, traces and table
    values now fail before publication or on read. Validation uses
    constant additional space and no calculator or geometry rebuild.
    A disposable pre-ST07 five-name project reopened read-only with its
    original 10 Å padding, IDs, v2 derivative traces and database checksum.
    Separate processes produced identical POSCARs, companions and trial
    rows for a new ordinary build and two distinct derivatives.
  - In `calm-science`, 140 existing checks passed on `c526f8a`. Running
    the two updated test files on that revision passed 16 existing cases
    and failed all eight new cases as expected. In a disposable copy of
    that revision with only ST07 changes, 262 focused tests passed with
    zero failures or skips. `python -m mkdocs build --strict` passed with
    upstream theme and plugin notices. The six surface guide examples ran
    in order, including reopening the saved inputs and reading the POSCAR.
    The wider run passed 1,856 tests in 190.08 s with no failures or
    skips. It covered slab and interface science, project storage and
    reuse, exports, public workflows, all three tutorials (ASE/EMT
    enabled), architecture and the affected documentation contracts.
    Ruff passed on all eight changed Python files.

- [x] **ST08** qualified the completed series and added two executable
  [surface guide examples](../docs/use/surfaces.md#grow-cu-without-changing-either-contact).
  The production code is unchanged from ST07.
  - The [crystal matrix](../tests/slab/test_interface_ready_crystal_system_matrix.py)
    exercised 21 orientations in seven systems, each with 0 and 6 Å padding.
    All 42 finite geometries gave the requested 2.4 Å at both contacts
    after in-plane doubling. The separate 2 and 4 Å control also passed.
  - Public generation and index-one self-matching succeeded on 12 of
    the 21 orientations. The remaining nine correctly stopped at the
    96-step classification limit. An independent primitive-coordinate
    sweep found a minimum fractional residual above 0.001 for each stop.
    These were tetragonal (101), orthorhombic (111), hexagonal (101),
    trigonal (111), monoclinic (100, 101) and triclinic (100, 010, 111).
    An additional triclinic (001) with lateral offset \((a+b)/4\) gave
    a 10 Å atom span and a 24.8 Å periodic cell with two 2.4 Å gaps.
    Every system therefore has a positive public control. None of these
    checks bypasses classification or implies every cut is supported.
  - Review prompted an exact check separate from the bounded search.
    For primitive rows \(P\) and reduced signed plane indices \(m\), check
    \(PP^Tt\) parallel to \(m\) in rational arithmetic on the stored floats.
    Coprime components of the reported translation \(t\) establish
    minimality. Its sign gives \(q=m^Tt>0\). A near return in the bounded
    search can precede this exact repeat.
  - The [guide checks](../tests/slab/test_thickness_identity.py) kept
    maps, rotations and the common in-plane cell fixed. Three, six and
    nine Cu(111) steps against three Ni steps gave 6, 9 and 12 atoms.
    B minus A offsets modulo one stayed (⅓,⅓) and (⅔,⅔) with 2.4 Å
    gaps. Cu(210) at 7.5 Å required 11 steps and failed the ten-step
    target cap. Explicit counts 10, 11 and 20 gave phases 0, 1 and 0.
  - In `calm-science` the initial selection passed 180 tests. With the
    expanded matrix and thickness checks, 244 focused tests passed,
    including the six surface families and nine pairs of the v1.0.0
    matching fixture, declared molecular cuts, sheared energies and
    [project replay](../tests/unit/project/test_spacing_replay.py).
    Science, performance and quality review led to extra checks for the
    common frame, closure flag and capped ranking.
  - In a disposable source copy excluding unrelated working edits,
    `python engineering/qualification/run_numbered_examples.py --passes 2`
    with a fresh `--work-root` passed all six executions. Each pass
    built 88 atoms from 60 matches, shortlisted three of 429 candidates
    in the second lesson and obtained 2.0207 J/m² in the ASE/EMT
    adhesion demonstration. All eight guide snippets ran in order.
    Reopening recovered four saved IDs and the exported slab had 16 Å
    between images. Ruff passed on both changed Python files and
    `python -m mkdocs build --strict` passed with upstream theme and
    plugin notices.
  - The wider run passed 1,884 tests in 198.10 s, including the 244
    focused cases, with zero failures, errors or skips. It repeated
    the ST07 selection with `CALM_RUN_CALCULATOR_TUTORIAL=1` and added
    the Use CALM documentation contract. The final matrix assertion
    comparing the closure flag to the independent order was verified
    in the focused rerun. This completes local qualification. Public
    series anchoring and exact-closure sizing remain owner decisions.

### ST08 matched public workflows

Compare the full thickness series from `be31328` to `c62a4c1` using
separate Git archives of `calm/`. Only the two revisions' Python sources
and bundled tutorial inputs participated. Both ran on Apple M1 Max,
macOS 27.3 arm64 in the science environment below. Each row used six
fresh processes per revision, alternating which revision ran first,
serially with hash seed zero and numerical thread limits of one.
Each process prepared the two ASE inputs before timing. The timed call
generated and selected the surfaces, searched including ranking and
built the best candidate at `alpha=0.5`, `translation=(0.2, 0.35)` and
`gap=2.4`. It excluded verification, export and project I/O.

All searches used index 5 and mismatch weight 0.5. Cu/Ni used strain
limit 0.05, 40 atoms and cap 25. The 14 Å target applied to both sides.
LiF/Li₂O used (100) with four steps each, LiF top shift 0 and O bottom
shift 1, strain limit 0.15, 1,000 atoms and cap 500. The capped control
used `surface_symmetry_mode="identity_only"` and cap 7. Zero means
explicit `vacuum=0`. Default means omission, changing from 10 to 0 Å
per side. Candidate counts below are identical before and after.

| Inputs | A + B slab atoms | Built atoms | Accepted correspondences | Admitted | Retained | Retained on front |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Cu/Ni(111), 3/3 | 3 + 3 | 6 | 126 | 2 | 2 | 2 |
| Cu/Ni(111), 9/3 | 9 + 3 | 12 | 126 | 2 | 2 | 2 |
| Cu/Ni(100), 14 Å | 9 + 9 | 18 | 84 | 1 | 1 | 1 |
| LiF/Li₂O | 8 + 12 | 88 | 108 | 4 | 4 | 2 |
| LiF/Li₂O, capped | 8 + 12 | 88 | 108 | 28 | 7 | 7 |

Across all six final warm samples per row and independent first-call
controls, admitted-population digests and ordered retained primitive
keys, ranks, maps, rotations, scores, cell mismatch, maximum strain,
Pareto membership and estimated atom counts matched. After performance
review, repeating the capped control with cap 500 on each revision
confirmed 28 retained, 12 on the front and exactly the same first seven.
The best build had the predicted atom count, ordered species, normal
**c** and both requested gaps. Explicit zero preserved exact IDs, cells
and positions. Changing the default changed IDs with maximum absolute
cell or position difference below 8 × 10⁻¹⁵ Å. Explicit `vacuum=10` on
ST07 recovered the old default IDs and coordinates for all three rows.

Values are medians ± median absolute deviation over processes. Warm
uses the mean of two subsequent calls per process. Peak RSS is the
whole process high-water mark after all three calls and before checking
outputs, using macOS `ru_maxrss` bytes divided by 2²⁰. Parentheses give
the change in the median, computed before rounding.

| Inputs and padding | First call (ms) | Warm call (ms) | Peak RSS (MiB) |
| --- | ---: | ---: | ---: |
| 3/3, zero | 728.44 ± 9.22 → 700.02 ± 6.72 (−28.42) | 186.10 ± 1.24 → 166.09 ± 0.58 (−20.01) | 98.70 ± 1.59 → 97.10 ± 0.47 (−1.59) |
| 3/3, default | 721.30 ± 7.14 → 718.29 ± 22.94 (−3.01) | 184.19 ± 0.36 → 165.77 ± 1.65 (−18.42) | 98.20 ± 0.95 → 98.03 ± 0.66 (−0.17) |
| 9/3, zero | 730.06 ± 4.97 → 710.36 ± 8.76 (−19.70) | 186.89 ± 0.66 → 166.93 ± 1.54 (−19.96) | 99.32 ± 0.96 → 97.64 ± 1.27 (−1.68) |
| 14 Å, zero | 910.18 ± 7.49 → 710.45 ± 12.57 (−199.73) | 377.35 ± 3.47 → 160.63 ± 1.03 (−216.72) | 97.52 ± 1.27 → 98.13 ± 1.39 (+0.61) |
| 14 Å, default | 908.64 ± 6.92 → 701.45 ± 7.42 (−207.18) | 369.26 ± 3.99 → 158.62 ± 0.62 (−210.63) | 98.32 ± 0.80 → 98.29 ± 0.94 (−0.03) |
| LiF/Li₂O, default | 850.39 ± 7.07 → 806.36 ± 10.44 (−44.03) | 313.51 ± 2.38 → 261.71 ± 2.44 (−51.80) | 98.46 ± 0.32 → 98.94 ± 1.05 (+0.48) |
| LiF/Li₂O, capped, zero | 888.74 ± 17.47 → 832.70 ± 5.70 (−56.04) | 334.24 ± 2.36 → 284.42 ± 1.76 (−49.82) | 100.57 ± 1.16 → 99.17 ± 0.74 (−1.40) |

Preparation accounted for most of the time saved. For 14 Å with explicit
zero, warm preparation fell from 335.84 ± 3.53 to 120.10 ± 1.02 ms,
search including ranking from 35.83 ± 0.20 to 35.46 ± 0.25 ms and build
from 5.22 ± 0.10 to 5.05 ± 0.10 ms. The other six preparation savings
ranged from 19.05 to 210.18 ms. Search changes ranged from −1.74 to
+0.40 ms and build from −0.43 to +0.09 ms. The measurements establish
no separate ranking speedup or consistent peak memory reduction. The
3/3 default first-call change is small relative to dispersion. These
workloads do not measure large searches, calculator time or HPC scaling.

### ST03 performance

Compared `0b7f0d0` with ST03 in separate source copies on Apple M1 Max,
macOS arm64, in the baseline science environment below. Each case used
five fresh processes per revision in alternating order, one first call
then three warm calls per process. The values are medians ± median absolute
deviation, with each process contributing its median warm call. The timed
region starts with an existing ASE input for `calm.generate_surfaces` and
includes material preparation. Vacuum was zero. OMP, OpenBLAS, MKL and
Accelerate thread limits were one and `PYTHONHASHSEED=0`. Peak RSS uses
macOS `ru_maxrss` divided by 2²⁰ for the whole process, including imports,
calls and output checks. Counts of `builder.build_oriented_slab` include
classification and were collected separately from timing.

| Case | Builds before → after | First call (ms) | Warm call (ms) | Peak RSS (MiB) |
| --- | ---: | ---: | ---: | ---: |
| Cu(111), 4.168 Å | 3 → 2 | 111.14 ± 1.93 → 102.30 ± 0.61 | 68.83 ± 0.43 → 58.86 ± 0.52 | 86.23 ± 1.41 → 86.66 ± 0.27 |
| Cu(100), 14 Å | 15 → 2 | 205.39 ± 1.34 → 103.85 ± 1.33 | 160.62 ± 1.09 → 59.42 ± 0.86 | 87.08 ± 1.02 → 87.80 ± 0.41 |
| Cu(210), 7.5 Å, cap rejection | 15 → 1 | 206.12 ± 1.48 → 99.16 ± 0.62 | 162.05 ± 1.28 → 55.37 ± 0.29 | 87.38 ± 0.53 → 86.89 ± 0.81 |
| Li₂O(111), 7 Å | 7 → 2 | 201.02 ± 1.14 → 152.37 ± 0.82 | 158.75 ± 0.40 → 108.23 ± 0.59 | 86.14 ± 0.80 → 86.81 ± 0.55 |
| Li₂O(111), 3 steps | 7 → 2 | 201.27 ± 2.87 → 153.75 ± 0.50 | 158.81 ± 0.66 → 109.35 ± 0.63 | 87.03 ± 0.61 → 87.44 ± 0.72 |
| Cu(111), 1 step | 3 → 1 | 114.05 ± 1.77 → 102.68 ± 0.63 | 68.56 ± 0.99 → 56.33 ± 1.17 | 86.61 ± 1.06 → 87.55 ± 1.16 |
| Private Li₂O(111), 3/6/3 steps | 6 → 3 | 61.00 ± 0.82 → 27.24 ± 0.24 | 54.37 ± 0.65 → 21.95 ± 0.20 | 87.30 ± 1.17 → 86.83 ± 0.66 |

Successful public calls matched in scientific IDs, termination pair identities,
ordered species, cells and positions. Both Cu(210) runs raised the ten-step
limit error. The private comparison starts from a prepared `Bulk`. The
baseline built each preselected shift and count separately. ST03 planned
and grouped the cuts from a 7 Å target. ASE numbers, cells, positions and
metadata matched exactly. Median peak RSS rose by up to 0.94 MiB on the
successful public cases. These small workloads show no general memory saving.

## Baseline checks

The following selection passed 215 tests with no skips in `calm-science`
on Python 3.12.16, NumPy 2.5.5, ASE 3.30.0 and spglib 2.8.0. These checks
cover the existing implementation. The separate Cu/Ni contact probe above
passed, as did direct span comparisons at \(q,q+1,2q\) for Cu(100), Cu(111),
Cu(210) and all three Li₂O(111) shifts within \(10^{-9}\) Å.

```bash
export SPGLIB_OLD_ERROR_HANDLING=False
python -m pytest -q -p no:cacheprovider --tb=short \
  tests/unit/slab/test_{target_width_contract,surface_snapshot,decorated_termination_enumeration,bounded_surface_gauges,interface_ready_cell_contract,oriented_slab_construction_invariants}.py \
  tests/slab/test_{zero_vacuum_surfaces,interface_ready_crystal_system_matrix,decorated_termination_integration,molecular_transport}.py \
  tests/unit/interface/test_{interface_construction_invariants,standalone_registry_search_m05a2,standalone_strained_bulk_excess_m05c,standalone_surface_work_m05c}.py
```
